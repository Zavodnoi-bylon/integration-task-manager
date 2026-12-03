# Mephisto: закрытый доступ и общая команда баеров

28 ноября закрытый доступ и buyer-права включены в production по утверждённым
спискам владельца. Kalisto сохраняет прежние роли и интерфейс, но также требует
одобренного ID. Выдача/отзыв доступа: [ACCESS_APPROVAL](ACCESS_APPROVAL.md).
Проверки и backup: [STATUS](STATUS.md). Тестовый @experementa1_bot сохранён отдельно;
@testmaniken_bot относится к отдельной аналитике.

## Тестовый контур

С 3 декабря `@experementa1_bot` работает на корпоративной VM `task-manager-test`,
профиль `mephisto`. Mini App https://task-manager-test.wisd.me/; SSH alias
`task-manager-test`, user `ubuntu`, private Compose
`/opt/task-manager-test/compose.private.json`, services `bot`, `web`, `worker`,
`postgres`, `advertiser-sync`, БД `task_manager_staging_20261203`.
Полная инструкция: [TEST_ENVIRONMENT](TEST_ENVIRONMENT.md).

Прежний VPS выведен из тестового контура. Исторические service names `kalisto-*`,
wrapper и старый общий Compose не использовать для текущего тестового запуска.
`@testmaniken_bot` относится к отдельной аналитике; она сохранена только архивом.
Реальные IDs и roster находятся в закрытой конфигурации и PostgreSQL, не в Git.

## Правила

В PostgreSQL membership дополнена `access_kind=bdm|buyer`; техническая роль остаётся
прежней. Баер — `client` с `access_kind=buyer`. Биздев-руководитель — `supervisor`
с `access_kind=bdm`; он сохраняет собственные BDM-функции и получает только обычные
задачи закреплённых баеров. Связи используются из `supervisor_subordinates`.

Баер видит и создаёт только свои обычные задачи, пишет публичные сообщения и
сохраняет обычные действия автора: принять review, вернуть с причиной, возобновить
с причиной. Destination, ПБ, advertisers, аналитика и офферные черновики недоступны
через интерфейс и прямой API. Пересылка баера не сохраняется как оффер; бот
направляет его к созданию обычной задачи. Для BDM пересылка офферов сохранена.

Оба руководителя общей команды видят обычные задачи всех закреплённых баеров,
пишут от своего имени и могут принять review, вернуть и возобновить задачу.
Внутренние заметки и технические действия им не выдаются. Решение записывается с
реальным ID и ролью биздева, автор тикета не подменяется.

`can_manage_workflow` в карточке вычисляет сервер после проверки видимости.
При изменении статуса сервер повторно проверяет и блокирует действующую связь
команды/членства на время транзакции. Повтор идемпотентной операции также проверяет
текущую видимость. SQL helpers имеют фиксированный search_path, не выполняют DML
и не дают runtime роли UPDATE-доступ к policy/таблице связей.

## Закрытие регистрации и roster

Миграция `0020_profile_enrollment_and_buyer_access.sql` по умолчанию оставляет
`bot_profiles.self_registration_enabled=true`. Старые memberships сохраняются
как `access_kind=bdm`. Включение закрытого режима — отдельное действие оператора.

Скрипт `services/task-miniapp/scripts/apply_mephisto_roster.py` принимает закрытый
CSV с колонками `profile,telegram_user_id,display_name,username,access_kind`.
CSV — вход оператора; актуальные разрешения хранятся в PostgreSQL. Реальные IDs,
имена, API credentials и CSV не добавлять в Git.

- `bdm`: активный supervisor; все BDM списка руководят всеми buyer списка;
- `buyer`: активный client, только собственные обычные задачи;
- `service`: сохранить существующий доступ служебного аккаунта; не создавать ему
  новую membership, не повышать роль и не восстанавливать отозванный доступ;
- `excluded_deleted`: не выдавать доступ удалённому аккаунту.

Существующие staff сохраняются; пересечение staff с BDM/buyer roster приводит к
ошибке до записи. Неуказанные обычные memberships Mephisto деактивируются,
их сессии удаляются. Исторические тикеты и сообщения сохраняются. Повторная
регистрация/пересылка и startup не могут обойти закрытый список.

Выполнить из административного окружения с `DATABASE_MIGRATION_URL`:

```bash
python services/task-miniapp/scripts/apply_mephisto_roster.py --roster /private/roster.csv
python services/task-miniapp/scripts/apply_mephisto_roster.py --roster /private/roster.csv --apply
```

Первый запуск — dry-run. Второй одной транзакцией меняет только memberships,
связи и enrollment policy Mephisto. Это явное административное назначение доступа;
из HTTP API скрипт не вызывается. При удалении BDM из roster его старые связи
деактивируются даже если членство уже отозвано. Kalisto не изменяется.

## Проверка и выпуск

Перед испытанием стенд Mephisto выровнен с production-кодом `a61847d`; baseline
применил `0018–0019`. Три контейнера Kalisto не пересоздавались. До включения нового
режима прошли 98 bot, 149 unit/API, 33 PostgreSQL и 9 Node тестов. Проверен настоящий
dump/restore синтетической схемы `0017` до `0020`, сохранены прежние тикеты,
revoked membership и failed outbox.

Обязательны rehearsal миграции/roster на восстановленной staging-БД и проверка
закрытого доступа перед переключением тестовых bot/web/worker. Использовать
активный cloud Compose из TEST_ENVIRONMENT; обновлять только затронутые сервисы
тестового стенда, не менять production images.

После активации buyer-режима нельзя просто откатить web к версии, которая не
проверяет `access_kind` и policy: она снова откроет бизнес-функции баерам. При
ошибке держать Mephisto остановленным до исправления либо отдельно согласовать
полный возврат access policy/roster. Не восстанавливать целиком общую БД ради
отката Mephisto: это затронет текущие данные Kalisto. Backup предыдущей схемы и
конфигов сохраняется; автоматически очередь уведомлений не переотправляется.
