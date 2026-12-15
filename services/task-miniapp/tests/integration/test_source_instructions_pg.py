import unittest
from uuid import uuid4

import test_postgres as fixtures
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.gateway import ResourceNotFound
from dest_miniapp.models import Actor
from dest_miniapp.postgres import PostgresDatabase,PostgresIdempotencyReservations
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.use_cases import (CatalogAdvertiser,CreateTicketCommand,DestinationFormatResult,
    DestinationResult,ResolvedAdvertiser,TicketWorkflow)


class Catalog:
    async def resolve(self,**kwargs):return ResolvedAdvertiser('Fixture','webid={{aio.visit.fields.buyer_utm}}')


class Formatter:
    async def format(self,request):
        assert request.prepared_source_urls and '{' not in request.source_body
        return DestinationFormatResult('Formatted',None,results=tuple(DestinationResult('Naming '+str(i),url)
            for i,url in enumerate(request.prepared_source_urls,1)))


@unittest.skipUnless(fixtures.DSN,'TEST_DATABASE_URL is required')
class SourceInstructionPostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin=PostgresDatabase(fixtures.DSN,max_size=1);await self.admin.open()
        async with self.admin.pool.connection() as conn:
            await conn.execute('UPDATE ticketing.bot_profiles SET self_registration_enabled=true')
        await fixtures.PostgresIntegrationTests.asyncSetUp(self)
        async with self.admin.pool.connection() as conn:
            for uid,role in ((100,'client'),(110,'client'),(200,'technician')):
                await conn.execute("SELECT ticketing.register_member('mephisto',%s,NULL,'Synthetic',%s,now())",(uid,role))
        self.workflow=TicketWorkflow(PostgresTicketMutationUow(self.db,technical_actor_telegram_id=200),advertisers=Catalog(),
            destination_formatter=Formatter(),idempotency_reservations=PostgresIdempotencyReservations(self.db,poll_seconds=0.01))
        self.gateway=PostgresMiniAppGateway(self.db,profile_key='mephisto',profile_name='Mephisto',
            advertiser_catalog=fixtures.EmptyCatalog(),postback_service=fixtures.EmptyPostbacks())

    async def asyncTearDown(self):
        await self.db.close();await self.admin.close()

    async def test_atomic_persistence_original_comment_visibility_and_replay(self):
        body='First https://example.test/?offer=1&sub1={{click}}\nSecond https://example.test/?offer=2&web={custom}'
        comment='Manual comment'
        command=CreateTicketCommand('mephisto',Actor(100,'Client','client'),uuid4(),'destination',body,
            CatalogAdvertiser('catalog','key'),20,'lifetime',important_comment=comment)
        created=await self.workflow.create_ticket(command)
        replay=await self.workflow.create_ticket(command)
        self.assertTrue(replay.replayed);self.assertEqual(replay.ticket_id,created.ticket_id)
        expected=[{'source_url_index':1,'parameter':'sub1','value':'{{click}}'},
                  {'source_url_index':2,'parameter':'web','value':'{custom}'}]
        async with self.db.pool.connection() as conn:
            row=await (await conn.execute('SELECT important_comment,metadata FROM ticketing.tickets WHERE ticket_id=%s',(created.ticket_id,))).fetchone()
            self.assertEqual(row['important_comment'],comment)
            self.assertEqual(row['metadata']['url_parameter_instructions'],expected)
            urls=await (await conn.execute('SELECT destination_url FROM ticketing.destination_results WHERE ticket_id=%s ORDER BY result_order',(created.ticket_id,))).fetchall()
            self.assertEqual([r['destination_url'] for r in urls],['https://example.test/?offer=1','https://example.test/?offer=2'])
            source=await (await conn.execute("SELECT body FROM ticketing.ticket_messages WHERE ticket_id=%s AND author_role='client'",(created.ticket_id,))).fetchone()
            self.assertIn(body,source['body'])
        for actor in (Actor(100,'Client','client'),Actor(200,'Tech','technician')):
            view=await self.gateway.get_ticket_view(profile_key='mephisto',actor=actor,ticket_id=created.ticket_id)
            self.assertEqual([row.model_dump() for row in view.url_parameter_instructions],expected)
            self.assertEqual(view.important_comment,comment)
        with self.assertRaises(ResourceNotFound):
            await self.gateway.get_ticket_view(profile_key='mephisto',actor=Actor(110,'Other','client'),ticket_id=created.ticket_id)
        self.assertEqual(await self.gateway.list_destination_comments(profile_key='mephisto',actor=Actor(100,'Client','client')),[comment])


if __name__=='__main__':unittest.main()
