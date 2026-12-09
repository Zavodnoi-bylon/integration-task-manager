# Production Mephisto → облачный Explorer, 9 декабря 2026

Применено и проверено 9 декабря в 11:02 МСК. Текущий Explorer:
https://explorer.wisd.me. Не возвращать старый sslip.io origin из env/backup.

В /opt/team-activity-prod/compose.private.json на VM1000 изменены только origin
ANALYTICS_URL и ANALYTICS_COMPACT_BASE_URL у mephisto-web и mephisto-worker.
Пути URL, подписи, issuer/bot/profile, allowlist, TTL, feature flags и образы
сохранены. Пересозданы только эти два сервиса: healthy/restarts0. Остальные
18 контейнеров неизменны, тестовый бот не запускался. Отдельного revoke URL
в ботах нет; Explorer обслуживает свои auth/revoke маршруты.

Перед переключением собственным SSH подтверждены DATA_VERIFIED=true и
READY_FOR_BOT_URL_SWITCH на explorer-prod. Получен отдельный green light
после свежего ingest и проверенной резервной копии Explorer.

Проверки на actual deployed image/settings: in-process same-origin API →
настоящий HTTPS нового Explorer. Summary/list200, tenant theraw; за1–9декабря
73created/36launched/37not_launched, REG5624/FTD1160. Mart07:57UTC после
sourcefreeze. Каждый compact запрос использует свежий JWT TTL<=300 секунд,
токены не сохраняются и не выводятся. Подписанный handoff, публичный launch,
обмен и проверка Explorer-сессии —200; cookie Secure/HttpOnly/15дней.
Только созданная smoke-сессия завершена logout200. БД ботов только читалась,
пользователи, тикеты и бот-сессии не менялись. Telegram UI вручную не проверялся.

Kalisto/TA: Explorer URL/compact/allowlist в web пусты/выключены, links{},
analytics endpoints404, ordinary tickets200, capability создания сохранена.
Исторические analytics env worker не используются outbox-циклом; не брать
их для восстановления Explorer-настроек Kalisto web.

Приватные backup/receipts/rollback на VM1000:
/opt/team-activity-prod/changes/explorer-cloud-20261209/
compose.before.private.json, compose.ready.private.json, PREPARED.json,
APPLIED.json, SMOKE_VERIFIED.json, KALISTO_VERIFIED.json, switch_urls.py.
Конфигурации содержат секреты: root0600, каталог0700; не печатать/не класть в Git.

Для отката: sudo python3 /opt/team-activity-prod/changes/explorer-cloud-20261209/switch_urls.py rollback
Возвращаются только два прежних URL у двух сервисов, остальные текущие настройки
сохраняются, БД не восстанавливается. Откат не выполнялся. Повторный apply не нужен.
