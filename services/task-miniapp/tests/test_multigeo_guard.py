import unittest
from unittest.mock import AsyncMock
from uuid import uuid4

import test_creation_diagnostics as fixtures
from dest_miniapp.creation_diagnostics import explicit_geo_candidates, selected_form_values


class MultigeoGuardTests(unittest.TestCase):
    client = fixtures.CreationDiagnosticTests.client

    def payload(self, **changes):
        return {'type': 'destination', 'advertiser': {'kind': 'new', 'name': 'Synthetic'},
                'cap': 20, 'cap_mode': 'lifetime', 'body': 'GEO: IN\nCPA 18 USD\nhttps://example.test/',
                'mephisto_naming': {'multigeo': True}, **changes}

    def test_explicit_country_codes_labels_names_and_lists(self):
        for source, countries in [
            ('GEO: IN', ['IN']), ('GEO:in', ['IN']), ('Страна: br', ['BR']),
            ('ГЕО IN / BR', ['IN', 'BR']), ('GEO: BR AR CPA 15 USD', ['BR', 'AR']),
            ('Brand | Product | FB | Slots | IN | 25$', ['IN']),
            ('FB Slots BR 15$', ['BR']), ('Batery IN', ['IN']),
            ('India', ['IN']), ('İNDİA', ['IN']), ('TÜRKİYE', ['TR']), ('Бразилия, Польша', ['BR', 'PL']),
            ('GEO: US, UK', ['US', 'GB']), ('IN\nIN\nGEO: IN', ['IN']),
        ]:
            with self.subTest(source=source): self.assertEqual(explicit_geo_candidates(source), countries)

    def test_detection_ignores_urls_currency_ids_substrings_and_english_prose(self):
        for source in [
            'https://example.in/?geo=BR&campaign=PL', 'CPA 18 USD\nCAP 20 FTD lifetime',
            'CASINO offer\nLOGIN\nASO', 'IN this offer there is no country',
            'Keep this in the original message', 'No country provided',
        ]:
            with self.subTest(source=source): self.assertEqual(explicit_geo_candidates(source), [])

    def test_conflicting_geo_blocks_new_and_draft_before_any_save_or_model(self):
        client, gateway, headers = self.client()
        gateway.save_draft = AsyncMock(side_effect=AssertionError('must not write'))
        for path, payload in [('/api/tickets', self.payload()),
                              ('/api/drafts/7/submit', self.payload(expected_version=1))]:
            response = client.post(path, json=payload, headers=headers)
            self.assertEqual(response.status_code, 422, response.text)
            self.assertEqual(response.json()['code'], 'multigeo_confirmation_required')
            self.assertEqual(response.json()['geo_candidates'], ['IN'])
        gateway.save_draft.assert_not_awaited()
        self.assertIsNone(gateway.mutations.last_command)

    def test_explicit_confirmation_or_clearing_multigeo_is_accepted_but_string_bool_is_not(self):
        client, gateway, headers = self.client()
        for payload in [self.payload(multigeo_confirmed=True), self.payload(mephisto_naming={'multigeo': False})]:
            response = client.post('/api/tickets', json=payload, headers={**headers, 'Idempotency-Key': str(uuid4())})
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(gateway.mutations.last_command.mephisto_naming.multigeo, payload['mephisto_naming']['multigeo'])
        for confirmed in ['true', 1, None]:
            self.assertEqual(client.post('/api/tickets', json=self.payload(multigeo_confirmed=confirmed), headers=headers).status_code, 422)

    def test_rate_and_geo_confirmations_are_independent_and_require_both_choices(self):
        client, gateway, headers = self.client()
        payload = self.payload(mephisto_naming={'no_rate': True, 'multigeo': True})
        response = client.post('/api/tickets', json=payload, headers=headers)
        self.assertEqual(response.json()['code'], 'rate_confirmation_required')
        response = client.post('/api/tickets', json={**payload, 'rate_omission_confirmed': True}, headers=headers)
        self.assertEqual(response.json()['code'], 'multigeo_confirmation_required')
        self.assertIsNone(gateway.mutations.last_command)
        response = client.post('/api/tickets', json={**payload, 'rate_omission_confirmed': True, 'multigeo_confirmed': True}, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(gateway.mutations.last_command.mephisto_naming.no_rate)
        self.assertTrue(gateway.mutations.last_command.mephisto_naming.multigeo)

    def test_no_country_does_not_add_an_unnecessary_warning_and_confirmation_is_in_snapshot(self):
        client, _, headers = self.client()
        response = client.post('/api/tickets', json=self.payload(body='No geography https://example.test/'), headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertTrue(selected_form_values({'multigeo_confirmed': True})['multigeo_confirmed'])
