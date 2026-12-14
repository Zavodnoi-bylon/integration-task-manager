# Advertiser sync → общий контроллер AIO

Production переключён 14 декабря 2026, 16:22 МСК, только сервис `advertiser-sync`
проекта `team-activity-prod` на VM1000. Мини-приложения и остальные 19 контейнеров
сохранили ID, images, StartedAt, state и restart count. Тестовый бот не запускался.

Действующий worker:
`sha256:b8347c58eb263424ee4dcb8468314c2d15bf865440d35195d03ffb76ca6d359b`.
Режим контроллера включён, `AIO_TOKEN` пустой. Новый служебный credential доставлен
между SSH-процессами через stdin, без значения в чате/argv/локальных файлах.
Сам credential и его отпечаток в документацию не включать.

Проверено фактически:

- HTTPS preflight точным transport: discovery всех 3 разрешённых aliases;
  anonymous401, non-admin/foreign tenant/запись/pivot403.
- Live manual smoke на новом worker: страница из одного реального рекламодателя
  и его параметры, 6,7 с; PostgreSQL только SELECT, Telegram-запросов 0.
- Первый scheduled cycle завершился по всем 3 направлениям. На16:23МСК
  каталог Kalisto177 / Mephisto139, pending manual0, ошибок старта0, restarts0.
- 34 focused Linux tests (controller16/priority8/advertisers10), 5 cutover isolation
  tests, 9 stdin receiver tests, Ruff и pip check прошли. 27 runtime dependencies
  проверены pip-audit: известных уязвимостей0.
- Дополнительно full root suite в историческом worker image:122tests,15одинаковых
  несовместимостей новых bot-тестов со старым app snapshot до/после обновления
  зависимостей. Они не относятся к advertiser-sync; новых отказов нет. Не выдавать
  этот общий прогон за полностью зелёный. Текущий canonical root suite отдельно
  проверен на актуальном app snapshot: 157 tests, OK. Receiver tests повторно
  прошли на финальном image.

На старом базовом worker обнаружены87advisory entries у aiohttp3.9.5 и
python-dotenv1.0.0. В отдельном image обновлены aiohttp3.14.4, dotenv1.2.2 и
совместимый aiogram3.34.0; его dependency resolution поднял pydantic2.14.4/core2.50.5
и добавил aiohappyeyeballs/typing-inspection. App-код относительно83e71ac4 тот же.
Раньше безопасный аудит web-образов не покрывал этот отдельный исторический worker.
Глобальные requirements остальных ботов не менялись.

## Поведение и конфигурация

`AIO_ADVERTISER_CONTROLLER_ENABLED=true`, `AIO_CONTROLLER_BASE_URL=https://explorer.wisd.me`,
`AIO_CONTROLLER_MAX_WAIT_SECONDS=600`, `AIO_CONTROLLER_SERVICE_TOKEN` — только сервер.
BASE_URL содержит origin: адаптер сам добавляет `/api/aio-controller/v1`.
Повторы доставки POST сохраняют idempotency key; опрос job не создаёт HTTP-попытку AIO.
Завершённый upstream retry получает новый key. Raw UTF-8 body сохраняется.

`manual` — существующая заявка из Mini App с отдельным producer на профиль;
не ждёт завершения полного фонового цикла. `scheduled` — прежние12h/discovery и
суточная сверка параметров. `bulk` — только явно вызванный backend run_once, нового
расписания нет. После перезапуска следующий обычный цикл — примерно через12ч от
завершения; новых ручных заявок poller ждёт каждые5с.

Aliases: theraw→Mephisto; ta+ai-buying-g→Kalisto. FA Finance исключён.
Новые/старые catalog rows, refresh audit и tenant state используют существующую
PostgreSQL схему, миграций нет. Generations/checkpoints и общий write lock защищают
каталог от перезаписи старым background snapshot при ручном обновлении.
При недоступности контроллера прямого fallback в AIO нет.

## Owning source и квитанции

App source: `app/integrations/aio/controller.py`, `app/workers/aio_advertisers.py`,
`app/workers/advertiser_scheduling.py`; unit tests `tests/test_aio_controller.py`,
`tests/test_advertiser_priority.py`, `tests/test_aio_advertisers.py`.
Application commit0b63e9b, receiver10386e0; последующие release files фиксируют
исправленные dependencies и service-scoped cutover.

VM1000: `/opt/team-activity-prod/changes/aio-controller-advertiser-cutover-20261214/`:
`APPLIED.json`, `PREFLIGHT_VERIFIED.json`, `SMOKE_VERIFIED.json`; private checkpoints
и логи там же. Не копировать целые Compose/inspect/env в Git или чат.
Build/tests/audit: `/opt/team-activity-prod/build/aio-controller-secure-20261214/`.
Предыдущие кандидаты80c5a131 и83e71ac4 superseded; не использовать для rollout.

## Откат

Откат согласовывать с владельцем Explorer controller: сначала остановить только
advertiser-sync. Вернуть только его service definition из свежего preapply checkpoint
поверх текущего Compose; остальные сервисы сохранить. Исходный image41ba14f7 и
прежняя закрытая конфигурация сохранены, без восстановления БД/catalog.
Возврат прямого AIO-подключения — только явное согласованное действие, а не fallback.
Пример merge/check и атомарного CAS — `apply_cutover.py`, `restored_config`.
Если контроллер откатывается первым, advertiser-sync должен быть остановлен.
Нельзя параллельно запускать вторую копию worker или самостоятельный live `--once`.
