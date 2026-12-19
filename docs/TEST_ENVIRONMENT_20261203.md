# Историческая инструкция: до восстановления 19 декабря 2026

Текущий стенд: [TEST_ENVIRONMENT.md](TEST_ENVIRONMENT.md). Команды ниже не выполнять как текущие.

> Production switched on 3 December 2026, 19:45 Moscow.
> VM task-manager-test (1000), SSH task-manager-test/ubuntu/sudo.
> Active Compose: /opt/team-activity-prod/compose.private.json (root0600).
> Kalisto https://team-activity.wisd.me/kalisto/; Mephisto /mephisto/; analytics /lead/.
> Test @experementa1_bot and its five services are STOPPED with data preserved.
> Do not start the old test Compose: port8000 belongs to production.
> Source VPS172.105.249.196 retains independent utilities; its core/PG are stopped.
> Operational map: deploy/corporate-prod/README.md and Explorer docs/TASK_MANAGER_PRODUCTION.md.

# Тестовый Task Manager в корпоративном облаке

Актуальная эксплуатационная инструкция с 3 декабря 2026. Единственный тестовый
вход Task Manager — **[@experementa1_bot](https://t.me/experementa1_bot)**,
backend profile **`mephisto`**. Это отдельный от production стенд.

## Адреса и файлы

| Что | Текущее значение |
|---|---|
| Облако | `adtech-cloud.jioso.me` |
| VM | `task-manager-test`, ID `1000`, Ubuntu 24.04 + Docker, 2 vCPU / 4 GiB / 40 GiB |
| Mini App | `https://task-manager-test.wisd.me/` |
| SSH alias | `task-manager-test` |
| SSH hostname / пользователь | `vm-18ba25.wisd.me` / `ubuntu` |
| Внутренний адрес VM | `10.77.1.10`; не использовать вместо публичного Mini App URL |
| SSH config на ПК | `C:\Users\Судак\.ssh\config`; cloudflared ProxyCommand уже настроен |
| Deployment root | `/opt/task-manager-test` |
| Source | `/opt/task-manager-test/source` |
| Private Compose и runtime env | `/opt/task-manager-test/compose.private.json`, поля `services.*.environment` |
| Compose project | `corporate-task-manager-test` |
| Сервисы | `postgres`, `web`, `bot`, `worker`, `advertiser-sync` |
| Рабочая тестовая БД | `task_manager_staging_20261203`, schema `0020` на момент переноса |
| PostgreSQL container | `corporate-task-manager-test-postgres-1`; host port не опубликован |
| Архив для восстановления | `/opt/test-server-rescue/20261203`, проверенный `VERIFIED.json` |

Корень deployment и private Compose доступны через sudo; каталог 0700, private
файлы 0600. Не печатать Compose/environment, DSN, ключи и токены в чат или Git.
Отдельных активных `kalisto.env`/`mephisto.env` на этой VM для управления стендом нет:
источник runtime-конфигурации — private Compose.

## Подключение и безопасная проверка

С Windows, используя существующий конфиг:

```powershell
ssh -F C:/Users/Судак/.ssh/config task-manager-test
```

Если Cloudflare Access запросит вход, пройти корпоративную авторизацию. Не менять
SSH hostname, ключ или бот-токен ради сбоя SSO. Проверять собственное соединение.

На VM:

```bash
sudo -n docker compose -f /opt/task-manager-test/compose.private.json config --quiet
sudo -n docker compose -f /opt/task-manager-test/compose.private.json ps
curl -fsS http://127.0.0.1:8000/healthz
```

Ожидается `profile=mephisto`, пять running-сервисов, healthy у `postgres`, `web`
и `worker`, отсутствие неожиданных перезапусков. Для открытия Mini App использовать
кнопку в Telegram-боте: обычная вкладка сайта не заменяет Telegram-аутентификацию.

## Обновления

Код готовить локально в
`C:\Users\Судак\PycharmProjects\Integration_task_manager\integration-task-manager`.
Перед обновлением сохранить конфигурацию/image и свежий дамп рабочей тестовой БД,
проверить изменённый код, затем применять только затронутые сервисы этого Compose.
Сохранить действующие роли, allowlist и разделение профилей. Одновременно может
работать только один polling process с токеном `@experementa1_bot`.

Путь `/opt/task-manager-test/source` — перенесённый тестовый snapshot, а не автоматически
обновляющийся Git checkout. Перенос не включал обновление до production-кода:
bot image `integration-task-manager:staging-mephisto-buyers-abf43b0`, web/worker
`dest-bot-miniapp:staging-mephisto-buyers-abf43b0`, sync
`integration-task-manager:20261120-kalisto-comments-0aac028`.
Фактические версии перед новой операцией проверить заново.

Production Kalisto/Mephisto — отдельная площадка. Работа над этим тестовым стендом
сама по себе не означает обновление production. `@testmaniken_bot` — отдельная
тестовая аналитика: по решению владельца сохранена только архивом, здесь не запущена.

## БД и восстановление

Приложения используют **`task_manager_staging_20261203`**. Сохранённая репетиционная
БД `task_manager_staging` и начальный `POSTGRES_DB` PG-контейнера не определяют
текущую БД приложений. Не подменять её production-БД `activity_trial`.

Все 11 прежних тестовых тикетов сохранены с профилем Kalisto. Активный тестовый бот
работает с Mephisto, где на момент переноса было 0 тикетов. Не менять `profile_key`
или авторов ради отображения старых тестов в другом профиле.

Для восстановления использовать свежий backup облачного deployment и проверенный
архив `/opt/test-server-rescue/20261203`: источники, configs, images, роли и дампы.
SHA256 всех 10 payload files совпали; обе БД восстановлены проверочно, count/hash
27 таблиц совпали. Исторический backup старого ПК сохранён зашифрованным без
расшифровки. Ночные VM backups включены.

Прежний VPS выведен из тестового контура: его доступность, IP, SSH aliases,
каталоги, quick tunnels и старые контейнеры не являются частью текущего запуска
или обязательным способом отката. Возвращать бота на прежнюю площадку не нужно.
