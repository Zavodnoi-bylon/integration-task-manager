import json
import unittest
from pathlib import Path

import httpx

from app.services.destination_contract import DestinationContractError
from app.services.destination_service import DestinationFormatterError, DestinationService
from app.services.mephisto_naming import parse_mephisto_results


def extraction(**changes):
    row = {"product": None, "source": None, "geo": "BR", "approach": None,
           "rate_value": "16", "currency": "USD", "landing_name": None,
           "destination_url": "https://example.test/?id=1&campaign=2", "warnings": []}
    return {**row, **changes}


def parse(row, preferences=None, **kwargs):
    return parse_mephisto_results(json.dumps({"results": [row]}), advertiser="Trader",
                                  cap=30, cap_mode="lifetime", preferences=preferences or {}, **kwargs)


class MephistoNamingTests(unittest.TestCase):
    def test_new_advertiser_uses_original_url_despite_model_url_and_tracking_warning(self):
        original = "https://example.test/?id=1&partner_click_id={partner_click_id}"
        result = parse(extraction(destination_url="https://wrong.test/changed", warnings=["unresolved_tracking_placeholder"]), source_urls=(original,))[0]
        self.assertEqual(result.url, original)
        self.assertEqual(result.warnings, ())
        self.assertIn(" | FB | Slots | BR | ", result.naming)

    def test_source_passthrough_does_not_hide_missing_naming_fields_or_results(self):
        with self.assertRaises(DestinationContractError) as caught:
            parse(extraction(geo=None), source_urls=("https://example.test/",))
        self.assertEqual(caught.exception.fields, ("GEO",))
        with self.assertRaises(DestinationContractError) as caught:
            parse(extraction(), source_urls=("https://example.test/1", "https://example.test/2"))
        self.assertEqual(caught.exception.code, "destination_result_count_mismatch")

    def test_source_and_approach_stay_adjacent_for_every_landing(self):
        rows = [extraction(product="TigerX", rate_value="15", landing_name=label)
                for label in (None, "REG", "Wheel")]
        result = parse_mephisto_results(
            json.dumps({"results": rows}), advertiser="Reconnect", cap=100,
            cap_mode="lifetime", preferences={},
        )
        base = "Reconnect | TigerX | FB | Slots | BR | 15$ | cap 100 FTD"
        self.assertEqual([item.naming for item in result],
                         [base, base + " | REG", base + " | Wheel"])

    def test_cap_labels_for_each_mode_with_optional_landing(self):
        rows = [extraction(product="Winz", geo="DE", rate_value="200", landing_name=label)
                for label in (None, "REG")]
        cases = [
            (20, "lifetime", "cap 20 FTD"),
            (20, "daily", "cap 20 FTD daily"),
            (20, "monthly", "cap 20 FTD monthly"),
            ("uncap", "unlim", "unlim"),
        ]
        for cap, mode, label in cases:
            with self.subTest(mode=mode):
                results = parse_mephisto_results(
                    json.dumps({"results": rows}), advertiser="MoonWalkers",
                    cap=cap, cap_mode=mode, preferences={},
                )
                base = f"MoonWalkers | Winz | FB | Slots | DE | 200$ | {label}"
                self.assertEqual([result.naming for result in results], [base, base + " | REG"])

    def test_product_fallback_and_all_required_components(self):
        result = parse(extraction())[0]
        self.assertEqual(result.naming, "Trader | Trader | FB | Slots | BR | 16$ | cap 30 FTD")

    def test_explicit_product_and_extracted_exceptions_beat_defaults(self):
        result = parse(extraction(product="1win", source="ASO", approach="Crash"))[0]
        self.assertEqual(result.naming, "Trader | 1win | ASO | Crash | BR | 16$ | cap 30 FTD")

    def test_manual_choices_override_extraction(self):
        result = parse(extraction(product="1win", source="FB", approach="Slots"),
                       {"source": "ASO", "approach": "Custom approach", "source_override": True, "approach_override": True})[0]
        self.assertIn(" | ASO | Custom approach | BR | ", result.naming)

    def test_landing_is_optional_and_rate_does_not_lose_integer_zeroes(self):
        result = parse(extraction(rate_value="100.00", currency="EUR", landing_name="reg"))[0]
        self.assertTrue(result.naming.endswith(" | 100€ | cap 30 FTD | reg"))

    def test_unknown_product_falls_back_and_missing_real_data_is_reported(self):
        self.assertIn("Trader | Trader |", parse(extraction(product="Brand не указан"))[0].naming)
        with self.assertRaises(DestinationContractError) as caught:
            parse(extraction(geo=None, rate_value=None, currency=None))
        self.assertEqual(caught.exception.fields, ("GEO", "ставка", "валюта"))

    def test_optional_modes_are_independent_and_never_make_empty_components(self):
        cases = [
            ({"no_rate": True}, extraction(rate_value=None, currency=None), "Trader | Trader | FB | Slots | BR | cap 30 FTD"),
            ({"multigeo": True}, extraction(geo=None), "Trader | Trader | FB | Slots | MULTIGEO | 16$ | cap 30 FTD"),
            ({"no_rate": True, "multigeo": True}, extraction(geo=None, rate_value=None, currency=None), "Trader | Trader | FB | Slots | MULTIGEO | cap 30 FTD"),
        ]
        for preferences, row, expected in cases:
            with self.subTest(preferences=preferences):
                self.assertEqual(parse(row, preferences)[0].naming, expected)
                self.assertEqual(parse(extraction(), preferences)[0].naming, expected)
                for field in ("geo", "rate_value", "currency"):
                    if (field == "geo" and preferences.get("multigeo")) or (field != "geo" and preferences.get("no_rate")):
                        row.pop(field)
                self.assertEqual(parse(row, preferences)[0].naming, expected)

    def test_options_allow_only_the_selected_missing_fields(self):
        for preferences, fields in [({"no_rate": True}, ("GEO",)), ({"multigeo": True}, ("ставка", "валюта")), ({"no_rate": False, "multigeo": False}, ("GEO", "ставка", "валюта"))]:
            with self.subTest(preferences=preferences), self.assertRaises(DestinationContractError) as caught:
                parse(extraction(geo=None, rate_value=None, currency=None), preferences)
            self.assertEqual(caught.exception.fields, fields)
        with self.assertRaises(DestinationContractError):
            parse(extraction(extra="unexpected"), {"no_rate": True, "multigeo": True})

    def test_optional_modes_preserve_landing_labels_and_new_advertiser_url(self):
        url = "https://example.test/?click={clickid}"
        result = parse(extraction(landing_name="Wheel"), {"no_rate": True, "multigeo": True}, source_urls=(url,))[0]
        self.assertEqual(result.naming, "Trader | Trader | FB | Slots | MULTIGEO | cap 30 FTD | Wheel")
        self.assertEqual(result.url, url)

    def test_unlimited_cap_has_no_fake_numeric_value(self):
        result = parse_mephisto_results(json.dumps({"results": [extraction()]}), advertiser="Trader", cap="uncap", cap_mode="unlim", preferences={})[0]
        self.assertTrue(result.naming.endswith(" | unlim"))

    def test_missing_fields_are_collected_across_all_destinations(self):
        rows=[extraction(geo=None),extraction(rate_value=None,currency=None),extraction(geo=None)]
        with self.assertRaises(DestinationContractError) as caught:
            parse_mephisto_results(json.dumps({'results':rows}),advertiser='Trader',cap=30,cap_mode='daily',preferences={})
        self.assertEqual(caught.exception.fields,('GEO','ставка','валюта'))

    def test_unsafe_or_incomplete_components_never_become_a_naming(self):
        for row in [extraction(source="FB | ASO"), extraction(approach="Slots\nCrash"),
                    extraction(warnings=["ambiguous_advertiser_continuation"]),
                    extraction(rate_value=True), extraction(rate_value="NaN"), extraction(rate_value="0")]:
            with self.subTest(row=row), self.assertRaises(DestinationContractError):
                parse(row)


class MephistoServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_landing_link_is_named_without_calling_openrouter(self):
        def respond(request):raise AssertionError('no upstream request for missing link')
        service=DestinationService(api_key='synthetic',model='test',prompt_path=str(Path('content/destination/system_prompt.md').resolve()),transport=httpx.MockTransport(respond))
        with self.assertRaises(DestinationFormatterError) as caught:
            await service.format_offer(advertiser='Trader',source_body='GEO: BR; Rate: 16 USD',cap=30,cap_mode='daily',naming_preferences={})
        self.assertEqual(caught.exception.fields,('ссылка на лендинг',))

    async def test_upstream_rejections_and_temporary_failures_have_distinct_codes(self):
        for status,code in [(401,'openrouter_rejected'),(402,'openrouter_rejected'),(429,'openrouter_unavailable'),(503,'openrouter_unavailable')]:
            with self.subTest(status=status):
                service=DestinationService(api_key='synthetic',model='test',prompt_path=str(Path('content/destination/system_prompt.md').resolve()),transport=httpx.MockTransport(lambda request:httpx.Response(status)))
                with self.assertRaises(DestinationFormatterError) as caught:
                    await service.format_offer(advertiser='Trader',source_body='https://example.test/?id=1',cap=30,cap_mode='daily',naming_preferences={})
                self.assertEqual(caught.exception.code,code)

    async def test_structured_mode_keeps_tracking_validation(self):
        seen = []
        def respond(request):
            body = json.loads(request.content)
            context = json.loads(body["messages"][1]["content"].split("SERVER_CONFIG_JSON:\n", 1)[1])
            seen.append(context)
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"results": [extraction(destination_url="https://example.test/?id=1")]})}}]})
        service = DestinationService(api_key="synthetic", model="test", prompt_path=str(Path("content/destination/system_prompt.md").resolve()), transport=httpx.MockTransport(respond))
        with self.assertRaises(DestinationFormatterError) as caught:
            await service.format_offer(advertiser="Trader", source_body="https://example.test/?id=1&campaign=2", cap=30, cap_mode="lifetime", naming_preferences={"source": "FB", "approach": "Slots", "no_rate": True, "multigeo": True})
        self.assertEqual(caught.exception.code, "destination_query_changed")
        self.assertEqual(seen[0]["response_mode"], "mephisto_components_and_destination")
        self.assertTrue(seen[0]["naming_preferences"]["no_rate"])
        self.assertTrue(seen[0]["naming_preferences"]["multigeo"])

    async def test_missing_fields_survive_service_error_translation(self):
        def respond(request):
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"results": [extraction(geo=None)]})}}]})
        service = DestinationService(api_key="synthetic", model="test", prompt_path=str(Path("content/destination/system_prompt.md").resolve()), transport=httpx.MockTransport(respond))
        with self.assertRaises(DestinationFormatterError) as caught:
            await service.format_offer(advertiser="Trader", source_body="https://example.test/?id=1&campaign=2", cap=30, cap_mode="lifetime", naming_preferences={})
        self.assertEqual(caught.exception.fields, ("GEO",))
