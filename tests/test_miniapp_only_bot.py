import os
import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from aiogram import Bot
from aiogram.types import CallbackQuery, Chat, Message, MessageOriginUser, Update, User

from app import sql
from app.bootstrap import build_dispatcher
from app.domain import STATUS_OPEN
from app.miniapp_navigation import miniapp_keyboard
from app.repositories.module_adapter import ModuleTicketRepository
from app.services.ticket_service import AccessDeniedError, TicketService
from app.settings import Settings


NOW = datetime.now(UTC)


class MiniAppOnlyBotTests(unittest.IsolatedAsyncioTestCase):
    async def test_closed_enrollment_denial_is_safe_in_start_and_forward(self):
        service, dispatcher = self.runtime("mephisto")
        with patch.object(self.repository, "register_user", side_effect=PermissionError("closed")):
            for index, message in enumerate((self.message('/start', user_id=999),
                self.message('Offer', user_id=999, forward_origin=MessageOriginUser(
                    type='user',date=NOW,sender_user=User(id=9999,is_bot=False,first_name='Source')))),1):
                await dispatcher.feed_update(self.bot,Update(update_id=index,message=message))
        self.assertIsNone(service.get_user(999))
        self.assertFalse(service.finalize_due_forward_batches(NOW + timedelta(minutes=1)))

    async def test_buyer_forward_and_comment_do_not_create_offer_drafts(self):
        service, dispatcher = self.runtime("mephisto")
        original = self.repository.get_user
        def buyer(profile, uid):
            user = original(profile, uid)
            return replace(user, access_kind='buyer') if user and uid == 100 else user
        with patch.object(self.repository, "get_user", side_effect=buyer):
            await dispatcher.feed_update(self.bot,Update(update_id=1,message=self.message('Comment')))
            await dispatcher.feed_update(self.bot,Update(update_id=2,message=self.message('Offer',forward_origin=MessageOriginUser(
                type='user',date=NOW,sender_user=User(id=999,is_bot=False,first_name='Source')))))
        self.assertFalse(service.finalize_due_forward_batches(NOW + timedelta(minutes=1)))

    async def asyncSetUp(self):
        handle, self.path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)
        self.original_path = sql.DB_PATH
        sql.DB_PATH = self.path
        sql.create_tables()
        self.repository = ModuleTicketRepository(sql)
        self.bot = Bot(token="123456:TEST_TOKEN")
        self.bot.session.make_request = AsyncMock(return_value=True)
        self.dispatchers = []

    async def asyncTearDown(self):
        for dispatcher in self.dispatchers:
            await dispatcher.storage.close()
        await self.bot.session.close()
        sql.DB_PATH = self.original_path
        os.remove(self.path)

    def runtime(self, profile):
        settings = Settings(
            bot_token="123456:TEST_TOKEN", admin_users=frozenset({200}),
            technician_users=frozenset({200}), admin_message=200, bot_key=profile,
            miniapp_url=f"https://{profile}.example.test/?v=original",
        )
        service = TicketService(settings, self.repository)
        service.register_user(100, "Client", NOW)
        service.register_user(200, "Tech", NOW)
        dispatcher = build_dispatcher(self.bot, settings, self.repository)
        self.dispatchers.append(dispatcher)
        return service, dispatcher

    def message(self, text, user_id=100, **extra):
        return Message(
            message_id=10, date=NOW, chat=Chat(id=user_id, type="private"),
            from_user=User(id=user_id, is_bot=False, first_name="User"),
            text=text, **extra,
        )

    async def test_old_callbacks_cannot_mutate_tickets_or_expose_notes(self):
        for profile in ("kalisto", "mephisto"):
            service, dispatcher = self.runtime(profile)
            ticket = service.create_ticket(100, "General task", NOW)
            service.add_comment(ticket.ticket_id, 200, "PRIVATE_MARKER", NOW)
            before = service.get_events(ticket.ticket_id)
            for index, callback in enumerate((
                f"complete_{ticket.ticket_id}", f"reopen_{ticket.ticket_id}",
                f"add_comment_{ticket.ticket_id}", f"public_message_{ticket.ticket_id}",
                "new_ticket", "ticket_type_destination", "postbacks", "postback_test",
                "admin_panel", f"ticket_{ticket.ticket_id}",
            ), 1):
                with self.subTest(profile=profile, callback=callback):
                    query = CallbackQuery(
                        id=str(index), chat_instance="test", data=callback,
                        from_user=User(id=200, is_bot=False, first_name="Tech"),
                        message=self.message("old notification", user_id=200),
                    )
                    await dispatcher.feed_update(self.bot, Update(update_id=index, callback_query=query))
                    self.assertEqual(service.get_ticket(ticket.ticket_id).status, STATUS_OPEN)
                    self.assertEqual(service.get_events(ticket.ticket_id), before)
            for call in self.bot.session.make_request.await_args_list:
                request = call.args[1]
                self.assertNotIn("PRIVATE_MARKER", getattr(request, "text", "") or "")

    async def test_start_only_opens_miniapp(self):
        for profile in ("kalisto", "mephisto"):
            _, dispatcher = self.runtime(profile)
            await dispatcher.feed_update(self.bot, Update(update_id=1, message=self.message("/start")))
            request = self.bot.session.make_request.await_args.args[1]
            button = request.reply_markup.inline_keyboard[0][0]
            self.assertIsNone(button.callback_data)
            self.assertIn(f"https://{profile}.example.test", button.web_app.url)

    async def test_forward_and_preceding_comment_still_make_a_draft(self):
        for profile in ("kalisto", "mephisto"):
            service, dispatcher = self.runtime(profile)
            await dispatcher.feed_update(self.bot, Update(
                update_id=1, message=self.message("В чат не выдавать"),
            ))
            forward = self.message("Synthetic offer", forward_origin=MessageOriginUser(
                type="user", date=NOW, sender_user=User(id=999, is_bot=False, first_name="Advertiser"),
            ))
            await dispatcher.feed_update(self.bot, Update(update_id=2, message=forward))
            drafts = service.finalize_due_forward_batches(datetime.now(UTC) + timedelta(minutes=1))
            self.assertEqual(len(drafts), 1)
            self.assertIn("Synthetic offer", drafts[0].source_body)
            self.assertEqual(drafts[0].client_comment, "В чат не выдавать")

    async def test_revoked_start_and_forward_cannot_restore_or_create_drafts(self):
        for profile in ("kalisto", "mephisto"):
            service, dispatcher = self.runtime(profile)
            sql.execute_query("UPDATE users SET active=0 WHERE tg_id=? AND bot_key=?", (100, profile))
            with self.assertRaises(AccessDeniedError):
                service.register_user(100, "Client again", NOW)
            service.repository.sync_configured_roles(profile, frozenset({100, 200}), frozenset())
            self.assertFalse(service.get_user(100).active)
            for text, extra in (("/start", {}), ("comment", {}), ("offer", {
                "forward_origin": MessageOriginUser(
                    type="user", date=NOW, sender_user=User(id=999, is_bot=False, first_name="Advertiser"),
                ),
            })):
                await dispatcher.feed_update(self.bot, Update(
                    update_id=10, message=self.message(text, **extra),
                ))
                request = self.bot.session.make_request.await_args.args[1]
                self.assertIn("Доступ", request.text)
            self.assertFalse(service.get_user(100).active)
            self.assertEqual(service.finalize_due_forward_batches(datetime.now(UTC) + timedelta(minutes=1)), ())

    async def test_existing_per_user_menu_url_is_used_without_new_configuration(self):
        settings = Settings(bot_token="123456:TEST_TOKEN", admin_users=frozenset({200}), admin_message=200, bot_key="mephisto")
        from aiogram.types import MenuButtonWebApp, WebAppInfo
        bot = AsyncMock()
        bot.get_chat_menu_button.return_value = MenuButtonWebApp(
            type="web_app", text="Open", web_app=WebAppInfo(url="https://mephisto.example.test/?v=current"),
        )
        keyboard = await miniapp_keyboard(bot, settings, 100, ticket_id=7)
        target = keyboard.inline_keyboard[0][0].web_app.url
        self.assertIn("v=current", target)
        self.assertIn("ticket_id=7", target)


if __name__ == "__main__":
    unittest.main()
