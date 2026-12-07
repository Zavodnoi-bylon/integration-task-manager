from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import re
from collections.abc import Callable
from typing import Any, Protocol
from uuid import UUID, uuid4

from .postgres import PostgresDatabase
from .notifications import TelegramDeliveryError
from .review_reminders import REMINDER_TYPE, REVIEW_GRACE, first_review_reminder, following_review_morning


class NotificationDelivery(Protocol):
    async def send(
        self, *, profile_key: str, telegram_user_id: int,
        notification_type: str, payload: dict[str, Any],
    ) -> None: ...


@dataclass(frozen=True)
class OutboxItem:
    outbox_id: int
    profile_key: str
    telegram_user_id: int
    notification_type: str
    payload: dict[str, Any]
    attempts: int
    lease_token: UUID


class PostgresOutboxWorker:
    def __init__(
        self, database: PostgresDatabase, delivery: NotificationDelivery,
        *, profile_key: str, lease_seconds: int = 60, max_attempts: int = 8,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if lease_seconds <= 0 or max_attempts <= 0:
            raise ValueError("outbox lease and attempt limit must be positive")
        self._database = database
        self._delivery = delivery
        self._profile_key = profile_key
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts
        self._clock = clock or (lambda: datetime.now(UTC))

    async def run_once(self, *, limit: int = 25) -> int:
        handled = 0
        for _ in range(limit):
            # Claim immediately before delivery: waiting items must not burn lease.
            items = await self._claim(1)
            if not items:
                break
            item = items[0]
            try:
                await self._delivery.send(
                    profile_key=item.profile_key,
                    telegram_user_id=item.telegram_user_id,
                    notification_type=item.notification_type,
                    payload=item.payload,
                )
            except TelegramDeliveryError as exc:
                await self._failed(item, exc.error_code, retry_after=exc.retry_after, permanent=exc.permanent)
            except Exception as exc:
                await self._failed(item, type(exc).__name__)
            else:
                await self._sent(item)
            handled += 1
        return handled

    async def _claim(self, limit: int) -> list[OutboxItem]:
        now = self._clock()
        lease = now + timedelta(seconds=self._lease_seconds)
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                exhausted = await connection.execute(
                    """UPDATE ticketing.outbox SET status='dead_letter',
                       locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,
                       last_error_code=coalesce(last_error_code,'retry_exhausted')
                       WHERE profile_key=%s AND attempts>=%s AND (
                         status IN ('pending','failed') OR
                         (status='sending' AND (lease_expires_at IS NULL OR lease_expires_at<=%s))
                       ) RETURNING outbox_id,notification_type""", (self._profile_key, self._max_attempts, now)
                )
                for expired in await exhausted.fetchall():
                    if expired["notification_type"] == REMINDER_TYPE:
                        await self._schedule_next_reminder(connection, expired["outbox_id"], now)
                rows = await (await connection.execute(
                    """
                    SELECT o.*,u.telegram_user_id,t.status_code,t.ticket_number,
                           t.review_cycle AS current_cycle,t.review_started_at
                    FROM ticketing.outbox o
                    JOIN ticketing.telegram_users u ON u.user_id=o.recipient_user_id
                    LEFT JOIN ticketing.tickets t ON t.ticket_id=o.ticket_id
                                               AND t.profile_key=o.profile_key
                    WHERE o.profile_key=%s AND o.available_at<=%s
                      AND o.attempts<%s AND (
                        o.status IN ('pending','failed') OR
                        (o.status='sending' AND o.lease_expires_at<=%s)
                    )
                    ORDER BY o.available_at,o.outbox_id
                    FOR UPDATE OF o SKIP LOCKED LIMIT %s
                    """, (self._profile_key, now, self._max_attempts, now, min(limit, 1))
                )).fetchall()
                result: list[OutboxItem] = []
                for row in rows:
                    eligible = (
                        (row["required_status"] is None
                         or row["required_status"] == row["status_code"])
                        and (row["review_cycle"] is None
                             or row["review_cycle"] == row["current_cycle"])
                    )
                    if row["notification_type"] == REMINDER_TYPE and row["review_started_at"] is None:
                        eligible = False
                    if not eligible:
                        await connection.execute(
                            """UPDATE ticketing.outbox SET status='skipped',
                               locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,
                               last_error_code='condition_not_met'
                               WHERE outbox_id=%s""", (row["outbox_id"],)
                        )
                        continue
                    if row["notification_type"] == REMINDER_TYPE and now <= row["review_started_at"] + REVIEW_GRACE:
                        await connection.execute(
                            """UPDATE ticketing.outbox SET status='pending',available_at=%s,
                               locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,
                               last_error_code='review_grace_pending'
                               WHERE outbox_id=%s""",
                            (first_review_reminder(row["review_started_at"]), row["outbox_id"]),
                        )
                        continue
                    ownership = uuid4()
                    await connection.execute(
                        """UPDATE ticketing.outbox SET status='sending',locked_at=%s,
                           lease_expires_at=%s,attempts=attempts+1,lease_token=%s
                           WHERE outbox_id=%s""", (now, lease, ownership, row["outbox_id"])
                    )
                    payload = dict(row["payload"])
                    if row["ticket_number"] is not None:
                        payload["ticket_number"] = int(row["ticket_number"])
                    result.append(OutboxItem(
                        outbox_id=int(row["outbox_id"]),
                        profile_key=row["profile_key"],
                        telegram_user_id=int(row["telegram_user_id"]),
                        notification_type=row["notification_type"],
                        payload=payload, attempts=int(row["attempts"]) + 1,
                        lease_token=ownership,
                    ))
                return result

    async def _schedule_next_reminder(self, connection, outbox_id: int, now: datetime) -> None:
        due_at = following_review_morning(now)
        # Keep each day's delivery history and atomically seed the next slot.
        # Required status/cycle are checked again immediately before delivery.
        await connection.execute(
            """INSERT INTO ticketing.outbox
               (profile_key,ticket_id,event_id,recipient_user_id,notification_type,
                deduplication_key,payload,available_at,review_cycle,required_status)
               SELECT t.profile_key,t.ticket_id,o.event_id,t.requester_user_id,%s,
                 concat('ticket:',t.ticket_id,':review:',t.review_cycle,':reminder:',%s::text,':',t.requester_user_id),
                 o.payload,%s,t.review_cycle,'review'
               FROM ticketing.outbox o
               JOIN ticketing.tickets t ON t.ticket_id=o.ticket_id AND t.profile_key=o.profile_key
               JOIN ticketing.memberships m ON m.user_id=t.requester_user_id AND m.profile_key=t.profile_key AND m.active
               WHERE o.outbox_id=%s AND o.profile_key=%s AND o.notification_type=%s
                 AND o.status IN ('sent','dead_letter') AND t.ticket_type_code='general'
                 AND t.status_code='review' AND t.review_cycle=o.review_cycle
                 AND t.review_started_at<%s-interval '24 hours'
               ON CONFLICT (profile_key,deduplication_key) DO NOTHING""",
            (REMINDER_TYPE, due_at.date().isoformat(), due_at, outbox_id,
             self._profile_key, REMINDER_TYPE, due_at),
        )

    async def _sent(self, item: OutboxItem) -> None:
        now = self._clock()
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                result = await connection.execute(
                    """UPDATE ticketing.outbox SET status='sent',sent_at=%s,
                       locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,last_error_code=NULL
                       WHERE outbox_id=%s AND profile_key=%s AND status='sending' AND lease_token=%s""",
                    (now, item.outbox_id, item.profile_key, item.lease_token),
                )
                if result.rowcount and item.notification_type == REMINDER_TYPE:
                    await self._schedule_next_reminder(connection, item.outbox_id, now)

    async def _failed(
        self, item: OutboxItem, error_code: str, *, retry_after: int | None = None,
        permanent: bool = False,
    ) -> None:
        delay = max(min(3600, 2 ** min(item.attempts, 10)), retry_after or 0)
        terminal = permanent or item.attempts >= self._max_attempts
        safe_code = re.sub(r"[^a-zA-Z0-9_]", "_", error_code)[:128]
        now = self._clock()
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                result = await connection.execute(
                    """UPDATE ticketing.outbox SET status=%s,available_at=%s,
                       locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,last_error_code=%s
                       WHERE outbox_id=%s AND profile_key=%s AND status='sending' AND lease_token=%s""",
                    ("dead_letter" if terminal else "failed", now + timedelta(seconds=delay),
                     safe_code, item.outbox_id, item.profile_key, item.lease_token),
                )
                if result.rowcount and terminal and item.notification_type == REMINDER_TYPE:
                    await self._schedule_next_reminder(connection, item.outbox_id, now)
        if terminal and result.rowcount:
            logging.getLogger(__name__).error(
                "Outbox terminal failure profile=%s id=%s attempts=%s code=%s",
                item.profile_key, item.outbox_id, item.attempts, safe_code,
            )
