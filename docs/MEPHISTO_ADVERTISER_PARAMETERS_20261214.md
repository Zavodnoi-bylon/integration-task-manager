# Mephisto: параметры рекламодателя — 14 декабря 2026

Выпущено 11:34 МСК только в `dest-bot-miniapp-mephisto-web-1` на VM1000.
В «Инструментах», после Postbacks и перед справкой, появился блок
**«Параметры рекламодателя»**: поиск, полный список и копирование всего значения
по нажатию. При отсутствии значения показывается «Параметры не заданы».
Ручного обновления AIO в этом блоке нет.

Источник — существующий профильный `ticketing.advertiser_catalog`, через
`AdvertiserCatalog`. Фоновая синхронизация не менялась. Browser обращается только
к своему backend. Новый GET `/api/advertisers/{key}/url-parameters` возвращает
только key/name/url_parameters. Профиль фиксируется backend; Kalisto получает404,
buyer403, без сессии401. Внутренние заметки и служебные политики не выдаются.
Новая форма, черновики и их рекламодатель не меняются при выборе в инструментах.

## Исходники и точный выпуск

Канонический Task Manager repo: code `dbf873f`, ветка
`codex/kalisto-create-result-recovery`. Git push не выполнялся.

- `services/task-miniapp/src/dest_miniapp/{api,canonical,dto,gateway}.py`;
- `web/index.html`, `web/assets/{app.js,styles.css}`;
- `tests/test_advertiser_tails.py`, `advertiser_tails.test.cjs`, существующая
  проверка третьего disabled placeholder в `test_ui_assets.py`;
- `deploy/releases/mephisto-advertiser-parameters-20261214/`: patch script,
  Dockerfile, baseline comparison runner.

Production image:
`sha256:25315067cbd81094ef8c2719ff362c294e62fdd69754f10b04e524db0ffd47d9`.
Прежний image для rollback:
`sha256:adfd1bac15950dbe1347e97dbe4d03e9df95043f9a7ba09132e0c0df5e53579e`.
Overlay меняет только7файлов установленного Mini App; весь прежний base и его
зависимости сохранены. Никаких env/ACL/схемы/данных/таймеров/ботов/workers изменений.
Другие19контейнеров, включая Kalisto, не менялись. Mephisto healthy/restarts0.

## Проверки и ограничения

- Канонический текущий код: **208/208 Python**, **99/99 Node**, Ruff E9/F и JS syntax.
- Изолированный Linux-кандидат на действующем baseline: **206/208**; два теста
  `FormRecoveryApiTests` относятся к более новому Kalisto-only API восстановления
  формы, которого в исходном Mephisto нет. Оба падения воспроизведены на неизменённом
  baseline. Тесты не удалялись/не отключались; новых failures/errors0.
- **65/65 Node** на точных файлах Mephisto overlay, включая новую функцию,
  clipboard, поиск всех страниц, права, сессии и навигацию.
- Fresh pip-audit:21PyPI packages/0known vulnerabilities; собственный
  `dest-bot-miniapp` проверяется исходниками, отсутствует на PyPI. Библиотеки не менялись.
- Реальный каталог139/139непустых параметров; точное совпадение с SQL у4рекламодателей,
  включая Reconnect. Проверка через настоящий gateway/API с эфемерной сессией в памяти
  и PostgreSQL `default_transaction_read_only=on`; DBwrites/AIO/Telegram calls0.
- Chromium: поиск Reconnect за пределами первой страницы, отображение и копирование.
  Блок помещается на320/390/720; на390/720нет горизонтального overflow страницы.
  На320существующее глобальное body min-width320с классическим scrollbar даёт15px;
  сам новый блок помещается, глобальная верстка не менялась.
- Actual running origin: index200, новый markup присутствует, новый endpoint без
  авторизации401. Реальный вход пользователя из Telegram отдельно не воспроизводился.

Локальная страница проверки компоновки использовала явные synthetic fixtures и
длинную строку `x`, что владелец заметил в открытом браузере. Это не данные AIO.
Страница закрыта, локальный HTTP helper остановлен. Fixtures/preview не входят
ни в production context, ни в Git-коммит. В ответ API и production UI не добавляется
ни одного параметра: значение копируется целиком из каталога.

## Квитанции и откат

VM1000:

- `/opt/team-activity-prod/build/mephisto-advertiser-tails-20261214/`:
  source context, оба build logs, BUILT.json;
- `/opt/team-activity-prod/changes/mephisto-advertiser-tails-20261214/`:
  APPLIED.json, CATALOG_VERIFIED.json, AUDIT_VERIFIED.json,
  контейнерный snapshot и private Compose backup/candidate.

Рабочий `/opt/team-activity-prod/compose.private.json` root0600. Для отката
поменять **только image mephisto-web** на прежний immutable ID и пересоздать
только этот сервис с `--no-deps --no-build --wait`. Не восстанавливать целиком
старый Compose поверх более новых изменений и не откатывать БД.
