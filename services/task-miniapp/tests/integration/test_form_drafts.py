import asyncio
import unittest
from uuid import uuid4

import test_postgres as fixtures
import test_multi_device as device_fixtures


@unittest.skipUnless(fixtures.DSN, 'TEST_DATABASE_URL is required')
class FormDraftPostgresTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = device_fixtures.MultiDevicePostgresTests.asyncSetUp
    asyncTearDown = device_fixtures.MultiDevicePostgresTests.asyncTearDown
    devices = device_fixtures.MultiDevicePostgresTests.devices
    login_devices = device_fixtures.MultiDevicePostgresTests.login_devices

    async def test_partial_roundtrip_retries_cas_and_profile_isolation(self):
        for profile in ['kalisto', 'mephisto']:
            a, b = await self.devices(profile)
            async with a, b:
                await self.login_devices(a, b)
                form = {'body': '', 'advertiser': '__new__', 'new_advertiser': '',
                        'cap': '0', 'cap_mode': 'unlim', 'rate': '-1',
                        'naming': 'Manual name', 'naming_manual': True,
                        'no_rate': profile == 'mephisto', 'multigeo': profile == 'mephisto',
                        'source_choice': 'custom', 'source_custom': '', 'source_override': True,
                        'approach_choice': 'Crash', 'approach_custom': 'inactive custom',
                        'approach_override': True, 'important_comment': 'Keep whitespace  ',
                        'landings': [{'label': 'REG', 'url': 'https://example.test/?a={click}'},
                                     {'label': 'Wheel2', 'url': ''}, {'label': '', 'url': ''}]}
                payload = {'form_id': str(uuid4()), 'expected_version': 0, 'form_state': form}
                first = await a.post('/api/drafts/form', json=payload)
                self.assertEqual(first.status_code, 200, first.text)
                draft = first.json(); draft_id = draft['draft_id']
                self.assertEqual(draft['form_state']['landings'], form['landings'])
                self.assertEqual(draft['form_state']['cap'], '0')
                self.assertEqual(draft['form_state']['no_rate'], profile == 'mephisto')
                self.assertEqual(draft['form_state']['multigeo'], profile == 'mephisto')
                replay = await b.post('/api/drafts/form', json=payload)
                self.assertEqual(replay.json()['version'], 1)
                self.assertEqual(replay.json()['draft_id'], draft_id)
                updated = {**payload, 'expected_version': 1,
                           'form_state': {**form, 'cap': '50'}}
                response = await b.post('/api/drafts/form', json=updated)
                self.assertEqual(response.json()['version'], 2, response.text)
                self.assertEqual((await b.post('/api/drafts/form', json=updated)).json()['version'], 2)
                stale = await a.post('/api/drafts/form', json={**payload, 'expected_version': 1})
                self.assertEqual(stale.status_code, 409)
                self.assertEqual((await a.get(f'/api/drafts/{draft_id}')).json()['form_state']['cap'], '50')
                self.assertEqual(len((await a.get('/api/drafts')).json()), 1)
                self.assertEqual((await a.post('/api/drafts/form', json={**payload, 'tenant': 'other'})).status_code, 422)
                self.assertEqual((await a.post('/api/drafts/form', json=payload, headers={'X-CSRF-Token': 'wrong'})).status_code, 403)
                deleted = await b.request('DELETE', f'/api/drafts/{draft_id}', json={'expected_version': 2})
                self.assertEqual(deleted.status_code, 204)
                self.assertEqual((await a.post('/api/drafts/form', json=payload)).status_code, 404)

    async def test_two_devices_have_separate_forms_and_one_draft_allows_only_one_concurrent_update(self):
        for profile in ['kalisto', 'mephisto']:
            a, b = await self.devices(profile)
            async with a, b:
                await self.login_devices(a, b)
                payloads = [{'form_id': str(uuid4()), 'expected_version': 0, 'form_state': {'body': body}}
                            for body in ['Device A', 'Device B']]
                responses = await asyncio.gather(a.post('/api/drafts/form', json=payloads[0]), b.post('/api/drafts/form', json=payloads[1]))
                self.assertTrue(all(r.status_code == 200 for r in responses), [r.text for r in responses])
                self.assertNotEqual(responses[0].json()['draft_id'], responses[1].json()['draft_id'])
                draft = responses[0].json()['draft_id']
                changes = await asyncio.gather(*[client.post(f'/api/drafts/{draft}/form', json={'expected_version': 1, 'form_state': {'body': body}})
                                                for client, body in [(a, 'A edit'), (b, 'B edit')]])
                self.assertEqual(sorted(r.status_code for r in changes), [200, 409])

    async def test_forwarded_evidence_preserved_and_empty_form_submission_is_rejected(self):
        a, b = await self.devices('mephisto')
        async with a, b:
            await self.login_devices(a, b)
            async with self.db.pool.connection() as c:
                draft = (await (await c.execute("SELECT ticketing.create_forwarded_draft('mephisto',200,200,918273,'Original evidence',NULL,NULL,NULL,now()) AS id")).fetchone())['id']
            saved = await a.post(f'/api/drafts/{draft}/form', json={'expected_version': 1, 'form_state': {'body': '', 'cap': '50'}})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()['source_body'], 'Original evidence')
            self.assertEqual(saved.json()['edited_body'], '')
            invalid = await a.post(f'/api/drafts/{draft}/submit', json={'type': 'destination', 'body': '', 'advertiser': {'kind': 'new', 'name': 'Advertiser'}, 'cap': 50, 'cap_mode': 'lifetime', 'expected_version': 2})
            self.assertEqual(invalid.status_code, 422)
            async with self.db.pool.connection() as c:
                self.assertEqual((await (await c.execute('SELECT count(*) AS n FROM ticketing.tickets')).fetchone())['n'], 0)

    async def test_form_draft_can_submit_structured_kalisto_with_no_flattened_body(self):
        a, b = await self.devices('kalisto', fixtures.Formatter())
        async with a, b:
            await self.login_devices(a, b)
            payload = {'form_id': str(uuid4()), 'expected_version': 0, 'form_state': {'offer': 'Offer'}}
            saved = await a.post('/api/drafts/form', json=payload)
            draft = saved.json()['draft_id']
            result = await a.post(f'/api/drafts/{draft}/submit', json={
                'type': 'destination', 'body': '', 'advertiser': {'kind': 'catalog', 'key': 'fixture'},
                'cap': 50, 'cap_mode': 'lifetime', 'expected_version': 1,
                'details': {'naming': 'Advertiser | Offer | BR', 'offer_name': 'Offer', 'platform': 'own',
                            'approach': 'Slots', 'geo': 'BR', 'rate': '15', 'currency': 'USD',
                            'landing_url': 'https://example.test/?a=1'},
            })
            self.assertEqual(result.status_code, 201, result.text)
            self.assertEqual((await a.get('/api/drafts')).json(), [])
            self.assertEqual((await a.post('/api/drafts/form', json=payload)).status_code, 404)
