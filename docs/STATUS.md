# Проверенное состояние — 28 ноября 2026

## Исправление назначения тестового бота — 28 ноября 2026

Пользовательская проверка выявила неверный выбор Telegram-бота в выпуске 25 ноября:
`@testmaniken_bot` используется отдельной аналитической Mini App, а Task Manager
должен тестироваться через `@experementa1_bot`. Старое постоянное соответствие
`BOT_KEY → username` в Mini App README было ошибочным. Предыдущий раздел ниже
сохраняет факты развёртывания и API-проверок, но не является подтверждением
корректного входа через Telegram. Перенос в нужный бот ещё не выполнен.

На скриншоте `/start` отклонён Task Manager, а menu button открывает оболочку
отдельной аналитики, которая также показывает отказ в доступе к данным. Проверка
Task Manager не управляет авторизацией другого сервиса. Аналитический backend,
его env и menu button не менять при исправлении тестового Task Manager.

28 ноября прямой SSH `193.32.8.179:22` не отвечает. Не сработали также маршруты
через два доступных SSH-сервера; TCP-проверка с Hit0 подтвердила timeout на порту 22.
Уточнение актуального доступа запрошено у владельца. Remote config, токены, menu
buttons и сервисы в этой проверке не менялись. Следующий шаг после восстановления
доступа: перепроверить bot identity/menu URL/profile binding, сохранить backup,
устранить конкурирующий polling и привязать Mephisto buyer-режим к тестовому
Task Manager с сохранением отдельной аналитики. Production не затрагивать.

## Тестовый Mephisto: баеры и общая команда — 22:47 МСК

На отдельном staging VPS `193.32.8.179` в `@testmaniken_bot` включён commit
`abf43b0`, ветка `codex/mephisto-buyer-access`. Перед тестами Mephisto выровнен с
production-кодом `a61847d`. Production остался на `a61847d` и не изменялся.

Обновлены только три сервиса проекта `integration-task-manager-staging`:
`mephisto-bot`, `mephisto-web`, `mephisto-worker`. Images:
`integration-task-manager:staging-mephisto-buyers-abf43b0` и
`dest-bot-miniapp:staging-mephisto-buyers-abf43b0`. Polling работает, web/worker
healthy, restarts=0, прежние runtime env сохранены. Все остальные 13 контейнеров,
включая три Kalisto, сохранили прежние ID.

Миграция `0020` проверена на настоящем восстановлении staging dump: fingerprints
26 прежних таблиц и все 11 тикетов совпали до/после миграции (новые default-поля
исключены из сравнения). После применения roster: 2 BDM-supervisor, 8 buyer-client,
16 активных связей; сохранены один существующий admin и один служебный client.
Удалённый аккаунт не добавлен. Mephisto `self_registration_enabled=false`,
Kalisto остаётся `true`.

Пройдены 98 bot + 149 unit/API + 33 PostgreSQL + 9 Node проверок, всего 289.
Финальный Mini App image повторно прошёл 149 тестов без сети. Полный HTTP workflow
create/message/review/return/review/accept/reopen выполнен на изолированной копии
реальной staging-БД с фактическим roster, фиктивным bot token и без внешней сети.
Там же проверены unknown=403, чужой buyer-ticket=404 и запрет internal notes.
На работающем стенде read-only HTTP smoke прошёл для всех десяти бизнес-аккаунтов;
публичный health=200. Production-токены не использовались. Проверка не создавала
тикетов и не отправляла Telegram-сообщений на работающем стенде. Реальный запуск
через Telegram WebView пользователями остаётся ручной приёмкой.

Код: `/home/vpnadmin/integration-task-manager-staging/source-mephisto` →
`releases/20261125Tmephisto-buyers-abf43b0`. Основной `source` Kalisto не менялся.
Выбор images: `/home/vpnadmin/integration-task-manager-staging/mephisto-images.yaml`;
он используется вместе с прежним staging Compose и `staging.env`.
Закрытый input roster: `/home/vpnadmin/.config/integration-task-manager-staging/mephisto-access.csv`.
После редактирования CSV нужен явный dry-run/apply скрипта; актуальные права — в БД.
Реальные IDs, имена и CSV не входят в Git.

Backup/rehearsal receipts:
`/home/vpnadmin/integration-task-manager-staging/backups/20261125-mephisto-buyers-abf43b0`.
Сохранены `before.dump`, `before-cutover.dump`, прежние images/runtime metadata,
restore/migration/roster/HTTP receipts, checksum artifacts. Временные PostgreSQL,
preview web и сети тестов удалены. При сбое после активации используется fail-closed
остановка Mephisto: старые образы не умеют ограничивать buyer и не являются
безопасным автоматическим откатом. Детали — [MEPHISTO_BUYERS](MEPHISTO_BUYERS.md).

## Production Kalisto и Mephisto

В 20:33 МСК проверен выпуск `a61847d` на `172.105.249.196`. Он включает первый
пакет `e0c0bd6` и исправления атомарности черновиков/доставки уведомлений.

Обновлены только шесть контейнеров:

- `integration-task-manager-kalisto-1`, `integration-task-manager-mephisto-1`:
  `integration-task-manager:20261125-reliability-a61847d`;
- `dest-bot-miniapp-{kalisto,mephisto}-{web,worker}-1`:
  `dest-bot-miniapp:20261125-reliability-a61847d`.

Оба polling-процесса работают, четыре Mini App healthcheck — healthy, restarts=0.
Девять остальных работающих контейнеров сохранили прежние ID. Advertiser sync,
FTD, Domain Monitor, Telegram Monitor, Explorer/reporting, Caddy и PostgreSQL
не пересоздавались.

Код обоих запусков теперь из одного release:
`/home/teamactivity/integration-task-manager/releases/20261125Treliability-a61847d`.
`integration-task-manager/source` указывает на него, `dest-bot-miniapp/source` —
на его `services/task-miniapp`. Runtime-файлы ссылаются на новый image tag;
profile credentials, роли, allowlists, аналитический handoff и URL не менялись.

## Проверки и сохранение данных

- Production-образы прошли 96 тестов ботов и 145 тестов Mini App с отключённой
  сетью. До выпуска отдельно прошли 27 PostgreSQL и 7 Node проверок.
- Настоящий production dump восстановлен в изолированный PostgreSQL 16 без
  публичных портов; `0018–0019` проверены на восстановленной копии.
- При production cutover остановлены только шесть целевых контейнеров, сделан
  финальный dump, применены `0018_preserve_membership_revocation.sql` и
  `0019_outbox_delivery_ownership.sql`. Fingerprints всех 26 прежних таблиц
  `ticketing` совпали до/после миграций, 208 тикетов сохранены. Новая версия — `0019`.
- Локальные и публичные health endpoints обоих Mini App возвращают правильный
  профиль; JavaScript совпадает с коммитом, `Cache-Control: no-store`;
  анонимный `/api/me` возвращает 401.
- Старые 181 недоставленное уведомление Mephisto с attempts=8 переведены worker
  в terminal `dead_letter` без новых попыток. Причина прежнего общего
  `TelegramDeliveryError` неизвестна. Повторная отправка не запускалась.
- Не создавались проверочные production-тикеты, не отправлялись тестовые
  сообщения, не вызывался OpenRouter. Полный пользовательский проход в реальном
  Telegram WebView после выпуска не выполнялся.
- Временные PostgreSQL и internal network проверки restore удалены.

## Backup и откат

Закрытый каталог на production:
`/home/teamactivity/integration-task-manager/backups/20261125-production-reliability-a61847d`.

Содержит `before.dump`, `before-cutover.dump`, резервные конфиги/runtime,
прежние source paths и image references, build/test logs, результаты restore и
live migration, `release-verification.json`, `success.utc`. Доступ root-only;
секретные материалы не скачивались на ПК и не добавлялись в Git.

`rollback.sh` в этом каталоге возвращает точные прежние образы шести сервисов,
source links и runtime selection. Миграции `0018–0019` и пользовательские данные
при откате образов сохраняются. Старые образы и releases оставлены на сервере.
Не смешивать workers прежней и новой версии и не сбрасывать dead-letter очередь.

## Карта исправлений

- [MINIAPP_ONLY_CHAT](MINIAPP_ONLY_CHAT.md): чат открывает Mini App; пересылка
  офферов в черновики сохранена, старые callback не меняют тикеты.
- [RELIABILITY_FIXES_20261125](RELIABILITY_FIXES_20261125.md): атомарный submit,
  идемпотентные повторы, владение попытками outbox, безопасная диагностика.
- `services/task-miniapp/scripts/outbox_status.py`: read-only агрегаты доставки.

В production режим баеров/закрытая выдача доступа ещё не внедрён. Публикация коммитов в
GitHub в рамках данного выпуска не выполнялась; production собран из локального
зафиксированного `a61847d`.
