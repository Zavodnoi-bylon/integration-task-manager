import asyncio,time,unittest
from test_api import make_client,login
from test_auth import signed_init_data
from dest_miniapp.models import Actor
from dest_miniapp.sessions import MemorySessionStore,csrf_matches

class SessionRestoreTests(unittest.TestCase):
    def test_restore_requires_the_signed_launch_to_match_the_cookie_account(self):
        client,gateway=make_client();first=login(client)
        before_context=first.json()['session_context']
        for user_id in [99,8989453853]:
            for age in [0,3600]:
                response=client.post('/api/session/restore',json={'init_data':signed_init_data(user_id=user_id,auth_date=int(time.time())-age)},headers={'Origin':'https://miniapp.example'})
                self.assertEqual(response.status_code,401,response.text)
                self.assertEqual(response.json()['detail'],'session identity mismatch')
        self.assertEqual(client.get('/api/me').json()['session_context'],before_context)

    def test_old_signed_identity_restores_only_existing_cookie_and_never_extends_expiry(self):
        client,gateway=make_client();first=login(client);cookie=first.cookies.get('kalisto_session')
        expiry=asyncio.run(gateway.session_store.get(cookie)).expires_at
        old=signed_init_data(auth_date=int(time.time())-86400)
        restored=client.post('/api/session/restore',json={'init_data':old},headers={'Origin':'https://miniapp.example'})
        self.assertEqual(restored.status_code,200,restored.text)
        self.assertEqual(asyncio.run(gateway.session_store.get(cookie)).expires_at,expiry)
        self.assertEqual(client.post('/api/session',json={'init_data':old},headers={'Origin':'https://miniapp.example'}).status_code,401)
        self.assertEqual(client.post('/api/session/restore',json={'init_data':old.replace('tester','forged')},headers={'Origin':'https://miniapp.example'}).status_code,401)
        other,_=make_client()
        self.assertEqual(other.post('/api/session/restore',json={'init_data':old},headers={'Origin':'https://miniapp.example'}).status_code,401)

    def test_restore_uses_cookie_without_old_telegram_data_and_preserves_expiry(self):
        client,gateway=make_client();first=login(client);cookie=first.cookies.get('kalisto_session')
        before=asyncio.run(gateway.session_store.get(cookie))
        response=client.post('/api/session/restore',json={},headers={'Origin':'https://miniapp.example'})
        self.assertEqual(response.status_code,200);self.assertNotIn('set-cookie',response.headers)
        self.assertEqual(response.json()['csrf_token'],first.json()['csrf_token'])
        self.assertEqual(asyncio.run(gateway.session_store.get(cookie)).expires_at,before.expires_at)
        self.assertEqual(client.post('/api/session',json={'init_data':signed_init_data(auth_date=int(time.time())-1000)},headers={'Origin':'https://miniapp.example'}).status_code,401)
        self.assertEqual(client.post('/api/session/restore',json={},headers={'Origin':'https://miniapp.example'}).status_code,200)

    def test_restore_requires_origin_live_cookie_and_active_membership(self):
        client,gateway=make_client()
        self.assertEqual(client.post('/api/session/restore',json={},headers={'Origin':'https://miniapp.example'}).status_code,401)
        login(client)
        self.assertEqual(client.post('/api/session/restore',json={},headers={'Origin':'https://evil.invalid'}).status_code,403)
        gateway.users[42]=Actor(42,'Disabled','client',False)
        self.assertEqual(client.post('/api/session/restore',json={},headers={'Origin':'https://miniapp.example'}).status_code,403)

class IndependentMemorySessions(unittest.IsolatedAsyncioTestCase):
    async def test_two_devices_keep_independent_csrf_and_logout(self):
        store=MemorySessionStore();a=await store.rotate(telegram_user_id=42,profile_key='kalisto',ttl_seconds=600);b=await store.rotate(telegram_user_id=42,profile_key='kalisto',ttl_seconds=600)
        self.assertIsNotNone(await store.get(a.session_id));self.assertIsNotNone(await store.get(b.session_id))
        self.assertFalse(csrf_matches(await store.get(a.session_id),b.csrf_token))
        self.assertIsNone(await store.restore(a.session_id,profile_key='mephisto'))
        self.assertEqual((await store.restore(a.session_id,profile_key='kalisto')).csrf_token,a.csrf_token)
        await store.invalidate(a.session_id);self.assertIsNotNone(await store.get(b.session_id))
