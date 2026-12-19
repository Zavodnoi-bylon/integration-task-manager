# dest_bot Mini App

Текущий тестовый Task Manager — `@experementa1_bot` в корпоративном облаке,
VM `task-manager-test`, профиль `mephisto`, https://team-activity.wisd.me/test/.
Инструкция активного deployment: [TEST_ENVIRONMENT](../../docs/TEST_ENVIRONMENT.md).
Этот каталог входит в канонический Integration Task Manager. Описание отдельного
прототипа ниже историческое; его локальный Compose не управляет cloud-стендом.

Экспериментальный Telegram Mini App transport для Integration Task Manager.

Репозиторий содержит только интерфейс Mini App, HTTP/auth boundary, контракты,
тестовые адаптеры и проверки. Он не является копией production-ботов и не
содержит их Telegram handlers, PostgreSQL credentials или deployment runtime.

Целевой продукт:

- один общий код Mini App;
- два изолированных запуска: Kalisto и Mephisto;
- полный текущий клиентский и технический flow;
- подписанный короткоживущий переход в отдельный AIO Explorer;
- перенос в canonical Integration Task Manager только после review.

Начинать с ADR архитектуры, матрицы ролей и HTTP API-контракта в каталоге docs.
Production deployment из этого репозитория запрещён.

## Реализованный первый слой

- проверка Telegram Web App `initData`;
- opaque server-side sessions, rotation, CSRF и повторная проверка membership;
- actor-aware read-only gateway для профиля текущего server instance;
- `/api/me`, списки/карточка тикетов, advertisers и postbacks;
- domain state machine и mutation API для create/message/review/accept/return/
  Destination complete/reopen;
- canonical PostgreSQL gateway/UOW, persistent sessions, durable idempotency
  reservations и transactional outbox worker;
- versioned migration `0002_miniapp_workflow.sql` и reporting views для review,
  returns и reopens.
- адаптивный Mini App интерфейс для клиента и технаря:
  списки, создание General/Destination, переписка, статусные
  действия, внутренние записи и postback-шаблоны.
- необязательные приватные черновики Destination из пересланных Telegram-
  сообщений: клиент проверяет текст, выбирает advertiser, CAP и его категорию и только затем
  передаёт тикет в работу; до отправки черновик не виден staff и аналитике.

Транзакционная модель, границы PostgreSQL и ограничения outbox
зафиксированы в `docs/ADR-0003-postgresql-runtime.md`.

`MemorySessionStore` предназначен только для тестов и локальной разработки.
Production composition root обязан передать общее persistent session storage и
адаптер к canonical application layer.

Проверка:

    python -m venv .venv
    .venv\Scripts\python -m pip install -e ".[test]"
    .venv\Scripts\python -m unittest discover -s tests -v

PostgreSQL integration tests выполняются только на отдельной test database:

    set TEST_DATABASE_URL=postgresql://...
    .venv\Scripts\python -m unittest discover -s tests\integration -v

Для испытаний Task Manager используется `@experementa1_bot`.
`@testmaniken_bot` выделен отдельной аналитической Mini App; Task Manager polling,
web и worker нельзя привязывать к его токену. `BOT_KEY` определяет профиль
серверного процесса, а не постоянное соответствие Telegram username. Перед
тестовым выпуском проверять `getMe`, default/per-user menu URL, фактический profile
backend и отсутствие второго polling с тем же токеном.
Кнопка `Аналитика` выпускает server-side handoff для внешнего
Explorer; контракт описан в `docs/ANALYTICS_HANDOFF.md`. Реальные `.env` и signing
secrets не коммитятся.

## Локальный test deployment

Mini App собирается одним образом. Compose запускает два изолированных
web-процесса и два outbox worker с разными bot token/env. Секреты
остаются вне Git.

1. Скопировать `deploy/database.env.example`, `deploy/kalisto.env.example`
   и `deploy/mephisto.env.example` в файлы без `.example`.
2. Указать путь к чистому checkout canonical Integration Task Manager:

       set CANONICAL_SOURCE_DIR=C:\path\to\integration-task-manager

3. Указать имя уже существующей PostgreSQL Docker network и запустить:

       set DATABASE_NETWORK=team-activity-trial_backend
       docker compose up --build -d

`migrate` применяет Mini App migrations 0002–0004 после canonical 0001.
Web healthcheck проверяет HTTP и PostgreSQL, worker healthcheck — свежий heartbeat.
Telegram-доставка имеет семантику at-least-once: после неопределённого
сетевого исхода Telegram одно безопасное повторное уведомление возможно.


## Browser regression: draft deletion and notifications

From `services/task-miniapp`, run `node --test tests/browser/draft_delete.browser.cjs`.
Requires local Chrome/Chromium; use `CHROME_BIN` if it is not in a standard location.
The test serves the shipped HTML/JS/CSS only on loopback, replaces backend calls with
synthetic drafts, and uses an isolated browser profile. It checks two deletions,
advertiser tap/search/selection while a notification overlaps the field, and the
form after the notification expires at mobile and desktop widths. No live API,
Telegram account or database is used. Usual Node tests: `node --test tests/*.test.cjs`.

Browser regression также проверяет inline-подтверждение удаления черновика, отмену кнопкой/Escape/«Назад» и отсутствие native JS dialog. Подробности: [локальный кандидат 19 декабря](../../docs/MEPHISTO_INLINE_DRAFT_CONFIRM_20261219.md).
