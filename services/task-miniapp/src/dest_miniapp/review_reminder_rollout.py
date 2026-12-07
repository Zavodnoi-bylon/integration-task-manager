"""One-time, idempotent adoption of existing review tickets into daily reminders."""
from datetime import datetime

from psycopg.types.json import Jsonb

from .review_reminders import REMINDER_TYPE, REVIEW_GRACE, next_review_morning, review_reminder_key

_DATED_KEY = r":reminder:[0-9]{4}-[0-9]{2}-[0-9]{2}:[0-9]+$"
_PROFILES = ["kalisto", "mephisto"]


class _DryRun(Exception):
    def __init__(self, result):
        self.result = result


async def seed_review_reminders(connection, *, now: datetime, apply: bool = False) -> dict:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    try:
        async with connection.transaction():
            await connection.execute("SELECT pg_advisory_xact_lock(814211970261127)")
            active = await (await connection.execute(
                """SELECT count(*) AS n FROM ticketing.outbox
                   WHERE profile_key=ANY(%s) AND notification_type=%s AND status='sending'
                     AND deduplication_key !~ %s AND lease_expires_at>%s""",
                (_PROFILES, REMINDER_TYPE, _DATED_KEY, now),
            )).fetchone()
            if active["n"]:
                raise RuntimeError("Legacy reminder delivery is in flight; retry after its lease")
            retired = await connection.execute(
                """UPDATE ticketing.outbox SET status='skipped',locked_at=NULL,
                   lease_expires_at=NULL,lease_token=NULL,last_error_code='daily_reminder_rollout'
                   WHERE profile_key=ANY(%s) AND notification_type=%s
                     AND status IN ('pending','failed','sending') AND deduplication_key !~ %s""",
                (_PROFILES, REMINDER_TYPE, _DATED_KEY),
            )
            tickets = await (await connection.execute(
                """SELECT t.ticket_id,t.profile_key,t.requester_user_id,t.ticket_number,
                      t.review_cycle,t.review_started_at,
                      (SELECT e.event_id FROM ticketing.ticket_events e
                       WHERE e.ticket_id=t.ticket_id AND e.profile_key=t.profile_key
                         AND e.to_status='review'
                       ORDER BY e.occurred_at DESC,e.event_id DESC LIMIT 1) AS event_id
                   FROM ticketing.tickets t
                   JOIN ticketing.memberships m ON m.user_id=t.requester_user_id
                     AND m.profile_key=t.profile_key AND m.active
                   WHERE t.profile_key=ANY(%s) AND t.ticket_type_code='general'
                     AND t.status_code='review'
                     AND NOT EXISTS(SELECT 1 FROM ticketing.outbox o
                       WHERE o.ticket_id=t.ticket_id AND o.profile_key=t.profile_key
                         AND o.notification_type=%s AND o.review_cycle=t.review_cycle
                         AND o.status IN ('pending','failed','sending') AND o.deduplication_key ~ %s)
                   ORDER BY t.profile_key,t.ticket_id""",
                (_PROFILES, REMINDER_TYPE, _DATED_KEY),
            )).fetchall()
            result = {"applied": apply, "retired_legacy": retired.rowcount,
                      "enqueued": 0, "slots": {}}
            for ticket in tickets:
                if ticket["review_started_at"] is None:
                    raise RuntimeError("Review ticket has no review start timestamp")
                due_at = next_review_morning(max(now, ticket["review_started_at"] + REVIEW_GRACE))
                prefix = review_reminder_key(ticket["ticket_id"], ticket["review_cycle"], due_at)
                inserted = await connection.execute(
                    """INSERT INTO ticketing.outbox
                       (profile_key,ticket_id,event_id,recipient_user_id,notification_type,
                        deduplication_key,payload,available_at,review_cycle,required_status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'review')
                       ON CONFLICT(profile_key,deduplication_key) DO NOTHING""",
                    (ticket["profile_key"], ticket["ticket_id"], ticket["event_id"],
                     ticket["requester_user_id"], REMINDER_TYPE,
                     f"{prefix}:{ticket['requester_user_id']}",
                     Jsonb({"ticket_id": ticket["ticket_id"], "ticket_number": ticket["ticket_number"],
                            "review_cycle": ticket["review_cycle"], "public_reason": None}),
                     due_at, ticket["review_cycle"]),
                )
                if inserted.rowcount:
                    result["enqueued"] += 1
                    slot = f"{ticket['profile_key']}:{due_at.isoformat()}"
                    result["slots"][slot] = result["slots"].get(slot, 0) + 1
            if not apply:
                raise _DryRun(result)
            return result
    except _DryRun as probe:
        return probe.result
