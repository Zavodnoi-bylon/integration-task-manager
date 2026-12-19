# Приватные черновики форм Destination

Сначала состояние до реализации зафиксировано коммитом `3fe44cf`.
Общий код применяется к Mini App Kalisto и Mephisto; обычные задачи и Telegram
intake пересланных сообщений сохраняют прежний flow.

## Поведение

Заполненный Destination при переходе из создания сохраняется отдельной записью
в существующем личном списке черновиков. После подтверждения сохранения форма
сбрасывается. Открытие черновика восстанавливает отдельные поля, переключатели,
ручной нейминг, незаконченные/пустые строки лендов и значения выключенных полей.
Редактирование обновляет тот же черновик. Пустые значения по умолчанию не создают
черновик. Передача в работу использует существующий атомарный draft submit.

Автосохранение после ввода (600 ms), сохранение перед Back/переходом/закрытием
редактора. При скрытии WebView инициируется сохранение и выход; pagehide делает
последнюю попытку. Ошибка обычного сохранения оставляет форму и её данные.
API/OR/AIO для обработки оффера во время сохранения не вызываются.

Внезапное завершение процесса не позволяет браузеру дождаться HTTP. Поэтому
IndexedDB содержит только очередь ещё открытых/неподтверждённых форм, без cookie,
initData и CSRF. Очередь изолирована authenticated session_context + profile;
после нового открытия она переносится в PostgreSQL, новая форма остаётся пустой.
При недоступном browser storage онлайн-сохранение продолжает работать; мгновенное
закрытие до записи в любое хранилище не даёт абсолютной гарантии сохранения.

## Данные и доступ

`0024_destination_form_drafts.sql`: добавляет form_id UUID и form_state JSONB к
ticketing.ticket_drafts. Origin constraint разделяет форму и пересланное сообщение;
source_body оригинальной пересылки остаётся обязательным и неизменным. Поля
источника Telegram у UI формы NULL, source_body пустой, поддельного сообщения нет.
JSONB хранит типизированный snapshot незавершённых значений, включая невалидные
ещё числа/пустой custom; проверка готовой заявки остаётся в существующем submit.
Существующие grants и version trigger не меняются.

POST /api/drafts/form: UUID формы + expected_version (0 для первого сохранения),
form_state. UUID уникален внутри (profile, author), повтор идентичного snapshot
возвращает ту же запись без bump версии. Другой snapshot требует актуальную CAS
версию. POST /api/drafts/{id}/form делает то же для существующего личного черновика.
Только cookie/CSRF, текущие membership/admission/role. Profile/author из клиента не
принимаются; покупатели Mephisto не получают Destination или доступ к draft API.
Закрытый/отправленный draft нельзя возродить повтором autosave.

Каждое устройство создаёт свою форму UUID. При изменении одного draft с двух
устройств устаревшее сохранение/submit/delete блокируется. Последовательная очередь
дожидается текущей записи, затем сохраняет последний ввод. Неизвестный результат
HTTP повторяется перед последующими изменениями; не создаёт второй draft. Конфликт
сохраняет локальную копию для просмотра/копирования, не перезаписывает сервер.
После известного конфликта queue помечена blocked: даже новый запуск не повторяет
запись автоматически. Правки после конфликта также остаются в локальной копии.

## Карта файлов и проверок

Проверка кликов после удаления и CSS уведомлений: [MEPHISTO_DRAFT_DELETE_UI_20261218](MEPHISTO_DRAFT_DELETE_UI_20261218.md).

- dto.py: DestinationFormState, FormDraftSaveInput, DraftFormUpdateInput.
- canonical.py: создание/обновление, private actor/profile scope, locks/CAS/retry.
- api.py/gateway.py: authenticated/CSRF endpoints, общий submit с пустым body у TA.
- web/assets/form-drafts.js: последовательная очередь, IndexedDB outbox.
- web/assets/app.js: capture/restore, выходы, фон, конфликт, submit lifecycle.
- web/index.html: очередь подключена перед app.js, индикаторы сохранения.
- tests/form_autosave.test.cjs: overlap, lost response, conflict, storage failure.
- tests/integration/test_form_drafts.py: реальный PostgreSQL, два клиента одного
  аккаунта, частичные данные, пустые значения, повтор, CAS, submit, original evidence.
- tests/test_buyer_access.py: новые endpoint также закрыты для buyer.
- docs/faq/{kalisto,mephisto}/FAQ_CLIENT.md: краткая пользовательская инструкция.

Перед production обязательна проверка 0024 поверх восстановленного dump версии
0023, сохранности старых draft/прав/оригиналов и двух устройств. Миграция additive
для старого приложения: при откате image новые form drafts не открывать старым UI;
не удалять их и не восстанавливать production dump поверх новых рабочих изменений.

1 декабря опубликован code `4f3f2c6`, общий image
`dest-bot-miniapp:20261201-form-drafts-4f3f2c6`; четыре Mini App healthy,
schema 0024. Проверки: 185 unit/API + 2 schema, 52 PostgreSQL, 55 Node, 90 Chrome.
Release/backup receipt: `/home/teamactivity/maintenance/form-drafts-4f3f2c6/verified.json`.
