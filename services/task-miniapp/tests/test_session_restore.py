import asyncio,time,unittest
from test_api import make_client,login
from test_auth import signed_init_data
from dest_miniapp.models import Actor
from dest_miniapp.sessions import MemorySessionStore,csrf_matches

class SessionRestoreTests(unittest.TestCase):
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
