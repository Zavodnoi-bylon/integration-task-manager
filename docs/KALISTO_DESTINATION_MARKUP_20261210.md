# Kalisto: Destination не открывался — 10 декабря 2026

## Причина

В выпуске9декабря `44c8c82` JavaScript был перенесён из актуального checkout,
а HTML остался из прежнего Kalisto image. В нём отсутствовали6элементов опций
Mephisto (два контейнера и четыре checkbox). Общий обработчик переключения
`syncMephistoNaming` обращается к ним даже для отключения на Kalisto и выбрасывал
`TypeError: Cannot read properties of null (reading 'classList')`.
Радиокнопка Destination выбиралась, но поля обычной задачи оставались видимыми.
Такой же дефект затрагивал открытие Destination в черновике.

Причина подтверждена сравнением фактического production HTML с canonical HTML
и точным воспроизведением ошибки на старой разметке. Предыдущие JS tests
создавали заглушки для отсутствующих DOM elements и не обнаруживали этот дефект.

## Исправление

Опубликован совместимый `index.html` из того же canonical checkout, что и JS.
Меняется только `/usr/local/lib/python3.12/site-packages/dest_miniapp/web/index.html`.
Mephisto-only controls остаются скрытыми и disabled для Kalisto. В Kalisto не
добавлены новые пользовательские опции. JS/API/зависимости/права/БД не менялись.
Вчерашняя проверка результата после таймаута сохранена.

Canonical repo:
`C:\Users\Судак\PycharmProjects\Integration_task_manager\integration-task-manager`.
Commit `be0a2075f5753b3ff8d79e803e9d5f57a229393f`, branch
`codex/kalisto-create-result-recovery`; прежний checkpoint `b9b6deb`.
Новые source files:

- `services/task-miniapp/tests/destination_form_dom.test.cjs` — lookup по реально
  существующим элементам HTML, без создания фиктивных отсутствующих nodes.
- `deploy/releases/kalisto-form-markup-20261210/Dockerfile` — one-file overlay;
  локальный base tag должен указывать точно на исходный immutable image.

Использовать полный обычный miniapp build для следующих общих релизов; при
частичной сборке сверять совместимость HTML+JS и тестировать извлечённый HTML
фактического image. Одних SHA скриптов для проверки интерфейса недостаточно.

## Применение и проверки

VM1000 `task-manager-test`, `/opt/team-activity-prod/compose.private.json`.
В16:53:31МСК обновлён только `kalisto-web`.
Image `sha256:1f89550c42f57c81ff136179812a645ce83f580ff2bc0172b8e4e6ede5b3f1da`.
От base `b104e7396923` отличается ровно index.html; Env/Cmd/User и зависимости
совпали, полный resolved Compose отличается только image Kalisto.

-85frontend tests passed, JS syntax/diff check passed.
-3новых DOM tests на старом production HTML падают на точной причине инцидента,
  на исправленном HTML проходят: создание, черновик, изоляция Mephisto controls.
-Эти же3tests повторно прошли на публичном HTML, скачанном после выкладки.
  Реальная сессия пользовательского WebView вручную не управлялась.
-Свежий audit22packages/0vulnerabilities. Backend не менялся; новый PG restore
  для этой HTML-only правки не выполнялся.
-Live read-only smoke16:53:58МСК: health healthy/restarts0, tickets200,
  own form #128200, foreign404; Kalisto Explorer остаётся404.
-Публичный HTML200 содержит все6элементов, оба versioned JS SHA прежние и точные.
-Другие19контейнеров не изменились. DB writes0, Telegram test messages0.

Работающая Mini App должна быть полностью закрыта и открыта заново для HTML.

## Файлы выпуска и откат

Private receipts/Compose backup:
`/opt/team-activity-prod/changes/kalisto-form-markup-20261210/`
(`PREPARED.json`, `APPLIED.json`, `VERIFIED.json`).
Build/log/audit: `/opt/team-activity-prod/build/kalisto-form-markup-20261210/`.
Секретные конфиги не копировать в Git и чат.

Откатить только image `kalisto-web` на b104e7396923 можно с тем же private Compose
и `up -d --no-deps --no-build --wait kalisto-web`, но это вернёт описанную поломку
Destination. Не восстанавливать весь старый Compose поверх более поздних изменений
других сервисов и не откатывать БД. Данные этим выпуском не изменялись.
