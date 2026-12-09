from unittest import TestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from dest_miniapp.gateway import ResourceNotFound
from test_api import login, make_client


class FormRecoveryApiTests(TestCase):
    def test_lookup_is_authenticated_typed_and_uses_server_profile_actor(self):
        client, gateway = make_client()
        form_id = str(uuid4())
        gateway.get_form_draft = AsyncMock(return_value={
            'draft_id': 17, 'version': 3, 'status': 'draft', 'form_state': {'body': 'private fixture'},
            'ticket_id': None, 'ticket_number': None,
        })
        self.assertEqual(client.get(f'/api/drafts/form/{form_id}').status_code, 401)
        gateway.get_form_draft.assert_not_called()
        login(client)
        result = client.get(f'/api/drafts/form/{form_id}')
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['form_state']['body'], 'private fixture')
        self.assertEqual(gateway.get_form_draft.call_args.kwargs['profile_key'], 'kalisto')
        self.assertEqual(gateway.get_form_draft.call_args.kwargs['form_id'], form_id)
        self.assertEqual(client.get('/api/drafts/form/not-a-uuid').status_code, 422)

    def test_submitted_lookup_returns_saved_ticket_identity_but_not_absent_forms(self):
        client, gateway = make_client()
        login(client)
        gateway.get_form_draft = AsyncMock(return_value={
            'draft_id': 17, 'version': 4, 'status': 'submitted', 'form_state': {'body': 'fixture'},
            'ticket_id': 128, 'ticket_number': 9,
        })
        path = f'/api/drafts/form/{uuid4()}'
        result = client.get(path)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()['ticket_id'], 128)
        gateway.get_form_draft.side_effect = ResourceNotFound
        self.assertEqual(client.get(path).status_code, 404)
