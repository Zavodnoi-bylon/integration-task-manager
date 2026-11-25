from __future__ import annotations

from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.types import Message

from app.miniapp_navigation import ACCESS_DENIED_TEXT
from app.services.ticket_service import AccessDeniedError, TicketService

from .helpers import telegram_display_name




def forwarded_origin_metadata(origin) -> tuple[str | None, str | None, datetime | None]:
    if origin is None:
        return None, None, None
    origin_type = str(getattr(origin, "type", None) or type(origin).__name__)
    date = getattr(origin, "date", None)
    sender_user = getattr(origin, "sender_user", None)
    chat = getattr(origin, "chat", None)
    if sender_user is not None:
        name = telegram_display_name(sender_user)
    elif getattr(origin, "sender_user_name", None):
        name = str(origin.sender_user_name)
    elif chat is not None:
        name = str(getattr(chat, "title", None) or getattr(chat, "username", None) or "")
    else:
        name = str(getattr(origin, "author_signature", None) or "")
    return origin_type, name or None, date


async def create_draft_from_forward(
    message: Message,
    ticket_service: TicketService,
) -> None:
    if message.from_user is None:
        return
    source_body = (message.text or message.caption or "").strip()
    if not source_body:
        await message.answer(
            "Пока черновик можно создать только из пересланного текста или подписи к файлу."
        )
        return
    try:
        user = ticket_service.register_user(
            tg_id=message.from_user.id,
            display_name=telegram_display_name(message.from_user),
            registered_at=message.date,
        )
    except AccessDeniedError:
        await message.answer(ACCESS_DENIED_TEXT)
        return
    if ticket_service.settings.bot_key == "mephisto" and user.access_kind == "buyer":
        await message.answer("Создайте обычную задачу в Mini App через меню бота.")
        return
    origin_type, origin_name, origin_date = forwarded_origin_metadata(
        message.forward_origin
    )
    batch_state = ticket_service.append_forwarded_message(
        author_id=message.from_user.id,
        chat_id=message.chat.id,
        message_id=message.message_id,
        source_body=source_body,
        received_at=datetime.now(UTC),
        forward_origin_type=origin_type,
        forward_origin_name=origin_name,
        forward_origin_date=origin_date,
    )
    if batch_state == "new":
        await message.answer(
            "Собираю пересланные сообщения в один черновик. "
            "Он появится в Mini App через несколько секунд."
        )


async def remember_forward_comment(
    message: Message,
    ticket_service: TicketService,
) -> None:
    if message.from_user is None or not message.text:
        return
    body = message.text.strip()
    if not body or body.startswith("/"):
        return
    try:
        user = ticket_service.register_user(
            tg_id=message.from_user.id,
            display_name=telegram_display_name(message.from_user),
            registered_at=message.date,
        )
    except AccessDeniedError:
        await message.answer(ACCESS_DENIED_TEXT)
        return
    if ticket_service.settings.bot_key == "mephisto" and user.access_kind == "buyer":
        await message.answer("Создайте обычную задачу в Mini App через меню бота.")
        return
    ticket_service.save_draft_intake(
        author_id=message.from_user.id,
        chat_id=message.chat.id,
        message_id=message.message_id,
        body=body,
        received_at=message.date,
    )


def create_router() -> Router:
    router = Router(name="drafts")
    router.message.register(create_draft_from_forward, F.forward_origin, StateFilter(None))
    router.message.register(remember_forward_comment, F.text, StateFilter(None))
    return router
