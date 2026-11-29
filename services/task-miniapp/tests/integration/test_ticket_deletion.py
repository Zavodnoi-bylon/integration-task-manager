import asyncio,unittest
from dataclasses import replace
from decimal import Decimal
from uuid import uuid4
import psycopg
from psycopg.errors import InsufficientPrivilege,ForeignKeyViolation,RaiseException
from psycopg.rows import dict_row
import test_postgres as fixtures
from dest_miniapp.gateway import AccessDenied,ResourceNotFound
from dest_miniapp.models import Actor
from dest_miniapp.postgres import PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import CreateTicketCommand,DeleteTicketCommand,DestinationRequestDetails,DraftSubmission,IdempotencyConflict,NewAdvertiser,TicketDeletionBusy,TicketDeletionNumberMismatch,TicketWorkflow

OWNER=8989453853

@unittest.skipUnless(fixtures.DSN,'TEST_DATABASE_URL is required')
class TicketDeletionPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.PostgresIntegrationTests.asyncSetUp(self)
        async with self.db.pool.connection() as c:
            for profile in ['kalisto','mephisto']:
                for uid,role in [(100,'client'),(200,'technician'),(OWNER,'admin')]:
                    await c.execute("SELECT ticketing.register_member(%s,%s,NULL,'Fixture',%s,now())",(profile,uid,role))
        self.uow=PostgresTicketMutationUow(self.db,technical_actor_telegram_id=200)
    asyncTearDown=fixtures.PostgresIntegrationTests.asyncTearDown

    async def admin(self):return await psycopg.AsyncConnection.connect(fixtures.DSN,row_factory=dict_row)

    async def create(self,profile='mephisto',kind='general',draft=None):
        formatter=fixtures.Formatter() if profile=='kalisto' else fixtures.MephistoFormatter()
        workflow=TicketWorkflow(self.uow,advertisers=fixtures.Catalog(),destination_formatter=formatter,idempotency_reservations=PostgresIdempotencyReservations(self.db))
        options={}
        if kind=='destination':
            options={'advertiser':NewAdvertiser('new','Advertiser'),'cap':30,'cap_mode':'daily'}
            if profile=='kalisto':options['details']=DestinationRequestDetails('Advertiser | Product | FB | BR | Slots | 16$ | cap 30','Product','own','Slots','BR',Decimal(16),'USD','https://example.test/?id=1')
        if draft:options['source_draft']=DraftSubmission(draft,'Synthetic source','',1)
        return await workflow.create_ticket(CreateTicketCommand(profile,Actor(100,'Fixture','client'),uuid4(),kind,'Synthetic source',**options))

    def command(self,result,profile='mephisto'):
        return DeleteTicketCommand(profile,Actor(OWNER,'Fixture','admin'),result.ticket_id,result.public_number,uuid4())

    async def test_delete_both_types_in_both_profiles_archives_children_and_preserves_other_tickets_and_numbers(self):
        for profile in ['kalisto','mephisto']:
            for kind in ['general','destination']:
                with self.subTest(profile=profile,kind=kind):
                    target=await self.create(profile,kind);keep=await self.create(profile)
                    async with await self.admin() as c:
                        counter=(await(await c.execute('SELECT to_jsonb(t) AS value FROM ticketing.profile_ticket_counters t WHERE profile_key=%s',(profile,))).fetchone())['value']
                        saved=(await(await c.execute('SELECT to_jsonb(t) AS value FROM ticketing.tickets t WHERE ticket_id=%s',(keep.ticket_id,))).fetchone())['value']
                        message=await(await c.execute("INSERT INTO ticketing.ticket_messages(ticket_id,profile_key,author_user_id,author_role,visibility,body,idempotency_key,sent_at) SELECT ticket_id,profile_key,requester_user_id,'client','public','Message','delete-fixture-'||ticket_id,now() FROM ticketing.tickets WHERE ticket_id=%s RETURNING message_id",(target.ticket_id,))).fetchone()
                        await c.execute("INSERT INTO ticketing.ticket_attachments(message_id,kind,telegram_file_id) VALUES (%s,'document','synthetic-file')",(message['message_id'],))
                        if profile=='kalisto':await c.execute('INSERT INTO ticketing.ticket_buying_flags(profile_key,ticket_id) VALUES (%s,%s)',(profile,target.ticket_id))
                    deleted=await self.uow.delete_ticket(self.command(target,profile))
                    self.assertFalse(deleted.replayed)
                    async with await self.admin() as c:
                        self.assertIsNone(await(await c.execute('SELECT ticket_id FROM ticketing.tickets WHERE ticket_id=%s',(target.ticket_id,))).fetchone())
                        archive=(await(await c.execute('SELECT aggregate FROM ticketing.deleted_ticket_archives WHERE ticket_id=%s',(target.ticket_id,))).fetchone())['aggregate']
                        self.assertTrue(archive['ticket_messages']);self.assertTrue(archive['ticket_events']);self.assertTrue(archive['outbox'])
                        self.assertEqual(len(archive['ticket_attachments']),1)
                        if kind=='destination':self.assertEqual(len(archive['destination_results']),1)
                        self.assertEqual((await(await c.execute('SELECT to_jsonb(t) AS value FROM ticketing.profile_ticket_counters t WHERE profile_key=%s',(profile,))).fetchone())['value'],counter)
                        self.assertEqual((await(await c.execute('SELECT to_jsonb(t) AS value FROM ticketing.tickets t WHERE ticket_id=%s',(keep.ticket_id,))).fetchone())['value'],saved)

    async def test_retries_concurrent_deletion_cross_profile_and_confirmation(self):
        ticket=await self.create();command=self.command(ticket)
        with self.assertRaises(ResourceNotFound):await self.uow.delete_ticket(replace(command,profile_key='kalisto'))
        with self.assertRaises(TicketDeletionNumberMismatch):await self.uow.delete_ticket(replace(command,ticket_number=999))
        first,second=await asyncio.gather(self.uow.delete_ticket(command),self.uow.delete_ticket(replace(command,idempotency_key=uuid4())))
        self.assertEqual(sorted([first.replayed,second.replayed]),[False,True])
        self.assertTrue((await self.uow.delete_ticket(command)).replayed)
        other=await self.create()
        with self.assertRaises(IdempotencyConflict):await self.uow.delete_ticket(replace(self.command(other),idempotency_key=command.idempotency_key))

    async def test_submitted_draft_is_cancelled_and_source_retained_in_private_archive(self):
        async with self.db.pool.connection() as c:
            draft=(await(await c.execute("SELECT ticketing.create_forwarded_draft('mephisto',100,100,777,'Forwarded fixture',NULL,NULL,NULL,now()) AS id")).fetchone())['id']
        result=await self.create(draft=draft);await self.uow.delete_ticket(self.command(result))
        async with await self.admin() as c:
            row=await(await c.execute('SELECT status,ticket_id,submitted_at,cancelled_at FROM ticketing.ticket_drafts WHERE draft_id=%s',(draft,))).fetchone()
            self.assertEqual((row['status'],row['ticket_id'],row['submitted_at']),('cancelled',None,None));self.assertIsNotNone(row['cancelled_at'])
            archive=(await(await c.execute('SELECT aggregate FROM ticketing.deleted_ticket_archives WHERE ticket_id=%s',(result.ticket_id,))).fetchone())['aggregate']
            self.assertEqual(archive['ticket_drafts'][0]['status'],'submitted')
            self.assertEqual(archive['ticket_drafts'][0]['source_body'],'Forwarded fixture')

    async def test_sending_notification_blocks_deletion_without_side_effects(self):
        ticket=await self.create()
        async with await self.admin() as c:
            await c.execute("UPDATE ticketing.outbox SET status='sending',locked_at=now(),lease_expires_at=now()+interval '1 minute',lease_token=%s WHERE ticket_id=%s",(uuid4(),ticket.ticket_id))
        with self.assertRaises(TicketDeletionBusy):await self.uow.delete_ticket(self.command(ticket))
        async with await self.admin() as c:
            self.assertIsNotNone(await(await c.execute('SELECT ticket_id FROM ticketing.tickets WHERE ticket_id=%s',(ticket.ticket_id,))).fetchone())
            self.assertIsNone(await(await c.execute('SELECT ticket_id FROM ticketing.deleted_ticket_archives WHERE ticket_id=%s',(ticket.ticket_id,))).fetchone())
            await c.execute("UPDATE ticketing.outbox SET status='sent',locked_at=NULL,lease_expires_at=NULL,lease_token=NULL WHERE ticket_id=%s",(ticket.ticket_id,))
        await self.uow.delete_ticket(self.command(ticket))

    async def test_permission_is_enforced_in_database_without_broad_delete_or_archive_read_grants(self):
        ticket=await self.create()
        for role in ['client','supervisor','technician','admin']:
            with self.assertRaises(AccessDenied):await self.uow.delete_ticket(replace(self.command(ticket),actor=Actor(200,'Other',role)))
        for query in ['SELECT * FROM ticketing.deleted_ticket_archives','DELETE FROM ticketing.tickets WHERE false']:
            with self.assertRaises(InsufficientPrivilege):
                async with self.db.pool.connection() as c:await c.execute(query)
        with self.assertRaises(RaiseException):
            async with self.db.pool.connection() as c:await c.execute('SELECT ticketing.delete_ticket_as_owner(%s,%s,%s,%s,%s)',('mephisto',200,ticket.ticket_id,ticket.public_number,uuid4()))
        async with await self.admin() as c:
            await c.execute("UPDATE ticketing.memberships SET active=false WHERE profile_key='mephisto' AND user_id=(SELECT user_id FROM ticketing.telegram_users WHERE telegram_user_id=%s)",(OWNER,))
        with self.assertRaises(AccessDenied):await self.uow.delete_ticket(self.command(ticket))

    async def test_failure_after_archiving_rolls_back_all_changes(self):
        ticket=await self.create()
        async with await self.admin() as c:
            await c.execute('CREATE TABLE ticketing.deletion_test_blocker(ticket_id bigint REFERENCES ticketing.tickets(ticket_id))')
            await c.execute('INSERT INTO ticketing.deletion_test_blocker VALUES (%s)',(ticket.ticket_id,))
        try:
            with self.assertRaises(ForeignKeyViolation):await self.uow.delete_ticket(self.command(ticket))
            async with await self.admin() as c:
                self.assertIsNotNone(await(await c.execute('SELECT ticket_id FROM ticketing.tickets WHERE ticket_id=%s',(ticket.ticket_id,))).fetchone())
                self.assertGreater((await(await c.execute('SELECT count(*) AS n FROM ticketing.outbox WHERE ticket_id=%s',(ticket.ticket_id,))).fetchone())['n'],0)
                self.assertIsNone(await(await c.execute('SELECT ticket_id FROM ticketing.deleted_ticket_archives WHERE ticket_id=%s',(ticket.ticket_id,))).fetchone())
        finally:
            async with await self.admin() as c:await c.execute('DROP TABLE ticketing.deletion_test_blocker')
