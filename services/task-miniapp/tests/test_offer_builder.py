import json
import unittest
from unittest.mock import AsyncMock

from dest_miniapp.offer_builder import OfferInput, OfferIssue, preview_offer
from dest_miniapp.use_cases import ResolvedAdvertiser


def row(link=1, geo="HU", rate=120, **kw):
    return dict(link=link, product="Sample", geo=geo, rate=rate, currency="EUR", **kw)


class OfferTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.catalog = AsyncMock()
        self.catalog.resolve.return_value = ResolvedAdvertiser(
            "Agency", suffix="?sid={{aio.visit.uuid}}"
        )
        self.model = AsyncMock()
        self.url = (
            "https://example.test/path?id=13&sid=static&click={YOURCLICKID}&ref=fb"
        )
        self.data = {
            "body": "HU 120 EUR\n" + self.url,
            "comment": "",
            "advertiser": {"kind": "catalog", "key": "a"},
            "links": [{"id": 1, "url": self.url}],
            "preferences": {},
            "cap": "uncap",
            "cap_mode": "unlim",
        }

    async def preview(self, rows, question=""):
        self.model.extract_offer.return_value = json.dumps(
            {"rows": rows, "question": question}
        )
        return await preview_offer(OfferInput(**self.data), self.catalog, self.model)

    async def test_link_references_are_never_landing_names(self):
        for marker in (
            "ленд №1",
            "[ленд №1]",
            "Ленд 1",
            "Landing #1",
            "№1",
            "1",
            "Link 1",
            "Лендинг 1",
            "выдуманная метка",
        ):
            with self.subTest(marker=marker):
                plan = (await self.preview([row(label=marker)]))["plan"]
                self.assertEqual(plan.rows[0].label, "")
                self.assertTrue(plan.rows[0].naming.endswith(" | unlim"))
                self.assertEqual(plan.rows[0].link, 1)

    async def test_real_labels_and_numbered_links_survive_together(self):
        self.data.update(
            body="HU 120 EUR\nREG " + self.url + "\nWheel2 https://example.test/b",
            comment="Ленд №1 — REG, ленд №3 — Wheel2",
        )
        self.data["links"].append({"id": 3, "url": "https://example.test/b"})
        plan = (
            await self.preview(
                [row(label="REG [ленд №1]"), row(3, label="Ленд №3 — Wheel2")]
            )
        )["plan"]
        self.assertEqual(
            [(r.link, r.label) for r in plan.rows], [(1, "REG"), (3, "Wheel2")]
        )
        self.assertTrue(plan.rows[1].naming.endswith(" | unlim | Wheel2"))

    async def test_check_and_submit_strip_stale_number_but_keep_user_label(self):
        from dest_miniapp.offer_builder import validate_plan

        result = await self.preview([row()])
        plan = result["plan"]
        advertiser = self.catalog.resolve.return_value
        r = plan.rows[0]
        original = r.naming
        r.label = "[ленд №1]"
        r.manual_name = original + " | ленд №1"
        validate_plan(plan, advertiser, False, preview=True)
        self.assertEqual(r.naming, original)
        self.assertEqual(r.label, "")
        r.manual_name = ""
        r.label = "Wheel2"
        validate_plan(plan, advertiser, False, preview=True)
        validate_plan(plan, advertiser, False)
        self.assertEqual(r.naming, original + " | Wheel2")

    async def test_explicit_brand_survives_model_omission_or_advertiser_copy(self):
        self.data["body"] = "Brand: Betarino\nHU 120 EUR"
        for product in ("", "Agency"):
            result = await self.preview(
                [{**row(), "product": product, "label": "ленд №1"}]
            )
            self.assertEqual(
                result["plan"].rows[0].naming,
                "Agency | Betarino | FB | Slots | HU | 120€ | unlim",
            )

    async def test_no_implicit_brand_override_in_other_offers(self):
        for body, comment, product in (
            ("HU 120 EUR", "", ""),
            ("Brand: First\nBrand: Second\nHU 120 EUR", "", ""),
            ("Brand: First\nHU 120 EUR", "Оставь название рекламодателя", "Agency"),
            ("Brand: First\nHU 120 EUR", "", "Named product"),
        ):
            self.data.update(body=body, comment=comment)
            result = await self.preview([{**row(), "product": product}])
            self.assertEqual(result["plan"].rows[0].product, product or "Agency")

    async def test_one_link_ten_geos_header_currency(self):
        pairs = {
            "HU": 120,
            "CZ": 130,
            "SK": 140,
            "SI": 140,
            "IE": 160,
            "LU": 160,
            "ES": 180,
            "IT": 180,
            "BE": 200,
            "CH": 250,
        }
        self.data["body"] = (
            "ставка EUR\n@"
            + "\n".join(f"{g} — {r}.0" for g, r in pairs.items())
            + "\n"
            + self.url
        )
        rows = [row(geo=g, rate=r, label="ленд №1") for g, r in pairs.items()]
        result = await self.preview(rows)
        self.assertEqual(len(result["plan"].rows), 10)
        for item, (g, r) in zip(result["plan"].rows, pairs.items(), strict=True):
            self.assertEqual(
                item.naming, f"Agency | Sample | FB | Slots | {g} | {r}€ | unlim"
            )
            self.assertEqual(item.url, "https://example.test/path?id=13&ref=fb")
        self.assertEqual(len(result["instructions"]), 1)
        self.assertNotIn("example.test", str(self.model.extract_offer.call_args))
        with self.assertRaises(OfferIssue):
            await self.preview(rows[:-1])
        with self.assertRaises(OfferIssue):
            await self.preview([row(rate=130), *rows[1:]])

    async def test_two_links_three_rates_five_countries(self):
        self.data["links"].append({"id": 3, "url": "https://example.test/b"})
        self.data.update(
            body="HU PL CZ SK DE 120 EUR, 130 EUR, 140 EUR",
            comment="№1 HU PL по 120 EUR, №3 CZ SK по 130 EUR и DE по 140 EUR",
        )
        rows = [
            row(),
            row(1, "PL"),
            row(3, "CZ", 130),
            row(3, "SK", 130),
            row(3, "DE", 140),
        ]
        result = await self.preview(rows)
        self.assertEqual([r.link for r in result["plan"].rows], [1, 1, 3, 3, 3])
        with self.assertRaises(OfferIssue):
            await self.preview([row(2)])
        self.data["comment"] = "Ленд №2"
        with self.assertRaises(OfferIssue):
            await self.preview(rows)

    async def test_five_links_individual_and_shared_caps(self):
        self.data.update(
            links=[{"id": i, "url": f"https://example.test/{i}"} for i in range(1, 6)],
            body="HU 120 EUR, cap 10 20 30 40 50",
            cap=None,
            cap_mode="lifetime",
        )
        rows = [row(i, cap=10 * i, mode="daily") for i in range(1, 6)]
        result = await self.preview(rows)
        self.assertEqual(
            [r.cap for r in result["plan"].rows], ["10", "20", "30", "40", "50"]
        )
        self.data.update(scope="shared", cap=100, cap_mode="monthly")
        result = await self.preview(rows)
        self.assertEqual(
            {(r.cap, r.mode, r.group) for r in result["plan"].rows},
            {("100", "monthly", "Общий")},
        )

    async def test_exceptions_and_override(self):
        self.data["preferences"] = {
            "no_rate": True,
            "multigeo": True,
            "source": "ASO",
            "source_override": True,
        }
        result = await self.preview([row(source="FB", approach="Crash")])
        self.assertEqual(
            result["plan"].rows[0].naming,
            "Agency | Sample | ASO | Crash | MULTIGEO | unlim",
        )

    async def test_problematic_extractions(self):
        for rows in (
            [],
            [row(geo="DE")],
            [row(rate=419)],
            [row(2)],
            [row(), row()],
            [row(destination_url="https://another.test")],
        ):
            with self.assertRaises(OfferIssue):
                await self.preview(rows)
        with self.assertRaisesRegex(OfferIssue, "Какие"):
            await self.preview([], "Какие GEO у ленда №1?")

    async def test_matrix_refuses_lossy_multigeo_and_unknown_codes(self):
        self.data.update(
            body="HU — 120 EUR\nCZ — 150 EUR", preferences={"multigeo": True}
        )
        with self.assertRaisesRegex(OfferIssue, "разные ставки"):
            await self.preview([row()])
        self.data.update(body="FB 120 EUR", preferences={})
        with self.assertRaises(OfferIssue):
            await self.preview([row(geo="FB")])

    async def test_unrequested_cartesian_product_requires_confirmation(self):
        self.data["links"].append({"id": 2, "url": "https://example.test/2"})
        self.data.update(body="HU CZ 120 EUR")
        rows = [row(link, geo) for link in (1, 2) for geo in ("HU", "CZ")]
        with self.assertRaisesRegex(OfferIssue, "распределение"):
            await self.preview(rows)
        self.data.update(comment="Оба ленда для каждой страны")
        self.assertEqual(len((await self.preview(rows))["plan"].rows), 4)

    async def test_invalid_url_rejected_before_call(self):
        for url in (
            "javascript:alert(1)",
            "https://name:pass@example.test/",
            "https://example.test/ bad",
        ):
            self.data["links"] = [{"id": 1, "url": url}]
            with self.assertRaises(OfferIssue):
                await self.preview([row()])
        self.model.extract_offer.assert_not_called()
