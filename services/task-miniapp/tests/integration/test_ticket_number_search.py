import unittest
from uuid import uuid4

import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.gateway import TicketQuery
from dest_miniapp.postgres import PostgresDatabase


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL is required')
class TicketNumberSearchPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin = PostgresDatabase(fixtures.DSN, max_size=1)
        await self.admin.open()
        async with self.admin.pool.connection() as conn:
            await conn.execute('UPDATE ticketing.bot_profiles SET self_registration_enabled=true')
        await fixtures.PostgresIntegrationTests.asyncSetUp(self)
        self.gateways = {}
        self.tickets = {}
        async with self.admin.pool.connection() as conn:
            for profile in ('kalisto', 'mephisto'):
                for uid, role in ((100,'client'), (110,'client'), (200,'technician'), (300,'supervisor')):
                    await conn.execute('SELECT ticketing.register_member(%s,%s,NULL,%s,%s,now())',
                                       (profile,uid,'Synthetic '+str(uid),role))
                if profile == 'mephisto':
                    await conn.execute("UPDATE ticketing.memberships SET access_kind='buyer' WHERE profile_key=%s AND role='client'", (profile,))
                await conn.execute('''INSERT INTO ticketing.supervisor_subordinates
                    (profile_key,supervisor_user_id,subordinate_user_id)
                    SELECT %s,s.user_id,b.user_id FROM ticketing.telegram_users s,ticketing.telegram_users b
                    WHERE s.telegram_user_id=300 AND b.telegram_user_id=100''', (profile,))
                self.tickets[profile] = []
                for number, (uid, kind, title) in enumerate(((100,'general','Own task'), (110,'general','Other task'),
                                         (100,'destination','Destination task'), (100,'general','Named %_ item')), 1):
                    row = await (await conn.execute('''INSERT INTO ticketing.tickets
                        (profile_key,ticket_number,requester_user_id,ticket_type_code,title,description,request_key,source,created_at,updated_at)
                        SELECT %s,%s,u.user_id,%s,%s,%s,%s,'ui',now(),now()
                        FROM ticketing.telegram_users u WHERE u.telegram_user_id=%s
                        RETURNING ticket_id,ticket_number''', (profile,number,kind,title,title,str(uuid4()),uid))).fetchone()
                    self.tickets[profile].append(row)
                self.gateways[profile] = PostgresMiniAppGateway(self.db,profile_key=profile,profile_name=profile,
                    advertiser_catalog=fixtures.EmptyCatalog(),postback_service=fixtures.EmptyPostbacks())

    async def asyncTearDown(self):
        await self.db.close()
        await self.admin.close()

    async def search(self, profile, search, *, uid=200, scope='team', status=None, page=1):
        gateway = self.gateways[profile]
        actor = await gateway.resolve_actor(profile_key=profile,telegram_user_id=uid)
        return await gateway.list_tickets(profile_key=profile,actor=actor,
            query=TicketQuery(scope,status,False,page,50,search))

    async def test_exact_public_number_variants_are_profile_scoped(self):
        for profile in ('kalisto','mephisto'):
            target = self.tickets[profile][0]
            number = target['ticket_number']
            for query in (str(number),'#'+str(number),' # 00'+str(number)+' '):
                with self.subTest(profile=profile,query=query):
                    found = await self.search(profile,query)
                    self.assertEqual(found.total,1)
                    self.assertEqual([x.ticket_id for x in found.items],[target['ticket_id']])
        target = self.tickets['mephisto'][0]
        self.assertNotEqual(target['ticket_id'],target['ticket_number'])
        found = await self.search('mephisto','#'+str(target['ticket_id']))
        self.assertEqual(found.total,0)

    async def test_number_cannot_bypass_client_team_or_buyer_permissions(self):
        for profile in ('kalisto','mephisto'):
            other_number = self.tickets[profile][1]['ticket_number']
            self.assertEqual((await self.search(profile,'#'+str(other_number),uid=100,scope='mine')).total,0)
            self.assertEqual((await self.search(profile,'#'+str(other_number),uid=300)).total,0)
            self.assertEqual((await self.search(profile,'#'+str(other_number))).total,1)
        destination = '#'+str(self.tickets['mephisto'][2]['ticket_number'])
        self.assertEqual((await self.search('mephisto',destination,uid=100,scope='mine')).total,0)
        self.assertEqual((await self.search('mephisto',destination,uid=300)).total,0)
        self.assertEqual((await self.search('mephisto',destination)).total,1)

    async def test_status_pagination_and_existing_literal_title_search(self):
        for profile in ('kalisto','mephisto'):
            number = '#'+str(self.tickets[profile][0]['ticket_number'])
            self.assertEqual((await self.search(profile,number,status='completed')).total,0)
            found = await self.search(profile,number,page=2)
            self.assertEqual(found.total,1)
            self.assertEqual(found.items,[])
            self.assertFalse(found.has_next)
            found = await self.search(profile,'Named %_')
            self.assertEqual([x.ticket_id for x in found.items],[self.tickets[profile][3]['ticket_id']])
            self.assertEqual((await self.search(profile,'9'*200)).total,0)
            self.assertEqual((await self.search(profile,"#1' OR 1=1 --")).total,0)


if __name__ == '__main__':
    unittest.main()
