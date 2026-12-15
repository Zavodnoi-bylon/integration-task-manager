import unittest
from dataclasses import dataclass
from unittest.mock import AsyncMock
from uuid import uuid4

from dest_miniapp.creation_diagnostics import explicit_rate_candidates, historical_settings, creation_snapshot
from dest_miniapp.models import Actor
from dest_miniapp.permissions import can_inspect_drafts
from dest_miniapp.use_cases import PreparedTicketAggregate
from test_api import make_client
from test_auth import signed_init_data

OWNER = 8989453853


@dataclass
class NamingFixture:
    source: str = 'FB'
    approach: str = 'Slots'
    no_rate: bool = True


class CreationDiagnosticTests(unittest.TestCase):
    def client(self, profile='mephisto', uid=OWNER, role='admin'):
        client, gateway = make_client(profile_key=profile, role=role)
        login = client.post('/api/session', json={'init_data': signed_init_data(user_id=uid)},
                            headers={'Origin': 'https://miniapp.example'})
        self.assertEqual(login.status_code, 201)
        return client, gateway, {'X-CSRF-Token': login.json()['csrf_token'], 'Idempotency-Key': str(uuid4())}

    def test_owner_only_even_for_another_admin_and_inactive_owner(self):
        self.assertTrue(can_inspect_drafts(Actor(OWNER, 'Owner', 'client')))
        self.assertFalse(can_inspect_drafts(Actor(OWNER, 'Owner', 'admin', active=False)))
        for profile in ['kalisto', 'mephisto']:
            for role in ['client', 'supervisor', 'technician', 'admin']:
                client, gateway, _ = self.client(profile, 42, role)
                gateway.inspect_drafts = AsyncMock(side_effect=AssertionError('must reject'))
                self.assertFalse(client.get('/api/me').json()['capabilities']['inspect_drafts'])
                for url in ['/api/owner/drafts', '/api/owner/drafts/7', '/api/tickets/7/creation-settings']:
                    self.assertEqual(client.get(url).status_code, 403)
                gateway.inspect_drafts.assert_not_awaited()

    def test_owner_list_filters_and_limits_are_validated_in_both_bots(self):
        for profile in ['kalisto', 'mephisto']:
            client, gateway, _ = self.client(profile)
            gateway.inspect_drafts = AsyncMock(return_value={'items': [], 'total': 0, 'page': 2, 'page_size': 10, 'has_next': False})
            self.assertTrue(client.get('/api/me').json()['capabilities']['inspect_drafts'])
            self.assertEqual(client.get('/api/owner/drafts?profile=mephisto&status=submitted&search=%23309&page=2&page_size=10').status_code, 200)
            args = gateway.inspect_drafts.call_args.kwargs
            self.assertEqual((args['profile_key'], args['profile'], args['status'], args['search']), (profile, 'mephisto', 'submitted', '#309'))
            for query in ['profile=alien', 'status=cancelled', 'page=0', 'page_size=101']:
                self.assertEqual(client.get('/api/owner/drafts?' + query).status_code, 422)

    def test_money_detection_handles_rate_forms_but_ignores_url_ids_and_cap(self):
        for value in ['Ставка: 18$', 'CPA $18', 'payout 18 USD', 'ставка 18,5', '20€']:
            self.assertTrue(explicit_rate_candidates(value), value)
        self.assertEqual(explicit_rate_candidates('cap 200 FTD lifetime\nhttps://example.test/?rate=18USD&offer_id=123'), [])
        self.assertEqual(explicit_rate_candidates('Ставка: 18$\nСтавка: 18$'), ['18$'])

    def test_rate_conflict_blocks_new_and_draft_before_model_and_save(self):
        client, gateway, headers = self.client()
        payload = {'type': 'destination', 'advertiser': {'kind': 'new', 'name': 'Test'},
                   'cap': 20, 'cap_mode': 'lifetime', 'body': 'Ставка: 18$\nhttps://example.test/',
                   'mephisto_naming': {'no_rate': True, 'multigeo': True}}
        for url, body in [('/api/tickets', payload), ('/api/drafts/7/submit', {**payload, 'expected_version': 1})]:
            gateway.save_draft = AsyncMock(side_effect=AssertionError('no write before confirmation'))
            response = client.post(url, json=body, headers=headers)
            self.assertEqual(response.status_code, 422, response.text)
            self.assertEqual(response.json()['code'], 'rate_confirmation_required')
            self.assertEqual(response.json()['rate_candidates'], ['18$'])
            gateway.save_draft.assert_not_awaited()
        self.assertIsNone(gateway.mutations.last_command)

    def test_confirmation_is_explicit_and_normal_submission_still_works(self):
        client, gateway, headers = self.client()
        payload = {'type': 'destination', 'advertiser': {'kind': 'new', 'name': 'Test'},
                   'cap': 20, 'cap_mode': 'lifetime', 'body': 'Ставка: 18$\nhttps://example.test/',
                   'mephisto_naming': {'no_rate': True}, 'rate_omission_confirmed': True}
        response = client.post('/api/tickets', json=payload, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(gateway.mutations.last_command.mephisto_naming.no_rate)
        for confirmed in ['true', 1]:
            self.assertEqual(client.post('/api/tickets', json={**payload, 'rate_omission_confirmed': confirmed}, headers=headers).status_code, 422)
        response = client.post('/api/tickets', json={**payload, 'rate_omission_confirmed': False,
            'mephisto_naming': {'no_rate': False}}, headers={**headers, 'Idempotency-Key': str(uuid4())})
        self.assertEqual(response.status_code, 201, response.text)

    def test_snapshot_is_complete_selection_without_offer_body_and_historical_fallback_is_honest(self):
        aggregate = PreparedTicketAggregate('destination', 'naming', 'source', None,
            advertiser_name='Test', cap=20, cap_mode='lifetime', mephisto_naming=NamingFixture())
        snapshot = creation_snapshot(aggregate, {'body': 'private original', 'cap': '20', 'source_choice': 'ASO', 'no_rate': True})
        self.assertNotIn('body', snapshot['form'])
        self.assertTrue(snapshot['mephisto_naming']['no_rate'])
        self.assertEqual(snapshot['form']['source_choice'], 'ASO')
        self.assertEqual(historical_settings({'profile_key': 'mephisto', 'metadata': {'creation_settings': snapshot}}).source, 'creation_snapshot')
        old = historical_settings({'profile_key': 'mephisto', 'metadata': {'cap': 20}})
        self.assertEqual(old.source, 'partial_history')
        self.assertNotIn('no_rate', old.values)
        saved = historical_settings({'profile_key': 'mephisto', 'draft_id': 1, 'metadata': {}, 'mephisto_naming': {'no_rate': True}})
        self.assertEqual(saved.source, 'submitted_draft')
        self.assertTrue(saved.values['mephisto_naming']['no_rate'])
