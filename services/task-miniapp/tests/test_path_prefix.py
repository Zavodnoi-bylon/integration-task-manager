from __future__ import annotations

import re
import unittest

from dest_miniapp.api import create_app
from dest_miniapp.sessions import MemorySessionStore
from dest_miniapp.settings import ConfigurationError, Settings
from fastapi.testclient import TestClient
from starlette.responses import Response
from test_api import FakeGateway, StubMutations
from test_auth import signed_init_data


class PrefixProxy:
    """Model nginx proxy_pass with a trailing slash: strip only the fixed prefix."""

    def __init__(self, apps):
        self.apps = apps

    async def __call__(self, scope, receive, send):
        for prefix, app in self.apps.items():
            if scope["path"].startswith(prefix + "/"):
                forwarded = {
                    **scope,
                    "path": scope["path"][len(prefix) :],
                    "root_path": "",
                }
                forwarded["raw_path"] = forwarded["path"].encode()
                return await app(forwarded, receive, send)
        return await Response(status_code=404)(scope, receive, send)


class PathPrefixTests(unittest.TestCase):
    def setup_clients(self):
        apps = {}
        tokens = {}
        for profile in ("kalisto", "mephisto"):
            token = "123456:" + profile + "-test-token"
            tokens[profile] = token
            gateway = FakeGateway(role="client")
            mutations = StubMutations()
            mutations.gateway = gateway
            store = MemorySessionStore()
            gateway.session_store = store
            apps["/" + profile] = create_app(
                settings=Settings(
                    bot_token=token,
                    profile_key=profile,
                    profile_name=profile,
                    allowed_origin="https://shared.example",
                    session_cookie_name="same_cookie_name",
                    miniapp_path_prefix="/" + profile,
                ),
                gateway=gateway,
                mutations=mutations,
                sessions=store,
            )
        return TestClient(PrefixProxy(apps), base_url="https://shared.example"), tokens

    def test_both_html_pages_load_only_their_own_versioned_assets(self):
        client, _ = self.setup_clients()
        for profile in ("kalisto", "mephisto"):
            response = client.get("/" + profile + "/?ticket_id=123")
            self.assertEqual(response.status_code, 200)
            self.assertIn(f'data-miniapp-base-path="/{profile}"', response.text)
            assets = re.findall(
                r'(?:src|href)="(/[^\"]+/assets/[^\"]+)"', response.text
            )
            self.assertEqual(len(assets), 4)
            self.assertTrue(any("creation-diagnostics.js?v=" in asset for asset in assets))
            for asset in assets:
                self.assertTrue(asset.startswith("/" + profile + "/assets/"))
                self.assertRegex(asset, r"\?v=[a-f0-9]{12}$")
                self.assertEqual(client.get(asset).status_code, 200)
        self.assertEqual(client.get("/api/me").status_code, 404)

    def test_same_host_sessions_are_isolated_by_cookie_path_and_logout(self):
        client, tokens = self.setup_clients()
        sessions = {}
        for profile, token in tokens.items():
            response = client.post(
                "/" + profile + "/api/session",
                json={"init_data": signed_init_data(token=token)},
                headers={"Origin": "https://shared.example"},
            )
            self.assertEqual(response.status_code, 201)
            self.assertIn("Path=/" + profile, response.headers["set-cookie"])
            sessions[profile] = response.json()
        for profile in tokens:
            me = client.get("/" + profile + "/api/me")
            self.assertEqual(me.status_code, 200)
            self.assertEqual(me.json()["profile"]["key"], profile)
        response = client.delete(
            "/kalisto/api/session",
            headers={
                "Origin": "https://shared.example",
                "X-CSRF-Token": sessions["kalisto"]["csrf_token"],
            },
        )
        self.assertEqual(response.status_code, 204)
        self.assertIn("Path=/kalisto", response.headers["set-cookie"])
        self.assertEqual(client.get("/kalisto/api/me").status_code, 401)
        self.assertEqual(client.get("/mephisto/api/me").status_code, 200)

    def test_other_bot_signature_and_foreign_origin_stay_forbidden(self):
        client, tokens = self.setup_clients()
        wrong = client.post(
            "/mephisto/api/session",
            json={"init_data": signed_init_data(token=tokens["kalisto"])},
            headers={"Origin": "https://shared.example"},
        )
        self.assertEqual(wrong.status_code, 401)
        foreign = client.post(
            "/kalisto/api/session",
            json={"init_data": signed_init_data(token=tokens["kalisto"])},
            headers={"Origin": "https://foreign.example"},
        )
        self.assertEqual(foreign.status_code, 403)

    def test_invalid_prefixes_fail_before_application_start(self):
        for prefix in (
            "/",
            "//host",
            "/..",
            "/x/../y",
            "/x/",
            "/x?y",
            "/x#y",
            "/x%2fy",
            '/x"bad',
        ):
            with self.subTest(prefix=prefix), self.assertRaises(ConfigurationError):
                Settings(
                    bot_token="test",
                    profile_key="kalisto",
                    profile_name="Test",
                    allowed_origin="https://shared.example",
                    session_cookie_name="test",
                    miniapp_path_prefix=prefix,
                )
