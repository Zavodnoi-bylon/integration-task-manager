import asyncio
import unittest
from dataclasses import replace
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

import test_postgres as fixtures
from dest_miniapp.models import Actor
from dest_miniapp.gateway import ResourceNotFound
from dest_miniapp.notifications import TelegramDeliveryError
from dest_miniapp.outbox import PostgresOutboxWorker
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import AddMessageCommand, CatalogAdvertiser, CreateTicketCommand, DestinationRequestDetails, DraftSubmission, IdempotencyConflict, TicketWorkflow


class BlockedDelivery(fixtures.Delivery):
    def __init__(self):
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def send(self, **item):
        self.started.set()
        await self.release.wait()
        await super().send(**item)


@unittest.skipUnless(fixtures.DSN, "TEST_DATABASE_URL is required")
class RemainingReliabilityTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.PostgresIntegrationTests.asyncSetUp
    asyncTearDown = fixtures.PostgresIntegrationTests.asyncTearDown

    def workflow(self, formatter=None):
        return TicketWorkflow(
            PostgresTicketMutationUow(self.db, technical_actor_telegram_id=200),
            advertisers=fixtures.Catalog(), destination_formatter=formatter or fixtures.Formatter(),
            idempotency_reservations=PostgresIdempotencyReservations(self.db, poll_seconds=0.01),
        )

    async def draft_command(self, profile="kalisto"):
        async with self.db.pool.connection() as connection:
            if profile == "mephisto":
                for user_id, role in ((100, "client"), (200, "technician")):
                    await connection.execute(
                        "SELECT ticketing.register_member(%s,%s,NULL,'Fixture',%s,now())", (profile, user_id, role),
                    )
            row = await (await connection.execute(
                "SELECT ticketing.create_forwarded_draft(%s,100,100,123,'Original source',NULL,NULL,NULL,now()) AS id",
                (profile,),
            )).fetchone()
        draft_id = row["id"]
        return CreateTicketCommand(
            profile, Actor(100, "Client", "client"),
            uuid5(NAMESPACE_URL, f"ticket-draft:{profile}:{draft_id}"), "general", "Note\n\nEdited source",
            source_draft=DraftSubmission(draft_id, "Edited source", "Note", 1),
        )

    async def test_draft_commit_and_replay_are_atomic_in_both_profiles(self):
        from dest_miniapp.canonical import PostgresMiniAppGateway
        for profile in ("kalisto", "mephisto"):
            command = await self.draft_command(profile)
            workflow = self.workflow()
            first = await workflow.create_ticket(command)
            retry = await workflow.create_ticket(command)
            self.assertEqual(first.ticket_id, retry.ticket_id)
            self.assertTrue(retry.replayed)
            with self.assertRaises(IdempotencyConflict):
                await workflow.create_ticket(replace(command, body="changed payload"))
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute(
                    "SELECT status,ticket_id,edited_body,client_comment FROM ticketing.ticket_drafts WHERE draft_id=%s",
                    (command.source_draft.draft_id,),
                )).fetchone()
            self.assertEqual(row["status"], "submitted")
            self.assertEqual(row["ticket_id"], first.ticket_id)
            self.assertEqual(row["edited_body"], "Edited source")
            self.assertEqual(row["client_comment"], "Note")
            gateway = PostgresMiniAppGateway(
                self.db, profile_key=profile, profile_name=profile,
                advertiser_catalog=fixtures.EmptyCatalog(), postback_service=fixtures.EmptyPostbacks(),
            )
            with self.assertRaises(ResourceNotFound):
                await gateway.get_draft(profile_key=profile, actor=command.actor, draft_id=command.source_draft.draft_id)
            await gateway.get_draft(profile_key=profile, actor=command.actor, draft_id=command.source_draft.draft_id, include_submitted=True)
            with self.assertRaises(ResourceNotFound):
                await gateway.get_draft(profile_key=profile, actor=Actor(200, "Tech", "technician"),
                                        draft_id=command.source_draft.draft_id, include_submitted=True)

    async def test_failed_draft_finalization_rolls_back_ticket_and_outbox(self):
        from dest_miniapp.postgres import PostgresDatabase
        command = await self.draft_command()
        admin = PostgresDatabase(fixtures.DSN, max_size=1)
        await admin.open()
        try:
            async with admin.pool.connection() as connection:
                await connection.execute("""CREATE FUNCTION ticketing.verify_failed_submit() RETURNS trigger
                    LANGUAGE plpgsql AS $$ BEGIN IF NEW.status='submitted' THEN
                    RAISE EXCEPTION 'synthetic finalization failure'; END IF; RETURN NEW; END $$""")
                await connection.execute("""CREATE TRIGGER verify_failed_submit BEFORE UPDATE ON ticketing.ticket_drafts
                    FOR EACH ROW EXECUTE FUNCTION ticketing.verify_failed_submit()""")
            with self.assertRaisesRegex(Exception, "synthetic finalization failure"):
                await self.workflow().create_ticket(command)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute("""SELECT
                    (SELECT count(*) FROM ticketing.tickets) tickets,
                    (SELECT count(*) FROM ticketing.ticket_events) events,
                    (SELECT count(*) FROM ticketing.outbox) outbox,
                    (SELECT status FROM ticketing.ticket_drafts WHERE draft_id=%s) status""",
                    (command.source_draft.draft_id,),
                )).fetchone()
            self.assertEqual(tuple(row.values()), (0, 0, 0, "draft"))
        finally:
            async with admin.pool.connection() as connection:
                await connection.execute("DROP TRIGGER IF EXISTS verify_failed_submit ON ticketing.ticket_drafts")
                await connection.execute("DROP FUNCTION IF EXISTS ticketing.verify_failed_submit()")
            await admin.close()
        result = await self.workflow().create_ticket(command)
        self.assertFalse(result.replayed)

    async def test_destination_draft_retains_submitted_fields_in_both_profiles(self):
        for profile in ("kalisto", "mephisto"):
            command = await self.draft_command(profile)
            details = DestinationRequestDetails(
                naming="Original naming", offer_name="Offer", platform="own", approach="ASO",
                geo="PL", rate=Decimal("140"), currency="eur", landing_url="https://example.test/?click={clickid}",
            )
            command = replace(command, ticket_type="destination", advertiser=CatalogAdvertiser("catalog", "key"),
                              cap=20, cap_mode="lifetime", details=details if profile == "kalisto" else None,
                              important_comment="Important note")
            formatter = fixtures.MephistoFormatter() if profile == "mephisto" else fixtures.Formatter()
            result = await self.workflow(formatter).create_ticket(command)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute(
                    "SELECT * FROM ticketing.ticket_drafts WHERE draft_id=%s", (command.source_draft.draft_id,),
                )).fetchone()
            self.assertEqual(row["ticket_id"], result.ticket_id)
            self.assertEqual(row["advertiser_key"], "key")
            self.assertEqual(row["advertiser_kind"], "catalog")
            self.assertEqual(row["important_comment"], "Important note")
            self.assertEqual(row["cap"], 20)
            self.assertEqual(row["cap_mode"], "lifetime")
            self.assertEqual(row["naming"], details.naming if profile == "kalisto" else None)
            self.assertEqual(row["landing_url"], details.landing_url if profile == "kalisto" else None)
            self.assertEqual(row["edited_body"], "Edited source")

    async def test_cancel_during_formatting_cannot_leave_a_ticket(self):
        class Formatter(fixtures.MephistoFormatter):
            def __init__(self):
                self.started = asyncio.Event()
                self.release = asyncio.Event()
            async def format(self, request):
                self.started.set()
                await self.release.wait()
                return await super().format(request)
        formatter = Formatter()
        command = await self.draft_command("mephisto")
        command = replace(command, ticket_type="destination", advertiser=CatalogAdvertiser("catalog", "key"), cap=20, cap_mode="daily")
        task = asyncio.create_task(self.workflow(formatter).create_ticket(command))
        try:
            await asyncio.wait_for(formatter.started.wait(), 5)
            async with self.db.pool.connection() as connection:
                await connection.execute(
                    "UPDATE ticketing.ticket_drafts SET status='cancelled',cancelled_at=now() WHERE draft_id=%s",
                    (command.source_draft.draft_id,),
                )
            formatter.release.set()
            with self.assertRaises(ResourceNotFound):
                await asyncio.wait_for(task, 5)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute("SELECT count(*) AS total FROM ticketing.tickets")).fetchone()
            self.assertEqual(row["total"], 0)
        finally:
            formatter.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_permanent_delivery_and_exhausted_history_never_auto_replay(self):
        class Forbidden(fixtures.Delivery):
            async def send(self, **item):
                await super().send(**item)
                raise TelegramDeliveryError("telegram_forbidden", permanent=True)
        await self.workflow().create_ticket(CreateTicketCommand(
            "kalisto", Actor(100, "Client", "client"), UUID("64646464-6464-4464-8464-646464646464"), "general", "Synthetic task",
        ))
        delivery = Forbidden()
        worker = PostgresOutboxWorker(self.db, delivery, profile_key="kalisto")
        await worker.run_once()
        await worker.run_once()
        self.assertEqual(len(delivery.items), 1)
        async with self.db.pool.connection() as connection:
            row = await (await connection.execute("SELECT status,attempts,last_error_code FROM ticketing.outbox")).fetchone()
            self.assertEqual(tuple(row.values()), ("dead_letter", 1, "telegram_forbidden"))
            await connection.execute("UPDATE ticketing.outbox SET status='failed',attempts=8,last_error_code='TelegramDeliveryError'")
        await worker.run_once()
        self.assertEqual(len(delivery.items), 1)
        async with self.db.pool.connection() as connection:
            row = await (await connection.execute("SELECT status,last_error_code FROM ticketing.outbox")).fetchone()
            self.assertEqual(tuple(row.values()), ("dead_letter", "TelegramDeliveryError"))

    async def test_rate_limit_respects_retry_after(self):
        class Limited(fixtures.Delivery):
            async def send(self, **item):
                raise TelegramDeliveryError("telegram_rate_limited", retry_after=120)
        await self.workflow().create_ticket(CreateTicketCommand(
            "kalisto", Actor(100, "Client", "client"), UUID("65656565-6565-4565-8565-656565656565"), "general", "Synthetic task",
        ))
        await PostgresOutboxWorker(self.db, Limited(), profile_key="kalisto").run_once()
        async with self.db.pool.connection() as connection:
            row = await (await connection.execute(
                "SELECT status,last_error_code,extract(epoch FROM available_at-now()) AS delay FROM ticketing.outbox"
            )).fetchone()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error_code"], "telegram_rate_limited")
        self.assertGreater(row["delay"], 115)

    async def test_first_idempotency_insert_is_safe_under_forced_race(self):
        # Delay INSERT after the absent-row lookup so both callers overlap.
        from dest_miniapp.postgres import PostgresDatabase
        admin = PostgresDatabase(fixtures.DSN, max_size=1)
        await admin.open()
        try:
            async with admin.pool.connection() as connection:
                await connection.execute("""CREATE OR REPLACE FUNCTION ticketing.verify_slow_reservation()
                    RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN PERFORM pg_sleep(0.05); RETURN NEW; END $$""")
                await connection.execute("""CREATE TRIGGER verify_slow_reservation BEFORE INSERT
                    ON ticketing.miniapp_idempotency FOR EACH ROW EXECUTE FUNCTION ticketing.verify_slow_reservation()""")
            command = CreateTicketCommand(
                "kalisto", Actor(100, "Client", "client"),
                UUID("61616161-6161-4161-8161-616161616161"), "general", "Synthetic task",
            )
            workflow = self.workflow()
            first, second = await asyncio.wait_for(asyncio.gather(
                workflow.create_ticket(command), workflow.create_ticket(command),
            ), 10)
            self.assertEqual(first.ticket_id, second.ticket_id)
            self.assertEqual(sum(item.replayed for item in (first, second)), 1)
        finally:
            async with admin.pool.connection() as connection:
                await connection.execute("DROP TRIGGER IF EXISTS verify_slow_reservation ON ticketing.miniapp_idempotency")
                await connection.execute("DROP FUNCTION IF EXISTS ticketing.verify_slow_reservation()")
            await admin.close()

    async def test_late_sender_cannot_complete_reclaimed_delivery(self):
        await self.workflow().create_ticket(CreateTicketCommand(
            "kalisto", Actor(100, "Client", "client"),
            UUID("62626262-6262-4262-8262-626262626262"), "general", "Synthetic task",
        ))
        delivery = BlockedDelivery()
        first = PostgresOutboxWorker(self.db, delivery, profile_key="kalisto")
        task = asyncio.create_task(first.run_once(limit=1))
        try:
            await asyncio.wait_for(delivery.started.wait(), 5)
            async with self.db.pool.connection() as connection:
                await connection.execute("UPDATE ticketing.outbox SET lease_expires_at=now()-interval '1 second'")
            second = PostgresOutboxWorker(self.db, fixtures.Delivery(), profile_key="kalisto")
            claimed = await second._claim(1)
            self.assertEqual(len(claimed), 1)
            delivery.release.set()
            await asyncio.wait_for(task, 5)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute("SELECT status,attempts FROM ticketing.outbox")).fetchone()
            self.assertEqual(row["status"], "sending")
            self.assertEqual(row["attempts"], 2)
        finally:
            delivery.release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_late_failure_cannot_overwrite_new_success(self):
        await self.workflow().create_ticket(CreateTicketCommand(
            "kalisto", Actor(100, "Client", "client"),
            UUID("67676767-6767-4767-8767-676767676767"), "general", "Synthetic task",
        ))
        first = PostgresOutboxWorker(self.db, fixtures.Delivery(), profile_key="kalisto")
        previous = (await first._claim(1))[0]
        async with self.db.pool.connection() as connection:
            await connection.execute("UPDATE ticketing.outbox SET lease_expires_at=now()-interval '1 second'")
        second = PostgresOutboxWorker(self.db, fixtures.Delivery(), profile_key="kalisto")
        await second.run_once()
        await first._failed(previous, "telegram_forbidden", permanent=True)
        async with self.db.pool.connection() as connection:
            row = await (await connection.execute("SELECT status,attempts,last_error_code FROM ticketing.outbox")).fetchone()
        self.assertEqual(tuple(row.values()), ("sent", 2, None))

    async def test_inline_message_idempotency_is_safe_under_forced_race(self):
        from dest_miniapp.postgres import PostgresDatabase
        workflow = self.workflow()
        created = await workflow.create_ticket(CreateTicketCommand(
            "kalisto", Actor(100, "Client", "client"),
            UUID("68686868-6868-4868-8868-686868686868"), "general", "Synthetic task",
        ))
        admin = PostgresDatabase(fixtures.DSN, max_size=1)
        await admin.open()
        try:
            async with admin.pool.connection() as connection:
                await connection.execute("""CREATE FUNCTION ticketing.verify_slow_inline()
                    RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN PERFORM pg_sleep(0.05); RETURN NEW; END $$""")
                await connection.execute("""CREATE TRIGGER verify_slow_inline BEFORE INSERT ON ticketing.miniapp_idempotency
                    FOR EACH ROW EXECUTE FUNCTION ticketing.verify_slow_inline()""")
            command = AddMessageCommand(
                "kalisto", Actor(100, "Client", "client"), created.ticket_id,
                UUID("69696969-6969-4969-8969-696969696969"), "public", "Concurrent message",
            )
            results = await asyncio.wait_for(asyncio.gather(workflow.add_message(command), workflow.add_message(command)), 10)
            self.assertEqual(sum(result.replayed for result in results), 1)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute(
                    "SELECT count(*) AS total FROM ticketing.ticket_messages WHERE body='Concurrent message'"
                )).fetchone()
            self.assertEqual(row["total"], 1)
        finally:
            async with admin.pool.connection() as connection:
                await connection.execute("DROP TRIGGER IF EXISTS verify_slow_inline ON ticketing.miniapp_idempotency")
                await connection.execute("DROP FUNCTION IF EXISTS ticketing.verify_slow_inline()")
            await admin.close()

    async def test_only_current_delivery_is_leased_not_the_whole_batch(self):
        for number in range(3):
            await self.workflow().create_ticket(CreateTicketCommand(
                "kalisto", Actor(100, "Client", "client"),
                UUID(f"63636363-6363-4363-8363-{number:012d}"), "general", f"Synthetic task {number}",
            ))
        delivery = BlockedDelivery()
        task = asyncio.create_task(PostgresOutboxWorker(self.db, delivery, profile_key="kalisto").run_once(limit=3))
        try:
            await asyncio.wait_for(delivery.started.wait(), 5)
            async with self.db.pool.connection() as connection:
                row = await (await connection.execute(
                    "SELECT count(*) AS total FROM ticketing.outbox WHERE status='sending'"
                )).fetchone()
            self.assertEqual(row["total"], 1)
        finally:
            delivery.release.set()
            await asyncio.wait_for(task, 5)
