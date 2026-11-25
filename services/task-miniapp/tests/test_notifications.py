from __future__ import annotations

import json
import unittest

import httpx

from dest_miniapp.domain import NotificationKind
from dest_miniapp.notifications import TelegramNotificationDelivery, render_notification


class NotificationTests(unittest.IsolatedAsyncioTestCase):
    def test_every_notification_kind_has_safe_copy(self):
        for kind in NotificationKind:
            text = render_notification(kind, {
                "ticket_id": 42,
                "ticket_number": 5,
                "public_reason": "public text",
                "internal_note": "must-not-leak",
            })
            self.assertIn("#5", text)
            self.assertNotIn("#42", text)
            self.assertNotIn("must-not-leak", text)
            self.assertLessEqual(len(text), 4096)

    async def test_delivery_calls_current_bot_api(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["url"] = str(request.url)
            captured["body"] = json.loads(request.content)
            return httpx.Response(200, json={"ok": True, "result": {}})

        delivery = TelegramNotificationDelivery(
            "test-token", transport=httpx.MockTransport(handler)
        )
        await delivery.send(
            profile_key="kalisto",
            telegram_user_id=123,
            notification_type="author_review_requested",
            payload={"ticket_id": 7},
        )
        self.assertEqual(captured["body"]["chat_id"], 123)
        self.assertEqual(captured["url"], "https://api.telegram.org/bottest-token/sendMessage")

    async def test_notification_links_to_authenticated_ticket_without_chat_callback(self):
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {}})

        delivery = TelegramNotificationDelivery(
            "test-token", transport=httpx.MockTransport(handler),
            miniapp_url="https://miniapp.example.test/?v=current",
        )
        await delivery.send(
            profile_key="mephisto", telegram_user_id=123,
            notification_type="author_review_requested",
            payload={"ticket_id": 77, "ticket_number": 5, "internal_note": "PRIVATE"},
        )
        button = captured["reply_markup"]["inline_keyboard"][0][0]
        self.assertIn("ticket_id=77", button["web_app"]["url"])
        self.assertIn("v=current", button["web_app"]["url"])
        self.assertNotIn("callback_data", button)
        self.assertNotIn("PRIVATE", captured["text"])
        self.assertIn("#5", captured["text"])


if __name__ == "__main__":
    unittest.main()
