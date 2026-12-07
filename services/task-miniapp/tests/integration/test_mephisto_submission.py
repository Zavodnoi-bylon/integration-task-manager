import unittest
import psycopg
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.dto import DraftSaveInput
from dest_miniapp.models import Actor
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import CatalogAdvertiser, CreateTicketCommand, DestinationFormatResult, DestinationFormattingError, DestinationResult, DraftSubmission, IdempotencyConflict, MephistoNamingOptions, TicketWorkflow


class ToggleFormatter:
    fail=True
    calls=0
    async def format(self,request):
        self.calls+=1
        if self.fail:raise DestinationFormattingError('Destination query parameter count changed unexpectedly')
        return DestinationFormatResult('Valid result',None,results=(DestinationResult('Advertiser | Product | FB | BR | Slots | 16$ | cap 30 FTD daily','https://example.test/?id=1'),))
    def fallback(self,request):raise AssertionError('Mephisto must not create a fallback task')


@unittest.skipUnless(fixtures.DSN,'TEST_DATABASE_URL is required')
class MephistoSubmissionPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.PostgresIntegrationTests.asyncSetUp
    asyncTearDown=fixtures.PostgresIntegrationTests.asyncTearDown

    async def setup_draft(self):
        async with self.db.pool.connection() as c:
            for uid,role in ((100,'client'),(200,'technician')):
                await c.execute("SELECT ticketing.register_member('mephisto',%s,NULL,'Fixture',%s,now())",(uid,role))
            row=await(await c.execute("SELECT ticketing.create_forwarded_draft('mephisto',100,100,989,'Original source',NULL,NULL,NULL,now()) AS id")).fetchone()
        return row['id']

    async def test_failed_preparation_creates_nothing_and_edited_retry_succeeds_once(self):
        draft=await self.setup_draft();formatter=ToggleFormatter()
        workflow=TicketWorkflow(PostgresTicketMutationUow(self.db,technical_actor_telegram_id=200),advertisers=fixtures.Catalog(),destination_formatter=formatter,idempotency_reservations=PostgresIdempotencyReservations(self.db,poll_seconds=.01))
        command=CreateTicketCommand('mephisto',Actor(100,'Fixture','client'),uuid5(NAMESPACE_URL,f'ticket-draft:mephisto:{draft}'),'destination','Bad source',advertiser=CatalogAdvertiser('catalog','key'),cap=30,cap_mode='daily',source_draft=DraftSubmission(draft,'Bad source','',1))
        with self.assertRaises(DestinationFormattingError):await workflow.create_ticket(command)
        async with self.db.pool.connection() as c:
            counts=await(await c.execute("SELECT (SELECT count(*) FROM ticketing.tickets) AS tickets,(SELECT count(*) FROM ticketing.ticket_events) AS events,(SELECT count(*) FROM ticketing.outbox) AS outbox")).fetchone()
            self.assertEqual(tuple(counts.values()),(0,0,0))
            row=await(await c.execute('SELECT status,ticket_id FROM ticketing.ticket_drafts WHERE draft_id=%s',(draft,))).fetchone()
            self.assertEqual((row['status'],row['ticket_id']),('draft',None))
        async with await psycopg.AsyncConnection.connect(fixtures.DSN) as admin:
            self.assertEqual((await(await admin.execute('SELECT count(*) FROM ticketing.profile_ticket_counters')).fetchone())[0],0)
        formatter.fail=False
        corrected=replace(command,body='Correct source',source_draft=DraftSubmission(draft,'Correct source','',1),mephisto_naming=MephistoNamingOptions('ASO','Crash',True,True,no_rate=True,multigeo=True))
        first=await workflow.create_ticket(corrected)
        replay=await workflow.create_ticket(corrected)
        self.assertEqual(first.ticket_id,replay.ticket_id)
        self.assertTrue(replay.replayed)
        self.assertEqual(formatter.calls,2)
        async with self.db.pool.connection() as c:
            row=await(await c.execute('SELECT mephisto_naming FROM ticketing.ticket_drafts WHERE draft_id=%s',(draft,))).fetchone()
            self.assertEqual(row['mephisto_naming'],{'source':'ASO','approach':'Crash','source_override':True,'approach_override':True,'no_rate':True,'multigeo':True})
        with self.assertRaises(IdempotencyConflict):await workflow.create_ticket(replace(corrected,body='Another request'))

    async def test_draft_preferences_round_trip_with_an_incomplete_custom_value(self):
        draft=await self.setup_draft()
        gateway=PostgresMiniAppGateway(self.db,profile_key='mephisto',profile_name='Mephisto',advertiser_catalog=fixtures.EmptyCatalog(),postback_service=fixtures.EmptyPostbacks())
        actor=Actor(100,'Fixture','client')
        saved=await gateway.save_draft(profile_key='mephisto',actor=actor,draft_id=draft,payload=DraftSaveInput(expected_version=1,type='destination',body='Edited source',mephisto_naming={'source':'','approach':'Crash','source_override':True,'approach_override':True,'no_rate':True,'multigeo':True}))
        self.assertEqual(saved.mephisto_naming.source,'')
        loaded=await gateway.get_draft(profile_key='mephisto',actor=actor,draft_id=draft)
        self.assertEqual(loaded.mephisto_naming.approach,'Crash')
        self.assertTrue(loaded.mephisto_naming.source_override)
        self.assertTrue(loaded.mephisto_naming.no_rate)
        self.assertTrue(loaded.mephisto_naming.multigeo)
