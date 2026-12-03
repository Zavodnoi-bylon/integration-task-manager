# Сортировка таблицы «Сводка»

В Mephisto заголовки «Создан», REG и FTD переключают сортировку всего списка
на стороне существующего Explorer compact API. ID и Dest остаются обычными заголовками.
Дополнительные значки и переключатели не добавляются.

Начальный порядок — created_at desc. Повторный клик по текущему столбцу меняет
asc/desc; выбор другого столбца начинает с desc. Смена порядка возвращает первую
страницу, выбранные период/рекламодатель/статус сохраняются. При переходе между
страницами сохраняется сортировка. Старый HTTP-ответ не заменяет более новый выбор;
ошибка показывается штатно, повтор запроса использует тот же порядок.

Обычные HTML button поддерживают клавиатуру. aria-sort у columnheader и доступное
название сообщают текущий и следующий порядок без визуальных иконок.

Карта файлов:

- `services/task-miniapp/src/dest_miniapp/web/assets/app.js`: состояние, обработчики,
  параметры sort/direction и доступные подписи;
- `services/task-miniapp/src/dest_miniapp/web/index.html`: три кнопки в заголовках;
- `services/task-miniapp/src/dest_miniapp/web/assets/styles.css`: кнопки без оформления,
  hover/focus, прежняя компактная сетка;
- `services/task-miniapp/tests/summary_sort.test.cjs`: сортировка за пределами первой
  страницы, числовой порядок, пагинация/фильтры, гонка ответов, ошибка/retry и допуск.

Проверено 3 декабря 2026: 64 Node tests, включая 6 новых; настоящий Chrome на
320/390/1280 px — по 10 UI-проверок и клавиатурное переключение, без горизонтального
overflow. Браузерные проверки используют явные локальные fixtures, к production API
не обращаются. Рабочий интерфейс продолжает использовать реальные данные Explorer.

Публикация предназначена только для mephisto-web. Достаточно слоя с тремя frontend
файлами поверх текущего production image; зависимости, backend, миграции, БД,
Telegram-боты и worker менять не требуется. Перед публикацией сверяются исходные
хеши трёх файлов и сохраняются runtime/source/image для отката.

## Проверено в production — 3 декабря 2026, 08:08 МСК

Code b51c187, image dest-bot-miniapp:20261203-summary-sort-b51c187, source:
`/home/teamactivity/integration-task-manager/releases/20261203Tsummary-sort-b51c187`.
Слой содержит только три frontend-файла поверх session-identity-f356676. Два Linux
asset-version теста прошли. Production API подтвердил все шесть направлений на
36 реальных дестах периода 01–03 декабря, порядок между страницами и Explorer handoff.
Обновлён только mephisto-web, healthy/restarts=0; остальные 14 контейнеров сохранили
ID/image/restarts. Profile env совпал с прежним. БД/schema и Explorer не менялись.

Source-mephisto указывает на новый release, общий source оставлен прежним.
В runtime.env добавлен MEPHISTO_IMAGE_TAG; worker не перезапускался и продолжает
использовать прежний image (изменение frontend не требует обновлять worker).
Backup/receipts: `/home/teamactivity/maintenance/summary-sort-b51c187/`:
`verified.json`, `live-smoke-verified.json`, `runtime-before.private.env`,
`aliases-before.json`, `containers-before.private.json`. Private файлы не печатать.
Для отката вернуть runtime/source-mephisto из backup и пересоздать только
mephisto-web на прежнем image с --no-deps. Backend и БД не откатываются.
