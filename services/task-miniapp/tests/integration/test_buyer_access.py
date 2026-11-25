import asyncio
import importlib.util
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.domain import ActionForbidden, InvalidTransition, WorkflowAction
from dest_miniapp.gateway import AccessDenied, ResourceNotFound, TicketQuery
from dest_miniapp.models import TelegramIdentity
from dest_miniapp.postgres import PostgresDatabase, PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import AddMessageCommand, CreateTicketCommand, NewAdvertiser, TicketWorkflow, TransitionCommand


@unittest.skipUnless(fixtures.DSN,'TEST_DATABASE_URL is required')
class BuyerPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin=PostgresDatabase(fixtures.DSN,max_size=1)
        await self.admin.open()
        async with self.admin.pool.connection() as conn:
            await conn.execute('UPDATE ticketing.bot_profiles SET self_registration_enabled=true')
        await fixtures.PostgresIntegrationTests.asyncSetUp(self)
        async with self.admin.pool.connection() as conn:
            for uid,role in ((100,'client'),(110,'client'),(120,'client'),(200,'technician'),(300,'supervisor'),(310,'supervisor'),(320,'supervisor')):
                await conn.execute("SELECT ticketing.register_member('mephisto',%s,NULL,'Synthetic',%s,now())",(uid,role))
            await conn.execute("UPDATE ticketing.memberships m SET access_kind='buyer' FROM ticketing.telegram_users u WHERE u.user_id=m.user_id AND m.profile_key='mephisto' AND u.telegram_user_id IN(100,110)")
            for lead in (300,310):
                for buyer in (100,110):
                    await conn.execute("""INSERT INTO ticketing.supervisor_subordinates(profile_key,supervisor_user_id,subordinate_user_id)
                        SELECT 'mephisto',l.user_id,b.user_id FROM ticketing.telegram_users l,ticketing.telegram_users b
                        WHERE l.telegram_user_id=%s AND b.telegram_user_id=%s""",(lead,buyer))
            await conn.execute("UPDATE ticketing.bot_profiles SET self_registration_enabled=false WHERE profile_key='mephisto'")
        self.gateway=PostgresMiniAppGateway(self.db,profile_key='mephisto',profile_name='Mephisto',
            advertiser_catalog=fixtures.EmptyCatalog(),postback_service=fixtures.EmptyPostbacks())
        self.workflow=TicketWorkflow(PostgresTicketMutationUow(self.db,technical_actor_telegram_id=200),
            advertisers=fixtures.Catalog(),destination_formatter=fixtures.MephistoFormatter(),
            idempotency_reservations=PostgresIdempotencyReservations(self.db,poll_seconds=0.01))

    async def asyncTearDown(self):
        async with self.admin.pool.connection() as conn:
            await conn.execute('UPDATE ticketing.bot_profiles SET self_registration_enabled=true')
        await self.db.close()
        await self.admin.close()

    async def actor(self,uid):
        return await self.gateway.resolve_actor(profile_key='mephisto',telegram_user_id=uid)

    async def create(self,uid=100):
        return await self.workflow.create_ticket(CreateTicketCommand('mephisto',await self.actor(uid),uuid4(),'general','Synthetic buyer task'))

    async def transition(self,ticket,uid,action,reason=None):
        return await self.workflow.transition(TransitionCommand('mephisto',await self.actor(uid),ticket.ticket_id,uuid4(),action,reason))

    async def test_closed_registration_denies_unknown_in_gateway_and_sql_without_identity_insert(self):
        with self.assertRaises(AccessDenied):
            await self.gateway.onboard_or_resolve(profile_key='mephisto',identity=TelegramIdentity(999,'Unknown',None))
        async with self.db.pool.connection() as conn:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                async with conn.transaction():
                    await conn.execute("SELECT ticketing.register_member('mephisto',999,NULL,'Unknown','client',now())")
            row=await (await conn.execute('SELECT count(*) AS n FROM ticketing.telegram_users WHERE telegram_user_id=999')).fetchone()
            self.assertEqual(row['n'],0)
            await conn.execute("SELECT ticketing.register_member('kalisto',999,NULL,'Allowed','client',now())")
        existing=await self.gateway.onboard_or_resolve(profile_key='mephisto',identity=TelegramIdentity(100,'Buyer',None))
        self.assertEqual(existing.access_kind,'buyer')

    async def test_buyers_are_isolated_and_both_bdms_see_and_decide_team_tasks(self):
        task=await self.create()
        second=await self.create(110)
        outsider=await self.create(120)
        for lead in (300,310):
            listing=await self.gateway.list_tickets(profile_key='mephisto',actor=await self.actor(lead),query=TicketQuery('team',None,False,1,50))
            self.assertEqual({item.ticket_id for item in listing.items},{task.ticket_id,second.ticket_id})
            view=await self.gateway.get_ticket_view(profile_key='mephisto',actor=await self.actor(lead),ticket_id=task.ticket_id)
            self.assertTrue(view.can_manage_workflow)
            self.assertFalse(view.is_author)
            self.assertFalse(hasattr(view,'internal_history'))
        for uid in (110,120,320):
            with self.assertRaises(ResourceNotFound):
                await self.gateway.get_ticket_view(profile_key='mephisto',actor=await self.actor(uid),ticket_id=task.ticket_id)
        await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(300),task.ticket_id,uuid4(),'public','BDM response'))
        await self.transition(task,200,WorkflowAction.SUBMIT_REVIEW)
        await self.transition(task,310,WorkflowAction.RETURN,'Fix this')
        await self.transition(task,200,WorkflowAction.SUBMIT_REVIEW)
        await self.transition(task,300,WorkflowAction.ACCEPT)
        await self.transition(task,310,WorkflowAction.REOPEN,'Another change')
        async with self.db.pool.connection() as conn:
            rows=await (await conn.execute("""SELECT u.telegram_user_id,e.actor_role FROM ticketing.ticket_events e
                JOIN ticketing.telegram_users u ON u.user_id=e.actor_user_id
                WHERE e.ticket_id=%s AND e.metadata->>'workflow_action'='general_accepted'""",(task.ticket_id,))).fetchall()
        self.assertEqual([(row['telegram_user_id'],row['actor_role']) for row in rows],[(300,'supervisor')])

    async def test_buyer_destination_and_team_internal_note_are_forbidden(self):
        buyer=await self.actor(100)
        with self.assertRaises(ActionForbidden):
            await self.workflow.create_ticket(CreateTicketCommand('mephisto',buyer,uuid4(),'destination','Offer',NewAdvertiser('new','Name'),20,'daily'))
        task=await self.create()
        for uid in (100,300):
            with self.assertRaises(ActionForbidden):
                await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(uid),task.ticket_id,uuid4(),'internal','Hidden'))
        # A historical Destination becomes inaccessible after changing to buyer.
        async with self.admin.pool.connection() as conn:
            await conn.execute("UPDATE ticketing.tickets SET ticket_type_code='destination' WHERE ticket_id=%s",(task.ticket_id,))
        for uid in (100,300,310):
            with self.assertRaises(ResourceNotFound):
                await self.gateway.get_ticket_view(profile_key='mephisto',actor=await self.actor(uid),ticket_id=task.ticket_id)
            listing=await self.gateway.list_tickets(profile_key='mephisto',actor=await self.actor(uid),query=TicketQuery('mine' if uid==100 else 'team',None,False,1,50))
            self.assertEqual(listing.total,0)

    async def test_removed_team_link_blocks_mutation_and_replay(self):
        task=await self.create()
        command=AddMessageCommand('mephisto',await self.actor(300),task.ticket_id,uuid4(),'public','One response')
        await self.workflow.add_message(command)
        async with self.admin.pool.connection() as conn:
            await conn.execute("UPDATE ticketing.supervisor_subordinates SET active=false WHERE profile_key='mephisto'")
        with self.assertRaises(ResourceNotFound): await self.workflow.add_message(command)
        with self.assertRaises(ResourceNotFound): await self.transition(task,300,WorkflowAction.REOPEN,'Denied')

    async def test_concurrent_bdm_acceptance_commits_only_one_decision(self):
        task=await self.create()
        await self.transition(task,200,WorkflowAction.SUBMIT_REVIEW)
        results=await asyncio.gather(self.transition(task,300,WorkflowAction.ACCEPT),self.transition(task,310,WorkflowAction.ACCEPT),return_exceptions=True)
        self.assertEqual(sum(not isinstance(item,Exception) for item in results),1)
        self.assertEqual(sum(isinstance(item,InvalidTransition) for item in results),1)

    async def test_roster_dry_run_and_apply_are_atomic_and_profile_scoped(self):
        path=Path(__file__).resolve().parents[2]/'scripts/apply_mephisto_roster.py'
        spec=importlib.util.spec_from_file_location('apply_roster',path)
        module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        rows=[{'telegram_user_id':uid,'display_name':'Fixture','username':'','access_kind':kind}
            for uid,kind in ((100,'buyer'),(110,'buyer'),(300,'bdm'),(310,'bdm'))]
        dry=await asyncio.to_thread(module.apply_roster,fixtures.DSN,rows)
        self.assertFalse(dry['applied'])
        self.assertTrue((await self.actor(120)).active)
        async with self.admin.pool.connection() as conn:
            await conn.execute("""INSERT INTO ticketing.supervisor_subordinates(profile_key,supervisor_user_id,subordinate_user_id)
                SELECT 'mephisto',l.user_id,b.user_id FROM ticketing.telegram_users l,ticketing.telegram_users b
                WHERE l.telegram_user_id=320 AND b.telegram_user_id=100""")
            await conn.execute("UPDATE ticketing.memberships m SET active=false FROM ticketing.telegram_users u WHERE u.user_id=m.user_id AND m.profile_key='mephisto' AND u.telegram_user_id=320")
        applied=await asyncio.to_thread(module.apply_roster,fixtures.DSN,rows,apply=True)
        self.assertEqual(applied['shared_team_links'],4)
        self.assertFalse((await self.actor(120)).active)
        self.assertTrue((await self.actor(200)).active)
        async with self.db.pool.connection() as conn:
            row=await (await conn.execute("SELECT active FROM ticketing.memberships m JOIN ticketing.telegram_users u USING(user_id) WHERE m.profile_key='kalisto' AND u.telegram_user_id=100")).fetchone()
            self.assertTrue(row['active'])
