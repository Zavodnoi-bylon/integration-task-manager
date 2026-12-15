import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from dest_miniapp.models import Actor
from dest_miniapp.source_url_parameters import prepare_source_urls
from dest_miniapp.use_cases import (CatalogAdvertiser,CreateTicketCommand,DestinationFormatResult,
    DestinationResult,NewAdvertiser,ResolvedAdvertiser,TicketWorkflow)


class SourceUrlParametersTests(unittest.TestCase):
    def test_literal_names_values_and_raw_static_parts_are_preserved(self):
        source='https://EXAMPLE.test/a%2Fb?offer=123&tag=a+b&sub1={{click}}&tag=%2F%26&web={custom_web}#part'
        prepared=prepare_source_urls('Offer\n'+source+'.')
        self.assertEqual(prepared.urls,('https://EXAMPLE.test/a%2Fb?offer=123&tag=a+b&tag=%2F%26#part',))
        self.assertEqual(prepared.body,'Offer\n'+prepared.urls[0]+'.')
        self.assertEqual(prepared.instructions,(
            {'source_url_index':1,'parameter':'sub1','value':'{{click}}'},
            {'source_url_index':1,'parameter':'web','value':'{custom_web}'}))

    def test_all_brace_forms_are_instructions_not_inferred_macros(self):
        values=('{{click}}','{web}','pre_{{anything}}_suffix','{{aio.visit.uuid}}','%7Bencoded%7D','{unfinished')
        for value in values:
            with self.subTest(value=value):
                prepared=prepare_source_urls('https://example.test/?id=7&x='+value)
                self.assertEqual(prepared.urls,('https://example.test/?id=7',))
                self.assertEqual(len(prepared.instructions),1)

    def test_multiple_urls_keep_their_indexes_and_duplicate_parameters(self):
        body='https://example.test/?x={{a}}&x={{b}}\nhttps://example.test/?static=1\nhttps://example.test/?z={c}'
        prepared=prepare_source_urls(body)
        self.assertEqual([x['source_url_index'] for x in prepared.instructions],[1,1,3])
        self.assertEqual([x['value'] for x in prepared.instructions],['{{a}}','{{b}}','{c}'])
        self.assertEqual(prepared.urls,('https://example.test/','https://example.test/?static=1','https://example.test/'))

    def test_non_url_text_and_normal_urls_are_unchanged(self):
        body='Comment {not_url}\nhttps://example.test/?sub1=fb&empty=&id=123'
        prepared=prepare_source_urls(body)
        self.assertEqual(prepared.body,body)
        self.assertEqual(prepared.instructions,())


class SourceInstructionUseCaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_original_and_comment_are_separate_from_generated_instructions(self):
        body='Offer\nhttps://example.test/?id=123&sub1={{click}}'
        async def format(request):
            self.request=request
            return DestinationFormatResult('Formatted',None,results=(DestinationResult('Naming',request.prepared_source_urls[0]),))
        formatter=SimpleNamespace(format=AsyncMock(side_effect=format))
        advertisers=SimpleNamespace(resolve=AsyncMock(return_value=ResolvedAdvertiser('Fixture','sub1={{aio.visit.uuid}}')))
        workflow=TicketWorkflow(None,advertisers=advertisers,destination_formatter=formatter,idempotency_reservations=None)
        for advertiser in (CatalogAdvertiser('catalog','key'),NewAdvertiser('new','Fixture')):
            result=await workflow._prepare_destination(CreateTicketCommand('mephisto',Actor(1,'Client','client'),uuid4(),
                'destination',body,advertiser,20,'lifetime',important_comment='Manual comment'))
            self.assertEqual(result.important_comment,'Manual comment')
            self.assertIn(body,result.source_public_message)
            self.assertEqual(result.url_parameter_instructions,({'source_url_index':1,'parameter':'sub1','value':'{{click}}'},))
            self.assertEqual(self.request.prepared_source_urls,('https://example.test/?id=123',))
            self.assertNotIn('{{click}}',self.request.source_body)


if __name__=='__main__':unittest.main()
