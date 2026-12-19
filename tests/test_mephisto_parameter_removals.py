import json
import tempfile
import unittest
from pathlib import Path

import httpx

from app.services.destination_service import DestinationFormatterError, DestinationService
from app.services.destination_contract import DestinationContractError, removable_placeholder_parameters, validate_destination_url

SOURCE='https://example.test/offer?offer=123&visit_id={{visit_id}}&web_id={{web_id}}&sub1={{sub1}}'
TAIL='?visit_id={{aio.visit.uuid}}&webid={{aio.visit.fields.buyer_utm}}&sub1={{aio.visit.fields.fb_ad_name}}&sub2={{aio.visit.fields.fb_ad_set_name}}'
RESULT='https://example.test/offer?offer=123'


class MephistoParameterRemovalsTests(unittest.IsolatedAsyncioTestCase):
    async def format(self, url):
        self.context=None
        def handler(request):
            payload=json.loads(request.content)
            self.context=json.loads(payload['messages'][1]['content'].split('SERVER_CONFIG_JSON:\n',1)[1])
            row={'product':'Fixture Product','source':'FB','geo':'IN','approach':'Slots',
                 'rate_value':'25','currency':'USD','landing_name':None,'destination_url':url,'warnings':[]}
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'results':[row]})}}]})
        with tempfile.TemporaryDirectory() as directory:
            prompt=Path(directory)/'prompt.md';prompt.write_text('Synthetic test only',encoding='utf-8')
            service=DestinationService(api_key='synthetic',model='synthetic',prompt_path=str(prompt),transport=httpx.MockTransport(handler))
            return await service.format_offer(advertiser='Fixture Ads',source_body='Synthetic offer\n'+SOURCE,
                cap=20,cap_mode='lifetime',url_parameters=TAIL,naming_preferences={'source':'FB','approach':'Slots'})

    async def test_different_source_and_catalog_names_have_explicit_removal_instruction(self):
        result=await self.format(RESULT)
        self.assertEqual(self.context['removable_placeholder_parameters'],[
            {'source_url_index':1,'parameter':'web_id','placeholder':'{{web_id}}'}])
        self.assertEqual(result.results[0].url,RESULT)
        self.assertEqual(result.results[0].naming, 'Fixture Ads | Fixture Product | FB | Slots | IN | 25$ | cap 20 FTD')

    async def test_unexpected_mapped_parameter_remains_rejected(self):
        with self.assertRaises(DestinationFormatterError) as error:
            await self.format(RESULT+'&web_id={{aio.visit.fields.buyer_utm}}')
        self.assertEqual(error.exception.code,'destination_query_changed')

    async def test_unchanged_double_placeholder_is_not_a_completed_url(self):
        with self.assertRaises(DestinationFormatterError) as error:
            await self.format(RESULT+'&web_id={{web_id}}')
        self.assertEqual(error.exception.code,'unresolved_placeholder')

    async def test_static_offer_parameter_cannot_be_lost_or_changed(self):
        for url in ('https://example.test/offer','https://example.test/offer?offer=999'):
            with self.subTest(url=url),self.assertRaises(DestinationFormatterError) as error:
                await self.format(url)
            self.assertEqual(error.exception.code,'destination_query_changed')


class DoublePlaceholderContractTests(unittest.TestCase):
    def test_complete_placeholders_removed_but_real_aio_macro_preserved(self):
        source='https://example.test/?offer=123&extra={{aio.visit.domain}}&buyer={{web_id}}'
        result='https://example.test/?offer=123&extra={{aio.visit.domain}}'
        self.assertEqual(validate_destination_url(source_url=source,result_url=result,advertiser_url_parameters=TAIL),result)
        rules=removable_placeholder_parameters((source,),advertiser_url_parameters=TAIL)
        self.assertEqual([row['parameter'] for row in rules],['buyer'])
        with self.assertRaises(DestinationContractError):
            validate_destination_url(source_url=source,result_url='https://example.test/?offer=123',advertiser_url_parameters=TAIL)

    def test_unknown_mapping_is_not_guessed_without_dynamic_tail(self):
        source='https://example.test/?buyer={{web_id}}'
        for tail in ('','fixed=123','_{{aio.visit.fields.fb_ad_name}}'):
            with self.subTest(tail=tail),self.assertRaises(DestinationContractError) as error:
                validate_destination_url(source_url=source,result_url='https://example.test/',advertiser_url_parameters=tail)
            self.assertEqual(error.exception.code,'missing_placeholder_mapping')

    def test_known_continuation_mapping_uses_valid_aio_macro_without_triple_braces(self):
        source='https://example.test/?buyer={{sub1}}'
        result='https://example.test/?buyer={{aio.visit.fields.buyer_utm}}'
        self.assertEqual(validate_destination_url(source_url=source,result_url=result,
            advertiser_url_parameters='_{{aio.visit.fields.fb_ad_name}}'),result)

    def test_static_composites_and_existing_static_values_cannot_be_removed(self):
        for value in ('campaign_{{web_id}}_suffix','fb','123'):
            source='https://example.test/?keep='+value
            self.assertEqual(removable_placeholder_parameters((source,),advertiser_url_parameters=TAIL),[])
            self.assertEqual(validate_destination_url(source_url=source,result_url=source,advertiser_url_parameters=TAIL),source)
            with self.assertRaises(DestinationContractError):
                validate_destination_url(source_url=source,result_url='https://example.test/',advertiser_url_parameters=TAIL)


if __name__=='__main__':unittest.main()
