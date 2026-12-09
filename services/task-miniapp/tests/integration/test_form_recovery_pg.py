import unittest
from uuid import uuid4

import test_multi_device as device_fixtures
import test_postgres as fixtures


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL is required')
class FormRecoveryPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = device_fixtures.MultiDevicePostgresTests.asyncSetUp
    asyncTearDown = device_fixtures.MultiDevicePostgresTests.asyncTearDown
    devices = device_fixtures.MultiDevicePostgresTests.devices
    login_devices = device_fixtures.MultiDevicePostgresTests.login_devices

    async def test_private_lookup_isolated_by_author_and_profile_and_cancelled_is_hidden(self):
        for profile in ('kalisto', 'mephisto'):
            a, b = await self.devices(profile)
            async with a, b:
                await self.login_devices(a, b)
                identity = str(uuid4())
                payload = {'form_id': identity, 'expected_version': 0, 'form_state': {'body': 'private fixture'}}
                saved = await a.post('/api/drafts/form', json=payload)
                self.assertEqual(saved.status_code, 200, saved.text)
                path = f'/api/drafts/form/{identity}'
                self.assertEqual((await a.get(path)).json()['draft_id'], saved.json()['draft_id'])
                login = await b.post('/api/session', json={'init_data': device_fixtures.signed(100)})
                self.assertEqual(login.status_code, 201)
                self.assertEqual((await b.get(path)).status_code, 404)
                other, unused = await self.devices('mephisto' if profile == 'kalisto' else 'kalisto')
                async with other, unused:
                    await self.login_devices(other, unused)
                    self.assertEqual((await other.get(path)).status_code, 404)
                deleted = await a.request('DELETE', f"/api/drafts/{saved.json()['draft_id']}", json={'expected_version': saved.json()['version']})
                self.assertEqual(deleted.status_code, 204, deleted.text)
                self.assertEqual((await a.get(path)).status_code, 404)

    async def test_committed_submit_recovered_after_lost_reply_replays_without_formatting_or_duplicate(self):
        formatter = fixtures.Formatter()
        a, b = await self.devices('kalisto', formatter)
        async with a, b:
            await self.login_devices(a, b)
            identity = str(uuid4())
            saved = await a.post('/api/drafts/form', json={'form_id': identity, 'expected_version': 0, 'form_state': {'offer': 'Fixture'}})
            self.assertEqual(saved.status_code, 200, saved.text)
            draft_id = saved.json()['draft_id']
            payload = {'type': 'destination', 'body': '', 'advertiser': {'kind': 'catalog', 'key': 'fixture'},
                       'cap': 50, 'cap_mode': 'lifetime', 'expected_version': saved.json()['version'],
                       'details': {'naming': 'Fixture | Offer | BR', 'offer_name': 'Offer', 'platform': 'own',
                                   'approach': 'Slots', 'geo': 'BR', 'rate': '15', 'currency': 'USD',
                                   'landing_url': 'https://example.test/?a=1'}}
            original = await a.post(f'/api/drafts/{draft_id}/submit', json=payload)
            self.assertEqual(original.status_code, 201, original.text)
            recovered = await a.get(f'/api/drafts/form/{identity}')
            self.assertEqual(recovered.status_code, 200, recovered.text)
            self.assertEqual(recovered.json()['status'], 'submitted')
            self.assertEqual(recovered.json()['ticket_id'], original.json()['ticket_id'])
            self.assertEqual((await a.get(f'/api/drafts/{draft_id}')).status_code, 404)
            payload['expected_version'] = recovered.json()['version']
            replay = await a.post(f'/api/drafts/{draft_id}/submit', json=payload)
            self.assertEqual(replay.status_code, 201, replay.text)
            self.assertEqual(replay.json()['ticket_id'], original.json()['ticket_id'])
            self.assertTrue(replay.json()['replayed'])
            self.assertEqual(formatter.calls, 1)
            async with self.db.pool.connection() as connection:
                self.assertEqual((await (await connection.execute('SELECT count(*) AS n FROM ticketing.tickets')).fetchone())['n'], 1)
