import json
import unittest
from pathlib import Path

import httpx

from app.services.destination_contract import (
    DestinationContractError, composite_placeholder_mappings, validate_destination_url,
)
from app.services.destination_service import DestinationService

BUYER = "{{aio.visit.fields.buyer_utm}}"
TAIL = "click_id={{aio.visit.uuid}}&sub_id3=" + BUYER


class CompositeTrackingTests(unittest.TestCase):
    def test_mappings_use_existing_validator_rules_and_preserve_parameter_names(self):
        sources = tuple("https://example.test/?tag=prefix_{SUB1}_" + label + "&click_id={visit_uuid}&r=" + label for label in ("reg", "wheel", "wheel2", "casino"))
        self.assertEqual(composite_placeholder_mappings(sources, advertiser_url_parameters=TAIL),
                         [{"parameter": "tag", "placeholder": "{SUB1}", "replacement": BUYER}])

    def test_unknown_whole_and_advertiser_owned_placeholders_have_no_inline_permission(self):
        for value, tail in [("{SUB1}", ""), ("prefix_{unknown}", ""), ("prefix_{SUB1}", "tag=owned")]:
            with self.subTest(value=value, tail=tail):
                self.assertEqual(composite_placeholder_mappings(("https://example.test/?tag=" + value,), advertiser_url_parameters=tail), [])

    def test_inline_mapping_does_not_allow_changed_static_parts_or_unknown_placeholders(self):
        source = "https://example.test/?tag=prefix_{SUB1}_suffix&pb=static&click_id={visit_uuid}&r=reg"
        valid = "https://example.test/?tag=prefix_" + BUYER + "_suffix&pb=static&r=reg"
        self.assertEqual(validate_destination_url(source_url=source, result_url=valid, advertiser_url_parameters=TAIL), valid)
        for invalid in (valid.replace("prefix_", "changed_"), valid.replace("pb=static", "pb=changed"), valid.replace(BUYER, "{unknown}"), valid + "&sub_id3=" + BUYER):
            with self.subTest(invalid=invalid), self.assertRaises(DestinationContractError):
                validate_destination_url(source_url=source, result_url=invalid, advertiser_url_parameters=TAIL)


class CompositeServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_four_landings_without_rate_get_trusted_inline_mapping_and_validate(self):
        labels = ("REG", "Wheel", "Wheel2", "Casino")
        urls = ["https://example.test/?tag=prefix_{SUB1}_" + label + "&pb=static&click_id={visit_uuid}&r=" + label for label in labels]
        body = "GEO: BR\n" + "\n".join(label + ": " + url for label, url in zip(labels, urls))
        rows = [{"product": "Brand", "source": None, "geo": "BR", "approach": None, "rate_value": None, "currency": None, "landing_name": label, "destination_url": url.replace("{SUB1}", BUYER).replace("&click_id={visit_uuid}", ""), "warnings": []} for label, url in zip(labels, urls)]
        def respond(request):
            sent = json.loads(request.content)
            context = json.loads(sent["messages"][1]["content"].split("SERVER_CONFIG_JSON:\n", 1)[1])
            self.assertEqual(context["composite_placeholder_mappings"], [{"parameter": "tag", "placeholder": "{SUB1}", "replacement": BUYER}])
            self.assertTrue(context["naming_preferences"]["no_rate"])
            self.assertEqual(sent["messages"][-1]["content"], body)
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"results": rows})}}]})
        service = DestinationService(api_key="synthetic", model="test", prompt_path=str(Path("content/destination/system_prompt.md").resolve()), transport=httpx.MockTransport(respond))
        result = await service.format_offer(advertiser="Advertiser", source_body=body, cap="uncap", cap_mode="unlim", url_parameters=TAIL, naming_preferences={"no_rate": True})
        self.assertEqual(len(result.results), 4)
        for label, item in zip(labels, result.results):
            self.assertEqual(item.naming, "Advertiser | Brand | FB | Slots | BR | uncap | " + label)
            self.assertNotIn("{SUB1}", item.url)
            self.assertIn("prefix_" + BUYER + "_" + label, item.url)
