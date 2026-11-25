"""Telegram entry points into the authenticated Mini App, with no ticket actions."""
from __future__ import annotations

import logging
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from app.settings import Settings


ENTRY_TEXT = (
    "Задачи, переписка и статусы доступны в Mini App. "
    "Нажмите «Открыть Mini App» или кнопку приложения в меню бота.\n\n"
    "Пересланные офферы по-прежнему собираются в черновики."
)
ACCESS_DENIED_TEXT = "Доступ к боту отключён. Обратитесь к администратору."


def ticket_url(url: str, ticket_id: int | None = None) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Mini App URL must use HTTPS without credentials")
    if ticket_id is None:
        return url
    query = [(key, value) for key, value in parse_qsl(parsed.query) if key != "ticket_id"]
    query.append(("ticket_id", str(ticket_id)))
    return urlunsplit(parsed._replace(query=urlencode(query)))


async def miniapp_keyboard(
    bot: Bot,
    settings: Settings,
    user_id: int,
    *,
    ticket_id: int | None = None,
) -> InlineKeyboardMarkup | None:
    url = settings.miniapp_url
    if not url:
        try:
            menu = await bot.get_chat_menu_button(chat_id=user_id)
            if getattr(menu, "web_app", None) is None:
                menu = await bot.get_chat_menu_button()
            web_app = getattr(menu, "web_app", None)
            url = web_app.url if web_app else ""
        except Exception as exc:
            logging.getLogger(__name__).warning(
                "Unable to resolve Mini App menu (%s)", type(exc).__name__
            )
            return None
    if not url:
        return None
    try:
        target = ticket_url(url, ticket_id)
    except ValueError:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть Mini App", web_app=WebAppInfo(url=target))
    ]])
