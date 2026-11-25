import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.handlers import common, drafts
from app.repositories import TicketRepository, build_repository
from app.services.ticket_service import TicketService
from app.settings import Settings, load_settings


def build_dispatcher(
    bot: Bot,
    settings: Settings,
    repository: TicketRepository | None = None,
) -> Dispatcher:
    ticket_service = TicketService(settings, repository)
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["ticket_service"] = ticket_service
    dispatcher.include_routers(
        common.create_router(),
        drafts.create_router(),
    )
    return dispatcher


async def run() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    repository = build_repository()
    repository.initialize()
    repository.sync_configured_roles(
        settings.bot_key,
        settings.admin_users,
        settings.technician_users,
    )
    bot = Bot(token=settings.bot_token)
    dispatcher = build_dispatcher(bot, settings, repository)
    ticket_service = dispatcher["ticket_service"]
    stop_batches = asyncio.Event()
    batch_worker = asyncio.create_task(
        _run_forward_batch_worker(bot, ticket_service, stop_batches),
        name=f"forward-batches-{settings.bot_key}",
    )
    try:
        await dispatcher.start_polling(bot)
    finally:
        stop_batches.set()
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(batch_worker, timeout=5)
        if not batch_worker.done():
            batch_worker.cancel()
            with suppress(asyncio.CancelledError):
                await batch_worker


async def _run_forward_batch_worker(
    bot: Bot,
    ticket_service: TicketService,
    stop: asyncio.Event,
) -> None:
    logger = logging.getLogger(__name__)
    while not stop.is_set():
        try:
            drafts = await asyncio.to_thread(
                ticket_service.finalize_due_forward_batches,
                datetime.now(UTC),
            )
            for draft in drafts:
                try:
                    await bot.send_message(
                        draft.author_id,
                        f"Черновик #{draft.draft_id} готов. Откройте Mini App → Создать, "
                        "выберите тип задачи и проверьте данные.",
                    )
                except Exception:
                    logger.exception(
                        "Unable to notify the author about draft %s",
                        draft.draft_id,
                    )
        except Exception:
            logger.exception("Forward batch worker iteration failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.5)
        except TimeoutError:
            pass
