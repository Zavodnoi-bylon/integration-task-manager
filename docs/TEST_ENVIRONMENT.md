# Тестовый Task Manager — проверено 25 декабря 2026

Единственный действующий тестовый бот — **[@experementa1_bot](https://t.me/experementa1_bot)**.
Он работает рядом с боевыми ботами на VM1000, в отдельном Compose, с отдельной БД.
Открывать через `/start` и кнопку Mini App в меню бота. Текущий профиль — **Mephisto**.
Доступ пока только у владельца. Старое сообщение о полном отключении стенда с 3 декабря
заменено этой инструкцией; прежние данные сохранены отдельно.

## Адреса и изоляция

| Объект | Действующее значение |
|---|---|
| VM / SSH alias | `task-manager-test` / VM1000, пользователь `ubuntu`, sudo |
| Mini App | `https://team-activity.wisd.me/test/` |
| Deployment | `/opt/task-manager-test` |
| Private Compose | `/opt/task-manager-test/compose.private.json` |
| Compose project | `corporate-task-manager-test` |
| Активные сервисы | `postgres`, `web`, `bot`, `worker` |
| Web host port | `127.0.0.1:8771` → container `8000` |
| БД | `task_manager_staging_20261219`, миграции до `0026` |
| PostgreSQL | `corporate-task-manager-test-postgres-1`, host port не опубликован |
| DB role | `task_manager_test_app`, ограниченные runtime-права, без superuser |
| Cookie | `task_manager_test_session`, Path `/test`, Secure / HttpOnly |
| Сети | отдельные `corporate-task-manager-test_database` и `_egress` |
| Текущий release web | `/opt/task-manager-test/releases/offer-builder-20261225` |
| Приватные квитанции и rollback | `/opt/task-manager-test/ops/revive-20261219` |

Рабочие `activity_trial`, роли и allowlist production не подключены к тестовым
приложениям. Из production взяты схема и справочники; реальные пользователи,
задачи, комментарии и черновики не копировались. На момент smoke: 0 тикетов,
два синтетических черновика для проверки удаления, outbox пуст. Эти количества
могут измениться после пользовательских тестов; не сбрасывать их автоматически.

## Что включено

Создание задач и Destination, сохранение и восстановление черновиков, поиск,
каталог рекламодателей, Telegram-вход и отдельные сессии. В web установлена
подготовленная правка удаления: подтверждение внутри формы вместо системного
диалога; неинтерактивное уведомление пропускает клики. Владелец подтвердил
19 декабря на настоящем Telegram Desktop: после удаления список работает.
По его разрешению тот же frontend применён только в production Mephisto.

Каталог — проверенный снимок: Kalisto 200, Mephisto 143 записи на момент установки.
Автоматической синхронизации рекламодателей нет: `advertiser-sync` исключён из
активного Compose, старый остановленный контейнер имеет restart=no. Кнопка ручного
обновления не подключена к отдельному AIO-потребителю. Для проверки самой синхронизации
нужна отдельная настройка тестового consumer, без запуска старой копии sync.
Explorer/«Сводка» отключены (`ANALYTICS_URL` пуст, `ANALYTICS_COMPACT_ENABLED=false`).
Тестовый профиль нельзя выбирать из клиента. Проверки TA проводить на этом же
боте после явной серверной перенастройки профиля; второй тестовый бот не запускать.
Генерация оффера при пользовательском тесте использует настроенного провайдера;
автономные модельные или AIO-запуски не добавлены.

## Проверка состояния

С ПК, с существующим SSH config:

```powershell
ssh -F C:/Users/Судак/.ssh/config task-manager-test
```

На VM:

```bash
sudo -n docker compose -f /opt/task-manager-test/compose.private.json config --quiet
sudo -n docker compose -f /opt/task-manager-test/compose.private.json ps
curl -fsS http://127.0.0.1:8771/healthz
curl -fsS https://team-activity.wisd.me/test/healthz
```

Ожидаются четыре running-сервиса; postgres/web/worker healthy, bot работает
в polling. Health возвращает `profile=mephisto`; API без Telegram-сессии — 401,
неодобренный Telegram ID — 403. Обычная вкладка сайта не заменяет вход из Telegram.
Не печатать private Compose, DSN, токены, cookies или тексты форм в Git/чат.

## Версии и порядок обновления

Канонический исходник:
`C:\Users\Судак\PycharmProjects\Integration_task_manager\integration-task-manager`.
Исторический `/opt/task-manager-test/source` не является текущим release или
автоматически обновляемым checkout.

- Web `dest-bot-miniapp:test-20261225-builder-1bd886dadb9b` добавляет конструктор и сохраняет защиту CAP.
  Он собран на основе `dest-bot-miniapp:test-20261222-postback-message` с копированием сообщения.
  Предыдущий образ `dest-bot-miniapp:test-20261222-postback-copy` основан на
  `dest-bot-miniapp:test-20261219-cap-naming`, который включает [формат CAP](MEPHISTO_CAP_NAMING_TEST_20261219.md) поверх
  `dest-bot-miniapp:test-20261219-inline-confirm`. В основе была production-сборка
  Mephisto плюс только `index.html`, `assets/app.js`, `assets/styles.css` правки удаления.
- Bot: `integration-task-manager:test-20261219-safe-runtime`, актуальный tracked
  канонический код. Только здесь зависимости обновлены до aiogram 3.34.0,
  aiohttp 3.14.4, python-dotenv 1.2.4; production core не пересобирался.
- Worker: сохранён production-образ outbox-worker без изменений.

Сначала локальная проверка, затем только нужный test service, затем проверка
в Telegram. Сохранять текущие image/config и свежий дамп именно тестовой БД перед
её изменением. Производственное продвижение — в пределах отдельной фактической
авторизации владельца. Один токен — один polling process. Не использовать порт8000
на хосте и не поднимать старый Compose из архива: там production.

Тестовая БД живёт в сохранённом PG volume `corporate-task-manager-test_postgres-data`.
Старые БД и `/opt/test-server-rescue/20261203` сохранены, но это исторические данные,
а не текущая база. Отдельный S3 backup этой новой тестовой БД не настраивался;
не считать production S3 backup её резервной копией. `@testmaniken_bot` архивный,
не запускать. Прежний тестовый VPS не нужен для работы или отката.

## Proxy и откат

В существующий `/opt/team-activity-prod/Caddyfile` добавлен только `/test/` route
на 127.0.0.1:8771. Конфигурация проверена и применена без пересоздания Caddy.
На этой VM Caddy 2.11.7 с выключенным admin API: штатный reload через API недоступен.
Для текущего процесса, запущенного `caddy run --config ... --adapter caddyfile`,
применён документированный SIGUSR1; перед будущим использованием проверить версию
и способ запуска. Bind-mounted Caddyfile редактировать на месте, сохраняя inode.

Откат теста: остановить только test `bot worker web`, сохранить БД/volume; при
необходимости убрать только `/test/` route и восстановить тестовое меню из приватной
копии. Перед откатом общего Caddyfile проверить чужие изменения. Не восстанавливать
production БД, не перезапускать боевых ботов и не поднимать старую конфигурацию8000.

## Конструктор Destination

Включён только на тестовом web для профиля Mephisto. По умолчанию флаг
`MEPHISTO_OFFER_BUILDER_ENABLED` выключен. Сборка `3096c69` в GitHub.
Путь проверки — Создать → Destination → Разобрать оффер → Передать в работу.
Проверить также открытие пересланного сообщения из черновиков.

- Одна заявка содержит до 20 пронумерованных ссылок и до 50 дестов. Один ленд
  может использоваться повторно. При разных CAP оставить верхнее поле пустым.
- Комментарий помогает разобрать оффер. Важный комментарий виден технарю.
  Ссылки в тексте заменяются номерами перед вызовом модели. Сервер проверяет
  URL и параметры рекламодателя. Повторная проверка правок обходится без модели.
- Автор новой заявки может изменить десты через историю версий. Сохранение меняет
  текущую версию, пишет комментарий и ставит уведомление технарям в очередь.
  Закрытая задача возвращается в работу. Устаревшую версию нельзя закрыть.
- Интерфейс и API проверены на синтетике, в том числе на 10 GEO с одной ссылкой.
  PostgreSQL проверена в отдельном временном контейнере без сети. Реальный разбор
  и доставку Telegram предстоит проверить владельцу в тестовом боте.

В PostgreSQL сохранены исходные `destination_results`, версии в `ticket_events.metadata`
и текущие результаты правок в `tickets.metadata.current_destinations`. Миграций нет.
При необходимости откатить только test web, используя `before.private.json` из
каталога выпуска и сохранив последующие изменения конфигурации. Если уже есть
правки, прежняя сборка покажет исходные результаты. До возврата совместимой версии
не завершать отредактированные задачи. БД при откате не восстанавливать из копии.

## Прокрутка над CAP

25 декабря в тестовой Mini App обновлён только web. В новой заявке и в черновике
при прокрутке над CAP фокус уходит с поля, а страница или окно продолжает прокручиваться.
Ввод числа, стрелки и выбор категории работают по-прежнему. В репозитории Task Manager
изменены `services/task-miniapp/src/dest_miniapp/web/assets/app.js` и
`services/task-miniapp/tests/cap_wheel.test.cjs`.

В изолированном Chrome до исправления значение 50 менялось на 49 или 51.
После исправления в обоих профилях оно сохранялось при прокрутке вверх и вниз.
Прошли 139 тестов Node и 21 проверка интерфейса Python. Повторная проверка JS
с тестового адреса прошла для обеих форм. HTTPS health 200, анонимный запрос
черновиков 401. Остальные 18 контейнеров без изменений. Проверка в Telegram Desktop
и выпуск в рабочие Mini App остаются отдельными шагами.

Для отката сверить текущую конфигурацию с закрытой копией выпуска, вернуть
только образ web на `dest-bot-miniapp:test-20261222-postback-message` и
пересоздать только тестовый web.

## Копирование постбэков

22 декабря 2026 года на VM1000 обновлён только тестовый web, профиль Mephisto.
Название раздела разворачивает и сворачивает шаблон. Подпись «Скопировать всё
сообщение» и сам текст образуют одну кнопку. Нажатие в любом месте, включая URL,
копирует исходную строку шаблона из API. Заголовок раздела и подпись кнопки
в буфер не попадают. Ссылки не открываются.

В репозитории Task Manager под `services/task-miniapp/` задействованы
`src/dest_miniapp/web/assets/app.js`, `src/dest_miniapp/web/assets/styles.css`
и `tests/postback_copy.test.cjs`. Шаблоны, API и доступы не менялись.

- Прошли 136 тестов Node и 24 теста Python. В изолированном Chromium проверены
  три шаблона на ширинах 320, 390 и 800 пикселей. При нажатиях на подпись, начало,
  каждую ссылку и конец текста, а также при повторном открытии и резервном
  копировании все 156 записей в тестовый буфер совпали с сообщениями целиком.
- HTTPS и проверка состояния вернули 200, оба файла совпали с проверенной
  сборкой по SHA-256. Без сессии API постбэков вернул 401. Остальные 18
  запущенных контейнеров не изменились. Проверка владельцем в Telegram и выпуск
  на рабочие профили остаются отдельными шагами.
- Для отката только тестового web сверить конфигурацию с закрытой копией
  в каталоге выпуска и вернуть `dest-bot-miniapp:test-20261222-postback-copy`.
  В этой предыдущей версии по нажатию копировался один URL.

## Карта файлов

| Назначение | Файл |
|---|---|
| Эксплуатация | этот документ |
| Конструктор и история | `offer_builder.py`, `offer_revisions.py`, `web/assets/offer-builder.js` и `offer-builder.css` в `services/task-miniapp/src/dest_miniapp` |
| Проверка и откат конструктора | `releases/offer-builder-20261225/{VERIFIED.json,before.private.json}` на VM |
| Прокрутка над CAP и откат | `releases/20261225-cap-wheel/{image,VERIFIED.json,before.private.json}` на VM |
| Квитанция развёртывания | [TEST_BOT_RESTORED_20261219](TEST_BOT_RESTORED_20261219.md) |
| Копирование постбэков и откат | `releases/20261222-postback-message/{image,VERIFIED.json,before.private.json}` на VM |
| Формат CAP и проверка web | `releases/20261219-cap-naming/{image,CHECKED.json,STAGED.json}` |
| Сборка и проверенная статика | `releases/20261219-inline-confirm/{Dockerfile,Dockerfile.bot,MANIFEST.json,web,code}` на VM |
| Текущая конфигурация | private `compose.private.json` на VM |
| Проверки/rollback | private `ops/revive-20261219/{VERIFIED.json,SMOKE_VERIFIED.json,Caddyfile.before.private,compose.before.private.json}` |

История прежнего стенда: [TEST_ENVIRONMENT_20261203.md](TEST_ENVIRONMENT_20261203.md).
