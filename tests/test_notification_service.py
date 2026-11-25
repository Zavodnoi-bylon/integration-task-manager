import unittest
from unittest.mock import AsyncMock

from app.domain import STATUS_OPEN, TICKET_TYPE_DESTINATION, TicketRecord
from app.services.notification_service import NotificationService
from app.settings import Settings


class NotificationServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_internal_note_is_included_only_in_technician_alert(self):
        bot = AsyncMock()
        service = NotificationService(
            bot,
            Settings(
                bot_token="123456:TEST_TOKEN",
                admin_users=frozenset({200}),
                technician_users=frozenset({200}),
                admin_message=200,
                bot_key="kalisto",
                miniapp_url="https://miniapp.example.test/?v=test",
            ),
        )
        ticket = TicketRecord(
            ticket_id=7,
            owner_id=100,
            body="Destination | New Brand | cap 20",
            created_at="2026-10-31 10:00:00",
            status=STATUS_OPEN,
            latest_comment="Системная пометка: Новый рекл",
            assigned_to=200,
            updated_at="2026-10-31 10:00:00",
            closed_at=None,
            bot_key="kalisto",
            ticket_type=TICKET_TYPE_DESTINATION,
            ticket_number=2,
        )

        await service.new_ticket(ticket, "@client")

        sent_text = bot.send_message.await_args.args[1]
        self.assertIn("Новый рекл", sent_text)
        self.assertIn("Внутренняя пометка", sent_text)
        self.assertNotIn("Telegram ID", sent_text)
        self.assertNotIn("<code>100</code>", sent_text)
        self.assertIn("#2", sent_text)
        self.assertNotIn("#7", sent_text)
        self.assertIn("ticket_id=7", str(bot.send_message.await_args.kwargs["reply_markup"]))
        self.assertNotIn("callback_data=", bot.send_message.await_args.kwargs["reply_markup"].model_dump_json(exclude_none=True))

    async def test_completed_never_sends_internal_note_to_any_recipient(self):
        for profile in ("kalisto", "mephisto"):
            with self.subTest(profile=profile):
                bot = AsyncMock()
                service = NotificationService(bot, Settings(
                    bot_token="123456:TEST_TOKEN", admin_users=frozenset({200}),
                    technician_users=frozenset({200}), admin_message=200, bot_key=profile,
                    miniapp_url="https://miniapp.example.test/",
                ))
                ticket = TicketRecord(
                    ticket_id=7, owner_id=100, body="test", created_at="2026-11-25 10:00:00",
                    status=STATUS_OPEN, latest_comment="PRIVATE_MARKER", assigned_to=200,
                    updated_at="2026-11-25 10:00:00", closed_at=None, bot_key=profile,
                )
                await service.completed(ticket, 200, "PRIVATE_MARKER")
                self.assertEqual(bot.send_message.await_count, 2)
                for call in bot.send_message.await_args_list:
                    self.assertNotIn("PRIVATE_MARKER", call.args[1])
                    self.assertNotIn("callback_data", call.kwargs["reply_markup"].model_dump_json(exclude_none=True))


if __name__ == "__main__":
    unittest.main()
