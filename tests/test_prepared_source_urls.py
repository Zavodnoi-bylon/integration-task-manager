import json
import tempfile
import unittest
from pathlib import Path

import httpx
from app.services.destination_service import DestinationService


class BackendPreparedUrlsTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_cannot_reintroduce_parameters_change_url_or_drop_static_values(self):
        clean=('https://example.test/offer?offer=123&campaign=static%2Fvalue',)
        def handler(request):
            row={'product':'Product','source':'FB','geo':'IN','approach':'Slots','rate_value':'25','currency':'USD',
                 'landing_name':None,'destination_url':'https://wrong.test/?sub1={{click}}','warnings':['unresolved_tracking_placeholder']}
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'results':[row]})}}]})
        with tempfile.TemporaryDirectory() as directory:
            prompt=Path(directory)/'prompt.md';prompt.write_text('Synthetic')
            service=DestinationService(api_key='synthetic',model='synthetic',prompt_path=str(prompt),transport=httpx.MockTransport(handler))
            result=await service.format_offer(advertiser='Fixture',source_body='Offer\n'+clean[0],cap=20,cap_mode='lifetime',
                naming_preferences={},url_parameters='?campaign={{aio.visit.fields.fb_ad_name}}',prepared_source_urls=clean)
            self.assertEqual(result.results[0].url,clean[0])
            self.assertEqual(result.results[0].warnings,())
            self.assertEqual(result.results[0].naming, 'Fixture | Product | FB | Slots | IN | 25$ | cap 20 FTD')
            with self.assertRaises(ValueError):
                await service.format_offer(advertiser='Fixture',source_body=clean[0],cap=20,naming_preferences={},prepared_source_urls=('https://different.test/',))


if __name__=='__main__':unittest.main()
