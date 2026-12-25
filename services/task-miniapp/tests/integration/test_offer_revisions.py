import unittest
from uuid import uuid4

import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.domain import WorkflowAction
from dest_miniapp.gateway import AccessDenied
from dest_miniapp.models import Actor
from dest_miniapp.offer_builder import OfferIssue, Plan, Revision
from dest_miniapp.offer_revisions import edit_offer, read_versions
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import (
    CatalogAdvertiser,
    CreateTicketCommand,
    DraftSubmission,
    IdempotencyConflict,
    MephistoNamingOptions,
    TicketWorkflow,
    TransitionCommand,
)


@unittest.skipUnless(fixtures.DSN, "TEST_DATABASE_URL required")
class RevisionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.PostgresIntegrationTests.asyncSetUp
    asyncTearDown = fixtures.PostgresIntegrationTests.asyncTearDown

    async def test_revision_lifecycle_and_concurrent_edits(self):
        async with self.db.pool.connection() as conn:
            for uid, role in ((100, "client"), (200, "technician")):
                await conn.execute(
                    "SELECT ticketing.register_member('mephisto',%s,NULL,'Fixture',%s,now())",
                    (uid, role),
                )
            draft = (
                await (
                    await conn.execute(
                        "SELECT ticketing.create_forwarded_draft('mephisto',100,100,989,'Offer',NULL,NULL,NULL,now()) AS id"
                    )
                ).fetchone()
            )["id"]
        client = Actor(100, "Fixture", "client")
        tech = Actor(200, "Fixture", "technician")
        catalog = fixtures.Catalog()
        workflow = TicketWorkflow(
            PostgresTicketMutationUow(self.db, technical_actor_telegram_id=200),
            advertisers=catalog,
            destination_formatter=None,
            idempotency_reservations=PostgresIdempotencyReservations(
                self.db, poll_seconds=0.01
            ),
        )
        plan = Plan(
            links=[
                {"id": 1, "url": "https://example.test/landing?id=123&click={subid}"}
            ],
            rows=[
                {
                    "id": i,
                    "link": 1,
                    "source": "FB",
                    "approach": "Slots",
                    "product": "Product",
                    "geo": g,
                    "rate": str(120 + i),
                    "currency": "EUR",
                    "mode": "daily",
                    "cap": str(10 * i),
                }
                for i, g in enumerate(["HU", "CZ"], 1)
            ],
        )
        command = CreateTicketCommand(
            "mephisto",
            client,
            uuid4(),
            "destination",
            "Offer",
            advertiser=CatalogAdvertiser("catalog", "test"),
            cap=10,
            cap_mode="daily",
            important_comment="",
            mephisto_naming=MephistoNamingOptions(),
            offer_plan=plan.model_dump(),
            source_draft=DraftSubmission(draft, "Offer", "", 1),
        )
        created = await workflow.create_ticket(command)
        tid = created.ticket_id
        self.assertTrue((await workflow.create_ticket(command)).replayed)
        gateway = PostgresMiniAppGateway(
            self.db,
            profile_key="mephisto",
            profile_name="Mephisto",
            advertiser_catalog=fixtures.EmptyCatalog(),
            postback_service=fixtures.EmptyPostbacks(),
        )

        async def view():
            return await gateway.get_ticket_view(
                profile_key="mephisto", actor=tech, ticket_id=tid
            )

        def close(v):
            return workflow.transition(
                TransitionCommand(
                    "mephisto",
                    tech,
                    tid,
                    uuid4(),
                    WorkflowAction.COMPLETE_DESTINATION,
                    expected_revision=v,
                )
            )

        old = await view()
        self.assertIsNone(old.important_comment)
        self.assertEqual(old.offer_number, 1)
        self.assertEqual(len(old.destination_results), 2)
        self.assertNotIn("subid", old.destination_results[0].url)
        await close(1)
        state = await read_versions(self.db, tid, client)
        self.assertIsNone((await read_versions(self.db, tid, tech))["current"])
        data = {
            "expected_version": state["version"],
            "plan": state["current"]["plan"],
            "important_comment": "Updated",
        }
        data["plan"]["rows"][1]["rate"] = "150"
        data["plan"]["rows"][1]["naming"] = data["plan"]["rows"][1]["naming"].replace(
            "122€", "150€"
        )
        key = uuid4()

        async def edit(actor, token):
            return await edit_offer(
                self.db, catalog, tid, actor, Revision(**data), token
            )

        with self.assertRaises(AccessDenied):
            await edit(tech, uuid4())
        self.assertEqual((await edit(client, key)).status, "open")
        self.assertTrue((await edit(client, key)).replayed)
        with self.assertRaises(OfferIssue):
            await edit(client, uuid4())
        with self.assertRaises(IdempotencyConflict):
            await close(1)
        curr = await view()
        self.assertEqual(curr.offer_number, 2)
        self.assertIn("150€", curr.destination_results[1].naming)
        self.assertIn("ставка", curr.conversation[-1].body)
        self.assertEqual(curr.important_comment, "Updated")
        state = await read_versions(self.db, tid, client)
        self.assertEqual([x["number"] for x in state["history"]], [2, 1, 1])
        self.assertTrue(state["history"][1]["closed"])
        self.assertIn("122€", state["history"][2]["rows"][1]["naming"])
        delta = state["history"][0]["delta"]
        self.assertNotIn("delta", state["history"][2])
        self.assertEqual([row["id"] for row in delta["rows"]], [2])
        self.assertEqual(
            delta["rows"][0]["fields"],
            [{"field": "rate", "before": "122", "after": "150"}],
        )
        self.assertEqual(
            delta["shared"], [{"field": "important", "before": "", "after": "Updated"}]
        )
        staff_history = await read_versions(self.db, tid, tech)
        self.assertIsNone(staff_history["current"])
        self.assertEqual(staff_history["history"], state["history"])
        data.update(
            expected_version=state["version"],
            plan=state["current"]["plan"],
            important_comment="Newest",
        )
        self.assertEqual((await edit(client, uuid4())).status, "open")
        self.assertEqual((await close(3)).status, "completed")
        history = (await read_versions(self.db, tid, tech))["history"]
        self.assertTrue(history[0]["closed"])
        self.assertEqual(history[1]["delta"]["rows"], [])
        self.assertEqual(history[1]["delta"]["shared"][0]["before"], "Updated")
        self.assertEqual(history[2]["delta"], delta)
        async with self.db.pool.connection() as conn:
            sent = await (
                await conn.execute(
                    "SELECT notification_type FROM ticketing.outbox WHERE ticket_id=%s AND payload->>'public_reason' LIKE 'Автор %%' ORDER BY notification_type",
                    (tid,),
                )
            ).fetchall()
            self.assertEqual(
                [r["notification_type"] for r in sent],
                ["staff_public_message", "staff_ticket_reopened"],
            )
