# Telegram-аккаунт при новом запуске Mini App

2 декабря 2026 владелец 8989453853 сообщил, что в Mephisto сводка видна на ПК,
но отсутствует на телефоне. В production у этого ID подтверждены active/admin/bdm
и admission в обоих профилях, наличие в analytics allowlist, /api/me и handoff 200,
реальный compact summary 200 с tenant=theraw. Изменение ролей не требовалось.

У menu button владельца/default Mephisto был URL с v=20261112-numbering.
Личная кнопка владельца переведена на свежую version URL того же сервиса;
кнопки других пользователей и их права не менялись.

## Воспроизведённый дефект

При холодном запуске frontend сначала восстанавливал любую валидную cookie,
не сверяя её с signed initData текущего запуска. В WebView с cookie другого
аккаунта UI мог получить его роль и набор кнопок. Три новых Node regression tests
падали на исходном коде. Это воспроизводимый дефект; конкретное содержимое cookie
на физическом телефоне пользователя не считывалось.

Новый запуск с initData сначала выполняет /api/session, проверяет Telegram HMAC
и прежний TTL 300 секунд. Совпадающая cookie переиспользуется без продления;
при другом аккаунте выдаётся отдельная сессия, остальные сессии не отзываются.

Если initData состарились при долгом открытии, fallback /api/session/restore
принимает их только для сверки signed Telegram ID с уже действующей cookie.
HMAC, bot token, Origin, активное членство, admission и срок cookie обязательны.
Истёкшие initData не создают сессию и не продлевают её срок; несовпадение аккаунта
даёт 401. Возврат в открытое окно и автоматический retry также передают initData;
session_context предотвращает повтор mutation под другой личностью.
Пустое тело restore оставлено для совместимости прежних клиентов/обычного браузера.

HTML отдаёт JS/CSS с v=SHA256(content)[:12], поэтому новый релиз меняет URL
изменённого ресурса. Cache-Control:no-store сохраняется. Клиентские роли и query
параметры не используются для выдачи прав.

## Карта файлов / проверки

- auth.py: identity-only проверка HMAC для уже authenticated restore; создание
  новых сессий по-прежнему требует свежие initData.
- api.py: SessionRestoreRequest, account binding, content-versioned HTML.
- web/assets/app.js: cold launch first, signed restore, сохранённый account guard.
- tests/test_session_restore.py: mismatch, старые signed данные, expiry, tampering.
- tests/integration/test_multi_device.py: два аккаунта и независимое второе
  устройство в обоих профилях на настоящем PostgreSQL.
- tests/session_recovery.test.cjs: три новых cold-launch regression tests.
- tests/test_asset_versions.py: содержимое ресурсов и смена URL после изменения.

Проверено до публикации: 191 API/unit, 53 PostgreSQL на отдельной тестовой БД,
58 Node, 80 Chrome checks на 320/360/390/412/1280 px. Код/схема/данные Explorer и
AIO, другие роли и memberships не меняются. Миграции не нужны (schema 0024).

Опубликован `f356676`, image `dest-bot-miniapp:20261202-session-identity-f356676`,
source `/home/teamactivity/integration-task-manager/releases/20261202Tsession-identity-f356676`.
Четыре Mini App healthy, остальные 11 контейнеров и настройки/права сохранены.
В production у владельца admin/handoff 200 в обоих профилях и summary 200/theraw;
его личный menu URL v=20261202-owner-session-f356676 подтверждён Bot API. Тестовые
сессии проверки отозваны поштучно. 2 декабря владелец подтвердил успешную работу
на физическом телефоне: «Все получилось». Backup/receipts:
`/home/teamactivity/maintenance/session-identity-f356676/`.
