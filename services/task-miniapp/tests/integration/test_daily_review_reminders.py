import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import test_postgres as fixtures
from dest_miniapp.domain import WorkflowAction
from dest_miniapp.models import Actor
from dest_miniapp.notifications import TelegramDeliveryError
from dest_miniapp.outbox import PostgresOutboxWorker
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.review_reminder_rollout import seed_review_reminders
from dest_miniapp.review_reminders import (
    REMINDER_TYPE,
    following_review_morning,
    review_reminder_key,
)
from dest_miniapp.use_cases import (
    CreateTicketCommand,
    TicketWorkflow,
    TransitionCommand,
)


class Clock:
    value = datetime(2030, 1, 2, 8, tzinfo=UTC)

    def __call__(self):
        return self.value


class PermanentFailure(fixtures.Delivery):
    async def send(self, **item):
        raise TelegramDeliveryError("telegram_forbidden", permanent=True)


@unittest.skipUnless(fixtures.DSN, "TEST_DATABASE_URL is required")
class DailyReviewReminderTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.PostgresIntegrationTests.asyncSetUp
    asyncTearDown = fixtures.PostgresIntegrationTests.asyncTearDown

    async def review(self, profile="kalisto"):
        async with self.db.pool.connection() as c:
            for uid, role in ((100, "client"), (200, "technician")):
                await c.execute(
                    "SELECT ticketing.register_member(%s,%s,NULL,'Fixture',%s,now())",
                    (profile, uid, role),
                )
        workflow = TicketWorkflow(
            PostgresTicketMutationUow(self.db, technical_actor_telegram_id=200),
            advertisers=fixtures.Catalog(),
            destination_formatter=fixtures.Formatter(),
            idempotency_reservations=PostgresIdempotencyReservations(self.db),
        )
        ticket = await workflow.create_ticket(
            CreateTicketCommand(
                profile,
                Actor(100, "Client", "client"),
                uuid4(),
                "general",
                "Daily reminder fixture",
            )
        )
        await workflow.transition(
            TransitionCommand(
                profile,
                Actor(200, "Tech", "technician"),
                ticket.ticket_id,
                uuid4(),
                WorkflowAction.SUBMIT_REVIEW,
            )
        )
        async with self.db.pool.connection() as c:
            row = await (
                await c.execute(
                    "UPDATE ticketing.tickets SET review_started_at=%s WHERE ticket_id=%s RETURNING requester_user_id",
                    (self.clock.value - timedelta(hours=25), ticket.ticket_id),
                )
            ).fetchone()
            await c.execute(
                "UPDATE ticketing.outbox SET status='sent',sent_at=%s WHERE ticket_id=%s AND notification_type<>%s",
                (self.clock.value, ticket.ticket_id, REMINDER_TYPE),
            )
            key = (
                review_reminder_key(ticket.ticket_id, 1, self.clock.value)
                + ":"
                + str(row["requester_user_id"])
            )
            await c.execute(
                "UPDATE ticketing.outbox SET available_at=%s,deduplication_key=%s WHERE ticket_id=%s AND notification_type=%s",
                (self.clock.value, key, ticket.ticket_id, REMINDER_TYPE),
            )
        return ticket, workflow

    def worker(self, profile="kalisto", delivery=None, **kwargs):
        return PostgresOutboxWorker(
            self.db,
            delivery or self.delivery,
            profile_key=profile,
            clock=self.clock,
            **kwargs,
        )

    async def rows(self, ticket):
        async with self.db.pool.connection() as c:
            return await (
                await c.execute(
                    "SELECT * FROM ticketing.outbox WHERE ticket_id=%s AND notification_type=%s ORDER BY outbox_id",
                    (ticket.ticket_id, REMINDER_TYPE),
                )
            ).fetchall()

    def prepare(self):
        self.clock = Clock()
        self.delivery = fixtures.Delivery()

    async def test_both_profiles_repeat_daily_until_accepted_or_returned(self):
        self.prepare()
        for profile, action in (
            ("kalisto", WorkflowAction.ACCEPT),
            ("mephisto", WorkflowAction.RETURN),
        ):
            ticket, workflow = await self.review(profile)
            worker = self.worker(profile)
            for day in range(2):
                previous = len(self.delivery.items)
                await worker.run_once()
                self.assertEqual(len(self.delivery.items) - previous, 1)
                await worker.run_once()
                self.assertEqual(
                    len(self.delivery.items) - previous,
                    1,
                    "same day must not be sent twice",
                )
                rows = await self.rows(ticket)
                self.assertEqual(sum(r["status"] == "sent" for r in rows), day + 1)
                future = [r for r in rows if r["status"] == "pending"]
                self.assertEqual(len(future), 1)
                self.assertEqual(
                    future[0]["available_at"],
                    following_review_morning(self.clock.value),
                )
                self.assertEqual(self.delivery.items[-1]["telegram_user_id"], 100)
                self.clock.value += timedelta(days=1)
            before = len(
                [
                    x
                    for x in self.delivery.items
                    if x["notification_type"] == REMINDER_TYPE
                ]
            )
            await workflow.transition(
                TransitionCommand(
                    profile,
                    Actor(100, "Client", "client"),
                    ticket.ticket_id,
                    uuid4(),
                    action,
                    "Please adjust" if action is WorkflowAction.RETURN else None,
                )
            )
            await worker.run_once()
            after = len(
                [
                    x
                    for x in self.delivery.items
                    if x["notification_type"] == REMINDER_TYPE
                ]
            )
            self.assertEqual(after, before)
            self.assertEqual((await self.rows(ticket))[-1]["status"], "skipped")

    async def test_exactly_or_less_than_24_hours_is_deferred(self):
        self.prepare()
        for hours in (23, 24):
            ticket, _ = await self.review()
            async with self.db.pool.connection() as c:
                await c.execute(
                    "UPDATE ticketing.tickets SET review_started_at=%s WHERE ticket_id=%s",
                    (self.clock.value - timedelta(hours=hours), ticket.ticket_id),
                )
            await self.worker().run_once()
            self.assertEqual(self.delivery.items, [])
            row = (await self.rows(ticket))[0]
            self.assertEqual(row["status"], "pending")
            self.assertEqual(
                row["available_at"], following_review_morning(self.clock.value)
            )

    async def test_parallel_workers_and_stale_acknowledgement_have_one_next_slot(self):
        self.prepare()
        ticket, _ = await self.review()
        a, b = self.worker(), self.worker()
        await asyncio.gather(a.run_once(), b.run_once())
        self.assertEqual(len(self.delivery.items), 1)
        self.assertEqual(
            sum(r["status"] == "pending" for r in await self.rows(ticket)), 1
        )
        self.clock.value += timedelta(days=1)
        old = (await a._claim(1))[0]
        async with self.db.pool.connection() as c:
            await c.execute(
                "UPDATE ticketing.outbox SET lease_expires_at=%s WHERE outbox_id=%s",
                (self.clock.value - timedelta(seconds=1), old.outbox_id),
            )
        fresh = (await b._claim(1))[0]
        await a._sent(old)
        self.assertEqual(
            len(await self.rows(ticket)), 2, "stale owner must not enqueue a new day"
        )
        await b._sent(fresh)
        await b._sent(fresh)
        self.assertEqual(len(await self.rows(ticket)), 3)

    async def test_terminal_failure_and_exhausted_lease_do_not_break_following_days(
        self,
    ):
        self.prepare()
        ticket, _ = await self.review()
        worker = self.worker(delivery=PermanentFailure())
        with self.assertLogs("dest_miniapp.outbox", level="ERROR"):
            await worker.run_once()
        rows = await self.rows(ticket)
        self.assertEqual([r["status"] for r in rows], ["dead_letter", "pending"])
        self.clock.value += timedelta(days=1)
        next_worker = self.worker()
        item = (await next_worker._claim(1))[0]
        async with self.db.pool.connection() as c:
            await c.execute(
                "UPDATE ticketing.outbox SET attempts=8,lease_expires_at=%s WHERE outbox_id=%s",
                (self.clock.value - timedelta(seconds=1), item.outbox_id),
            )
        await next_worker.run_once()
        self.assertEqual(
            [r["status"] for r in await self.rows(ticket)],
            ["dead_letter", "dead_letter", "pending"],
        )
        self.clock.value += timedelta(days=1)
        await next_worker.run_once()
        self.assertEqual(len(self.delivery.items), 1)

    async def test_new_review_cycle_invalidates_old_future_reminders(self):
        self.prepare()
        ticket, workflow = await self.review()
        await self.worker().run_once()
        await workflow.transition(
            TransitionCommand(
                "kalisto",
                Actor(100, "Client", "client"),
                ticket.ticket_id,
                uuid4(),
                WorkflowAction.RETURN,
                "Fix",
            )
        )
        await workflow.transition(
            TransitionCommand(
                "kalisto",
                Actor(200, "Tech", "technician"),
                ticket.ticket_id,
                uuid4(),
                WorkflowAction.SUBMIT_REVIEW,
            )
        )
        self.clock.value += timedelta(days=1)
        # Only the old cycle's pending entry is due; the fresh cycle keeps its own grace.
        async with self.db.pool.connection() as c:
            await c.execute(
                "UPDATE ticketing.tickets SET review_started_at=%s WHERE ticket_id=%s",
                (self.clock.value, ticket.ticket_id),
            )
        # Each skipped stale event ends one poll, as in the existing worker loop.
        for _ in range(4):
            await self.worker().run_once()
        reminders = [
            x for x in self.delivery.items if x["notification_type"] == REMINDER_TYPE
        ]
        self.assertEqual(len(reminders), 1)
        self.assertEqual((await self.rows(ticket))[1]["status"], "skipped")

    async def test_rollout_preserves_sent_history_is_dry_run_safe_and_idempotent(self):
        self.prepare()
        tickets = []
        for profile, status in (("kalisto", "sent"), ("mephisto", "pending")):
            ticket, _ = await self.review(profile)
            tickets.append(ticket)
            async with self.db.pool.connection() as c:
                await c.execute(
                    "UPDATE ticketing.outbox SET status=%s,deduplication_key=concat('ticket:',ticket_id,':review:1:reminder:',recipient_user_id) WHERE ticket_id=%s AND notification_type=%s",
                    (status, ticket.ticket_id, REMINDER_TYPE),
                )
        before = [len(await self.rows(t)) for t in tickets]
        async with self.db.pool.connection() as c:
            dry = await seed_review_reminders(c, now=self.clock.value)
        self.assertEqual(dry["enqueued"], 2)
        self.assertEqual(dry["retired_legacy"], 1)
        self.assertEqual([len(await self.rows(t)) for t in tickets], before)
        async with self.db.pool.connection() as c:
            applied = await seed_review_reminders(c, now=self.clock.value, apply=True)
        self.assertEqual(applied["enqueued"], 2)
        self.assertEqual((await self.rows(tickets[0]))[0]["status"], "sent")
        self.assertEqual((await self.rows(tickets[1]))[0]["status"], "skipped")
        async with self.db.pool.connection() as c:
            again = await seed_review_reminders(c, now=self.clock.value, apply=True)
        self.assertEqual(again["enqueued"], 0)
        self.assertEqual(again["retired_legacy"], 0)
