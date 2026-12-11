import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

import httpx

from app.services.destination_contract import (
    DestinationContractError,
    removable_placeholder_parameters,
    validate_destination_url,
)
from app.services.destination_service import DestinationFormatterError, DestinationService

TAIL = '?visit_id={{aio.visit.uuid}}&sub5={referrer}&web_id={{aio.visit.fields.buyer_utm}}&sub4={{aio.visit.fields.fb_ad_name}}'
SOURCE = 'https://example.test/offer?visit_id={subid}&sub5={referrer}&web_id={sub2}&sub4=ВАШПАРАМЕТР&sub1=ВАШПАРАМЕТР&sub3=ВАШПАРАМЕТР'
RESULT = 'https://example.test/offer'


class BarePlaceholderContractTests(unittest.TestCase):
    def test_ticket_138_shape_removes_owned_and_bare_placeholders(self):
        self.assertEqual(validate_destination_url(source_url=SOURCE, result_url=RESULT, advertiser_url_parameters=TAIL), RESULT)
        rules=removable_placeholder_parameters((SOURCE,),advertiser_url_parameters=TAIL)
        self.assertEqual([rule['parameter'] for rule in rules], ['sub1','sub3'])
        self.assertTrue(all(rule['source_url_index']==1 for rule in rules))

    def test_unbraced_labels_are_detected_by_intent_case_and_separators(self):
        for value in ('ВАШПАРАМЕТР','ваш_параметр','Ваш-параметр','YOUR_PARAMETER','your-param','YourClickId','YOUR_WEB_ID','ВАШ_КЛИК_ID','ваш айди веба'):
            with self.subTest(value=value):
                url='https://example.test/?offer=123&tracking='+quote(value)
                self.assertEqual(validate_destination_url(source_url=url,result_url='https://example.test/?offer=123',advertiser_url_parameters=TAIL),'https://example.test/?offer=123')
                with self.assertRaises(DestinationContractError) as error:
                    validate_destination_url(source_url=url,result_url=url,advertiser_url_parameters=TAIL)
                self.assertEqual(error.exception.code,'unresolved_placeholder')

    def test_only_complete_placeholder_values_are_removed_and_static_values_survive(self):
        for value in ('fb','slot','12345','YOUR_BRAND','campaign_YOUR_PARAMETER_suffix','ВашПродукт'):
            with self.subTest(value=value):
                source='https://example.test/offer?keep=%2F%25&sub3='+quote(value)+'&sub1=ВАШПАРАМЕТР'
                result=source.rsplit('&',1)[0]
                self.assertEqual(validate_destination_url(source_url=source,result_url=result,advertiser_url_parameters=TAIL),result)
                with self.assertRaises(DestinationContractError):
                    validate_destination_url(source_url=source,result_url='https://example.test/offer?keep=%2F%25',advertiser_url_parameters=TAIL)

    def test_unknown_mapping_or_continuation_cannot_silently_drop_bare_labels(self):
        source='https://example.test/?offer=123&tracking=ВАШПАРАМЕТР'
        for tail in ('','fixed=static','_{{aio.visit.fields.fb_ad_name}}&extra=fb'):
            with self.subTest(tail=tail),self.assertRaises(DestinationContractError) as error:
                validate_destination_url(source_url=source,result_url='https://example.test/?offer=123',advertiser_url_parameters=tail)
            self.assertEqual(error.exception.code,'missing_placeholder_mapping')
            self.assertEqual(removable_placeholder_parameters((source,),advertiser_url_parameters=tail),[])

    def test_metadata_preserves_url_index_and_does_not_override_external_id_policy(self):
        urls=('https://example.test/first?a={external_id}', 'https://example.test/second?a=YOUR_PARAMETER&b={clickid}')
        rules=removable_placeholder_parameters(urls,advertiser_url_parameters=TAIL)
        self.assertEqual([r['parameter'] for r in rules],['a','b'])
        self.assertEqual([r['source_url_index'] for r in rules],[2,2])


class BarePlaceholderServiceTests(unittest.IsolatedAsyncioTestCase):
    async def format(self, url, *, preserve=False):
        self.calls=[]
        def handler(request):
            self.calls.append(json.loads(request.content))
            item={'destination_url':url,'warnings':[]}
            if preserve:
                item.update(product='Offer',source='FB',geo='BR',approach='Slots',rate_value='15',currency='$',landing_name=None)
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'results':[item]})}}]})
        with tempfile.TemporaryDirectory() as directory:
            prompt=Path(directory)/'prompt.md';prompt.write_text('Test prompt',encoding='utf-8')
            service=DestinationService(api_key='synthetic',model='synthetic',prompt_path=str(prompt),transport=httpx.MockTransport(handler))
            return await service.format_offer(advertiser='Fixture',source_body='Landing URL: '+SOURCE,cap=50,cap_mode='lifetime',
                url_parameters='' if preserve else TAIL,expected_source_urls=(SOURCE,),
                server_namings=None if preserve else ('Fixture | Offer | BR',),
                naming_preferences={'source':'FB','approach':'Slots'} if preserve else None,preserve_source_urls=preserve)

    async def test_model_receives_trusted_removals_and_correct_result_passes(self):
        result=await self.format(RESULT)
        context=json.loads(self.calls[0]['messages'][1]['content'].split('SERVER_CONFIG_JSON:\n',1)[1])
        self.assertEqual([r['parameter'] for r in context['removable_placeholder_parameters']],['sub1','sub3'])
        self.assertEqual(result.results[0].url,RESULT)
        self.assertEqual(result.results[0].naming,'Fixture | Offer | BR')

    async def test_unchanged_bare_placeholder_from_model_is_rejected(self):
        with self.assertRaises(DestinationFormatterError) as error:
            await self.format(RESULT+'?sub1=ВАШПАРАМЕТР&sub3=ВАШПАРАМЕТР')
        self.assertEqual(error.exception.code,'unresolved_placeholder')

    async def test_new_mephisto_advertiser_source_passthrough_is_unchanged(self):
        result=await self.format('https://wrong.test/',preserve=True)
        context=json.loads(self.calls[0]['messages'][1]['content'].split('SERVER_CONFIG_JSON:\n',1)[1])
        self.assertNotIn('removable_placeholder_parameters',context)
        self.assertEqual(result.results[0].url,SOURCE)
