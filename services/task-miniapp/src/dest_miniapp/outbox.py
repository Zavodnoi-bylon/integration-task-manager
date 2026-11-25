from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
import re
from typing import Any, Protocol
from uuid import UUID, uuid4

from .postgres import PostgresDatabase
from .notifications import TelegramDeliveryError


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
    ) -> None:
        if lease_seconds <= 0 or max_attempts <= 0:
            raise ValueError("outbox lease and attempt limit must be positive")
        self._database = database
        self._delivery = delivery
        self._profile_key = profile_key
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts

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
        now = datetime.now(UTC)
        lease = now + timedelta(seconds=self._lease_seconds)
        async with self._database.pool.connection() as connection:
            async with connection.transaction():
                await connection.execute(
                    """UPDATE ticketing.outbox SET status='dead_letter',
                       locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,
                       last_error_code=coalesce(last_error_code,'retry_exhausted')
                       WHERE profile_key=%s AND attempts>=%s AND (
                         status IN ('pending','failed') OR
                         (status='sending' AND (lease_expires_at IS NULL OR lease_expires_at<=%s))
                       )""", (self._profile_key, self._max_attempts, now)
                )
                rows = await (await connection.execute(
                    """
                    SELECT o.*,u.telegram_user_id,t.status_code,t.ticket_number,
                           t.review_cycle AS current_cycle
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
                    if not eligible:
                        await connection.execute(
                            """UPDATE ticketing.outbox SET status='skipped',
                               locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,
                               last_error_code='condition_not_met'
                               WHERE outbox_id=%s""", (row["outbox_id"],)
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

    async def _sent(self, item: OutboxItem) -> None:
        async with self._database.pool.connection() as connection:
            await connection.execute(
                """UPDATE ticketing.outbox SET status='sent',sent_at=now(),
                   locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,last_error_code=NULL
                   WHERE outbox_id=%s AND profile_key=%s AND status='sending' AND lease_token=%s""",
                (item.outbox_id, item.profile_key, item.lease_token)
            )

    async def _failed(
        self, item: OutboxItem, error_code: str, *, retry_after: int | None = None,
        permanent: bool = False,
    ) -> None:
        delay = max(min(3600, 2 ** min(item.attempts, 10)), retry_after or 0)
        terminal = permanent or item.attempts >= self._max_attempts
        safe_code = re.sub(r"[^a-zA-Z0-9_]", "_", error_code)[:128]
        async with self._database.pool.connection() as connection:
            result = await connection.execute(
                """UPDATE ticketing.outbox SET status=%s,available_at=%s,
                   locked_at=NULL,lease_expires_at=NULL,lease_token=NULL,last_error_code=%s
                   WHERE outbox_id=%s AND profile_key=%s AND status='sending' AND lease_token=%s""",
                ("dead_letter" if terminal else "failed", datetime.now(UTC) + timedelta(seconds=delay),
                 safe_code, item.outbox_id, item.profile_key, item.lease_token),
            )
        if terminal and result.rowcount:
            logging.getLogger(__name__).error(
                "Outbox terminal failure profile=%s id=%s attempts=%s code=%s",
                item.profile_key, item.outbox_id, item.attempts, safe_code,
            )
