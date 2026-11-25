from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from .domain import NotificationKind


class TelegramDeliveryError(RuntimeError):
    def __init__(self, error_code: str, *, retry_after: int | None = None, permanent: bool = False):
        super().__init__(error_code)
        self.error_code = error_code
        self.retry_after = retry_after
        self.permanent = permanent


def delivery_error(status: int, data: object) -> TelegramDeliveryError:
    if status == 429:
        parameters = data.get("parameters") if isinstance(data, dict) else None
        value = parameters.get("retry_after") if isinstance(parameters, dict) else None
        delay = value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None
        return TelegramDeliveryError("telegram_rate_limited", retry_after=delay)
    if status in (400, 401, 403, 404):
        code = {400: "telegram_bad_request", 401: "telegram_unauthorized", 403: "telegram_forbidden", 404: "telegram_not_found"}[status]
        return TelegramDeliveryError(code, permanent=True)
    return TelegramDeliveryError(f"telegram_http_{status}")


class TelegramNotificationDelivery:
    def __init__(
        self,
        bot_token: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        miniapp_url: str | None = None,
    ) -> None:
        if not bot_token.strip():
            raise ValueError("BOT_TOKEN is required")
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._transport = transport
        self._miniapp_url = miniapp_url
        if miniapp_url:
            parsed = urlsplit(miniapp_url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("Mini App URL must use HTTPS without credentials")

    async def send(
        self,
        *,
        profile_key: str,
        telegram_user_id: int,
        notification_type: str,
        payload: dict[str, Any],
    ) -> None:
        try:
            kind = NotificationKind(notification_type)
        except ValueError as exc:
            raise TelegramDeliveryError("unsupported_notification_type", permanent=True) from None
        text = render_notification(kind, payload)
        message = {
            "chat_id": telegram_user_id,
            "text": text,
            "disable_web_page_preview": True,
        }
        if self._miniapp_url:
            target = urlsplit(self._miniapp_url)
            query = [(key, value) for key, value in parse_qsl(target.query) if key != "ticket_id"]
            query.append(("ticket_id", str(int(payload["ticket_id"]))))
            message["reply_markup"] = {"inline_keyboard": [[{
                "text": "Открыть Mini App",
                "web_app": {"url": urlunsplit(target._replace(query=urlencode(query)))},
            }]]}
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=httpx.Timeout(20.0, connect=10.0),
            ) as client:
                response = await client.post(
                    self._url,
                    json=message,
                )
        except httpx.TransportError:
            # Do not retain HTTP exception text: it can contain the bot token.
            raise TelegramDeliveryError("telegram_transport_error") from None
        try:
            data = response.json()
        except ValueError:
            if response.is_error:
                raise delivery_error(response.status_code, None) from None
            raise TelegramDeliveryError("telegram_invalid_response") from None
        if response.is_error:
            raise delivery_error(response.status_code, data)
        if not isinstance(data, dict) or data.get("ok") is not True:
            status = data.get("error_code", 502) if isinstance(data, dict) else 502
            if not isinstance(status, int) or isinstance(status, bool) or not 400 <= status <= 599:
                status = 502
            raise delivery_error(status, data)


def render_notification(
    kind: NotificationKind, payload: dict[str, Any]
) -> str:
    ticket_id = int(payload.get("ticket_number") or payload["ticket_id"])
    reason = str(payload.get("public_reason") or "").strip()
    base = {
        NotificationKind.STAFF_TICKET_OPENED: f"Открыт тикет #{ticket_id}",
        NotificationKind.AUTHOR_PUBLIC_MESSAGE: f"Новое сообщение в тикете #{ticket_id}",
        NotificationKind.STAFF_PUBLIC_MESSAGE: f"Клиент ответил в тикете #{ticket_id}",
        NotificationKind.AUTHOR_REVIEW_REQUESTED: f"Тикет #{ticket_id} ждёт вашей проверки",
        NotificationKind.AUTHOR_REVIEW_REMINDER: f"Напоминание: проверьте тикет #{ticket_id}",
        NotificationKind.STAFF_TICKET_ACCEPTED: f"Клиент принял тикет #{ticket_id}",
        NotificationKind.STAFF_TICKET_RETURNED: f"Тикет #{ticket_id} вернут на доработку",
        NotificationKind.AUTHOR_DESTINATION_COMPLETED: f"Destination #{ticket_id} завершён",
        NotificationKind.STAFF_TICKET_REOPENED: f"Тикет #{ticket_id} возобновлён",
    }[kind]
    if reason and kind in {
        NotificationKind.AUTHOR_PUBLIC_MESSAGE,
        NotificationKind.STAFF_PUBLIC_MESSAGE,
        NotificationKind.STAFF_TICKET_RETURNED,
        NotificationKind.STAFF_TICKET_REOPENED,
    }:
        base += "\n\n" + reason[:3000]
    return base[:4096]
