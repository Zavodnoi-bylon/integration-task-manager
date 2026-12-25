import json
import unittest
from unittest.mock import AsyncMock
from uuid import uuid4

from dest_miniapp.use_cases import ResolvedAdvertiser
from test_api import login, make_client


class OfferApiTests(unittest.TestCase):
    def setUp(self):
        self.catalog = AsyncMock()
        self.catalog.resolve.return_value = ResolvedAdvertiser("Agency")
        self.model = AsyncMock()
        self.services = (self.catalog, self.model, None)
        self.body = {
            "body": "HU 120 EUR",
            "links": [{"id": 1, "url": "https://example.test/?a=1&b={subid}"}],
            "advertiser": {"kind": "catalog", "key": "test"},
            "cap": "uncap",
            "cap_mode": "unlim",
            "preferences": {},
        }
        self.model.extract_offer.return_value = json.dumps(
            {"rows": [{"link": 1, "geo": "HU", "rate": "120", "currency": "EUR"}]}
        )

    def test_only_enabled_on_mephisto(self):
        for profile, services in (("kalisto", self.services), ("mephisto", None)):
            client, _ = make_client(profile_key=profile, offer_builder=services)
            login(client)
            self.assertNotIn("offer-builder", client.get("/").text)
            self.assertNotIn(
                "offer_builder", client.get("/api/me").json()["capabilities"]
            )
            self.assertEqual(
                client.post("/api/offers/preview", json=self.body).status_code, 404
            )
        self.model.extract_offer.assert_not_called()

    def test_preview_check_and_submit(self):
        client, _gateway = make_client(
            profile_key="mephisto", offer_builder=self.services
        )
        self.assertEqual(
            client.post("/api/offers/preview", json=self.body).status_code, 401
        )
        self.assertIn("offer-builder.js?v=", client.get("/").text)
        headers = {
            "X-CSRF-Token": login(client).json()["csrf_token"],
            "Idempotency-Key": str(uuid4()),
        }
        self.assertTrue(client.get("/api/me").json()["capabilities"]["offer_builder"])
        self.assertEqual(
            client.post("/api/offers/preview", json=self.body).status_code, 403
        )
        res = client.post("/api/offers/preview", json=self.body, headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        plan = res.json()["plan"]
        self.assertEqual(plan["rows"][0]["url"], "https://example.test/?a=1")
        self.assertEqual(len(res.json()["instructions"]), 1)
        plan["rows"][0]["rate"] = "150"
        res = client.post(
            "/api/offers/check",
            json={
                "plan": plan,
                "advertiser": self.body["advertiser"],
                "preferences": {},
            },
            headers=headers,
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("150€", res.json()["plan"]["rows"][0]["naming"])
        plan = res.json()["plan"]
        payload = {
            "type": "destination",
            "expected_version": 1,
            "body": self.body["body"],
            "advertiser": self.body["advertiser"],
            "mephisto_naming": {},
            "cap": "uncap",
            "cap_mode": "unlim",
            "offer_plan": plan,
        }
        res = client.post("/api/drafts/7/submit", json=payload, headers=headers)
        self.assertEqual(res.status_code, 201, res.text)
        self.model.extract_offer.assert_awaited_once()
