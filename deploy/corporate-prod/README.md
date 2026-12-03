# Корпоративный production Task Manager

Подготовка 3 декабря 2026; до финального переключения production остаётся на
172.105.249.196. Тестовая и production БД различны даже на общей VM.

## Площадка и границы

- VM task-manager-test, ID1000, SSH alias task-manager-test, ubuntu/sudo.
- Production root `/opt/team-activity-prod`, private Compose `compose.private.json`:
  каталог0700, файл0600; environment/DSN/токены не печатать и не коммитить.
- Планируемый публичный hostname: `team-activity.wisd.me`.
- `/kalisto/` и `/mephisto/` — раздельные backend с фиксированным профилем;
  `/lead/` — действующая техническая аналитика, `/` — dashboard с Basic Auth.
- Caddy убирает Mini App prefix перед передачей upstream. `MINIAPP_PATH_PREFIX`
  задаёт asset/API URL и cookie Path; пустое значение сохраняет прежний root deployment.
- `ALLOWED_ORIGIN` — HTTPS-origin без пути. `MINIAPP_URL` у bots/web/workers
  содержит полный URL профиля, включая завершающий slash, для меню и уведомлений.
- Логика Telegram auth, admission/roles/team access и JWT Explorer не меняется.
- С PostgreSQL переносятся все его writers, в том числе advertiser-sync/AIO FTD;
  dashboard/lead и ежедневный отчёт читают ту же БД.
- DO/domain monitors, collectors, Mephisto personal-account destination alerts и
  VW остаются на исходном VPS. Перенос VW backup в S3 — отдельная задача.

## Защита от двойного запуска

Профиль `cutover` в private Compose содержит постоянные сервисы; `scheduled` —
однократный daily-report. До остановки source writers разрешены только закрытая
копия PostgreSQL, web/dashboard/lead и Caddy на непубличном проверочном порту.
Не запускать ботов, worker, advertiser-sync/AIO FTD или таймеры одновременно с source.
При cutover требуется новый согласованный дамп и холодная копия report delivery state.
Предварительный PG volume сохранять; финальный restore выполнять в новый volume.
После target writes откат требует обратного переноса новых данных.

Проверки подготовки: 195 Python API/unit и 70 Node; линтер затронутых файлов;
pip-audit 22 runtime dependencies без известных уязвимостей. Реальный HTTP/Caddy
smoke подтвердил profile/cookie/device isolation, admission, Explorer handoff,
реальные summary/list и authenticated lead summary. Runtime image для этой проверки:
`sha256:94f72b23df0dab5db50d104f1c4313a7d3d4731027a1566302f039854006ad8a`.
Receipts находятся в deployment root и `build/prefix-20261203-v2`.

## S3 backup

`backup.py` — самостоятельный резервировщик на стандартной библиотеке Python;
использует проверенную схему logical dump → encrypted upload → full readback SHA256.
Исходный резервировщик Explorer и его таймер не изменяются.

- Конфиг rclone: `/etc/team-activity-s3/rclone.conf`, root0600.
- Независимый crypt namespace: `ftch/igaming/team-activity-prod`; remote `production:`.
- Ключ восстановления сохранён отдельно на ПК владельца в
  `Documents/Backups/Team-Activity-Prod-Recovery-20261203` с закрытым NTFS ACL.
- Перед работой проверяется соответствие конфигурации escrow SHA256.
- Ledger — `/var/lib/team-activity-s3-backup/state.sqlite3` (SQLite, не JSON).
- Резервируются все текущие БД/роли, конфигурация/код ботов, consistent SQLite
  state ежедневного отчёта и content-addressed набор настроенных Docker images.
- Объект `READY` создаётся последним, после проверки всех артефактов. Не считать
  запуск успешным только по upload complete или наличию папки в S3.
- PG-архивы полностью декодируются; ежедневная проверка не выдаётся за реальное
  восстановление БД. Реальный restore проверяется отдельно при миграциях/DR rehearsal.
- Удаления старых резервных копий нет. Удаляются только новые staging-файлы после
  их успешного encrypted readback; при ошибке staging и private log сохраняются.
- Таймер: 03:30 МСК с задержкой до5 минут. До production ACTIVE marker не запускать.
- Состояние: `sudo python3 /opt/team-activity-prod/tools/backup.py --status`.

Восстановление: получить вне сервера crypt config; расшифровать выбранный завершённый
набор, сверить manifest SHA256, загрузить images; восстановить roles/DB в новый PG16
с bootstrap user `activity_admin`. Убрать только дублирующий `CREATE ROLE activity_admin`
из globals, сохранив ALTER/GRANT/GRANTED BY. Восстановить app files, затем online SQLite
snapshots поверх исходных путей. До запуска writers проверить ACL/количества/хеши.
Тестовые volumes и исторические архивы не удалять ради восстановления production.
