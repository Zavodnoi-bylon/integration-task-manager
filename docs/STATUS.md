# Проверенное состояние — 25 ноября 2026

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

Режим баеров/закрытая выдача доступа ещё не внедрён. Публикация этих коммитов в
GitHub в рамках данного выпуска не выполнялась; production собран из локального
зафиксированного `a61847d`.
