import asyncio
import re

from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.miniapp_navigation import ACCESS_DENIED_TEXT, ENTRY_TEXT, miniapp_keyboard
from app.services.ticket_service import AccessDeniedError, TicketService

from .helpers import telegram_display_name




_TICKET_CALLBACK = re.compile(
    r"(?:ticket|user_ticket|completed_ticket|public_message|add_comment|complete|reopen)_([1-9][0-9]*)"
)


async def start(message: Message, state: FSMContext, ticket_service: TicketService):
    if message.from_user is None:
        return
    await state.clear()
    try:
        await asyncio.to_thread(
            ticket_service.register_user,
            tg_id=message.from_user.id,
            display_name=telegram_display_name(message.from_user),
            registered_at=message.date,
        )
    except AccessDeniedError:
        await message.answer(ACCESS_DENIED_TEXT)
        return
    keyboard = await miniapp_keyboard(
        message.bot, ticket_service.settings, message.from_user.id
    )
    await message.answer(ENTRY_TEXT, reply_markup=keyboard)


async def redirect_legacy_callback(
    query: CallbackQuery,
    state: FSMContext,
    ticket_service: TicketService,
):
    await state.clear()
    user = await asyncio.to_thread(ticket_service.get_user, query.from_user.id)
    if user is None or not user.active:
        await query.answer(ACCESS_DENIED_TEXT, show_alert=True)
        return
    await query.answer("Это действие доступно в Mini App")
    if not isinstance(query.message, Message):
        return
    match = _TICKET_CALLBACK.fullmatch(query.data or "")
    ticket_id = int(match[1]) if match else None
    keyboard = await miniapp_keyboard(
        query.bot,
        ticket_service.settings,
        query.from_user.id,
        ticket_id=ticket_id,
    )
    await query.message.answer(ENTRY_TEXT, reply_markup=keyboard)


def create_router() -> Router:
    router = Router(name="common")
    router.message.register(start, Command("start", "help", "menu"))
    router.callback_query.register(redirect_legacy_callback)
    return router
