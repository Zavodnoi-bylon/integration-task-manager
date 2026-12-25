**25 декабря 2026, 17:19 МСК. Конструктор и история в рабочем Мефисто.**
Включены разбор офферов, предпросмотр, правки автора и сравнение версий.
Обновлён только `mephisto-web`. Проверены PostgreSQL в изоляции, браузер,
состояние сервиса и HTTPS. [Проверки и откат](MEPHISTO_OFFERS_RELEASE_20261225.md#конструктор-destination-и-история-правок-mephisto).

**25 декабря 2026. Изменения дестов в истории тестового Mephisto.**
Только web @experementa1_bot, сборка `f29a959`. В истории отображаются
изменённые поля, добавленные и удалённые десты. Полная версия раскрывается отдельно.
Проверены существующие версии в режиме чтения, отдельная PostgreSQL, браузер
на ширине 360 и 960 пикселей, HTTPS и версии ресурсов. Данные не менялись.
[Проверка и откат](TEST_ENVIRONMENT.md#конструктор-destination).

**25 декабря 2026. Проверка конструктора на тестовом Mephisto.**
Только web @experementa1_bot, сборка `a1cf79a`. Номера ссылок исключены
из нейминга, обработаны пропущенный бренд и пустой важный комментарий.
Реальный разбор, передача формы в работу и повторное чтение карточки
проверены для одного тикета с десятью дестами. Telegram принял уведомление.
[Проверки и откат](TEST_ENVIRONMENT.md#конструктор-destination).

**25 декабря 2026, 15:34 МСК. Конструктор Destination в тестовом Mephisto.**
Только web @experementa1_bot. Сборка `3096c69`, флаг `MEPHISTO_OFFER_BUILDER_ENABLED`.
По HTTPS проверены страница, версии файлов, закрытый API и состояние сервиса.
Разбор на тестовых ответах модели и работа с отдельной PostgreSQL проверены.
На этом этапе вызов модели, Telegram WebView и доставку ещё не проверяли.
[Версия, проверки и откат](TEST_ENVIRONMENT.md#конструктор-destination).

**25 декабря 2026, 13:58 МСК. Прокрутка над CAP в Калисто и Мефисто.**
В рабочих Mini App колесо мыши прокручивает новую заявку и окно черновика,
сохраняя число в CAP. Обновлены только `kalisto-web` и `mephisto-web`.
[Проверки и откат](CAP_WHEEL_RELEASE_20261225.md#прокрутка-над-cap-в-калисто-и-мефисто).

**25 декабря 2026, 13:14 МСК. Прокрутка над CAP в тестовом боте.**
В @experementa1_bot колесо мыши прокручивает форму без изменения CAP в новой
заявке и в черновике. В рабочих ботах обновление пока не установлено.
[Проверки и откат](TEST_ENVIRONMENT.md#прокрутка-над-cap).

**22 декабря 2026, 17:24 МСК. Копирование сообщения с постбэками целиком.**
В @experementa1_bot откройте «Инструменты» → Postbacks → TheRaw и нажмите
на любую часть сообщения. В буфер попадут приветствие, все ссылки и инструкции
с исходными переносами строк. Рабочие Mini App не обновлялись.
[Проверки и карта файлов](TEST_ENVIRONMENT.md#копирование-постбэков).

**19 декабря 2026, 21:09 МСК. Новый формат CAP в рабочем Мефисто.**
После проверки владельцем тестовой версии установлен образ с правкой из `2d57b44`.
Обновлён только `mephisto-web`. Для новых названий Lifetime даёт `cap 20 FTD`,
Daily и Monthly сохраняют суффиксы `daily` и `monthly`, без лимита выводится `unlim`.
Сохранённые тикеты и Калисто не менялись. [Проверка и откат](MEPHISTO_CAP_NAMING_RELEASE_20261219.md).

**19 декабря 2026, 20:59 МСК. Формат CAP в тестовом Мефисто.**
В @experementa1_bot для новых Destination выводятся `cap 20 FTD`, `cap 20 FTD daily`,
`cap 20 FTD monthly` или `unlim`. Категория Lifetime в данных сохраняется.
Проверены четыре варианта в запущенном приложении и сохранение на изолированной БД.
Изменился только тестовый web. Рабочие боты остались на своих версиях.
[Карта файлов и откат](MEPHISTO_CAP_NAMING_TEST_20261219.md).

**19 декабря 2026, 12:55 МСК: исправление удаления черновиков выложено в Mephisto.**
Владелец подтвердил Desktop-тест на staging. Обновлён только mephisto-web:
inline-подтверждение вместо window.confirm, toast пропускает клики. 132 Node,
health/HTTPS4assets/anonymous401 прошли; остальные18контейнеров без изменений.
БД, права и environment сохранены. [Проверки и откат](MEPHISTO_DRAFT_DELETE_RELEASE_20261219.md).

**19 декабря 2026: тестовый @experementa1_bot восстановлен на VM1000.**
Mephisto, отдельные БД/сети/cookie, https://team-activity.wisd.me/test/;
четыре test services running, доступ пока владельцу, два синтетических черновика.
Правка удаления установлена только в тест; настоящий Telegram Desktop ждёт проверки.
Production images/контейнеры/данные сохранены, добавлен отдельный Caddy route.
Каталог — снимок; test AIO-sync и Explorer отключены.
[Инструкция](TEST_ENVIRONMENT.md), [проверки и карта файлов](TEST_BOT_RESTORED_20261219.md).

**19 декабря 2026: Mephisto, подтверждение удаления внутри формы подготовлено.**
Только локальный frontend-кандидат: без native confirm, с отменой/Back/CAS.
132 Node и две browser проверки прошли; реальный Telegram Desktop ещё не проверен.
Последнее сообщение владельца пришло в plain intake, права в порядке.
Production не менялся. [Кандидат, тесты и пересылки](MEPHISTO_INLINE_DRAFT_CONFIRM_20261219.md).

**19 декабря 2026: Mephisto, длительная блокировка select пока не воспроизведена.**
17 сценариев на рабочей статике с синтетикой: настоящее mouse раскрытие/AX
подтверждены до/после mock-refresh, включая 23,5 с и focus/visibility.
CSS-кандидат чинит только отдельный дефект уведомления. Production не менялся.
[Доказательства, ограничения и следующий шаг](MEPHISTO_ADVERTISER_SELECT_20261219.md).

**18 декабря 2026: Mephisto, перехват нажатий после удаления черновиков.**
Подтверждён перехват клика всплывающим уведомлением на 3,2 с. CSS-кандидат
подготовлен, 126 Node + browser regression прошли; неизменённая сборка
проверку перехвата не проходит. Постоянная блокировка не воспроизведена.
Production и реальные черновики не менялись.
[Диагностика, карта файлов и проверки](MEPHISTO_DRAFT_DELETE_UI_20261218.md).

**18December16:28Moscow: occupied-key fix DEPLOYED; Kalisto retry RUNNING.**
Worker8807910071b0only,14othercontainers unchanged.319old bindings preserved;
Mephisto142catalog/state/request unchanged and not queued. Next scheduled cycle
retained19December02:50Moscow using an expiring absolute startup marker.
Kalisto claimed16:28:04, completion NOT verified; ETA17:00–17:30Moscow.
17PG+43regressions/audit28packages0findings; both web healthy/public200.
[Deployment, exact scope and next check](ADVERTISER_KEY_COLLISION_20261218.md).

**18December15:22Moscow: Kalisto refresh FAILED; occupied-key fix tested, NOT DEPLOYED.**
TA commit hit advertiser_catalog_pkey after all184parameter reads;23UUIDs remain
missing. Mephisto is complete142/142. A worker-only candidate preserves old keys
and allocates a separate key on collision;17PG+39regressions pass on an isolated
production schema restore. No production switch or new sync in this follow-up.
[Candidate, tests and rollback](ADVERTISER_KEY_COLLISION_20261218.md).

**18December14:19Moscow: Mephisto advertisers fully refreshed; Kalisto still RUNNING.**
Mephisto succeeded14:14:35:142listed/detailed/committed and142visible in runtime.
The alert referred to the old17December failure, notified13:14before this fix;
watcher resolved it14:17:30. AI Buying G complete16records; TA still processing.
Both web healthy/public200, old316UUID/key mappings intact, no new sync errors.
[Verified follow-up](ADVERTISER_UUID_IDENTITY_20261218.md).

**18December13:35Moscow: advertiser UUID identity deployed; full refresh RUNNING.**
Name uniqueness blocked TA/TheRaw updates. Migration0026 preserves316existing
UUID/catalog_key bindings and supports equal names under different UUIDs.
Two web images and advertiser-sync updated, healthy/running, environment/ACL
and12othercontainers unchanged.9PG/39regression/5candidate smokes, schema-only
restore/idempotence and changed-service audits0findings passed. Both full jobs
claimed13:34:37; completion NOT verified, ETA14:20–15:05Moscow.
[Code, receipts and next check](ADVERTISER_UUID_IDENTITY_20261218.md).

## Mephisto author readers — deployed17December17:32Moscow

Code6df9001,image2877b646285d healthy/restarts0. Nelli sees all9Mephisto-account
tickets, including Destination#323, in Вся очередь. One read grant only; original
authors/memberships/teams/environment and19othercontainers unchanged.227Python,
126Node,15PG and real read-only API/public4assets verified. No Telegram/model calls.
[Source map, checks and rollback](MEPHISTO_AUTHOR_READERS_20261217.md).

## Mephisto draft reconciliation — deployed17December11:39Moscow

Codeafb0f66, image437d9b5ea0ee healthy/restarts0. False autosave/local-restore
conflicts corrected without disabling genuine concurrent-edit protection.
227Python/123Node, isolatedPG and live forced-read-only API/public4assets pass.
Other19containers/env unchanged; no migration/model replay/test tickets.
[Evidence, source map and rollback](MEPHISTO_DRAFT_RECONCILIATION_20261217.md).

## Owner acceptance —16December2026

The owner tested the published owner-diagnostics/settings and offer-guard release
and confirmed that everything works. Accepted production code50b68f7;
[verified rollout and owner acceptance](OWNER_DIAGNOSTICS_PRODUCTION_20261216.md).

## Owner diagnostics and rate/GEO guards — deployed16December13:08Moscow

Code50b68f7, explicit owner approval. Kalisto7980f0ddc6c0 and Mephistoc99d3b2a3402
healthy,restarts0;18othercontainers/env unchanged. Owner-only global draft view,
creation settings snapshot/history and both Mephisto guards are published.
Live source hashes, owner/other-user/anonymous access, real#309, HTTPS4assets per
profile and read-only synthetic rate/GEO rejections verified. No test tickets/model
replay/schema changes. Earlier pending-release sections below are historical.
[Receipt, operations and rollback](OWNER_DIAGNOSTICS_PRODUCTION_20261216.md).

## Multigeo guard — prepared, not deployed,16 December2026

The pending owner-diagnostics/rate-warning release now also confirms MULTIGEO
when the offer contains explicit GEO.227Python/109Node pass; both source and
restored draft flows are covered. Updated private candidates are in
`build/owner-diagnostics-multigeo-20261216`; earlier15December candidates are
superseded. Production still awaits explicit deployment approval.
[Behavior, code map, tests and release](MULTIGEO_GUARD_20261216.md).

## Owner drafts/settings and rate warning — ready, not deployed

15 December2026: code `cdcc8f0`, checkpoint `cb35e7b`.221Python/106Node,
real-profile isolated PostgreSQL and forced-read-only real#309 checks pass.
OwnerID8989453853 only; new tickets will store creation settings. Fresh audits0.
Automatic approval blocked production switch pending explicit owner permission;
working images remain Kalisto2daa1d7e70e9/Mephisto3cab37a6626b.
[Implementation, tests and pending rollout](OWNER_DRAFT_DIAGNOSTICS_20261215.md).

## Mephisto: параметры URL в «Важно» — 15 декабря 2026, 14:25 МСК

Query-пары со скобками удаляются из готового URL и сохраняются буквально в
блоке «Важно», отдельно от ручного комментария. Только mephisto-web3cab37a6626b,
healthy/restarts0, остальные19контейнеров прежние. Code469be28. Схема БД прежняя.
[Тесты, квитанции и rollback](MEPHISTO_URL_INSTRUCTIONS_20261215.md).

## Поиск по номеру тикета — 14 декабря 2026, 18:31 МСК

Оба рабочих Mini App принимают номер с # и без него. Только 2 web images:
Kalisto 2daa1d7e70e9 / Mephisto d33c1578cb30; healthy/restarts0, остальные
18 контейнеров прежние. Live READ ONLY API, включая Mephisto #292, проверен.
[Код, тесты и rollback](TICKET_NUMBER_SEARCH_20261214.md). Code f1e12f1.

## Mephisto: параметры рекламодателя — 14 декабря 2026, 11:34 МСК

После Postbacks добавлены поиск, список и копирование параметров из каталога.
Code dbf873f, image25315067cbd8; только mephisto-web, healthy/restarts0.
Остальные19контейнеров и БД сохранены. [Проверки и откат](MEPHISTO_ADVERTISER_PARAMETERS_20261214.md).

> Production switched on 3 December 2026, 19:45 Moscow.
> VM task-manager-test (1000), SSH task-manager-test/ubuntu/sudo.
> Active Compose: /opt/team-activity-prod/compose.private.json (root0600).
> Kalisto https://team-activity.wisd.me/kalisto/; Mephisto /mephisto/; analytics /lead/.
> Test @experementa1_bot and its five services are STOPPED with data preserved.
> Do not start the old test Compose: port8000 belongs to production.
> Source VPS172.105.249.196 retains independent utilities; its core/PG are stopped.
> Operational map: deploy/corporate-prod/README.md and Explorer docs/TASK_MANAGER_PRODUCTION.md.

# Проверенное состояние — 3 декабря 2026

## Оба Mini App: копирование нейминга и ссылки — 10 декабря 2026, 18:24 МСК

Полный нейминг и URL копируются отдельно по нажатию; каждый ленд имеет свою пару.
Code692a66a, images Kalisto d828cce06919 / Mephisto adfd1bac1595, оба healthy,
остальные18контейнеров прежние. Изменены только app.js/styles.css каждого baseline;
HTML/API/БД/права/worker сохранены. 92/84frontend tests повторены на опубликованных
файлах;7copy tests каждого, DOM переключение, Chromium320/390/720 без overflow,
syntax/Ruff/fresh audit22packages/0vulns и live read-only API прошли.
[Исходники, ограничения проверок, receipts и откат](DESTINATION_COPY_20261210.md).


## Kalisto: открытие Destination восстановлено — 10 декабря 2026, 16:54 МСК

Вчерашний JS overlay оставил старый HTML без6элементов общих обработчиков.
Опубликован только совместимый index.html; image1f89550c42f5, kalisto-web
healthy/restarts0, остальные19контейнеров неизменны. 85frontend tests,3DOM tests
на публичном HTML, syntax/diff check, fresh audit22/0 и live read-only API прошли.
Mephisto, БД и права не менялись. Вчерашнее восстановление ответа сохранено.
[Точная причина, файлы, границы проверки и откат](KALISTO_DESTINATION_MARKUP_20261210.md).


## Kalisto: подтверждение формы после таймаута — 9 декабря 2026, 19:00 МСК

1win #128 создан один раз в18:22МСК и уже завершён; серверный create2,1с.
После неопределённого сетевого результата форма сверяет UUID и поля с сервером,
подтверждает уже созданный тикет без повтора OR/создания. При реальном отказе ввод
сохраняется. Обновлён только kalisto-web, image b104e7396923, healthy/restarts0;
остальные19контейнеров неизменны. Схема, данные, Mephisto, worker и ACL не менялись.
82Node +202Linux unit/API +61isolated PG, audit22/0vulns и live read-only
lookup #128/foreign404/public JS прошли. Code44c8c82, checkpoint b6fb0c4.
[Инцидент, файлы, проверка и откат](KALISTO_FORM_RESULT_RECOVERY.md).


## Ежедневные рассылки аналитики — 9 декабря 2026, 12:01 МСК

На VM1000 общий team-activity-analytics.target: десты от аккаунта Mephisto
в22:00МСК и итоги в прежнюю группу от бота аналитики в10:00МСК. Source cron
рассылки отключён и закрыт marker. Истории16вечерних/20утренних доставок сохранены.
Контейнеры действующих ботов не перезапускались. 12Linux tests/Ruff,
новый минимальный image6packages/audit0, оба реальных dry-run и авторизация
Mephisto проверены, тестовых отправок0. Первый вечерний cloud запуск9декабря22:00.
Backup tool включает analytics runtime, ledgers и согласованный session snapshot;
SQLITE_ROOTS/host paths расширены. Отдельный encrypted S3 recovery4objects
analytics-cutover/20261209:readback SHA и изолированный restore проверены.
Операционная карта в Explorer repo: docs/ANALYTICS_DAILY_DELIVERIES.md.
Cloud receipt: /opt/team-activity-prod/changes/analytics-flow-20261209/VERIFIED.json.


## Explorer Mephisto переключён — 9 декабря 2026, 11:02 МСК

Текущий origin https://explorer.wisd.me; изменены только два URL у Mephisto web
и worker. Подписи/профиль/роли/allowlist/образы сохранены, оба healthy/restarts0;
остальные18контейнеров неизменны. Реальные HTTPS compact200/TheRaw и signed
handoff→15-дневная сессия200 проверены. Kalisto analytics404, tickets200.
БД ботов не менялась. Backup/receipt: changes/explorer-cloud-20261209 на VM1000.
Подробности: [EXPLORER_CLOUD_SWITCH_20261209](EXPLORER_CLOUD_SWITCH_20261209.md).


## Ежедневные напоминания о проверке — 7 декабря 2026, 22:25 МСК

Code `feffe9c`, production обновлён для Kalisto и Mephisto. После больше24часов
в статусе review напоминание автору назначается на11:00 Europe/Moscow и затем
повторяется ежедневно, пока задача не принята или не возвращена. Новый цикл
проверки начинает ожидание суток заново. Немедленный пуш при передаче на проверку
сохранён. Подробнее: [DAILY_REVIEW_REMINDERS](DAILY_REVIEW_REMINDERS.md).

Обновлены только четыре сервиса: kalisto-web, mephisto-web и два Mini App worker.
Images: web Kalisto c7647a52c7ac..., web Mephisto beb253a7c858..., общий worker
 af9c23afe52f... (полные immutable IDs в DEPLOYED.json). Остальные11контейнеров
не менялись. Frontend hashes и все настройки, включая Kalisto Explorer=off,
сохранены. Схема БД не менялась. Fresh consistent dump перед переключением:
`/opt/team-activity-prod/build/daily-review-reminders-20261207/predeploy-20261207T192344Z.dump`.

200 unit/API +59 реальных PostgreSQL integration, Ruff; восстановление dump
в отдельный PG с точным digest тикетов. В копии перехвачены6напоминаний первое
утро и9второе, повтор в тот же день0, после принятия0. Реальных Telegram-запросов
в тестах0. Dependency sets всех3runtime совпали с сегодняшним аудитом22/0vulns.

В production сохранена sent-история,3прежних pending напоминания отключены,
9текущих review-циклов подключены к расписанию. На8декабря11:00МСК назначено
3Kalisto+3Mephisto, на9декабря11:00МСК ещё1Kalisto+2Mephisto. Затем ежедневно.
LIVE_VERIFIED: legacy pending0/bad age or time0/missing schedule0/duplicate days0;
production tickets digest не изменился. Четыре сервиса healthy/restarts0/errors0,
обе страницы origin HTTP200. Это проверенное расписание; первые реальные
утренние доставки на момент выпуска ещё не наступили.

Runbook/receipts/backup/rollback:
`/opt/team-activity-prod/build/daily-review-reminders-20261207/` — DEPLOYED.json,
SEED_APPLIED.json, LIVE_VERIFIED.json, RESTORE_VERIFIED.json, TESTS.json,
DEPENDENCIES.json, compose.before.private.json (secret; не печатать).
Для отката вернуть предыдущие четыре image из DEPLOYED.json и пересоздать только
эти сервисы; всю БД поверх новых задач не восстанавливать. Дневные queued записи
совместимы со старым worker, но он отправит их однократно.
Source archive:
`/home/teamactivity/integration-task-manager/releases/20261207Tdaily-review-reminders-feffe9c/`.
## Mephisto: составная заглушка tag исправлена — 7 декабря 2026

Code `9304a0e`: production обновлён после отдельного подтверждения владельца;
финальная проверка 7 декабря 19:28 МСК. Image
`dest-bot-miniapp:20261207-mephisto-composite-fix`, ID
`sha256:e3f98f84ea2fd841e1c25db6360781abaafcfcd2101afe17ab9675c6addbe66b`.
Только mephisto-web пересоздан; остальные14контейнеров неизменны.
Healthy/restarts0/startup errors0; публичный Chrome видит свежий app.js
ad3239888b7c, CSS/JS сверены с runtime, origin HTTP200 и FAQ проверены.

Диагностика отказов из формы и черновика:
OR оставляет `{SUB1}` внутри составного `tag`, предупреждение
`unresolved_composite_placeholder`; backend отклоняет `mephisto_tracking_warning`.

Исправление передаёт в SERVER_CONFIG_JSON только inline mappings, уже разрешённые
существующим валидатором. Постоянные prefix/suffix, остальные query-параметры,
URL base и advertiser ownership сохраняются; неизвестные заглушки блокируются.
В диагностике теперь безопасный reason_code. Для не-JSON server error отправки
в UI есть понятное сообщение вместо общей «Ошибка запроса»; ключ повтора сохраняется.

Проверено: 47 root naming/URL/service/composite +197 Mini App/API +74 Node,
Ruff без замечаний. На сохранённом проблемном оффере реальный OR вернул4результата,
все4прошли tracking validation без warnings; тикеты/черновики не изменялись.
Миграций/изменений зависимостей нет. Runtime подготовлен отдельно:
`dest-bot-miniapp:20261207-mephisto-composite-fix`.
Proofs: `/opt/team-activity-prod/build/composite-fix-20261207/{TESTS.json,REAL_CASE.json}`.
## Mephisto: опции «Без ставки» / «Мультигео» — 7 декабря 2026

Реализованы две независимые опции над текстом оффера в создании Destination и
пересланном черновике. По умолчанию выключены. Без ставки — компонент Rate
полностью пропускается, Multigeo — GEO заменяется на `MULTIGEO`. Backend применяет
выбор независимо от ответа модели; исходный body не меняется. Опции передаются
в OR, сохраняются в JSONB preferences/form_state. Схема и старые тикеты не меняются;
обычный режим и проверки URL сохраняются. Справка Mephisto обновлена.

Проверено: 43 root naming/URL/service, 197 Mini App/API, 53 PostgreSQL integration
на новой tmpfs БД и 72 Node tests; Ruff изменённого кода и регрессий прошёл.
В том числе сохранение/восстановление обоих флагов, CAS двух устройств,
профильные права и совместимость прежних idempotency fingerprint.
Runtime dependency audit: 22 entries, известных уязвимостей0; собственный
пакет dest-bot-miniapp отсутствует в PyPI и проверен тестами, не vulnerability DB.
Визуальный просмотр локального HTML не выполнен: browser policy запрещает file://.
Production обновлён 7 декабря 2026; финальная проверка 17:58 МСК.
Code `0b830f5`, image `dest-bot-miniapp:20261207-mephisto-offer-options`,
ID `sha256:285170ded0650355dcc55e6184a5daf7a946f80c392f3e3312a29b2113ff1c44`.
Пересоздан только `mephisto-web`; остальные 14 контейнеров не менялись.
Healthy/restarts0/startup errors0. Обычный Chrome открыл публичный Mini App;
4 checkbox в двух формах присутствуют и выключены по умолчанию. Asset versions
JS/CSS совпали с файлами контейнера; origin HTTP200 и новая FAQ проверены.
Прямой Python HTTP к внешнему адресу блокируется Cloudflare1010; это не ошибка
Mini App: публичная страница проверена обычным браузером, без обхода авторизации.
Реальный OR smoke на вымышленном оффере без ставки/GEO прошёл до выпуска:
`Synthetic | Synthetic | FB | Slots | MULTIGEO | cap 50 FTD lifetime`;
ссылка сохранена, тестовых тикетов в production не создавалось.

Receipt/tests/backup/rollback image: `/opt/team-activity-prod/build/offer-options-20261207/`.
`DEPLOYED.json`, `PUBLIC_VERIFIED.json`, `PUBLIC_BROWSER.json`, `TESTS.json`,
`MODEL_SMOKE.json`, `dependency-audit.json`; private Compose backup
`compose.before.private.json` (не выводить содержимое). Для отката вернуть только
image mephisto-web к `sha256:d7550dec7cc07b0ec3c94eabc6486e576831a1b8fb618c3dfc2faea6c94af405`
и пересоздать только этот сервис через active private Compose. БД не откатывать.
Архив исходников: `/home/teamactivity/integration-task-manager/releases/20261207Tmephisto-offer-options-0b830f5/`.

## Kalisto: вход в Explorer отключён — 6 декабря 2026

По запросу владельца в production `kalisto-web` обнулены URL/issuer/bot UUID/
profile ID/signing secret/allowlist/compact URL для Explorer, compact flag=false.
Пустой `links` в /api/me скрывает кнопку в существующем UI; handoff без настройки
возвращает404. Это runtime configuration change: код/image/БД не менялись.
Перезапущен только kalisto-web; остальные11 контейнеров не пересоздавались.
Healthy/restarts0, ошибок запуска0, публичный /kalisto/ HTTP200.

До изменения прошли3 штатных изолированных API-теста analytics и проверки для
ролей client/technician/admin: links пуст, compact=false, handoff404. Реальный
container env проверен без вывода значений секретов. Активная конфигурация:
`/opt/team-activity-prod/compose.private.json`; при будущих обновлениях сохранять
analytics отключённой для Kalisto. Backup/receipt:
`/opt/team-activity-prod/changes/kalisto-disable-explorer-20261206/`.
Mephisto Explorer integration этим изменением не затронута.


## Порядок нейминга Mephisto — 5 декабря 2026, production

Code `b14bd46`: новый порядок Advertiser | Product | Source | Approach | GEO |
Rate | CAP | optional Landing. Сборка детерминирована backend; модель возвращает
прежние компоненты. Ручные source/approach, fallback продукта, CAP, дополнительные
метки лендингов и валидация URL сохранены. Прежние тикеты не переписываются.

Обновлён только `mephisto-web` на корпоративной VM task-manager-test; остальные
11 контейнеров не пересоздавались. Image `dest-bot-miniapp:20261205-mephisto-naming-order`,
immutable ID `sha256:d7550dec7cc07b0ec3c94eabc6486e576831a1b8fb618c3dfc2faea6c94af405`.
Health healthy, restarts0, ошибок запуска0; публичные Mephisto/Kalisto HTTP200.
Live parser без OR/создания тикета дал точный пример Reconnect | TigerX | FB |
Slots | BR | 15$ | cap 100 FTD lifetime.

Пройдены 40 root naming/URL/service tests, 195 Mini App tests и Ruff сборщика/
регрессии. pip-audit: 22 runtime dependencies, уязвимостей0. PostgreSQL integration
не запускалась: схема и SQL не менялись, обновлён только ожидаемый нейминг её теста.
Исторические три Ruff замечания в двух больших тестовых файлах остались прежними.

Код: `releases/20261205Tmephisto-naming-b14bd46` под
`/home/teamactivity/integration-task-manager`. Проверки/receipt/backup runtime:
`/opt/team-activity-prod/build/naming-20261205/{TESTS.json,dependency-audit.json,DEPLOYED.json,compose.before.private.json}`.
Для отката вернуть только image `mephisto-web` к прежнему
`sha256:94f72b23df0dab5db50d104f1c4313a7d3d4731027a1566302f039854006ad8a`
и пересоздать этот сервис через active private Compose. БД отката не требует.
Карта сборки: [MEPHISTO_NAMING](MEPHISTO_NAMING.md). Git push не выполнялся.


## Текущий тестовый бот — корпоративное облако

`@experementa1_bot`, profile mephisto: VM `task-manager-test`,
https://task-manager-test.wisd.me/. SSH alias `task-manager-test`, user ubuntu;
deployment `/opt/task-manager-test`, private `compose.private.json`, БД
`task_manager_staging_20261203`. Пять сервисов running/restarts=0, PG/web/worker
healthy при проверке 3 декабря. Владелец подтвердил открытие бота и сводки.
Прежний VPS выведен из тестового контура; полный recovery archive на этой VM
`/opt/test-server-rescue/20261203`, VERIFIED.json от 08:28 МСК. Все 10 SHA256,
восстановление обеих БД и 27 count/hash проверок прошли. Test analytics только архивом.
Текущая инструкция: [TEST_ENVIRONMENT](TEST_ENVIRONMENT.md). Записи старых staging
выпусков ниже — история, не адреса и команды для текущей эксплуатации.
## Сортировка сводки Mephisto — production, 3 декабря

Code b51c187, image dest-bot-miniapp:20261203-summary-sort-b51c187. Нажатие на
«Создан», REG или FTD переключает сортировку всего списка asc/desc; без значков,
с сохранением фильтров и порядка между страницами. Только mephisto-web обновлён,
healthy/restarts=0; 14 остальных контейнеров, profile env и schema 0024 сохранены.
64 Node, Chrome на 320/390/1280 px, 2 Linux asset-version проверки и live сортировка
реальных данных по всем шести направлениям прошли. Explorer handoff сохранён.
Карта, исходники и откат: [SUMMARY_SORT.md](SUMMARY_SORT.md). Receipt:
`/home/teamactivity/maintenance/summary-sort-b51c187/verified.json`.


## Привязка входа к текущему Telegram-аккаунту — production, 2 декабря

У владельца 8989453853 права admin/admission и analytics allowlist подтверждены
в обоих production-профилях; Mephisto compact summary реально отвечает 200.
Воспроизведён дефект cold launch: принималась cookie другого аккаунта без сверки
с signed initData запуска. Теперь первым используется свежий Telegram login,
а restore проверяет signed identity существующей cookie и не продлевает её TTL.
JS/CSS получают URL с content hash. Права других пользователей не расширяются.

191 API/unit, 53 PostgreSQL, 58 Node и 80 Chrome checks прошли. Опубликован code
`f356676`, общий image `dest-bot-miniapp:20261202-session-identity-f356676`, source
`/home/teamactivity/integration-task-manager/releases/20261202Tsession-identity-f356676`.
Четыре Mini App healthy/restarts=0; 11 остальных контейнеров, profile env,
admission/membership и схема 0024 сохранены. Runtime/source aliases согласованы.
Публичные content-versioned ресурсы совпали с релизом; read-only FAQ/catalog/drafts
и buyer denial пройдены. У владельца повторно получены admin, handoff 200 в обоих
профилях и summary 200/theraw в Mephisto. Временные проверочные сессии удалены.
Личная кнопка владельца: v=20261202-owner-session-f356676; остальные меню не менялись.
2 декабря владелец подтвердил: сводка на телефоне появилась, всё работает.
Backup/receipts: `/home/teamactivity/maintenance/session-identity-f356676/verified.json`,
`owner-access-verified.json`. Карта — `SESSION_IDENTITY.md`.

## Черновики форм Destination — production, 1 декабря

Checkpoint до изменений: `3fe44cf`. Общий flow Mini App Kalisto/Mephisto:
при выходе форма сохраняется отдельным приватным черновиком и очищается;
редактор восстанавливает исходные поля, manual flags, CAP и строки лендов.
Изменения обновляют ту же запись. При ошибке переход не очищает форму.
Автосохранение и account/profile IndexedDB outbox защищают закрытие WebView;
сохранённый черновик при новом открытии не подставляется в пустую новую форму.
CAS и существующий атомарный submit сохранены; OR/AIO при autosave не вызываются.

Миграция 0024 проверена на восстановленном production dump схемы 0023:
существующие черновики до/после совпадают. 185 Mini App unit/API и 2 дополнительных
schema tests, 52 PostgreSQL tests (две независимые HTTP-сессии одного аккаунта
в обоих профилях), 55 Node, 90 Chrome checks на 320/390/1280 px прошли.

Итоговый code `4f3f2c6`, image `dest-bot-miniapp:20261201-form-drafts-4f3f2c6`,
source `/home/teamactivity/integration-task-manager/releases/20261201Tform-drafts-4f3f2c6`.
Согласован лимит метки ленда 512 с существующим полем. После конфликта новые правки
сохраняются только локально; blocked queue не повторяет запись автоматически.
Все четыре Mini App healthy/restarts=0; остальные 11 контейнеров, profile env,
admission/membership сохранены. Runtime и оба source alias указывают на общий релиз.
Live read-only FAQ/catalog/draft API и buyer denial проверены; production-тикеты,
сессии пользователей и сообщения проверками не создавались. БД schema 0024.
Backup и receipt: `/home/teamactivity/maintenance/form-drafts-4f3f2c6/verified.json`.
Карта файлов, контракты, recovery/rollback ограничения: `DESTINATION_FORM_DRAFTS.md`.

## CAP Lifetime по умолчанию — production, 1 декабря

Release `2b59d4b`, общий image четырёх Mini App web/worker
`dest-bot-miniapp:20261201-cap-lifetime-2b59d4b`, source
`/home/teamactivity/integration-task-manager/releases/20261201Tcap-lifetime-2b59d4b`.
В `web/index.html` Lifetime выбран в обеих новых формах. `web/assets/app.js`
при открытии черновика без категории использует Lifetime; сохранённая категория
имеет приоритет, legacy uncap по-прежнему выбирает Unlim. Новые значения CAP
не подставляются, существующие записи в БД не переписываются.

49 существующих Node tests и Chrome 90 checks на 320/390/1280 px, оба профиля:
новая форма/reset, свежий черновик, сохранённые daily/monthly/lifetime/unlim,
legacy uncap, корректная блокировка числового поля. Публичный HTML обоих ботов
подтвердил Lifetime checked; live read-only FAQ/catalog smoke пройден.
Четыре сервиса healthy/restarts=0, остальные 11 контейнеров и права/env/schema 0023
сохранены. Оба source alias/runtime снова объединены; MEPHISTO_IMAGE_TAG снят.
Правило исходных ссылок нового рекла Mephisto из 21eeebb сохранено.
Backup/receipt: `/home/teamactivity/maintenance/cap-lifetime-2b59d4b/verified.json`.

## Mephisto: новый рекламодатель сохраняет исходные ссылки — production, 1 декабря

По явному указанию владельца новый рекламодатель Mephisto обрабатывает через OR
только компоненты нейминга. Backend подставляет URL из исходного сообщения дословно,
включая placeholders; tracking-проверки advertiser и tracking warnings в этом режиме
не блокируют тикет. Режим определяется серверным `NewAdvertiser`, не HTTP флагом.
Обычные рекламодатели сохраняют прежние проверки; GEO/ставка/валюта, JSON и число
результатов проверяются и в новом режиме. Карта: [MEPHISTO_NEW_ADVERTISER](MEPHISTO_NEW_ADVERTISER.md).

Code `21eeebb`, image `dest-bot-miniapp:20261201-new-advertiser-21eeebb`, source
`/home/teamactivity/integration-task-manager/releases/20261201Tnew-advertiser-21eeebb`.
Обновлены только Mephisto web/worker; healthy/restarts=0. Остальные 13 контейнеров,
включая Kalisto и Telegram-ботов, сохранены. Alias `source-mephisto` обновлён;
runtime MEPHISTO_IMAGE_TAG указывает новый image, IMAGE_TAG/CANONICAL_SOURCE_DIR
и alias `source` оставлены для Kalisto c3b624c. Env/права/schema 0023 не менялись.

Пройдены 117 root, 185 Mini App, 48 PostgreSQL tests на изолированной копии.
Реальный Fonbet Batery успешно обработан без создания тикета: ожидаемый нейминг
с Batery/FB/IN/Slots/15$/cap 50 FTD lifetime, URL совпал с исходным посимвольно.
До правки реальный OR отвечал, но tracking warning блокировал результат.
Backup/receipt: `/home/teamactivity/maintenance/new-advertiser-21eeebb/verified.json`.

## FAQ: краткие инструкции для пользователей — production, 30 ноября

По уточнению владельца все пять активных FAQ переписаны как короткие инструкции
для своих ролей. Убраны разделы об удалении, конфигурации доступа, расписании,
устройстве сессий и другие административные подробности. Правило для дальнейшей
редактуры закреплено в `docs/faq/README.md`; операторская документация сохранена.
Текст сокращён с 30 231 до 10 405 символов. Прикладной код не менялся.

Release `c3b624c`, общий image `dest-bot-miniapp:20261130-user-faq-c3b624c`;
source `/home/teamactivity/integration-task-manager/releases/20261130Tuser-faq-c3b624c`.
Оба source alias/runtime согласованы. Проверены существующие help API role/profile
tests, отображение в Chrome 320/390/1280 px и пять live FAQ ответов 200. Четыре
Mini App healthy/restarts=0; остальные 11 контейнеров, env/права/схема сохранены.
Backup/receipt: `/home/teamactivity/maintenance/user-faq-c3b624c/verified.json`.

## Оба профиля: полный каталог и актуальный FAQ — production, 30 ноября

Изменения `b944a94` и защита выбора `27864b1`. Общий image всех четырёх Mini App
web/worker — `dest-bot-miniapp:20261130-faq-catalog-27864b1`. Source:
`/home/teamactivity/integration-task-manager/releases/20261130Tfaq-catalog-27864b1`.
Оба alias `dest-bot-miniapp/source` и `source-mephisto` снова указывают на один
release, runtime IMAGE_TAG/CANONICAL_SOURCE_DIR согласованы; MEPHISTO_IMAGE_TAG убран.

Reconnect был 103-м из 134 рекламодателей Mephisto. UI читал только первую сотню,
а отдельный поиск находил запись. Инцидент около 16:33 МСК подтверждён запросами
первой страницы 16:31–16:35 и последующим поиском Rec/Reco/Reconn. Исправлено чтение
всех страниц в форме/черновике, атомарная публикация списка, локальный поиск по всему
каталогу, минутный кеш и защита от устаревших ответов. Ручное обновление сбрасывает
кеш; ошибка второй страницы сохраняет последний полный набор. Выбор, сделанный
пользователем во время загрузки, не откатывается старым ответом.

FAQ обновлён отдельно: Kalisto client/staff, Mephisto client/staff/buyer. Дополнены
авто-нейминг/ленды TA, роли TheRaw, Сводка/Explorer, автор/дата, независимые устройства,
конфликты черновиков, удаление и загрузка рекламодателей. Карта и расследование:
[ADVERTISER_CATALOG_UI](ADVERTISER_CATALOG_UI.md).

184 API/unit, 49 Node tests; Chrome 72 checks на 320/390/1280 px. На реальных данных
до и после выпуска read-only API smoke подтвердил: Kalisto 171 запись/2 страницы,
Mephisto 134/2, Reconnect на позиции 103; все пять вариантов FAQ возвращают 200,
buyer по-прежнему не имеет доступа к каталогу. Production сессии/тикеты не писались.
Четыре сервиса healthy/restarts=0, HTTPS assets совпали с release. Остальные 11
контейнеров, Telegram-боты и AIO worker не менялись; schema 0023, права, profile env
и расписание синхронизации сохранены. Дополнительных AIO/OR запросов не было.
Backup/receipt: `/home/teamactivity/maintenance/faq-catalog-27864b1/verified.json`.

## TA: несколько лендов и видимость важного комментария — production, 30 ноября

Release `b1c17a8`, image `dest-bot-miniapp:20261130-kalisto-landings-b1c17a8`.
В Kalisto до 20 строк **Метка | Ссылка**, добавление/удаление и live preview.
Общий нейминг редактируется один раз, сервер добавляет произвольную метку каждого
ленда. OR получает чистые URL и прежний advertiser context; сопоставление по
порядку, число строк и tracking checks сохранены. Новые рекламодатели обходят OR.
Важный комментарий виден также при fallback без `destination_results` — причина
скрытия комментария у #85 устранена; сам тикет не редактировался.

184 API/unit, 47 PostgreSQL на отдельной копии, 35 Node tests; Chrome 100 checks
на 320/360/390/1280 px. Дополнительно один реальный OR запрос по исходным данным
#85: три проверенных результата REG/Wheel/Wheel2, без создания нового тикета.
После выпуска gateway подтвердил комментарий #85 для автора и staff read-only.

Обновлены только `dest-bot-miniapp-kalisto-web-1` и `kalisto-worker-1`:
healthy/restarts=0, публичные assets совпали с release. Остальные 13 контейнеров,
включая Mephisto и оба Telegram-бота, не менялись. Схема остаётся 0023, права,
profile env и сессии сохранены. Source:
`/home/teamactivity/integration-task-manager/releases/20261130Tkalisto-landings-b1c17a8`;
alias `dest-bot-miniapp/source` обновлён. `source-mephisto` оставлен на 4559a47;
runtime `MEPHISTO_IMAGE_TAG=20261129-multi-device-4559a47` фиксирует прежний image.
Backup/receipt: `/home/teamactivity/maintenance/kalisto-landings-b1c17a8/verified.json`.
Карта файлов и формат хранения: [KALISTO_LANDINGS](KALISTO_LANDINGS.md).

## Независимые устройства и защита черновиков — production, 29 ноября

Checkpoint до изменений `63cc134`; выпуск `4559a47`, общий image
`dest-bot-miniapp:20261129-multi-device-4559a47`. Migration 0023 убрала уникальность
сессии на профиль/пользователя и добавила version/trigger для черновиков. Новый
вход сохраняет другие активные сессии, logout завершает только текущую. TTL 12 ч
и свежесть initData 5 мин сохранены. Cookie restore не продлевает срок, проверяет
Origin/профиль/членство; смена личности не допускает автоматического replay.

Save/submit/cancel требуют expected_version. Save — атомарный CAS; submit повторно
проверяет версию при commit после formatter. Конфликт сохраняет локальную форму
и требует явной загрузки новой версии. На возврате карточка/список обновляются,
прокрутка и локальный комментарий сохраняются. Нет фонового таймера/AIO/OR вызовов.
Карта, протокол и ограничения: [MULTI_DEVICE_SESSIONS](MULTI_DEVICE_SESSIONS.md).

Пройдены 110 root, 169 API/unit, 46 PG, 30 Node checks и Chrome: 30 сценариев на
каждой ширине 320/390/1280 CSS px, оба профиля. PG suite использует два отдельных
HTTP cookie jar одного аккаунта: одновременные сообщения/статусы, draft save/submit/
cancel конфликты, logout/CSRF/revocation и сохранение во время formatter. Реальный
production dump восстановлен в multi_device_restore_20261129, все 28 прежних таблиц
сохранены (кроме добавленной draft.version=1).

Четыре web/worker healthy/restarts=0; остальные 11 контейнеров, profile env,
admission/membership и ledger 0001–0022 сохранены. HTTPS assets совпали с release.
После выпуска проверены restore 200, чужой Origin 403 и независимый logout на
memory-only сессиях с реальными membership; production сессии не перевыпускались,
тикеты не менялись. Все 4 действовавшие до обновления сессии сохранились.
Source/aliases/runtime: releases/20261129Tmulti-device-4559a47/services/task-miniapp.
Backup/receipt: `/home/teamactivity/maintenance/multi-device-4559a47/verified.json`;
restore/tests: `/home/teamactivity/maintenance/multi-device-candidate`.

Для старых уже открытых WebView нужен однократный reload/reopen; несохранённый
текст перед этим скопировать. Старые draft-запросы без версии получают 428 и не
перезаписывают данные. Rollback сохраняет schema/данные; ограничения старого кода
описаны в MULTI_DEVICE_SESSIONS.

## Удаление тикетов только владельцем — production, 29 ноября

Code `c88743e`, общий image `dest-bot-miniapp:20261129-owner-deletion-c88743e`.
Кнопка в карточке и DELETE API доступны только активному Telegram ID 8989453853
в обоих профилях. Роль admin/technician/supervisor доступа не даёт. Подтверждение
содержит публичный номер; Back отменяет действие. Проверки — API/use case/UOW/SQL.

Migration 0022 сохраняет полный aggregate в приватный deleted_ticket_archives и
атомарно удаляет рабочие записи; submitted-черновик становится cancelled, counters
и create-idempotency остаются. Активная доставка блокирует удаление. Runtime не
получил широких DELETE прав и чтения архива. Восстановление и карта файлов:
[OWNER_TICKET_DELETION](OWNER_TICKET_DELETION.md).

110 root, 165 Mini App/API, 42 PostgreSQL и 25 Node tests пройдены. Chrome — 18
проверок при каждой ширине 320/360/390 px, оба профиля. Реальный production dump
восстановлен в owner_deletion_restore_20261129: после migration 0022 сохранены
все 27 прежних таблиц. Проверены rollback после сохранения архива, повтор/
конкурентное удаление, граница профилей, номера, связанные черновики и outbox.

Четыре web/worker healthy, restarts=0; остальные 11 контейнеров сохранили ID/restarts.
Admission/membership, profile env и ledger 0001–0021 сохранены. Runtime/source и
source-mephisto снова используют общий релиз; временный MEPHISTO_IMAGE_TAG убран.
HTTPS assets совпали с release. Существующие тикеты выпуск не удалял.
Source: `/home/teamactivity/integration-task-manager/releases/20261129Towner-deletion-c88743e`.
Backup/receipt: `/home/teamactivity/maintenance/owner-deletion-c88743e/verified.json`;
restore/tests: `/home/teamactivity/maintenance/owner-deletion-candidate`.

Post-deploy API smoke проверил все активные membership: Kalisto 7, Mephisto 15.
Только 8989453853 получил delete_tickets=true; остальные 6/14 получили 403 при
прямом DELETE. Владелец с заведомо отсутствующим ID получил 404 от реальной
SQL-функции. Использованы memory-only sessions, тикеты и рабочие сессии не менялись.

## Mephisto: понятные причины отказа — production, 29 ноября

Code `4bae209`, image `dest-bot-miniapp:20261129-mephisto-errors-4bae209`.
Пропущенные GEO/ставка/валюта перечисляются в inline-плашке отдельными строками;
пропуски собираются по всем результатам оффера. Отсутствие ссылки определяется
до вызова OR. Ошибки трекинга, настроек и ответа модели отделены от временной
недоступности; совет повторить позже есть только в последней категории. В журнале
только фиксированная категория и имена полей, без source_body/URL/ключей.

110 root и 160 Mini App/API tests пройдены; Chrome: 19 проверок при каждой ширине
320/360/390 CSS px. Реальный OR + HTTP API на ссылке из backup #212 без GEO/ставки/
валюты вернули 422 и ровно эти три поля; UOW запрещал запись, рабочие сессии не
ротировались. Исходная причина старого 503 не сохранялась и не восстановлена;
новая диагностика различает категории без журналирования офферов.

Обновлены только mephisto-web/mephisto-worker, healthy/restarts=0; остальные 13
контейнеров, approval/membership, schema ledger и profile env сохранены.
Миграций нет. HTTPS assets совпали с release. Runtime MEPHISTO_IMAGE_TAG и alias
source-mephisto обновлены; Kalisto остаётся d333a26. Backup/receipt:
`/home/teamactivity/maintenance/mephisto-errors-4bae209/verified.json`;
тесты и real API smoke: `/home/teamactivity/maintenance/mephisto-errors-candidate`.

## Mephisto: полный нейминг и отказ до создания — production, 29 ноября

Пользователь подтвердил работу новой формы 29 ноября. По прямому запросу удалён
только тестовый Mephisto #212 (internal 282) с зависимостями; остальные тикеты,
счётчики, доступы и idempotency сохранены. Dump/snapshot/receipt:
`/home/teamactivity/maintenance/delete-mephisto-212-20261129T133759Z`.

Code `be464db`, image `dest-bot-miniapp:20261129-mephisto-naming-be464db`.
В формах Destination/черновика — FB / ASO / своё и Slots / Crash / своё;
custom input включается выбором, каждую группу проверили одной строкой при
320/360/390 CSS px. Backend собирает полный нейминг из компонентов OR,
подставляет Advertiser вместо отсутствующего продукта. Ручной выбор приоритетен,
затем текст оффера, затем FB/Slots. При ошибке подготовки тикет/событие/outbox не
создаются; форма/черновик остаются доступны для исправления и повторной отправки.

107 root, 158 Mini App/API, 36 PostgreSQL и 20 Node tests пройдены; Chrome —
18 проверок на каждой из трёх ширин. Migration 0021 проверена на реальном restore:
27 прежних ticketing таблиц сохранены. Исходный оффер #210 отдельно обработан OR:
4 результата, все URL прошли tracking validation, все нейминги полные. #210 не менялся.
На выпущенном коде подтверждены API 503 при техническом отказе, 422 с отсутствующим
GEO и 403 для buyer Destination; тестовые сессии/резервации только в памяти, записей
в production БД и уведомлений не было.

Заменены только mephisto-web/mephisto-worker: healthy, restarts=0; остальные 13
контейнеров сохранили IDs/restarts. HTTPS assets побайтно совпадают с release,
Cache-Control=no-store. Profile env, approval gate (8/15) и роли (2 BDM/8 buyer)
сохранены. Global IMAGE_TAG/source остаются на Kalisto `d333a26`; Mephisto использует
MEPHISTO_IMAGE_TAG и `/home/teamactivity/dest-bot-miniapp/source-mephisto`.
Source: `/home/teamactivity/integration-task-manager/releases/20261129Tmephisto-naming-be464db`.
Backup/build/verification: `/home/teamactivity/maintenance/mephisto-naming-be464db`;
restore/tests: `/home/teamactivity/maintenance/mephisto-naming-candidate-b2f665f`.
Карта файлов и rollback: [MEPHISTO_NAMING](MEPHISTO_NAMING.md).

## Возврат к позиции списка — production, 29 ноября

Code `d333a26` сохраняет прокрутку списка в момент открытия тикета и восстанавливает
её при Back. Поиск, фильтры и номер страницы сохраняются. При возврате прежние строки
остаются до окончания обновления, поэтому список не схлопывается в loading placeholder.
Обновление той же карточки после сообщения сохраняет её собственную прокрутку и не
перезаписывает позицию списка. Поздний ответ GET не открывает карточку после перехода
на другой экран. При transient error оставлен список; 401/403 очищают cached content.

Пройдены 16 Node + 21 UI asset checks. В настоящем headless Chrome воспроизведён баг
на production baseline `8fad42b`; исправление прошло сценарии при фактических viewport
512×662 и 1418×802, включая scroll 900 → длинная карточка → Back 900, delayed response,
повторное обновление карточки и отсутствие горизонтального overflow списка/карточки.

Image `dest-bot-miniapp:20261129-ticket-scroll-d333a26`, source:
`/home/teamactivity/integration-task-manager/releases/20261129Tticket-scroll-d333a26`.
Mini App source alias/runtime selector обновлены; четыре web/worker healthy,
restarts=0. Остальные 16 контейнеров сохранили IDs/restart counts; все env значения
совпадают с прежними. Backend, БД и доступы не менялись. Публичный JS обоих профилей
побайтно совпадает с release, Cache-Control=no-store, HTTPS health — 200.
Backup/runtime snapshot, `browser-checks.json`, UI checks и `verified.json`:
`/home/teamactivity/maintenance/ticket-scroll-d333a26`. Текущие открытые WebView
нужно переоткрыть, чтобы загрузить JS. Git push не выполнялся.

## Автор рядом с датой — production, 28 ноября

Code `8fad42b` добавляет `author_display_name` в detail DTO из requester записи
`telegram_users`, не из переписки. В карточке обоих профилей автор расположен
рядом с датой, на узком экране переносится. Имя экранируется. Изменение действует
для general и Destination, включая задачи без публичных сообщений.

Пройдены 151 API/unit + 34 PostgreSQL + 9 Node = 194 проверки; дополнительно
проверен render имени с HTML и пустой перепиской для обоих профилей/типов.
На production HTTP handler с реальными memberships и сессиями в памяти подтвердил
совпадение автора с requester; живые сессии не ротировались, smoke не создавал
тикеты/сообщения. В Kalisto проверена также пустая переписка.

Image `dest-bot-miniapp:20261128-ticket-author-8fad42b`; source:
`/home/teamactivity/integration-task-manager/releases/20261128Tticket-author-8fad42b`.
Mini App source alias/runtime selector обновлены; четыре web/worker healthy,
restarts=0. Остальные 16 контейнеров и все env значения сохранены. Схема БД,
allowlist, роли и Telegram polling не менялись. Публичные JS/CSS совпадают с
release, health обоих профилей 200. Backup и receipt:
`/home/teamactivity/maintenance/ticket-author-8fad42b/verified.json`.

Отдельно по прямому поручению владельца удалён только Kalisto #77. До удаления
сохранены полный PG dump, его checksum/list check и snapshot заблокированного
aggregate. Удалены 1 тикет, 1 сообщение, 2 события и 6 outbox строк. Остальные
агрегаты и profile counters совпали до/после в транзакции; номера не переиспользованы.
Idempotency записи сохранены. Новый API возвращает удалённому тикету 404.
Private backup/receipt: `/home/teamactivity/maintenance/delete-kalisto-77-20261128T134130Z`.

## Дата создания в карточке — production, 28 ноября

Code `5e6093d` добавляет в карточку обычной задачи и Destination строку
«Дата создания: ДД.ММ.ГГГГ, ЧЧ:ММ МСК» перед действиями. Источник — существующий
`created_at`, не `updated_at`; year и Europe/Moscow заданы явно. Строка переносится
на мобильном экране. Backend, БД и access policy не менялись.

Прошли 9 Node-регрессий, отдельная проверка реального render для двух профилей/типов
с timezone клиента America/Los_Angeles и переходом года, syntax check и UI asset
checks в изолированном Linux-контейнере. Candidate image:
`dest-bot-miniapp:20261128-ticket-date-5e6093d`; source:
`/home/teamactivity/integration-task-manager/releases/20261128Tticket-date-5e6093d`.
Build/test metadata: `/home/teamactivity/maintenance/ticket-date-5e6093d`.
Автоматическая проверка потребовала явное подтверждение production-обновления;
пользователь разрешил обновить оба Mini App. Выложен указанный image, обновлены
Mini App runtime selector и source alias; четыре web/worker healthy, restarts=0.
Остальные 16 контейнеров из snapshot сохранили IDs/restart counts. Публичные
JS/CSS обоих профилей побайтно совпадают с release, Cache-Control=no-store;
HTTPS health — 200. Все значения env совпали с прежними (сравнение по ключам).
Прошли 21 UI asset check и ранее указанные 9 Node проверок. Backend, БД,
права доступа и Telegram polling ботов не менялись. Receipt: `verified.json`
в указанном backup. Для загруженного ранее интерфейса нужно переоткрыть Mini App.

## Production: закрытый доступ обоих ботов — 13:00 МСК

Дополнение в 13:13 МСК: по прямому поручению владельца в Kalisto добавлен его
собственный аккаунт, восстановлена прежняя роль admin. Сейчас одобрено 8 ID;
активная membership, оба profile env и закрытый CSV согласованы. Обновлены только
три Kalisto services на прежних images; остальные 17 контейнеров не менялись.
Backup/receipt: `/home/teamactivity/maintenance/kalisto-owner-access-20261128T101323Z`.

По поручению владельца production Kalisto и Mephisto требуют явного одобрения
Telegram ID. Независимые списки: Kalisto — 7 ID; Mephisto — 7 основных и 8 баеров.
Источник разрешений — `ticketing.approved_profile_users`, а не факт прежней
саморегистрации или отдельный список аналитики. Реальные списки остаются вне Git.
Порядок выдачи/отзыва: [ACCESS_APPROVAL](ACCESS_APPROVAL.md).

DB gate установлен до обновления приложений и проверен на настоящем восстановлении.
Неодобренные memberships деактивированы, их сессии удалены. Триггер блокирует новую
регистрацию и повторную активацию, в том числе прежним кодом. Runtime роли не могут
редактировать allowlist. Fingerprints всех тикетов и сообщений до/после совпали.

Установлен code `d94a465` (ветка `codex/prod-approved-access`), application code
основного локального checkout синхронизирован через `c2a6379`. Images:
`integration-task-manager:20261128-approved-d94a465` и
`dest-bot-miniapp:20261128-approved-d94a465`, dependency layers сохранены, сборка без
сети. Применена миграция `0020`: Mephisto self-registration=false; 2 supervisor,
8 buyer-client, 16 связей. Двум дополнительным одобренным пользователям выдано
обычное клиентское членство, без повышения роли. Баерам — только свои general
tickets, без Destination, ПБ и аналитики. Отказ регистрации возвращает HTTP 403.

98 bot + 151 API/unit + 33 PostgreSQL + 9 Node = **291 passed**. Migration, полный
allowlist и roster проверены на отдельном восстановлении production dump. После
cutover все 6 bot/web/worker работают, четыре web/worker healthy, restarts=0.
Публичные health обоих профилей — 200, анонимный API — 401, подписанные входы
постороннего и отозванного ID — 403 без cookie. Проверены все 15 участников
Mephisto через HTTP app с реальной БД и сессиями только в памяти: 8 buyer,
2 supervisor, 5 остальных разрешённых. Живые сессии при smoke не ротировались;
тикеты/сообщения не создавались. Остальные 14 контейнеров из snapshot сохранили
IDs/restart counts. Explorer, AIO, отдельная аналитика и staging не менялись.

Source: `/home/teamactivity/integration-task-manager/releases/20261128Tapproved-access-d94a465`;
оба `source` symlinks и runtime selectors обновлены. Backup первичного закрытия:
`/home/teamactivity/maintenance/approved-access-20261128T095108Z`. Release backup:
`/home/teamactivity/maintenance/approved-access-release-d94a465` — private config,
`before-release.dump`, `rehearsed.json`, `cutover.json`, `verified.json`.
В profile env изменены только ADMIN_USERS/TECHNICIAN_USERS по утверждённым спискам;
analytics handoff параметры сохранены. Откат не должен снимать gate или возвращать
buyer полный интерфейс. Git push не выполнялся.

## История: исправление назначения тестового бота — 28 ноября 2026

> Прежняя площадка выведена из тестового контура 3 декабря. Для текущей работы читать [TEST_ENVIRONMENT](TEST_ENVIRONMENT.md).

Пользовательская проверка выявила неверный выбор Telegram-бота в выпуске 25 ноября:
`@testmaniken_bot` используется отдельной аналитической Mini App, а Task Manager
должен тестироваться через `@experementa1_bot`. Старое постоянное соответствие
`BOT_KEY → username` в Mini App README было ошибочным. Предыдущий раздел ниже
сохраняет факты развёртывания и API-проверок, но не является подтверждением
корректного входа через Telegram. На момент выявления ошибки перенос ещё не был выполнен.

**Исправлено 28 ноября:** прежний SSH host key подтвердил, что новый IP стенда —
`45.89.106.75`. Локальные `aeza179`/`backup179` обновлены с сохранением проверки
прежнего ключа (`HostKeyAlias 193.32.8.179`), backup SSH config сохранён на ПК.
Изменений сети/sshd внутри ОС VPS не потребовалось.

Task Manager теперь работает в `@experementa1_bot`, backend profile — **mephisto**.
Для этого переиспользованы три основных staging services с историческими именами
`kalisto-bot`, `kalisto-web`, `kalisto-worker`; все три используют проверенный code
`abf43b0` и images `*:staging-mephisto-buyers-abf43b0`. Старый тестовый Kalisto больше
не является профилем этого тестового входа. Production Kalisto не изменён.
Три ошибочно привязанных Task Manager services `mephisto-*` остановлены, restart=no.
Отдельные `team-activity-analytics-staging-*` продолжают работать без изменений.

Перед запуском сделан staging dump, snapshots config/menu/container IDs и проверен
roster: 2 BDM, 8 buyer, 16 связей, 1 прежний admin. Новые staff memberships не
потребовались. Первый cutover остановлен readiness-проверкой: technician list не
может быть пустым при admin-only конфигурации, а старые health probes слота были
неприменимы к новому image. Восстановлено поддерживаемое пересечение admin/technician
для существующего технического получателя, использованы здоровые probes Mephisto;
перед повтором load_settings проверен в offline контейнере. Новых прав не выдавалось.

Наблюдаемо после исправления: 3 services running/healthy, restarts=0; getMe строго
`experementa1_bot`; public `/healthz` возвращает `profile=mephisto`; публичный JS
совпадает с release, Cache-Control=no-store. Проверены все 10 бизнес-пользователей
через настоящий staging HTTP API и их memberships через bot repository. Тикеты и
сообщения при проверке не создавались. Все наблюдавшиеся default/per-user menu
buttons **обоих** ботов остались прежними. Config, image, container IDs и restart
counts двух analytics containers не менялись; остальные 10 контейнеров сохранили ID.
Root bot получает явный MINIAPP_URL правильного Task Manager, а не выбирает другую
Mini App через menu lookup. Analytics handoff settings основного тестового бота
сохранены; отдельная аналитика не перенастраивалась. Production не затрагивался.

Активный private Compose:
`/home/vpnadmin/integration-task-manager-staging/task-manager-test.compose.json`
(`0600`, содержит env, не печатать и не добавлять в Git). Управление только тремя
Task Manager services: `task-manager-test.sh`; исходники: `task-manager-test-source`.
Прежние `kalisto.env`, `mephisto.env` и общий staging Compose не переписывались.
Backup и receipts: `backups/20261128-experementa1-mephisto-rebind`, в том числе
`rebind-verified.json`, `roles-http-verified.json`, `before-rebind.dump` и исходные
private snapshots. При будущих обновлениях не запускать отставленные services
с токеном отдельной аналитики и не использовать старый общий source для тестового входа.

На скриншоте `/start` отклонён Task Manager, а menu button открывает оболочку
отдельной аналитики, которая также показывает отказ в доступе к данным. Проверка
Task Manager не управляет авторизацией другого сервиса. Аналитический backend,
его env и menu button не менять при исправлении тестового Task Manager.

28 ноября прямой SSH `193.32.8.179:22` не отвечает. Не сработали также маршруты
через два доступных SSH-сервера; TCP-проверка с Hit0 подтвердила timeout на порту 22.
Уточнение актуального доступа было запрошено у владельца. До установления нового IP remote config, токены, menu
buttons и сервисы не менялись. После восстановления доступа перенос выполнен
и проверен, как описано выше.

## Тестовый Mephisto: баеры и общая команда — 22:47 МСК

На отдельном staging VPS `193.32.8.179` в `@testmaniken_bot` включён commit
`abf43b0`, ветка `codex/mephisto-buyer-access`. Перед тестами Mephisto выровнен с
production-кодом `a61847d`. Production остался на `a61847d` и не изменялся.

Обновлены только три сервиса проекта `integration-task-manager-staging`:
`mephisto-bot`, `mephisto-web`, `mephisto-worker`. Images:
`integration-task-manager:staging-mephisto-buyers-abf43b0` и
`dest-bot-miniapp:staging-mephisto-buyers-abf43b0`. Polling работает, web/worker
healthy, restarts=0, прежние runtime env сохранены. Все остальные 13 контейнеров,
включая три Kalisto, сохранили прежние ID.

Миграция `0020` проверена на настоящем восстановлении staging dump: fingerprints
26 прежних таблиц и все 11 тикетов совпали до/после миграции (новые default-поля
исключены из сравнения). После применения roster: 2 BDM-supervisor, 8 buyer-client,
16 активных связей; сохранены один существующий admin и один служебный client.
Удалённый аккаунт не добавлен. Mephisto `self_registration_enabled=false`,
Kalisto остаётся `true`.

Пройдены 98 bot + 149 unit/API + 33 PostgreSQL + 9 Node проверок, всего 289.
Финальный Mini App image повторно прошёл 149 тестов без сети. Полный HTTP workflow
create/message/review/return/review/accept/reopen выполнен на изолированной копии
реальной staging-БД с фактическим roster, фиктивным bot token и без внешней сети.
Там же проверены unknown=403, чужой buyer-ticket=404 и запрет internal notes.
На работающем стенде read-only HTTP smoke прошёл для всех десяти бизнес-аккаунтов;
публичный health=200. Production-токены не использовались. Проверка не создавала
тикетов и не отправляла Telegram-сообщений на работающем стенде. Реальный запуск
через Telegram WebView пользователями остаётся ручной приёмкой.

Код: `/home/vpnadmin/integration-task-manager-staging/source-mephisto` →
`releases/20261125Tmephisto-buyers-abf43b0`. Основной `source` Kalisto не менялся.
Выбор images: `/home/vpnadmin/integration-task-manager-staging/mephisto-images.yaml`;
он используется вместе с прежним staging Compose и `staging.env`.
Закрытый input roster: `/home/vpnadmin/.config/integration-task-manager-staging/mephisto-access.csv`.
После редактирования CSV нужен явный dry-run/apply скрипта; актуальные права — в БД.
Реальные IDs, имена и CSV не входят в Git.

Backup/rehearsal receipts:
`/home/vpnadmin/integration-task-manager-staging/backups/20261125-mephisto-buyers-abf43b0`.
Сохранены `before.dump`, `before-cutover.dump`, прежние images/runtime metadata,
restore/migration/roster/HTTP receipts, checksum artifacts. Временные PostgreSQL,
preview web и сети тестов удалены. При сбое после активации используется fail-closed
остановка Mephisto: старые образы не умеют ограничивать buyer и не являются
безопасным автоматическим откатом. Детали — [MEPHISTO_BUYERS](MEPHISTO_BUYERS.md).

## Production Kalisto и Mephisto

В 20:33 МСК проверен выпуск `a61847d` на `172.105.249.196`. Он включает первый
пакет `e0c0bd6` и исправления атомарности черновиков/доставки уведомлений.

Обновлены только шесть контейнеров:

- `integration-task-manager-kalisto-1`, `integration-task-manager-mephisto-1`:
  `integration-task-manager:20261125-reliability-a61847d`;
- `dest-bot-miniapp-{kalisto,mephisto}-{web,worker}-1`:
  `dest-bot-miniapp:20261125-reliability-a61847d`.

Оба polling-процесса работают, четыре Mini App healthcheck — healthy, restarts=0.
Девять остальных работающих контейнеров сохранили прежние ID. Advertiser sync,
FTD, Domain Monitor, Telegram Monitor, Explorer/reporting, Caddy и PostgreSQL
не пересоздавались.

Код обоих запусков теперь из одного release:
`/home/teamactivity/integration-task-manager/releases/20261125Treliability-a61847d`.
`integration-task-manager/source` указывает на него, `dest-bot-miniapp/source` —
на его `services/task-miniapp`. Runtime-файлы ссылаются на новый image tag;
profile credentials, роли, allowlists, аналитический handoff и URL не менялись.

## Проверки и сохранение данных

- Production-образы прошли 96 тестов ботов и 145 тестов Mini App с отключённой
  сетью. До выпуска отдельно прошли 27 PostgreSQL и 7 Node проверок.
- Настоящий production dump восстановлен в изолированный PostgreSQL 16 без
  публичных портов; `0018–0019` проверены на восстановленной копии.
- При production cutover остановлены только шесть целевых контейнеров, сделан
  финальный dump, применены `0018_preserve_membership_revocation.sql` и
  `0019_outbox_delivery_ownership.sql`. Fingerprints всех 26 прежних таблиц
  `ticketing` совпали до/после миграций, 208 тикетов сохранены. Новая версия — `0019`.
- Локальные и публичные health endpoints обоих Mini App возвращают правильный
  профиль; JavaScript совпадает с коммитом, `Cache-Control: no-store`;
  анонимный `/api/me` возвращает 401.
- Старые 181 недоставленное уведомление Mephisto с attempts=8 переведены worker
  в terminal `dead_letter` без новых попыток. Причина прежнего общего
  `TelegramDeliveryError` неизвестна. Повторная отправка не запускалась.
- Не создавались проверочные production-тикеты, не отправлялись тестовые
  сообщения, не вызывался OpenRouter. Полный пользовательский проход в реальном
  Telegram WebView после выпуска не выполнялся.
- Временные PostgreSQL и internal network проверки restore удалены.

## Backup и откат

Закрытый каталог на production:
`/home/teamactivity/integration-task-manager/backups/20261125-production-reliability-a61847d`.

Содержит `before.dump`, `before-cutover.dump`, резервные конфиги/runtime,
прежние source paths и image references, build/test logs, результаты restore и
live migration, `release-verification.json`, `success.utc`. Доступ root-only;
секретные материалы не скачивались на ПК и не добавлялись в Git.

`rollback.sh` в этом каталоге возвращает точные прежние образы шести сервисов,
source links и runtime selection. Миграции `0018–0019` и пользовательские данные
при откате образов сохраняются. Старые образы и releases оставлены на сервере.
Не смешивать workers прежней и новой версии и не сбрасывать dead-letter очередь.

## Карта исправлений

- [MINIAPP_ONLY_CHAT](MINIAPP_ONLY_CHAT.md): чат открывает Mini App; пересылка
  офферов в черновики сохранена, старые callback не меняют тикеты.
- [RELIABILITY_FIXES_20261125](RELIABILITY_FIXES_20261125.md): атомарный submit,
  идемпотентные повторы, владение попытками outbox, безопасная диагностика.
- `services/task-miniapp/scripts/outbox_status.py`: read-only агрегаты доставки.

В production режим баеров/закрытая выдача доступа ещё не внедрён. Публикация коммитов в
GitHub в рамках данного выпуска не выполнялась; production собран из локального
зафиксированного `a61847d`.

Composite-fix release archive:
`/home/teamactivity/integration-task-manager/releases/20261207Tmephisto-composite-9304a0e/`.
Backup/receipts `/opt/team-activity-prod/build/composite-fix-20261207/`:
DEPLOYED.json, PUBLIC_VERIFIED.json, PUBLIC_BROWSER.json, TESTS.json, REAL_CASE.json,
compose.before.private.json (secret; не выводить). Rollback — только mephisto-web
image285170ded065... из DEPLOYED.json, затем recreate этого сервиса; БД не откатывать.