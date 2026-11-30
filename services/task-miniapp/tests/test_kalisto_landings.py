import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import httpx

from app.services.destination_service import DestinationService
from dest_miniapp.canonical import CanonicalDestinationFormatterAdapter
from dest_miniapp.domain import TicketSnapshot
from dest_miniapp.landings import LandingInputError, parse_landings
from dest_miniapp.models import Actor
from dest_miniapp.use_cases import (CatalogAdvertiser, CreateTicketCommand,
    DestinationRequestDetails, NewAdvertiser, ResolvedAdvertiser)
from test_api import kalisto_details, login, make_client
from test_use_cases import RecordingUnitOfWork, make_workflow


RAW = "REG https://example.test/?landing=48&t={clickid}\nWheel - https://example.test/?landing=150&t={clickid}\nWheel2 https://example.test/?landing=280&t={clickid}"
NAMING = "Advertiser | Product [own] | MX | slot | 100 | 28 $"


def details(raw=RAW):
    return DestinationRequestDetails(NAMING, "Product", "own", "slot", "MX", Decimal("28"), "USD", raw)


def payload(raw=RAW):
    return {"type": "destination", "advertiser": {"kind": "catalog", "key": "adv-1"},
            "cap": 100, "cap_mode": "lifetime", "important_comment": "Do a test registration",
            "details": {**kalisto_details(), "naming": NAMING, "landing_url": raw}}


class LandingApiTests(unittest.TestCase):
    def test_create_forwards_all_original_rows_and_keeps_comment_separate(self):
        client, gateway = make_client()
        response = client.post('/api/tickets', json=payload(), headers={
            'X-CSRF-Token': login(client).json()['csrf_token'], 'Idempotency-Key': str(uuid4())})
        self.assertEqual(response.status_code, 201, response.text)
        command = gateway.mutations.last_command
        self.assertEqual(command.details.landing_url, RAW)
        self.assertEqual(command.details.naming, NAMING)
        self.assertEqual(command.important_comment, "Do a test registration")

    def test_incomplete_or_duplicate_row_blocks_create_without_mutation(self):
        for raw in (RAW + '\nbroken', RAW + '\nhttps://example.test/', RAW + '\nREG https://example.test/'):
            client, gateway = make_client()
            response = client.post('/api/tickets', json=payload(raw), headers={
                'X-CSRF-Token': login(client).json()['csrf_token'], 'Idempotency-Key': str(uuid4())})
            self.assertEqual(response.status_code, 422, response.text)
            self.assertIn('строка 4', response.json()['detail'])
            self.assertEqual(response.json()['code'], 'invalid_landing_input')
            self.assertIsNone(gateway.mutations.last_command)

    def test_draft_roundtrip_preserves_multiline_landings(self):
        client, gateway = make_client()
        headers = {'X-CSRF-Token': login(client).json()['csrf_token']}
        body = {**payload(), 'body': 'Original forwarded offer', 'expected_version': 1}
        saved = client.post('/api/drafts/7/save', json=body, headers=headers)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()['details']['landing_url'], RAW)
        body['expected_version'] = saved.json()['version']
        submitted = client.post('/api/drafts/7/submit', json=body, headers=headers)
        self.assertEqual(submitted.status_code, 201, submitted.text)
        self.assertEqual(gateway.mutations.last_command.details.landing_url, RAW)

    def test_invalid_draft_is_editable_and_cannot_submit(self):
        client, gateway = make_client()
        headers = {'X-CSRF-Token': login(client).json()['csrf_token']}
        body = {**payload(RAW + '\nbroken'), 'body': 'Original', 'expected_version': 1}
        saved = client.post('/api/drafts/7/save', json=body, headers=headers)
        self.assertEqual(saved.status_code, 200, saved.text)
        body['expected_version'] = saved.json()['version']
        response = client.post('/api/drafts/7/submit', json=body, headers=headers)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(7, gateway.submitted_draft_ids)
        self.assertEqual(client.get('/api/drafts/7').json()['details']['landing_url'], body['details']['landing_url'])


class LandingPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def _run(self, *, bad_index=None, drop=False, new=False):
        self.requests = []

        def respond(request):
            sent = json.loads(request.content)
            self.requests.append(sent)
            rows = []
            for index, item in enumerate(parse_landings(RAW, NAMING)):
                # Advertiser-owned tracking tail is attached in the tracker,
                # so the existing contract requires removing it from the dest URL.
                url = item.url.replace('&t={clickid}', '')
                if index == bad_index:
                    url = url.replace('landing=150', 'landing=999')
                rows.append({'destination_url': url, 'warnings': []})
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
                'content': json.dumps({'results': rows[:-1] if drop else rows})}}]})

        with tempfile.TemporaryDirectory() as tmp:
            prompt = Path(tmp) / 'prompt.md'
            prompt.write_text('Test instructions', encoding='utf-8')
            adapter = CanonicalDestinationFormatterAdapter(DestinationService(
                api_key='test', model='test', prompt_path=str(prompt), transport=httpx.MockTransport(respond)))
            uow = RecordingUnitOfWork(TicketSnapshot(7, 'kalisto', 'destination', 'open', 10))
            class Catalog:
                async def resolve(self, **kwargs):
                    return ResolvedAdvertiser('Advertiser', 't={{aio.visit.uuid}}', None)
            workflow = make_workflow(uow, formatter=adapter, advertisers=Catalog())
            await workflow.create_ticket(CreateTicketCommand(
                profile_key='kalisto', actor=Actor(10, 'Author', 'client'), idempotency_key=uuid4(),
                ticket_type='destination', body='', cap=100, cap_mode='lifetime', details=details(),
                advertiser=NewAdvertiser('new', 'Advertiser') if new else CatalogAdvertiser('catalog', 'key'),
                important_comment='Private instruction'))
            return uow.aggregates[0]

    async def test_real_contract_validates_all_links_and_server_controls_labels(self):
        aggregate = await self._run()
        self.assertFalse(aggregate.used_fallback, aggregate.internal_note)
        self.assertEqual([item.naming for item in aggregate.destination_results], [f'{NAMING} | {label}' for label in ('REG', 'Wheel', 'Wheel2')])
        for item in aggregate.destination_results:
            self.assertNotIn('{clickid}', item.url)
            self.assertNotIn('&t=', item.url)
        self.assertEqual(aggregate.destination_request.details.landing_url, RAW)
        self.assertEqual(aggregate.important_comment, 'Private instruction')
        self.assertEqual(len(self.requests), 1)
        source = self.requests[0]['messages'][-1]['content']
        self.assertEqual(source.count('Landing URL:'), 3)
        self.assertNotIn('Wheel', source)
        self.assertNotIn(NAMING, source)
        self.assertNotIn('Private instruction', source)

    async def test_tracking_change_in_second_link_rejects_whole_model_result(self):
        aggregate = await self._run(bad_index=1)
        self.assertTrue(aggregate.used_fallback)
        self.assertEqual(aggregate.destination_results, ())
        self.assertIn(RAW, aggregate.source_public_message)
        self.assertEqual(aggregate.important_comment, 'Private instruction')

    async def test_missing_link_cannot_create_a_partial_validated_result(self):
        aggregate = await self._run(drop=True)
        self.assertTrue(aggregate.used_fallback)
        self.assertEqual(aggregate.destination_results, ())

    async def test_new_advertiser_returns_each_labeled_url_without_calling_model(self):
        aggregate = await self._run(new=True)
        self.assertEqual(self.requests, [])
        self.assertEqual([item.url for item in aggregate.destination_results], [item.url for item in parse_landings(RAW, NAMING)])
        self.assertEqual([item.naming for item in aggregate.destination_results], [f'{NAMING} | {label}' for label in ('REG', 'Wheel', 'Wheel2')])


if __name__ == '__main__':
    unittest.main()
