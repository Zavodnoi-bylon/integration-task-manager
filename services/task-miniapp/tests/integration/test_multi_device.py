import asyncio,hashlib,hmac,json,time,unittest
from urllib.parse import urlencode
from uuid import uuid4
import httpx
import test_postgres as fixtures
from dest_miniapp.api import create_app
from dest_miniapp.canonical import PostgresMiniAppGateway
from dest_miniapp.postgres import PostgresIdempotencyReservations,PostgresSessionStore
from dest_miniapp.postgres_uow import PostgresTicketMutationUow
from dest_miniapp.settings import Settings
from dest_miniapp.use_cases import TicketWorkflow

TOKEN='123456:synthetic-token'
ORIGIN='https://devices.example'
def signed(user_id=200,age=0):
    fields={'auth_date':str(int(time.time())-age),'user':json.dumps({'id':user_id,'first_name':'Shared shift account'})}
    secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest()
    fields['hash']=hmac.new(secret,'\n'.join(k+'='+v for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest()
    return urlencode(fields)

@unittest.skipUnless(fixtures.DSN,'TEST_DATABASE_URL is required')
class MultiDevicePostgresTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fixtures.PostgresIntegrationTests.asyncSetUp(self)
        async with self.db.pool.connection() as c:
            for uid,role in [(100,'client'),(200,'technician')]:await c.execute("SELECT ticketing.register_member('mephisto',%s,NULL,'Fixture',%s,now())",(uid,role))
    asyncTearDown=fixtures.PostgresIntegrationTests.asyncTearDown

    async def devices(self,profile,formatter=None):
        gateway=PostgresMiniAppGateway(self.db,profile_key=profile,profile_name=profile,advertiser_catalog=fixtures.EmptyCatalog(),postback_service=fixtures.EmptyPostbacks())
        workflow=TicketWorkflow(PostgresTicketMutationUow(self.db,technical_actor_telegram_id=200),advertisers=fixtures.Catalog(),destination_formatter=formatter or fixtures.MephistoFormatter(),idempotency_reservations=PostgresIdempotencyReservations(self.db,poll_seconds=.01))
        app=create_app(settings=Settings(bot_token=TOKEN,profile_key=profile,profile_name=profile,allowed_origin=ORIGIN,session_cookie_name=profile+'_session'),gateway=gateway,sessions=PostgresSessionStore(self.db),mutations=workflow)
        a=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers={'Origin':ORIGIN})
        b=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,headers={'Origin':ORIGIN})
        return a,b

    async def login_devices(self,a,b):
        for client in [a,b]:
            login=await client.post('/api/session',json={'init_data':signed()});self.assertEqual(login.status_code,201,login.text)
            client.headers['X-CSRF-Token']=login.json()['csrf_token']

    async def draft(self,profile):
        async with self.db.pool.connection() as c:return (await(await c.execute("SELECT ticketing.create_forwarded_draft(%s,200,200,%s,'Synthetic draft',NULL,NULL,NULL,now()) AS id",(profile,int(time.time()*1e6)%1000000000))).fetchone())['id']

    async def test_two_devices_same_account_send_messages_and_compete_for_status_in_both_bots(self):
        for profile in ['kalisto','mephisto']:
            a,b=await self.devices(profile)
            async with a,b:
                await self.login_devices(a,b)
                for client in [a,b]:self.assertEqual((await client.get('/api/me')).status_code,200)

                created=await a.post('/api/tickets',json={'type':'general','body':'Two-device synthetic task'},headers={'Idempotency-Key':str(uuid4())});self.assertEqual(created.status_code,201,created.text)
                ticket=created.json()['ticket_id']
                responses=await asyncio.gather(*[client.post(f'/api/tickets/{ticket}/messages',json={'visibility':'public','body':text},headers={'Idempotency-Key':str(uuid4())}) for client,text in [(a,'Device A'),(b,'Device B')]])
                self.assertEqual([r.status_code for r in responses],[201,201])
                shared_key=str(uuid4())
                responses=await asyncio.gather(*[client.post(f'/api/tickets/{ticket}/messages',json={'visibility':'public','body':'One logical message'},headers={'Idempotency-Key':shared_key}) for client in [a,b]])
                self.assertEqual(sorted(r.status_code for r in responses),[200,201])
                responses=await asyncio.gather(*[client.post(f'/api/tickets/{ticket}/submit-review',json={},headers={'Idempotency-Key':str(uuid4())}) for client in [a,b]])
                self.assertEqual(sorted(r.status_code for r in responses),[200,409])
                detail=await b.get(f'/api/tickets/{ticket}');self.assertEqual(detail.json()['status'],'review')
                self.assertEqual(sum(m['body']=='One logical message' for m in detail.json()['conversation']),1)
                for client in [a,b]:self.assertEqual((await client.get('/api/me')).status_code,200)

    async def test_new_account_launch_cannot_inherit_another_cookie_and_keeps_other_device_active(self):
        for profile in ['kalisto','mephisto']:
            a,b=await self.devices(profile)
            async with a,b:
                for client in [a,b]:
                    login=await client.post('/api/session',json={'init_data':signed(100)})
                    self.assertEqual(login.status_code,201,login.text)
                old_cookie=a.cookies.get(profile+'_session')
                for age in [0,86400]:
                    blocked=await a.post('/api/session/restore',json={'init_data':signed(200,age)})
                    self.assertEqual(blocked.status_code,401,blocked.text)
                fresh=await a.post('/api/session',json={'init_data':signed(200)})
                self.assertEqual(fresh.status_code,201,fresh.text)
                self.assertNotEqual(a.cookies.get(profile+'_session'),old_cookie)
                owner_me=await a.get('/api/me');self.assertEqual(owner_me.json()['role'],'technician')
                self.assertTrue(owner_me.json()['capabilities']['technical_actions'])
                other_me=await b.get('/api/me');self.assertEqual(other_me.json()['role'],'client')
                restored=await a.post('/api/session/restore',json={'init_data':signed(200,86400)})
                self.assertEqual(restored.status_code,200,restored.text)

    async def test_competing_draft_saves_stale_submit_and_delete_cannot_overwrite_in_both_bots(self):
        for profile in ['kalisto','mephisto']:
            a,b=await self.devices(profile);draft=await self.draft(profile)
            async with a,b:
                await self.login_devices(a,b)
                self.assertEqual((await a.get(f'/api/drafts/{draft}')).json()['version'],1)
                responses=await asyncio.gather(*[client.post(f'/api/drafts/{draft}/save',json={'type':'general','body':body,'expected_version':1}) for client,body in [(a,'From A'),(b,'From B')]])
                self.assertEqual(sorted(r.status_code for r in responses),[200,409])
                latest=(await a.get(f'/api/drafts/{draft}')).json();self.assertEqual(latest['version'],2)
                self.assertEqual((await b.post(f'/api/drafts/{draft}/submit',json={'type':'general','body':'Stale text','expected_version':1})).status_code,409)
                self.assertEqual((await b.request('DELETE',f'/api/drafts/{draft}',json={'expected_version':1})).status_code,409)
                latest_after=(await b.get(f'/api/drafts/{draft}')).json();self.assertEqual(latest_after,latest)
                payload={'type':'general','body':latest['edited_body'],'expected_version':2}
                responses=await asyncio.gather(*[client.post(f'/api/drafts/{draft}/submit',json=payload) for client in [a,b]])
                self.assertTrue(all(r.status_code==201 for r in responses),[r.text for r in responses])
                self.assertEqual(responses[0].json()['ticket_id'],responses[1].json()['ticket_id'])

    async def test_restore_logout_cross_device_csrf_and_revocation_in_both_bots(self):
        for profile in ['kalisto','mephisto']:
            a,b=await self.devices(profile)
            async with a,b:
                await self.login_devices(a,b)
                restored=await a.post('/api/session/restore',json={});self.assertEqual(restored.status_code,200)
                self.assertEqual(restored.json()['csrf_token'],a.headers['X-CSRF-Token'])
                bad=await a.post('/api/tickets',json={'type':'general','body':'Invalid csrf'},headers={'X-CSRF-Token':b.headers['X-CSRF-Token'],'Idempotency-Key':str(uuid4())});self.assertEqual(bad.status_code,403)
                self.assertEqual((await a.delete('/api/session')).status_code,204)
                self.assertEqual((await b.get('/api/me')).status_code,200)
                async with self.db.pool.connection() as c:await c.execute("UPDATE ticketing.memberships SET active=false WHERE profile_key=%s AND user_id=(SELECT user_id FROM ticketing.telegram_users WHERE telegram_user_id=200)",(profile,))
                self.assertEqual((await b.get('/api/me')).status_code,403)

    async def test_save_on_second_device_while_formatter_runs_prevents_stale_submission(self):
        started=asyncio.Event();finish=asyncio.Event()
        class SlowFormatter(fixtures.MephistoFormatter):
            async def format(self,request):
                started.set();await finish.wait();return await super().format(request)
        a,b=await self.devices('mephisto',SlowFormatter());draft=await self.draft('mephisto')
        async with a,b:
            await self.login_devices(a,b)
            payload={'type':'destination','body':'Original offer','advertiser':{'kind':'catalog','key':'fixture'},'cap':30,'cap_mode':'daily','expected_version':1}
            pending=asyncio.create_task(a.post(f'/api/drafts/{draft}/submit',json=payload))
            await asyncio.wait_for(started.wait(),5)
            saved=await b.post(f'/api/drafts/{draft}/save',json={'type':'general','body':'Updated by B','expected_version':1});self.assertEqual(saved.status_code,200)
            finish.set();self.assertEqual((await pending).status_code,409)
            self.assertEqual((await b.get(f'/api/drafts/{draft}')).json()['edited_body'],'Updated by B')
            async with self.db.pool.connection() as c:self.assertEqual((await(await c.execute("SELECT count(*) AS n FROM ticketing.tickets WHERE profile_key='mephisto'")).fetchone())['n'],0)
