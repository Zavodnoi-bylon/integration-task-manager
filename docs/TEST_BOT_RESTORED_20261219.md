> 19 декабря 2026: владелец подтвердил исправление в Telegram Desktop на тесте.
> По его разрешению обновлён только рабочий Mephisto web; финальные health,
> публичные ассеты и изоляция прошли. [Production release](MEPHISTO_DRAFT_DELETE_RELEASE_20261219.md).
> Ниже сохранена история подготовки/восстановления теста.

# Тестовый бот восстановлен — 19 декабря 2026

**Развёрнут и проверен:** @experementa1_bot, Mephisto, VM1000 рядом с production.
Mini App https://team-activity.wisd.me/test/. Вход — `/start` и меню бота; обычная
вкладка не авторизует. В allowlist только владелец. Боевые образы, контейнеры,
роли и данные не обновлялись; в общий Caddy добавлен отдельный тестовый маршрут.

## Фактическая конфигурация

- Compose `/opt/task-manager-test/compose.private.json`, project
  `corporate-task-manager-test`, только postgres/web/bot/worker.
- Отдельный PostgreSQL, БД `task_manager_staging_20261219`, схема0026, runtime-role
  без superuser и права менять allowlist. Отдельные сети, web host127.0.0.1:8771,
  отдельная cookie с Path=/test. Нет подключения к production DB/network.
- Схема и справочники взяты read-only с production; UUID/keys/hashes каталога
  сверены, Kalisto200/Mephisto143. Реальных тикетов, черновиков и пользователей
  в тест не переносили. Три синтетических черновика созданы API, один удалён API,
  два оставлены владельцу. Тикетов0, outbox0; это состояние на момент smoke.
- Полностью отдельный bot token проверен через getMe; webhook отсутствует,
  pending updates не отбрасывались. Default и owner-specific menu указывают `/test/`.
- AIO sync не запущен и исключён из активного Compose. Каталог — снимок,
  кнопка ручного refresh не подключена к тестовому consumer. Explorer/compact off.
  `@testmaniken_bot` остаётся архивным.

## Изменённые файлы и образы

Web release `dest-bot-miniapp:test-20261219-inline-confirm`, SHA
`770d36279009db234257ff007b6ff547c122b063bf81f3d81ee90458cc3da87a`.
База — фактический production Mephisto image
`3c65fa4528accf98531fc264012f9500f1d25710d0dd7a34b04a50501189c97a`.
Заменены только `web/index.html`, `web/assets/app.js`, `web/assets/styles.css`:
подтверждение удаления внутри формы, Cancel/Back/Escape, ожидание autosave,
CAS/защита повторного клика; toast пропускает клики. Несвязанные незадеплоенные
изменения submit-recovery в этот образ не включены.

Bot `integration-task-manager:test-20261219-safe-runtime` собран с tracked кодом
канонического репозитория. Только тест получил aiogram3.34.0/aiohttp3.14.4/
python-dotenv1.2.4; старый production bot image не менялся. Worker оставлен на
проверенном production-образе. Поэтому стенд не является побайтовой копией всех
production-компонентов; будущие изменения зависимостей проверять отдельно.

Добавлены текущие инструкции TASK_MANAGER_TEST / TEST_ENVIRONMENT, эта квитанция,
ссылки в AGENTS/README/STATUS/SERVER_GUIDE/WORKFLOW. Прежние инструкции3декабря
сохранены как исторические, с предупреждением о занятом production порте8000.

## Проверки

- 132 Node: 126 прежних + 6 новых. Два isolated browser сценария на канонической
  и exact-runtime статике прошли; старый runtime отрицательный контроль не прошёл
  из-за native JS confirm. Мышью проверено настоящее открытие native select,
  без selectOption/showPicker. Настоящий Telegram Desktop ещё не проверен.
- Bot unit suite:187 total,17 PG-specific skipped,170 выполнены успешно.
  Схема дополнительно действительно восстановлена в отдельном PostgreSQL;
  Telegram-auth, catalog и операции drafts проверены на новом тестовом API.
- Read-only health production Kalisto/Mephisto и test — HTTP200; test anonymous401,
  неразрешённый ID403, подмена подписи отвергнута; cookie/token не выводились.
- Все4 публичных versioned assets совпадают с release. Все4test services running,
  postgres/web/worker healthy, bot polling подтверждён, restart0.
- Все15 ранее работавших production/monitor контейнеров сохранили ID и image.
- Аудит зависимостей: web21/worker21/bot33 пакета, известных уязвимостей0.
- Сознательные модельные вызовы/отправки сообщений и синхронизации AIO при smoke0.

## Evidence и откат

На VM приватно `/opt/task-manager-test/ops/revive-20261219`: DATABASE_READY,
WEB_PREPARED, SMOKE_VERIFIED, PUBLISHED, VERIFIED; предыдущие Compose/Caddy/menu,
схема/справочники и диагностические журналы. Содержимое private config/env/dump
не публиковать. Локальные source-only helpers и безопасные квитанции:
Explorer `.work/test-bot-20261219/`; они одноразовые, не запускать bootstrap заново
поверх действующего стенда. Release на VM: `releases/20261219-inline-confirm`.

Caddy2.11.7/admin off: после проверки применён SIGUSR1, Caddy контейнер не
пересоздавался. Сохранять inode bind-mounted файла. Откат — только test services
и добавленный route/menu, без восстановления production DB/старого Compose8000.
Новая test DB сохраняется на volume, отдельный S3 backup для неё не настраивался.

**Осталось:** владелец проверяет два удаления и выбор рекламодателя в Telegram
Desktop. Длительную блокировку в настоящем клиенте ещё нельзя считать доказанно
устранённой. Продвижения frontend-правки в production, commit или push не было.
