# Копирование нейминга и URL — оба Mini App, 10 декабря 2026

## Поведение

В каждом структурированном результате Destination название и URL стали отдельными
кликабельными областями. Нажатие копирует полное исходное значение поля, без
подписей, обратных кавычек и переносов, добавленных вёрсткой. Исходные пробелы,
Unicode, параметры URL, макросы и percent-encoding сохраняются без изменений.
Для нескольких дестов каждая пара относится только к своей строке результатов.

Вид: лёгкая подложка, существующий размер шрифта, ширина карточки, без иконок.
Нативный button поддерживает клавиатуру и focus-visible. Подтверждения:
«Нейминг скопирован» / «Ссылка скопирована». При отказе буфера нет ложного успеха.
Clipboard API имеет WebView fallback с временным readonly textarea, восстановлением
выделения, фокуса и scroll. CSS-класс временного элемента совместим с CSP;
inline styles/scripts и чтение буфера не добавлялись. URL не открывается нажатием.

Обычные задачи и неструктурированный fallback description сохраняют прежний вид.
Дополнительных API/OR-запросов и изменений данных для копирования не требуется.

## Источник и точная сборка

Canonical repo:
`C:\Users\Судак\PycharmProjects\Integration_task_manager\integration-task-manager`.
Commit `692a66a0cf8944dc6ca9da7b45c1dc0e4ec31a50`, branch
`codex/kalisto-create-result-recovery`; предыдущий checkpoint `70d44c4`.
Git push в этом выпуске не выполнялся.

Изменены `services/task-miniapp/src/dest_miniapp/web/assets/app.js` и `styles.css`;
добавлены `tests/destination_copy.test.cjs`,
`deploy/releases/destination-copy-20261210/{Dockerfile,patch_public_assets.py}`.

Существующие Kalisto и Mephisto имели разные версии JS/CSS. Одинаковая целевая
правка применена к публичным файлам каждого собственного baseline, без переноса
вчерашних Kalisto-only recovery функций в Mephisto. Для каждой сборки сравнение
всех package hashes доказало изменение только app.js/styles.css. HTML, API,
form-drafts.js, Cmd/User/Env/Healthcheck и зависимости сохранены. Обычная будущая
полная сборка берёт актуальный canonical checkout целиком.

## Production

VM1000, SSH `task-manager-test`, `/opt/team-activity-prod/compose.private.json`.
Применено10декабря18:22:26МСК только к kalisto-web и mephisto-web.
Оба healthy/restarts0; остальные18контейнеров по ID/image/start/restarts прежние.
Workers, Telegram polling, права, БД, рассылки и мониторинги не менялись.

| Профиль | Текущий image | Предыдущий image |
|---|---|---|
| Kalisto | `sha256:d828cce06919d29f31272b2ff6d6512e6c872fc4192a8cce3ac204e926d4128e` | `sha256:1f89550c42f57c81ff136179812a645ce83f580ff2bc0172b8e4e6ede5b3f1da` |
| Mephisto | `sha256:adfd1bac15950dbe1347e97dbe4d03e9df95043f9a7ba09132e0c0df5e53579e` | `sha256:beb253a7c858b1b8121005c3a97ce8918bcd29e0ee481adb0692de69e5be49f7` |

Private receipts/checkpoint:
`/opt/team-activity-prod/changes/destination-copy-20261210/`
(`PREPARED.json`, `APPLIED.json`, `VERIFIED.json`, private Compose before/candidate).
Build/audit каждого image:
`/opt/team-activity-prod/build/destination-copy-20261210/{kalisto,mephisto}/`.
На ПК синтетические fixtures/screenshots/tests:
`.work/destination-copy-20261210/`. Приватные Compose/logs не выводить в чат/Git.

## Проверка и ограничения

-92Node frontend tests для Kalisto,84для текущей Mephisto ветки — passed;
  в каждом7новых copy tests и3DOM tests переключения формы. Ещё8recovery tests
  существуют только у Kalisto, поскольку та правка не выкатывалась в Mephisto.
-Повтор этих наборов на скачанных опубликованных HTML/JS/CSS также прошёл.
-Проверены полные значения без DOM-фрагментов, два ленда, escaping, native/fallback
  success/failure, отсутствие ложного успеха, фокус/выделение/scroll.
-Реальный изолированный Chromium: viewport320/390/720 для обоих профилей,4copy
  buttons, все в границах карточек, горизонтального overflow нет. Скриншоты
  осмотрены; системный буфер пользователя тестом не менялся.
-JS syntax, Ruff release patch, diff check; свежий audit каждого image22packages,
  найденных уязвимостей0. Новые библиотеки не добавлялись.
-Live read-only smoke18:23:52МСК: me/tickets/advertisers200 у обоих; Kalisto
  Explorer выключен, существующие Mephisto Explorer/compact права сохранены.
  Публичные versioned JS/CSS SHA совпали; предыдущий HTML contract исправен.
-Backend/схема не менялись, новый PG restore не нужен. Production DB writes0,
  Telegram sends0. Копирование на реальных пользовательских Telegram WebView
  после выкладки ещё не подтверждено пользователем.

Для загрузки новых файлов закрыть и заново открыть Mini App.

## Откат

Из текущего private Compose заменить только images двух web-сервисов на предыдущие
из таблицы; проверить, что нет более поздних изменений. Затем выполнить
`docker compose -f /opt/team-activity-prod/compose.private.json up -d --no-deps --no-build --wait kalisto-web mephisto-web`.
Не восстанавливать весь старый Compose поверх новых настроек других сервисов;
БД не откатывать.
