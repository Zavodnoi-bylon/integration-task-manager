from __future__ import annotations

from .creation_diagnostics import creation_snapshot

import secrets
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb
from psycopg.errors import LockNotAvailable, RaiseException

from .domain import (
    EventKind,
    MessagePlan,
    NotificationIntentDraft,
    TicketSnapshot,
    TransitionPlan,
)
from .gateway import AccessDenied, ResourceNotFound
from .models import Actor
from .permissions import can_delete_tickets
from .postgres import PostgresDatabase, lock_idempotency_scope, mutation_result_json
from .use_cases import (
    AddMessageCommand,
    DraftConflict,
    DeleteTicketCommand,
    TicketDeletionResult,
    TicketDeletionBusy,
    TicketDeletionNumberMismatch,
    IdempotencyConflict,
    IdempotencyScope,
    MutationContext,
    MutationResult,
    PreparedTicketAggregate,
    TicketMutationUnitOfWork,
    TransitionCommand,
)


class PostgresTicketMutationUow(TicketMutationUnitOfWork):
    def __init__(
        self,
        database: PostgresDatabase,
        *,
        technical_actor_telegram_id: int,
    ) -> None:
        self._database = database
        self._technical_actor_telegram_id = technical_actor_telegram_id

    async def delete_ticket(self, command: DeleteTicketCommand) -> TicketDeletionResult:
        if not can_delete_tickets(command.actor):
            raise AccessDenied("ticket deletion is restricted to the owner")
        try:
            async with self._database.pool.connection() as connection:
                async with connection.transaction():
                    row = await (await connection.execute(
                        "SELECT ticketing.delete_ticket_as_owner(%s,%s,%s,%s,%s) AS result",
                        (command.profile_key, command.actor.telegram_user_id,
                         command.ticket_id, command.ticket_number, command.idempotency_key),
                    )).fetchone()
            return TicketDeletionResult(**row["result"])
        except LockNotAvailable as exc:
            raise TicketDeletionBusy from exc
        except RaiseException as exc:
            reason = exc.diag.message_primary
            if reason == "ticket_delete_forbidden":
                raise AccessDenied("ticket deletion is restricted to the owner") from exc
            if reason == "ticket_delete_not_found":
                raise ResourceNotFound from exc
            if reason == "ticket_delete_number_mismatch":
                raise TicketDeletionNumberMismatch from exc
            if reason == "ticket_delete_delivery_busy":
                raise TicketDeletionBusy from exc
            if reason == "ticket_delete_idempotency_conflict":
                raise IdempotencyConflict from exc
            raise

    async def create_ticket(
        self,
        context: MutationContext,
        aggregate: PreparedTicketAggregate,
        *,
        idempotency: IdempotencyScope,
        idempotency_lease: str,
        payload_hash: str,
        event,
        notification: NotificationIntentDraft,
    ) -> MutationResult:
        now = datetime.now(UTC)
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                replay = await _lock_reserved_idempotency(
                    connection, idempotency, payload_hash, idempotency_lease
                )
                if replay:
                    return replay
                actor_id, actor = await _actor(connection, context.profile_key,
                                               context.actor.telegram_user_id)
                _same_role(context.actor, actor)
                if actor.is_buyer(context.profile_key) and (
                    aggregate.ticket_type != "general" or context.source_draft is not None
                ):
                    raise AccessDenied("buyers can create only general tickets")
                draft = None
                if context.source_draft is not None:
                    draft = await (await connection.execute(
                        "SELECT status,version,form_state FROM ticketing.ticket_drafts "
                        "WHERE draft_id=%s AND profile_key=%s AND author_user_id=%s FOR UPDATE",
                        (context.source_draft.draft_id, context.profile_key, actor_id),
                    )).fetchone()
                    if draft is None or draft["status"] != "draft":
                        raise ResourceNotFound
                    if draft["version"] != context.source_draft.expected_version:
                        raise DraftConflict
                row = await (
                    await connection.execute(
                        """
                        INSERT INTO ticketing.tickets
                            (profile_key,ticket_number,requester_user_id,status_code,
                             ticket_type_code,description,title,important_comment,
                             new_advertiser,request_key,source,
                             created_at,updated_at,metadata)
                        VALUES (
                            %s,ticketing.next_ticket_number(%s),%s,'open',%s,%s,%s,%s,
                            %s,%s,'ui',%s,%s,%s
                        )
                        RETURNING ticket_id,ticket_number,review_cycle
                        """,
                        (
                            context.profile_key, context.profile_key, actor_id,
                            aggregate.ticket_type,
                            aggregate.formatted_ticket, aggregate.title,
                            aggregate.important_comment,
                            aggregate.new_advertiser,
                            idempotency.namespace,
                            now, now, Jsonb({
                                "creation_settings": creation_snapshot(aggregate, draft["form_state"] if draft else None),
                                **({"offer_revision":aggregate.offer_revision} if aggregate.offer_revision else {}),
                                "advertiser_name": aggregate.advertiser_name,
                                "cap": aggregate.cap,
                                "cap_mode": aggregate.cap_mode,
                                "used_fallback": aggregate.used_fallback,
                                **({"url_parameter_instructions": list(aggregate.url_parameter_instructions)}
                                   if aggregate.url_parameter_instructions else {}),
                            }),
                        ),
                    )
                ).fetchone()
                ticket_id = int(row["ticket_id"])
                if aggregate.destination_request is not None:
                    request = aggregate.destination_request
                    details = request.details
                    await connection.execute(
                        """
                        INSERT INTO ticketing.destination_requests
                            (ticket_id,profile_key,advertiser_key,advertiser_name,
                             naming,offer_name,platform,approach,geo,rate,currency,
                             cap,cap_unlimited,cap_mode,landing_url,
                             clickid_subid,additional,source_body,processing_status,
                             created_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        """,
                        (
                            ticket_id,
                            context.profile_key,
                            request.advertiser_key,
                            request.advertiser_name,
                            details.naming,
                            details.offer_name,
                            details.platform,
                            details.approach,
                            details.geo,
                            details.rate,
                            details.currency,
                            request.cap if isinstance(request.cap, int) else None,
                            request.cap == "uncap",
                            request.cap_mode,
                            details.landing_url,
                            details.clickid_subid,
                            details.additional,
                            request.source_body,
                            request.processing_status,
                            now,
                        ),
                    )
                for order, destination in enumerate(
                    aggregate.destination_results, start=1
                ):
                    await connection.execute(
                        """
                        INSERT INTO ticketing.destination_results
                            (ticket_id,profile_key,result_order,naming,destination_url,
                             warnings,created_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                        """,
                        (
                            ticket_id,
                            context.profile_key,
                            order,
                            destination.naming,
                            destination.url,
                            list(destination.warnings),
                            now,
                        ),
                    )
                event_id = await _insert_event(
                    connection, ticket_id, context.profile_key, actor_id, actor.role,
                    "created", None, None, f"{idempotency.namespace}:event", now,
                    {"workflow_action": event.kind.value,
                     **({"offer_revision":aggregate.offer_revision} if aggregate.offer_revision else {})},
                )
                if aggregate.source_public_message:
                    message_id = await _insert_message(
                        connection, ticket_id, context.profile_key, actor_id,
                        actor.role, "public", aggregate.source_public_message,
                        f"{idempotency.namespace}:source", now,
                    )
                    await _insert_event(
                        connection, ticket_id, context.profile_key, actor_id,
                        actor.role, "public_message", None, None,
                        f"{idempotency.namespace}:source:event", now,
                        {"message_id": message_id}, message_id=message_id,
                    )
                if aggregate.internal_note:
                    staff_id, staff_role = await _technical_staff(
                        connection,
                        context.profile_key,
                        self._technical_actor_telegram_id,
                    )
                    message_id = await _insert_message(
                        connection, ticket_id, context.profile_key, staff_id,
                        staff_role, "internal",
                        f"Техническая пометка: {aggregate.internal_note}",
                        f"{idempotency.namespace}:internal", now,
                    )
                    await _insert_event(
                        connection, ticket_id, context.profile_key, staff_id,
                        staff_role, "internal_note", None, None,
                        f"{idempotency.namespace}:internal:event", now,
                        {"message_id": message_id}, message_id=message_id,
                    )
                await _insert_notifications(
                    connection, context.profile_key, ticket_id,
                    int(row["ticket_number"]), event_id,
                    (notification,), now,
                )
                result = MutationResult(
                    ticket_id, "open", aggregate.ticket_type, int(row["review_cycle"]),
                    ticket_number=int(row["ticket_number"]),
                )
                await _complete_idempotency(
                    connection, idempotency, idempotency_lease, result
                )
                if context.source_draft is not None:
                    await _finalize_source_draft(connection, context, aggregate, ticket_id, now)
                return result

    async def add_message(
        self,
        command: AddMessageCommand,
        *,
        idempotency: IdempotencyScope,
        payload_hash: str,
        planner,
    ) -> MutationResult:
        now = datetime.now(UTC)
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                actor_id, actor = await _actor(
                    connection, command.profile_key, command.actor.telegram_user_id
                )
                _same_role(command.actor, actor)
                replay, lease = await _begin_inline_idempotency(
                    connection, idempotency, payload_hash, actor_id
                )
                if replay:
                    await _visible_ticket(connection, command.profile_key, actor_id, actor, command.ticket_id)
                    return replay
                ticket, snapshot = await _visible_ticket(
                    connection, command.profile_key, actor_id, actor,
                    command.ticket_id,
                )
                plan: MessagePlan = planner(snapshot)
                message_id = await _insert_message(
                    connection, command.ticket_id, command.profile_key, actor_id,
                    actor.role, plan.visibility, plan.body,
                    f"{idempotency.namespace}:message", now,
                )
                event_id = await _insert_event(
                    connection, command.ticket_id, command.profile_key, actor_id,
                    actor.role,
                    "public_message" if plan.visibility == "public" else "internal_note",
                    None, None, f"{idempotency.namespace}:event", now,
                    {"message_id": message_id}, message_id=message_id,
                )
                await connection.execute(
                    "UPDATE ticketing.tickets SET updated_at=%s,version=version+1 "
                    "WHERE ticket_id=%s", (now, command.ticket_id)
                )
                await _insert_notifications(
                    connection, command.profile_key, command.ticket_id,
                    int(ticket["ticket_number"]), event_id,
                    plan.notifications, now,
                )
                result = MutationResult(
                    command.ticket_id, ticket["status_code"],
                    ticket["ticket_type_code"], int(ticket["review_cycle"]),
                    ticket_number=int(ticket["ticket_number"]),
                )
                await _complete_idempotency(connection, idempotency, lease, result)
                return result

    async def transition(
        self,
        command: TransitionCommand,
        *,
        idempotency: IdempotencyScope,
        payload_hash: str,
        planner,
    ) -> MutationResult:
        now = datetime.now(UTC)
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                actor_id, actor = await _actor(
                    connection, command.profile_key, command.actor.telegram_user_id
                )
                _same_role(command.actor, actor)
                replay, lease = await _begin_inline_idempotency(
                    connection, idempotency, payload_hash, actor_id
                )
                if replay:
                    await _visible_ticket(connection, command.profile_key, actor_id, actor, command.ticket_id)
                    return replay
                ticket, snapshot = await _visible_ticket(
                    connection, command.profile_key, actor_id, actor,
                    command.ticket_id,
                )
                revision = (ticket.get("metadata") or {}).get("offer_revision")
                if revision and command.action.value == "complete_destination" and command.expected_revision != revision["number"]:
                    raise IdempotencyConflict("stale destination revision")
                plan: TransitionPlan = planner(snapshot)
                message_id = None
                if plan.public_message:
                    message_id = await _insert_message(
                        connection, command.ticket_id, command.profile_key,
                        actor_id, actor.role, "public", plan.public_message,
                        f"{idempotency.namespace}:reason", now,
                    )
                closed_at = now if plan.new_status == "completed" else None
                review_started_at = now if plan.new_status == "review" else None
                accepted_at = (
                    now if plan.event.kind is EventKind.GENERAL_ACCEPTED else None
                )
                await connection.execute(
                    """
                    UPDATE ticketing.tickets SET
                        status_code=%s,review_cycle=%s,review_started_at=%s,
                        first_review_at=CASE WHEN %s='review'
                            THEN coalesce(first_review_at,%s) ELSE first_review_at END,
                        accepted_at=%s,closed_at=%s,
                        updated_at=%s,version=version+1
                    WHERE ticket_id=%s AND profile_key=%s
                    """,
                    (
                        plan.new_status, plan.review_cycle, review_started_at,
                        plan.new_status, now, accepted_at, closed_at, now,
                        command.ticket_id, command.profile_key,
                    ),
                )
                event_id = await _insert_event(
                    connection, command.ticket_id, command.profile_key, actor_id,
                    actor.role, "status_changed", ticket["status_code"],
                    plan.new_status, f"{idempotency.namespace}:event", now,
                    {
                        "workflow_action": plan.event.kind.value,
                        **({"offer_number": revision["number"]} if revision else {}),
                        "review_cycle": plan.event.review_cycle,
                        "public_reason": plan.event.public_reason,
                    }, message_id=message_id,
                )
                await _insert_notifications(
                    connection, command.profile_key, command.ticket_id,
                    int(ticket["ticket_number"]), event_id,
                    plan.notifications, now,
                )
                result = MutationResult(
                    command.ticket_id, plan.new_status,
                    ticket["ticket_type_code"], plan.review_cycle,
                    ticket_number=int(ticket["ticket_number"]),
                )
                await _complete_idempotency(connection, idempotency, lease, result)
                return result


async def _actor(connection, profile_key: str, telegram_user_id: int):
    row = await (await connection.execute(
        """SELECT u.user_id,u.telegram_user_id,u.display_name,m.role,m.active,m.access_kind
           FROM ticketing.telegram_users u JOIN ticketing.memberships m USING(user_id)
           WHERE u.telegram_user_id=%s AND m.profile_key=%s AND m.active FOR SHARE OF m""",
        (telegram_user_id, profile_key),
    )).fetchone()
    if row is None:
        raise AccessDenied("membership inactive")
    return int(row["user_id"]), Actor(
        int(row["telegram_user_id"]), row["display_name"], row["role"], True, row["access_kind"]
    )


def _same_role(request_actor: Actor, database_actor: Actor) -> None:
    if (request_actor.role, request_actor.access_kind) != (database_actor.role, database_actor.access_kind):
        raise AccessDenied("membership changed")


async def _visible_ticket(connection, profile_key, actor_id, actor, ticket_id):
    params: list[Any] = [ticket_id, profile_key]
    owner_clause = ""
    if actor.is_supervisor:
        owner_clause = """
          AND (
            requester_user_id=%s
            OR EXISTS (
                SELECT 1
                FROM ticketing.supervisor_subordinates ss
                JOIN ticketing.memberships supervisor_membership
                  ON supervisor_membership.profile_key=ss.profile_key
                 AND supervisor_membership.user_id=ss.supervisor_user_id
                JOIN ticketing.memberships subordinate_membership
                  ON subordinate_membership.profile_key=ss.profile_key
                 AND subordinate_membership.user_id=ss.subordinate_user_id
                WHERE ss.profile_key=t.profile_key
                  AND ss.supervisor_user_id=%s
                  AND ss.subordinate_user_id=t.requester_user_id
                  AND ss.active
                  AND supervisor_membership.active
                  AND supervisor_membership.role='supervisor'
                  AND subordinate_membership.active
                  AND (t.profile_key<>'mephisto' OR (
                      subordinate_membership.access_kind='buyer' AND t.ticket_type_code='general'
                  ))
            )
          )
        """
        params.extend((actor_id, actor_id))
    elif not actor.is_staff:
        owner_clause = " AND requester_user_id=%s"
        params.append(actor_id)
    if actor.is_buyer(profile_key):
        owner_clause += " AND ticket_type_code='general'"
    row = await (await connection.execute(
        "SELECT * FROM ticketing.tickets t WHERE ticket_id=%s AND profile_key=%s"
        + owner_clause + " FOR UPDATE", params,
    )).fetchone()
    if row is None:
        raise ResourceNotFound
    team_managed = False
    if profile_key == "mephisto" and actor.is_supervisor and row["requester_user_id"] != actor_id:
        # Lock the active relationship and both memberships through the decision.
        # Team removal/revocation is serialized with this transaction.
        relation = await (await connection.execute(
            "SELECT ticketing.lock_buyer_team_link(%s,%s,%s) AS allowed",
            (profile_key, actor_id, row["requester_user_id"]),
        )).fetchone()
        if relation is None or not relation["allowed"] or row["ticket_type_code"] != "general":
            raise ResourceNotFound
        team_managed = True
    requester = await (await connection.execute(
        "SELECT telegram_user_id FROM ticketing.telegram_users WHERE user_id=%s",
        (row["requester_user_id"],),
    )).fetchone()
    return row, TicketSnapshot(
        ticket_id=int(row["ticket_id"]), profile_key=profile_key,
        ticket_type=row["ticket_type_code"], status=row["status_code"],
        author_telegram_user_id=int(requester["telegram_user_id"]),
        review_cycle=int(row["review_cycle"]), event_sequence=int(row["version"]),
        team_managed=team_managed,
    )


async def _technical_staff(
    connection, profile_key: str, telegram_user_id: int
) -> tuple[int, str]:
    row = await (await connection.execute(
        """SELECT m.user_id,m.role FROM ticketing.memberships m
           JOIN ticketing.telegram_users u USING(user_id)
           WHERE m.profile_key=%s AND u.telegram_user_id=%s AND m.active
             AND m.role IN ('admin','technician')
           LIMIT 1""",
        (profile_key, telegram_user_id),
    )).fetchone()
    if row is None:
        raise AccessDenied("configured technical actor is not active staff")
    return int(row["user_id"]), row["role"]


async def _insert_message(
    connection, ticket_id, profile_key, author_id, author_role,
    visibility, body, key, sent_at,
) -> int:
    row = await (await connection.execute(
        """INSERT INTO ticketing.ticket_messages
             (ticket_id,profile_key,author_user_id,author_role,visibility,body,
              idempotency_key,sent_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING message_id""",
        (ticket_id, profile_key, author_id, author_role, visibility, body, key, sent_at),
    )).fetchone()
    return int(row["message_id"])


async def _insert_event(
    connection, ticket_id, profile_key, actor_id, actor_role, event_type,
    from_status, to_status, key, occurred_at, metadata, *, message_id=None,
) -> int:
    row = await (await connection.execute(
        """INSERT INTO ticketing.ticket_events
             (ticket_id,profile_key,actor_user_id,actor_role,event_type,
              from_status,to_status,message_id,idempotency_key,occurred_at,metadata)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING event_id""",
        (ticket_id, profile_key, actor_id, actor_role, event_type,
         from_status, to_status, message_id, key, occurred_at, Jsonb(metadata)),
    )).fetchone()
    return int(row["event_id"])


async def _insert_notifications(
    connection, profile_key: str, ticket_id: int, ticket_number: int, event_id: int,
    intents: tuple[NotificationIntentDraft, ...], now: datetime,
) -> None:
    for intent in intents:
        if intent.target_telegram_user_id is None:
            recipients = await (await connection.execute(
                """SELECT m.user_id FROM ticketing.memberships m
                   WHERE m.profile_key=%s AND m.active
                     AND m.role IN ('admin','technician')""",
                (profile_key,),
            )).fetchall()
        else:
            recipients = await (await connection.execute(
                """SELECT u.user_id FROM ticketing.telegram_users u
                   JOIN ticketing.memberships m USING(user_id)
                   WHERE u.telegram_user_id=%s AND m.profile_key=%s AND m.active""",
                (intent.target_telegram_user_id, profile_key),
            )).fetchall()
        for recipient in recipients:
            recipient_id = int(recipient["user_id"])
            await connection.execute(
                """INSERT INTO ticketing.outbox
                     (profile_key,ticket_id,event_id,recipient_user_id,
                      notification_type,deduplication_key,payload,available_at,
                      review_cycle,required_status)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (profile_key,deduplication_key) DO NOTHING""",
                (
                    profile_key, ticket_id, event_id, recipient_id,
                    intent.kind.value, f"{intent.dedup_key}:{recipient_id}",
                    Jsonb({
                        "ticket_id": ticket_id,
                        "ticket_number": ticket_number,
                        "public_reason": intent.public_reason,
                        "review_cycle": intent.review_cycle,
                    }), intent.due_at or now, intent.review_cycle,
                    intent.deliver_if_status,
                ),
            )


async def _begin_inline_idempotency(
    connection, scope: IdempotencyScope, payload_hash: str, actor_id: int,
) -> tuple[MutationResult | None, str]:
    await lock_idempotency_scope(connection, scope.namespace)
    row = await (await connection.execute(
        "SELECT * FROM ticketing.miniapp_idempotency WHERE namespace=%s FOR UPDATE",
        (scope.namespace,),
    )).fetchone()
    if row:
        if row["payload_hash"] != payload_hash:
            raise IdempotencyConflict("idempotency payload mismatch")
        if row["state"] == "completed":
            payload = row["response"]
            return MutationResult(
                int(payload["ticket_id"]), payload["status"], payload["ticket_type"],
                int(payload["review_cycle"]), True,
                int(payload.get("ticket_number") or payload["ticket_id"]),
            ), ""
    lease = str(UUID(bytes=secrets.token_bytes(16)))
    expires = datetime.now(UTC) + timedelta(seconds=60)
    if row:
        await connection.execute(
            """UPDATE ticketing.miniapp_idempotency SET state='processing',
               lease_token=%s,lease_expires_at=%s,updated_at=now(),last_error_code=NULL
               WHERE namespace=%s""", (UUID(lease), expires, scope.namespace)
        )
    else:
        await connection.execute(
            """INSERT INTO ticketing.miniapp_idempotency
               (namespace,profile_key,actor_user_id,operation,request_uuid,payload_hash,
                state,lease_token,lease_expires_at)
               VALUES (%s,%s,%s,%s,%s,%s,'processing',%s,%s)""",
            (scope.namespace, scope.profile_key, actor_id, scope.operation, scope.key,
             payload_hash, UUID(lease), expires),
        )
    return None, lease


async def _finalize_source_draft(connection, context, aggregate, ticket_id, now) -> None:
    draft = context.source_draft
    assert draft is not None
    request = aggregate.destination_request
    details = request.details if request else None
    destination = aggregate.ticket_type == "destination"
    await connection.execute(
        """UPDATE ticketing.ticket_drafts SET
            status='submitted',ticket_id=%s,submitted_at=%s,updated_at=%s,
            ticket_type=%s,edited_body=%s,client_comment=%s,
            advertiser_kind=%s,advertiser_key=%s,advertiser_name=%s,
            cap=%s,cap_unlimited=%s,cap_mode=%s,important_comment=%s,
            naming=%s,offer_name=%s,platform=%s,approach=%s,geo=%s,rate=%s,currency=%s,
            landing_url=%s,clickid_subid=%s,additional=%s,mephisto_naming=%s
        WHERE draft_id=%s AND profile_key=%s""",
        (ticket_id, now, now, aggregate.ticket_type, draft.edited_body, draft.client_comment,
         ("new" if aggregate.new_advertiser else "catalog") if destination else None,
         aggregate.advertiser_key, aggregate.advertiser_name if aggregate.new_advertiser else None,
         aggregate.cap if isinstance(aggregate.cap, int) else None,
         aggregate.cap == "uncap", aggregate.cap_mode, aggregate.important_comment,
         details.naming if details else None, details.offer_name if details else None,
         details.platform if details else None, details.approach if details else None,
         details.geo if details else None, details.rate if details else None,
         details.currency if details else None, details.landing_url if details else None,
         details.clickid_subid if details else "", details.additional if details else "",
         Jsonb(asdict(aggregate.mephisto_naming) if aggregate.mephisto_naming else {}),
         draft.draft_id, context.profile_key),
    )


async def _lock_reserved_idempotency(
    connection, scope: IdempotencyScope, payload_hash: str, lease_token: str,
) -> MutationResult | None:
    row = await (await connection.execute(
        "SELECT * FROM ticketing.miniapp_idempotency WHERE namespace=%s FOR UPDATE",
        (scope.namespace,),
    )).fetchone()
    if row is None or row["payload_hash"] != payload_hash:
        raise IdempotencyConflict("missing or conflicting reservation")
    if row["state"] == "completed":
        payload = row["response"]
        return MutationResult(
            int(payload["ticket_id"]), payload["status"], payload["ticket_type"],
            int(payload["review_cycle"]), True,
            int(payload.get("ticket_number") or payload["ticket_id"]),
        )
    if row["state"] != "processing" or row["lease_token"] != UUID(lease_token):
        raise IdempotencyConflict("idempotency lease lost")
    return None


async def _complete_idempotency(
    connection, scope: IdempotencyScope, lease_token: str, result: MutationResult,
) -> None:
    cursor = await connection.execute(
        """UPDATE ticketing.miniapp_idempotency SET state='completed',
           lease_token=NULL,lease_expires_at=NULL,response=%s,completed_at=now(),
           updated_at=now(),last_error_code=NULL
           WHERE namespace=%s AND state='processing' AND lease_token=%s""",
        (Jsonb(mutation_result_json(result)), scope.namespace, UUID(lease_token)),
    )
    if cursor.rowcount != 1:
        raise IdempotencyConflict("idempotency lease lost")
