import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from app.services.destination_service import DestinationFormatterError, DestinationService


ORIGINAL = "https://example.test/click?offer_id=1&partner_id=2&landing_id=3&utm_medium=affiliate&partner_click_id={partner_click_id}"


def row(**changes):
    return {"product": "Example", "source": None, "geo": "IN", "approach": None,
            "rate_value": "15", "currency": "$", "landing_name": None,
            "destination_url": "https://wrong.test/?changed=1", "warnings": ["unresolved_tracking_placeholder"], **changes}


class NewAdvertiserPassthroughTests(unittest.IsolatedAsyncioTestCase):
    async def format(self, rows=None, urls=None, **changes):
        self.requests = []
        def respond(request):
            self.requests.append(json.loads(request.content))
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
                "content": json.dumps({"results": rows if rows is not None else [row()]})}}]})
        with tempfile.TemporaryDirectory() as directory:
            prompt = Path(directory)/"prompt.md";prompt.write_text("Test prompt", encoding="utf-8")
            service = DestinationService(api_key="test", model="test", prompt_path=str(prompt), transport=httpx.MockTransport(respond))
            options = dict(advertiser="New Trader", source_body="Example IN CPA 15$\n"+"\n".join(urls or [ORIGINAL]),
                           cap=50, cap_mode="lifetime", url_parameters="", external_id_policy=(),
                           naming_preferences={"source": "FB", "approach": "Slots"}, preserve_source_urls=True)
            options.update(changes)
            return await service.format_offer(**options)

    async def test_original_link_and_naming_are_returned_without_tracking_validation(self):
        with patch("app.services.destination_service.validate_destination_url", side_effect=AssertionError("must not validate new advertiser tracking")):
            result = await self.format()
        self.assertEqual(result.results[0].url, ORIGINAL)
        self.assertEqual(result.results[0].naming, "New Trader | Example | FB | IN | Slots | 15$ | cap 50 FTD lifetime")
        self.assertEqual(result.results[0].warnings, ())
        context = json.loads(self.requests[0]["messages"][1]["content"].split("SERVER_CONFIG_JSON:\n", 1)[1])
        self.assertEqual(context["destination_url_policy"], "source_passthrough")

    async def test_all_source_urls_keep_order_static_values_duplicates_and_encoding(self):
        urls = [ORIGINAL, "https://example.test/?a=%2F&a=2&x=%7Bclickid%7D", ORIGINAL]
        result = await self.format(rows=[row(), row(), row()], urls=urls)
        self.assertEqual([item.url for item in result.results], urls)

    async def test_catalog_advertiser_with_empty_tail_still_requires_valid_tracking(self):
        with self.assertRaises(DestinationFormatterError) as caught:
            await self.format(rows=[row(destination_url="https://example.test/click?offer_id=1&partner_id=2&landing_id=3&utm_medium=affiliate", warnings=[])], preserve_source_urls=False)
        self.assertEqual(caught.exception.code, "missing_placeholder_mapping")

    async def test_configured_tracking_or_other_naming_modes_cannot_enter_passthrough(self):
        for changes in ({"url_parameters": "click={{aio.visit.uuid}}"}, {"naming_preferences": None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                await self.format(**changes)
            self.assertEqual(self.requests, [])

    async def test_missing_geo_and_missing_output_link_still_block_creation(self):
        with self.assertRaises(DestinationFormatterError) as caught:
            await self.format(rows=[row(geo=None)])
        self.assertEqual(caught.exception.fields, ("GEO",))
        with self.assertRaises(DestinationFormatterError) as caught:
            await self.format(rows=[row()], urls=[ORIGINAL, "https://example.test/second"])
        self.assertEqual(caught.exception.code, "destination_result_count_mismatch")


if __name__ == "__main__":
    unittest.main()
