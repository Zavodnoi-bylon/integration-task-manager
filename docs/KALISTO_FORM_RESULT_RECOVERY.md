# Kalisto: подтверждение сохранения после потери ответа — 9 декабря 2026

## Проверенный инцидент

Клиент показал «Сервер не ответил вовремя» / «Не удалось сохранить», хотя 1win
был создан. Это Kalisto #128, внутренний ID406, создан9декабря18:22:35МСК;
на момент проверки уже завершён. Точного дубля нет. Серверная операция создания
заняла2,107с. Строка ошибки в интерфейсе относится к10-секундному autosave формы,
а не к обработке оффера. Точную последовательность клиентских сетевых сбоев по
имеющимся серверным журналам установить нельзя.

## Исправление и границы

- После неопределённого сетевого результата autosave/submit интерфейс читает
  собственную форму по стабильному UUID. Сравнивает её поля и подтверждает только
  фактически сохранённое состояние либо уже созданный тикет.
- Новый GET `/api/drafts/form/{form_id}` доступен только автору в серверном
  профиле; чужие/отменённые формы404, баеры не имеют доступа к Destination drafts.
- Обычные ошибки валидации/прав/CAS остаются ошибками. При отсутствии подтверждения
  ввод сохраняется; новый тикет автоматически не создаётся.
- Autosave timeout20с вместо10с. Сохранены optimistic locking, idempotent submit,
  независимые сессии, поля и переключатели формы.
- Нет миграции схемы, изменения данных, OR-промптов, ACL или уведомлений.

## Код и выпуск

Canonical repo:
`C:\Users\Судак\PycharmProjects\Integration_task_manager\integration-task-manager`.
Ветка `codex/kalisto-create-result-recovery`; checkpoint до правки `b6fb0c4`,
исправление `44c8c826e7b80b809456720fc76f8f5b03ab8413`. Git push не выполнялся.

Изменены только6runtime файлов в `services/task-miniapp/src/dest_miniapp`:
`api.py`, `canonical.py`, `dto.py`, `gateway.py`, `web/assets/app.js`,
`web/assets/form-drafts.js`. Добавлены API/JS/PG regression tests.

Production VM1000, SSH `task-manager-test`, Compose
`/opt/team-activity-prod/compose.private.json`, project `team-activity-prod`.
Применено9декабря18:58:31МСК только к `kalisto-web`.
Image: `sha256:b104e739692301fd8d65caf7c62a360eb3f9e4ab84db7c6742c6f5fcd60619ea`.
Ровно6runtime файлов отличаются от исходного образа; зависимости, Env/Cmd/User
и все настройки совпали. Другие19контейнеров по ID/image/start/restarts неизменны.
Mephisto и worker не обновлялись этой правкой.

Private checkpoints/receipts на VM:
`/opt/team-activity-prod/changes/kalisto-form-recovery-20261209/`:
`PREPARED.json`, `APPLIED.json`, `VERIFIED.json`,
`compose.before.private.json`, `compose.candidate.private.json`.
Build/tests:
`/opt/team-activity-prod/build/kalisto-form-recovery-20261209/`.
Не выводить private Compose/logs в чат или Git.

## Проверки

-82Node tests,202Linux unit/API,61isolated PostgreSQL integration — passed.
-24SQL migrations применены в синтетической отдельной PG. Рабочая БД в тестах
  не используется. Подтверждены потерянный ответ, один тикет, одна обработка
  форматтером, author/profile isolation и сохранение отказов/конфликтов.
-Ruff изменённых Python-файлов, Git diff check, dependency audit22packages/0vulns.
-Live smoke19:00МСК: PG connections принудительно read-only; #128 найден через
  новый маршрут200, чужой автор404, tickets200, Kalisto Explorer/compact404.
-Kalisto healthy/restarts0. Публичный HTML200 и SHA обоих версионированных JS
  совпали с новым образом. Синтетических тикетов и Telegram-отправок в проде0.
-Реальный потерянный ответ на пользовательском устройстве после выпуска пока
  не наблюдался. Открытую Mini App нужно закрыть и открыть заново для нового JS.

## Откат

Прежний Kalisto image:
`sha256:c7647a52c7acf46f1efbe6d62ec62a7f4f2acf412ced4bf62273849ebcd2edc2`.
Вернуть только `services.kalisto-web.image` в текущем private Compose и выполнить
`docker compose -f /opt/team-activity-prod/compose.private.json up -d --no-deps --no-build --wait kalisto-web`.
Сначала проверить отсутствие более поздних изменений Kalisto. Не восстанавливать
весь старый Compose поверх последующих настроек других сервисов. БД не откатывать.
