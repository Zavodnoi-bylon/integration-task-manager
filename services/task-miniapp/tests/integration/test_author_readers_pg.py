import unittest
from uuid import uuid4

import psycopg
import test_buyer_access as buyer_fixtures
import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.domain import WorkflowAction
from dest_miniapp.gateway import ResourceNotFound, TicketQuery
from dest_miniapp.use_cases import AddMessageCommand, CreateTicketCommand, NewAdvertiser


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL is required')
class AuthorReaderPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = buyer_fixtures.BuyerPostgresTests.asyncSetUp
    asyncTearDown = buyer_fixtures.BuyerPostgresTests.asyncTearDown
    actor = buyer_fixtures.BuyerPostgresTests.actor
    create = buyer_fixtures.BuyerPostgresTests.create
    transition = buyer_fixtures.BuyerPostgresTests.transition

    async def grant(self, reader=300, author=200, active=True):
        async with self.admin.pool.connection() as connection:
            await connection.execute('''INSERT INTO ticketing.ticket_author_readers(profile_key,reader_user_id,author_user_id,active)
                SELECT 'mephisto',r.user_id,a.user_id,%s FROM ticketing.telegram_users r,ticketing.telegram_users a
                WHERE r.telegram_user_id=%s AND a.telegram_user_id=%s
                ON CONFLICT (profile_key,reader_user_id,author_user_id) DO UPDATE SET active=excluded.active''',
                (active, reader, author))

    async def destination(self):
        return await self.workflow.create_ticket(CreateTicketCommand(
            'mephisto',await self.actor(200),uuid4(),'destination','Synthetic destination offer',
            NewAdvertiser('new','Synthetic advertiser'),20,'lifetime'))

    async def view(self, ticket, reader=300):
        return await self.gateway.get_ticket_view(profile_key='mephisto',actor=await self.actor(reader),ticket_id=ticket.ticket_id)

    async def test_author_grant_covers_old_and_future_both_types_search_and_pagination(self):
        old=await self.create(200)
        dest=await self.destination()
        buyer=await self.create(100)
        unrelated=await self.create(120)
        await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(200),old.ticket_id,uuid4(),'public','Public response'))
        await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(200),old.ticket_id,uuid4(),'internal','Private technical note'))
        with self.assertRaises(ResourceNotFound):await self.view(dest)
        await self.grant()
        future=await self.create(200)
        seen=set()
        for page in (1,2):
            result=await self.gateway.list_tickets(profile_key='mephisto',actor=await self.actor(300),query=TicketQuery('team',None,False,page,2))
            self.assertEqual(result.total,4)
            seen.update(t.ticket_id for t in result.items)
        self.assertEqual(seen,{old.ticket_id,dest.ticket_id,buyer.ticket_id,future.ticket_id})
        self.assertNotIn(unrelated.ticket_id,seen)
        mine=await self.gateway.list_tickets(profile_key='mephisto',actor=await self.actor(300),query=TicketQuery('mine',None,False,1,50))
        self.assertEqual(mine.total,0)
        for ticket in (old,dest,future):
            view=await self.view(ticket)
            self.assertFalse(view.is_author)
            self.assertEqual(view.author_display_name,'Synthetic')
            self.assertFalse(view.can_manage_workflow)
            self.assertFalse(view.can_post_message)
            self.assertNotIn('internal_history',view.model_dump())
        self.assertIn('Public response',[m.body for m in (await self.view(old)).conversation])
        self.assertNotIn('Private technical note',[m.body for m in (await self.view(old)).conversation])
        search=await self.gateway.list_tickets(profile_key='mephisto',actor=await self.actor(300),query=TicketQuery('team',None,False,1,50,'#'+str(dest.ticket_number)))
        self.assertEqual([t.ticket_id for t in search.items],[dest.ticket_id])

    async def test_grant_does_not_allow_messages_or_workflow_and_does_not_reassign_author(self):
        ticket=await self.create(200)
        await self.grant()
        await self.transition(ticket,200,WorkflowAction.SUBMIT_REVIEW)
        view=await self.view(ticket)
        self.assertFalse(view.can_manage_workflow)
        for visibility in ('public','internal'):
            with self.assertRaises(ResourceNotFound):
                await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(300),ticket.ticket_id,uuid4(),visibility,'Not permitted'))
        with self.assertRaises(ResourceNotFound):
            await self.transition(ticket,300,WorkflowAction.ACCEPT)
        async with self.admin.pool.connection() as connection:
            row=await(await connection.execute('''SELECT u.telegram_user_id,t.status_code FROM ticketing.tickets t
                JOIN ticketing.telegram_users u ON u.user_id=t.requester_user_id WHERE t.ticket_id=%s''',(ticket.ticket_id,))).fetchone()
        self.assertEqual((row['telegram_user_id'],row['status_code']),(200,'review'))

    async def test_other_leads_buyers_and_profiles_do_not_gain_access(self):
        ticket=await self.destination()
        await self.grant()
        for uid in (100,110,120,310,320):
            with self.assertRaises(ResourceNotFound):await self.view(ticket,uid)
        await self.grant(reader=100)
        with self.assertRaises(ResourceNotFound):await self.view(ticket,100)
        other=await self.workflow.create_ticket(CreateTicketCommand('kalisto',await self.actor(200),uuid4(),'general','Different profile'))
        gateway=PostgresMiniAppGateway(self.db,profile_key='kalisto',profile_name='Kalisto',advertiser_catalog=None,postback_service=None)
        with self.assertRaises(ResourceNotFound):
            await gateway.get_ticket_view(profile_key='kalisto',actor=await self.actor(300),ticket_id=other.ticket_id)

    async def test_grant_and_membership_revocation_are_checked_on_every_read(self):
        ticket=await self.destination()
        await self.grant()
        self.assertFalse((await self.view(ticket)).is_author)
        await self.grant(active=False)
        with self.assertRaises(ResourceNotFound):await self.view(ticket)
        await self.grant()
        async with self.admin.pool.connection() as connection:
            await connection.execute('''UPDATE ticketing.memberships m SET active=false FROM ticketing.telegram_users u
                WHERE m.user_id=u.user_id AND m.profile_key='mephisto' AND u.telegram_user_id=200''')
        with self.assertRaises(ResourceNotFound):await self.view(ticket)
        async with self.admin.pool.connection() as connection:
            await connection.execute('''UPDATE ticketing.memberships m SET active=true FROM ticketing.telegram_users u
                WHERE m.user_id=u.user_id AND m.profile_key='mephisto' AND u.telegram_user_id=200''')
        stale_actor=await self.actor(300)
        async with self.admin.pool.connection() as connection:
            await connection.execute('''UPDATE ticketing.memberships m SET active=false FROM ticketing.telegram_users u
                WHERE m.user_id=u.user_id AND m.profile_key='mephisto' AND u.telegram_user_id=300''')
        with self.assertRaises(ResourceNotFound):
            await self.gateway.get_ticket_view(profile_key='mephisto',actor=stale_actor,ticket_id=ticket.ticket_id)

    async def test_buyer_team_actions_remain_available_when_read_grant_overlaps(self):
        ticket=await self.create(100)
        await self.grant(author=100)
        view=await self.view(ticket)
        self.assertTrue(view.can_manage_workflow)
        self.assertTrue(view.can_post_message)
        await self.workflow.add_message(AddMessageCommand('mephisto',await self.actor(300),ticket.ticket_id,uuid4(),'public','Existing team response'))
        await self.transition(ticket,200,WorkflowAction.SUBMIT_REVIEW)
        await self.transition(ticket,300,WorkflowAction.ACCEPT)
        self.assertEqual((await self.view(ticket)).status,'completed')

    async def test_runtime_cannot_create_read_grants(self):
        async with self.db.pool.connection() as connection:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                async with connection.transaction():
                    await connection.execute('''INSERT INTO ticketing.ticket_author_readers(profile_key,reader_user_id,author_user_id)
                        SELECT 'mephisto',r.user_id,a.user_id FROM ticketing.telegram_users r,ticketing.telegram_users a
                        WHERE r.telegram_user_id=310 AND a.telegram_user_id=200''')


if __name__=='__main__':unittest.main()
