"""A revision is a new public event. The original result and closing events remain intact."""

from datetime import UTC, datetime
from hashlib import sha256

from psycopg.types.json import Jsonb

from .domain import NotificationIntentDraft, NotificationKind
from .gateway import AccessDenied, ResourceNotFound
from .offer_builder import OfferIssue, _cap, cap_groups, validate_plan
from .postgres_uow import (
    _actor,
    _begin_inline_idempotency,
    _complete_idempotency,
    _insert_event,
    _insert_message,
    _insert_notifications,
    _same_role,
    _visible_ticket,
)
from .use_cases import (
    DestinationResult,
    IdempotencyScope,
    MutationResult,
    ResolvedAdvertiser,
)

PROFILE = "mephisto"
FIELDS = {
    "product": "продукт",
    "geo": "GEO",
    "rate": "ставка",
    "currency": "валюта",
    "cap": "CAP",
    "source": "источник",
    "approach": "подход",
    "mode": "период",
    "label": "метка",
    "group": "общий CAP",
    "link": "ленд",
    "url": "URL",
    "naming": "нейминг",
}


def changes(old, new):
    before = {r["id"]: r for r in old["plan"]["rows"]}
    after = {r["id"]: r for r in new["plan"]["rows"]}
    lines = []
    for n in [*before, *(after.keys() - before.keys())]:
        if n not in after:
            lines.append(f"Дест №{n} удалён")
        elif n not in before:
            lines.append(f"Дест №{n} добавлен")
        else:
            fields = [
                label
                for field, label in FIELDS.items()
                if before[n][field] != after[n][field]
            ]
            if fields:
                lines.append(f"Дест №{n} — " + ", ".join(fields))
    if old["important_comment"] != new["important_comment"]:
        lines.append("Важный комментарий")
    if old["instructions"] != new["instructions"]:
        lines.append("Параметры лендингов")
    return lines


def _parameter_values(revision):
    values = {}
    for item in revision["instructions"]:
        key = (item["source_url_index"], item["parameter"])
        values.setdefault(key, []).append(item["value"])
    return {key: "\n".join(parts) for key, parts in values.items()}


def revision_delta(old, new):
    """Compare saved public values only. Row IDs survive edits and deletions."""
    before = {r["id"]: r for r in old["plan"]["rows"]}
    after = {r["id"]: r for r in new["plan"]["rows"]}
    rows = []
    for number in sorted(after.keys() | before.keys()):
        a, b = before.get(number), after.get(number)
        if a is None or b is None:
            row = b or a
            rows.append(
                {
                    "id": number,
                    "kind": "added" if b else "removed",
                    "naming": row["naming"],
                    "url": row["url"],
                }
            )
            continue
        keys = [key for key in FIELDS if a[key] != b[key]]
        # The automatic name is already the heading. Keep explicit renames.
        if "naming" in keys and len(keys) > 1 and not b.get("manual_name"):
            keys.remove("naming")
        fields = [{"field": key, "before": a[key], "after": b[key]} for key in keys]
        if fields:
            rows.append(
                {
                    "id": number,
                    "kind": "changed",
                    "naming": b["naming"],
                    "fields": fields,
                }
            )
    shared = []
    if old["important_comment"] != new["important_comment"]:
        shared.append(
            {
                "field": "important",
                "before": old["important_comment"],
                "after": new["important_comment"],
            }
        )
    previous, current = _parameter_values(old), _parameter_values(new)
    for key in sorted(previous.keys() | current.keys()):
        if previous.get(key) != current.get(key):
            shared.append(
                {
                    "field": "parameter",
                    "link": key[0],
                    "parameter": key[1],
                    "before": previous.get(key, ""),
                    "after": current.get(key, ""),
                }
            )
    return {"rows": rows, "shared": shared}


async def read_versions(database, ticket_id, actor):
    # The gateway checks visibility, including read-only grants, before this call.
    async with database.pool.connection() as conn:
        records = await (
            await conn.execute(
                """SELECT t.version,u.display_name,e.occurred_at,e.to_status,
                e.metadata->'offer_revision' AS revision,e.metadata->>'offer_number' AS closed_version,
                requester.telegram_user_id=%s AS own
                FROM ticketing.tickets t
                JOIN ticketing.telegram_users requester ON requester.user_id=t.requester_user_id
                JOIN ticketing.ticket_events e USING(profile_key,ticket_id)
                JOIN ticketing.telegram_users u ON u.user_id=e.actor_user_id
                WHERE t.profile_key=%s AND t.ticket_id=%s AND t.metadata ? 'offer_revision'
                AND (e.metadata ? 'offer_revision' OR (e.to_status='completed' AND e.metadata ? 'offer_number'))
                ORDER BY e.event_id DESC""",
                (actor.telegram_user_id, PROFILE, ticket_id),
            )
        ).fetchall()
    if not records or actor.is_buyer(PROFILE):
        raise ResourceNotFound
    history = []
    current = None
    newer = None
    for event in records:
        rev = event["revision"]
        entry = {"author": event["display_name"], "time": event["occurred_at"]}
        if rev:
            if event["own"] and current is None:
                current = rev
            # Events arrive newest first. A closure has no snapshot of its own.
            if newer is not None:
                next_entry, next_rev = newer
                if next_rev["number"] == rev["number"] + 1:
                    next_entry["delta"] = revision_delta(rev, next_rev)
            newer = entry, rev
            entry.update(
                number=rev["number"],
                important=rev["important_comment"],
                instructions=rev["instructions"],
                rows=[
                    {k: r[k] for k in ("id", "link", "naming", "url", "group")}
                    for r in rev["plan"]["rows"]
                ],
            )
        else:
            entry.update(number=int(event["closed_version"]), closed=True)
        history.append(entry)
    return {"history": history, "current": current, "version": records[0]["version"]}


async def edit_offer(database, catalog, ticket_id, request_actor, payload, key):
    from app.services.destination_contract import render_results

    scope = IdempotencyScope(
        PROFILE, request_actor.telegram_user_id, "edit_destination", key
    )
    digest = sha256(f"{ticket_id}:{payload.model_dump_json()}".encode()).hexdigest()
    async with database.pool.connection() as conn, conn.transaction():
        uid, actor = await _actor(conn, PROFILE, request_actor.telegram_user_id)
        _same_role(request_actor, actor)
        replay, lease = await _begin_inline_idempotency(conn, scope, digest, uid)
        ticket, _ = await _visible_ticket(conn, PROFILE, uid, actor, ticket_id)
        if actor.is_buyer(PROFILE) or uid != ticket["requester_user_id"]:
            raise AccessDenied("author only")
        old = ticket["metadata"].get("offer_revision")
        if not old or ticket["ticket_type_code"] != "destination":
            raise ResourceNotFound
        if replay:
            return replay
        if payload.expected_version != ticket["version"]:
            raise OfferIssue(
                "Тикет уже изменён. Откройте свежую версию и сравните изменения."
            )
        plan = payload.plan
        plan.comment = old["plan"]["comment"]
        catalog_key = old["catalog_key"]
        advertiser = (
            await catalog.resolve(profile_key=PROFILE, catalog_key=catalog_key)
            if catalog_key
            else ResolvedAdvertiser(old["advertiser"])
        )
        if advertiser.name != old["advertiser"]:
            raise OfferIssue(
                "Изменилось название рекламодателя. Проверьте каталог перед правкой."
            )
        pref = old["preferences"]
        notes = validate_plan(
            plan,
            advertiser,
            not catalog_key,
            no_rate=pref["no_rate"],
            multigeo=pref["multigeo"],
        )
        rev = dict(
            old,
            plan=plan.model_dump(),
            important_comment=payload.important_comment.strip(),
            number=old["number"] + 1,
            last_row=max(old.get("last_row", 0), *(row.id for row in plan.rows)),
            instructions=notes,
            groups=cap_groups(plan),
        )
        fields = changes(old, rev)
        if not fields:
            raise OfferIssue("Данные не изменились.")
        results = [DestinationResult(r.naming, r.url) for r in plan.rows]
        caps = {(_cap(r), r.mode) for r in plan.rows}
        cap, mode = next(iter(caps)) if len(caps) == 1 else (None, None)
        extra = {
            "offer_revision": rev,
            "current_destinations": [
                {"naming": r.naming, "url": r.url} for r in results
            ],
            "url_parameter_instructions": notes,
            "cap": cap,
            "cap_mode": mode,
        }
        now = datetime.now(UTC)
        await conn.execute(
            """UPDATE ticketing.tickets SET description=%s,title=%s,
            important_comment=%s,metadata=metadata||%s,status_code='open',
            closed_at=NULL,accepted_at=NULL,review_started_at=NULL,updated_at=%s,version=version+1
            WHERE ticket_id=%s AND profile_key=%s""",
            (
                render_results(results),
                results[0].naming,
                rev["important_comment"] or None,
                Jsonb(extra),
                now,
                ticket_id,
                PROFILE,
            ),
        )
        reopened = ticket["status_code"] != "open"
        reason = (
            f"Автор {actor.display_name} изменил данные тикета. Версия {rev['number']}.\n"
            + "\n".join(fields)
        )
        if reopened:
            reason += "\nЗадача возвращена в работу."
        mid = await _insert_message(
            conn,
            ticket_id,
            PROFILE,
            uid,
            actor.role,
            "public",
            reason,
            scope.namespace + ":message",
            now,
        )
        eid = await _insert_event(
            conn,
            ticket_id,
            PROFILE,
            uid,
            actor.role,
            "public_message",
            None,
            None,
            scope.namespace + ":event",
            now,
            {"offer_revision": rev, "message_id": mid},
            message_id=mid,
        )
        kind = NotificationKind.STAFF_PUBLIC_MESSAGE
        if reopened:
            kind = NotificationKind.STAFF_TICKET_REOPENED
            await _insert_event(
                conn,
                ticket_id,
                PROFILE,
                uid,
                actor.role,
                "status_changed",
                ticket["status_code"],
                "open",
                scope.namespace + ":reopened",
                now,
                {
                    "workflow_action": "ticket_reopened",
                    "offer_number": rev["number"],
                    "review_cycle": ticket["review_cycle"],
                },
            )
        number = int(ticket["ticket_number"])
        await _insert_notifications(
            conn,
            PROFILE,
            ticket_id,
            number,
            eid,
            (
                NotificationIntentDraft(
                    kind, scope.namespace + ":notice", None, public_reason=reason
                ),
            ),
            now,
        )
        result = MutationResult(
            ticket_id,
            "open",
            "destination",
            ticket["review_cycle"],
            ticket_number=number,
        )
        await _complete_idempotency(conn, scope, lease, result)
        return result
