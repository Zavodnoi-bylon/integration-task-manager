from __future__ import annotations

import json
import unittest

import httpx

from dest_miniapp.domain import NotificationKind
from dest_miniapp.notifications import TelegramDeliveryError, TelegramNotificationDelivery, render_notification


class NotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_telegram_errors_are_classified_without_secret_or_description(self):
        for status, code, permanent in (
            (400, "telegram_bad_request", True), (401, "telegram_unauthorized", True),
            (403, "telegram_forbidden", True), (429, "telegram_rate_limited", False),
            (503, "telegram_http_503", False),
        ):
            with self.subTest(status=status):
                def handler(request):
                    return httpx.Response(status, json={
                        "ok": False, "description": "PRIVATE synthetic-token",
                        "parameters": {"retry_after": 123},
                    })
                delivery = TelegramNotificationDelivery("synthetic-token", transport=httpx.MockTransport(handler))
                with self.assertRaises(TelegramDeliveryError) as caught:
                    await delivery.send(profile_key="mephisto", telegram_user_id=123,
                                        notification_type="staff_ticket_opened", payload={"ticket_id": 1})
                error = caught.exception
                self.assertEqual(error.error_code, code)
                self.assertEqual(error.permanent, permanent)
                self.assertEqual(error.retry_after, 123 if status == 429 else None)
                self.assertNotIn("PRIVATE", str(error))
                self.assertNotIn("synthetic-token", str(error))
                self.assertIsNone(error.__cause__)

    async def test_transport_error_does_not_retain_credential_bearing_exception(self):
        def handler(request):
            raise httpx.ConnectError("PRIVATE synthetic-token", request=request)
        delivery = TelegramNotificationDelivery("synthetic-token", transport=httpx.MockTransport(handler))
        with self.assertRaises(TelegramDeliveryError) as caught:
            await delivery.send(profile_key="mephisto", telegram_user_id=123,
                                notification_type="staff_ticket_opened", payload={"ticket_id": 1})
        self.assertEqual(caught.exception.error_code, "telegram_transport_error")
        self.assertNotIn("synthetic-token", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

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
