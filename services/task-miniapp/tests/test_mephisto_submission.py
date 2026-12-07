import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from test_api import StubMutations, login, make_client
from dest_miniapp.use_cases import DestinationFormattingError, MutationResult


def payload(**changes):
    return {"type": "destination", "body": "Source offer", "advertiser": {"kind": "catalog", "key": "key"},
            "cap": 30, "cap_mode": "daily", "mephisto_naming": {
                "source": "ASO", "approach": "Crash", "source_override": True, "approach_override": True,
                "no_rate": True, "multigeo": True,
            }, **changes}


class MephistoSubmissionTests(unittest.TestCase):
    def client(self):
        client, gateway = make_client(profile_key='mephisto')
        headers={'X-CSRF-Token':login(client).json()['csrf_token'],'Idempotency-Key':str(uuid4())}
        return client, gateway, headers

    def test_choices_reach_command_without_rewriting_original_body(self):
        client, _, headers=self.client()
        method=AsyncMock(return_value=MutationResult(101,'open','destination',0))
        with patch.object(StubMutations,'create_ticket',method):
            response=client.post('/api/tickets',json=payload(),headers=headers)
        self.assertEqual(response.status_code,201)
        command=method.call_args.args[0]
        self.assertEqual(command.body,'Source offer')
        self.assertEqual(command.mephisto_naming.source,'ASO')
        self.assertEqual(command.mephisto_naming.approach,'Crash')
        self.assertTrue(command.mephisto_naming.source_override)
        self.assertTrue(command.mephisto_naming.no_rate)
        self.assertTrue(command.mephisto_naming.multigeo)

    def test_formatter_failure_is_a_clear_retryable_error(self):
        client, _, headers=self.client()
        with patch.object(StubMutations,'create_ticket',AsyncMock(side_effect=DestinationFormattingError('private formatter diagnostic',code='openrouter_unavailable'))):
            response=client.post('/api/tickets',json=payload(),headers=headers)
        self.assertEqual(response.status_code,503)
        self.assertIn('Тикет не создан',response.json()['detail'])
        self.assertNotIn('private formatter diagnostic',response.text)
        self.assertEqual(response.json()['code'],'processing_unavailable')
        self.assertEqual(response.json()['missing_fields'],[])

    def test_missing_fields_are_named_and_no_other_fields_are_blamed(self):
        client, _, headers=self.client()
        with patch.object(StubMutations,'create_ticket',AsyncMock(side_effect=DestinationFormattingError('Missing fields',fields=('GEO',)))):
            response=client.post('/api/tickets',json=payload(),headers=headers)
        self.assertEqual(response.status_code,422)
        self.assertIn('GEO',response.json()['detail'])
        self.assertNotIn('рекламодатель',response.json()['detail'])

    def test_failed_draft_keeps_edits_and_choices(self):
        client, gateway, headers=self.client()
        body=payload(client_comment='Keep this note',expected_version=1)
        with patch.object(StubMutations,'create_ticket',AsyncMock(side_effect=DestinationFormattingError('bad URL',code='destination_query_changed'))):
            response=client.post('/api/drafts/7/submit',json=body,headers=headers)
        self.assertEqual(response.status_code,502)
        self.assertNotIn(7,gateway.submitted_draft_ids)
        draft=client.get('/api/drafts/7').json()
        self.assertEqual(draft['edited_body'],'Source offer')
        self.assertEqual(draft['client_comment'],'Keep this note')
        self.assertEqual(draft['mephisto_naming']['approach'],'Crash')
        self.assertTrue(draft['mephisto_naming']['no_rate'])
        self.assertTrue(draft['mephisto_naming']['multigeo'])
        self.assertEqual(response.json()['draft_version'],2)
        body['expected_version']=2
        body['body']='Corrected source'
        self.assertEqual(client.post('/api/drafts/7/submit',json=body,headers=headers).status_code,201)

    def test_missing_fields_are_a_complete_list_without_a_wait_suggestion(self):
        for fields in [('GEO',),('ставка',),('валюта',),('ссылка на лендинг',),('GEO','ставка','валюта')]:
            client,_,headers=self.client()
            with self.subTest(fields=fields),patch.object(StubMutations,'create_ticket',AsyncMock(side_effect=DestinationFormattingError('private',fields=fields))):
                response=client.post('/api/tickets',json=payload(),headers=headers)
                self.assertEqual(response.status_code,422)
                self.assertEqual(response.json()['missing_fields'],list(fields))
                self.assertEqual(response.json()['code'],'missing_offer_fields')
                for field in fields:self.assertIn('• '+field,response.json()['detail'])
                self.assertNotIn('позже',response.text)

    def test_tracking_configuration_and_model_errors_do_not_tell_client_to_wait_or_invent_missing_fields(self):
        cases={'destination_query_changed':(502,'link_processing_failed'),'missing_external_id_policy':(503,'processing_configuration'),'openrouter_rejected':(503,'processing_configuration'),'invalid_model_shape':(502,'processing_result_invalid'),'formatter_error':(502,'processing_result_invalid')}
        for diagnostic,(status,category) in cases.items():
            client,_,headers=self.client()
            with self.subTest(code=diagnostic),patch.object(StubMutations,'create_ticket',AsyncMock(side_effect=DestinationFormattingError('secret URL and source body',code=diagnostic))):
                with self.assertLogs('dest_miniapp.api',level='WARNING') as captured:
                    response=client.post('/api/tickets',json=payload(),headers=headers)
                self.assertEqual(response.status_code,status)
                self.assertEqual(response.json()['code'],category)
                self.assertEqual(response.json()['missing_fields'],[])
                self.assertNotIn('позже',response.text)
                self.assertNotIn('secret URL',response.text+' '.join(captured.output))

    def test_partial_custom_value_can_be_saved_but_cannot_be_submitted(self):
        client, _, headers=self.client()
        body=payload(mephisto_naming={'source':'','approach':'Slots','source_override':True},expected_version=1)
        self.assertEqual(client.post('/api/drafts/7/save',json=body,headers=headers).status_code,200)
        self.assertEqual(client.post('/api/drafts/7/submit',json=body,headers=headers).status_code,422)

    def test_kalisto_rejects_mephisto_only_options(self):
        client, _=make_client(profile_key='kalisto')
        headers={'X-CSRF-Token':login(client).json()['csrf_token'],'Idempotency-Key':str(uuid4())}
        self.assertEqual(client.post('/api/tickets',json=payload(),headers=headers).status_code,422)

    def test_optional_modes_reject_coerced_boolean_input(self):
        for option in ("no_rate", "multigeo"):
            for value in ("true", 1, None):
                client, _, headers = self.client()
                body = payload()
                body["mephisto_naming"][option] = value
                with self.subTest(option=option, value=value):
                    self.assertEqual(client.post('/api/tickets', json=body, headers=headers).status_code, 422)
