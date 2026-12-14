# Task Manager → AIO controller: production

## Текущий статус — 14 декабря 2026, 16:23 МСК

Подключён только advertiser-sync, image b8347c58eb26, running/restarts0/errors0.
Первый scheduled cycle всех3направлений завершён, live manual list+parameters прошёл.
Остальные19контейнеров прежние. Прямого fallback нет, AIO_TOKEN пустой.
27dependencies/0known vulnerabilities,34focused+5cutover+9receivertests.
[Фактический выпуск, конфигурация и откат](../deploy/releases/aio-controller-adapter-20261214/DEPLOYMENT.md).

Далее — исторические записи подготовки. Статус OFF и прежние candidate images
ниже относятся к этапу до разрешённого подключения, а не к текущему production.


Статус: локальный адаптер реализован и проверен; **этот адаптер в production не выкладывался**.
Флаг по умолчаниюfalse. До готовности опубликованного Explorer API не включать.
Базовый адаптер: локальный `a216094`, ветка `codex/aio-controller-adapter-20261214`.
Кандидат дополнен независимым manual producer и защитой фоновых снимков; ниже
описан новый image. Git push не выполнялся.

## Фактические запросы действующего advertiser-sync

Проверены source и безопасные настройки рабочего контейнера14декабря.

1. **GET `/api/v1/auth/user`**, без JSON body, AIO token query parameter.
   Парсер читает `available_tenants[].tenant.{uuid,name}`.
2. **POST `/api/v1/tables/data`**:
   `request["MTK\\Settings\\Advertisers"]` с тем же `table`, page≥1,
   limit100(до100), search="", sort_key="created_at", sort_direction="desc",
   analytics_position1, filters/dates/metric_filters/metric_definitions=[],
   metric_definition=null, hide_empty_metrics=false, hide_bots=true,
   unwrap_tree=false, hide_trash=false, event_time_attribution=false,
   back_fix_attribution=false. Парсер читает
   `["MTK\\Settings\\Advertisers"].response.{rows,next}`.
3. **POST `/api/v1/actions/data`**, только загрузка формы:

```json
{
  "uuids": ["<advertiser_uuid>"],
  "action": "Advertiser\\Create",
  "arguments": [],
  "repository": "Eloquent\\AdvertiserRepository"
}
```

Несмотря на название Create, это read-only загрузка данных формы по существующему
UUID. `/actions/run`, update/save и другие actions не нужны и не разрешаются.
Парсер находит `fields[].name=="settings"`, JSON-decodes `value`, читает
`settings.parameters`(string/null→empty), затем `.strip()`.

Секреты, их fingerprints и конкретные tenant UUID в этом handoff не включаются.
Aliases: `ta`, `ai-buying-g`→Kalisto; `theraw`→Mephisto.
FA Finance не включать. Token-level discovery использует разрешённый alias:
`theraw` при выбранном Mephisto, иначе`ta`. При ручном claim выбор делается по
claimed профилям. Controller фильтрует discovery по consumer allowlist; отдельный
глобальный tenant `catalog` не нужен и адаптер его не принимает.

## Текущие повторы и расписания

- HTTP timeout40s, максимум3попытки на запрос/страницу/форму/discovery.
- Retry на429,500,502,503,504и transport errors. Без Retry-After:1s,2s;
  Retry-After numeric ограничен0–60s. Другие4xx не повторяются.
- `x-ratelimit-remaining<=2`: существующая локальная пауза60s после успешного ответа.
- Между запросами форм одного цикла1.1s. Incremental12h, полный refresh24h.
- Если весь scheduled cycle упал, существующий `finally` всё равно переносит
  следующий scheduled запуск на12h. Manual request отмечается failed, loop sleep5s.
  Это прежнее поведение, адаптер его не меняет; важно проверить доступность до включения.
- Legacy production(flagOFF): Mini App пишет profile-scoped refresh request в PostgreSQL;
  прежний worker вызывает `claim_refresh_profiles` каждые5s, только между циклами.
  Повторно забрать running можно после1800s. Claim→run_once→run_cycle→commit_sync→
  complete_refresh_profiles(succeeded/failed). Схема и этот протокол не меняются.
- В новом кандидате(flagON) это ограничение **устранено**: отдельный poll/manual
  producer продолжает читать intake во время scheduled cycle. На каждый профиль
  допускается только один manual task; разные профили имеют независимые producers,
  поэтому второй manual не ждёт завершения первого полного цикла.

## Manual во время незавершённого background

Manual discovery/pages/details отправляются как manual независимо от текущего
scheduled. После обнаружения запроса(интервал5s) его первый HTTP поступает в
controller, не ожидая конца background cycle. Реальную отправку в AIO регулирует
тот же controller: один уже выполняющийся HTTP/cooldown/fairness не обходятся.

Для пересекающихся профилей используется поколение снимка: manual claim инвалидирует
незакоммиченный background snapshot. Уже отправленный фоновый HTTP завершается
штатно; перед следующим HTTP(включая caller retry), после страницы/детали и перед
записью выполняется checkpoint. Устаревшие данные не записываются. Background
возобновляется после manual с повторным чтением текущего full/incremental state,
не со старым накопленным списком параметров.

Все seed/state-read/commit sections сериализуются одним write lock. Поколение
повторно проверяется **после захвата lock**. Если фоновый commit уже начался до
manual claim, он заканчивается раньше manual write; если ещё ждалlock — старый
commit отвергается. Это защищает и параметры, и full/incremental timestamps/watermark.
Разные профили могут выполнять HTTP независимо, но их записи не накладываются.

Существующий PostgreSQL intake/audit и commit_sync SQL не менялись. Свои активные
manual profiles исключаются из stale-claim polling даже после1800s. Резервация
остаётся до успешной записи завершения в аудит: повтор DB-finalization не вызывает
повторный sync. После ошибки manual аудит получает failed, фон перечитывает state
и восстанавливается. Один serving worker; не запускать параллельные standalone
`--once` в обход координатора.

## Сверенная проекция в локальный контроллер

| operation | tenant alias | payload |
|---|---|---|
| `tenants` | разрешённый`theraw`либо`ta` | `{}` |
| `tables` | `ta` / `ai-buying-g` / `theraw` | весь исходный`request["MTK\\Settings\\Advertisers"]`payload |
| `advertiser_parameters` | тот же | исходные`uuids/action/arguments/repository` |

Адаптер разрешает только точный штатный list payload, проверяет единственный UUID
и строгое равенство разрешённых action/repository/arguments. Controller повторно
проверяет policy. Прямые URL/token/headers tenant не передаются в очередь.
`body` terminal envelope всегда raw UTF-8 string; decoded JSON отвергается,
денежные числовые лексемы не пересобираются. Возвращаются только quota/retry/content-type
headers, включая heavy/concurrency. Строковыйbody без изменений поступает прежним
парсерам. Socket timeout25s, poll wait0–20s, общая deadline600s.

Состояния queued/running и terminal succeeded/failed сверены с текущими
`deploy/aio-controller/{server,policy,queue_store}.py` Explorer. Контроллер ещё не
подключён к production; окончательная внешняя публикация и consumer policy ожидаются.

Адаптер: свежий UUID на одну логическую upstream HTTP-попытку; неопределённая
доставка POST повторяется только с тем же UUID/body. Poll повторяет тот же job ID.
После terminal upstream429/5xx/network existing caller retry создаёт новый UUID.
Неопределённый queue outcome/истечение ожидания не должно незаметно создавать
другой job или обращаться прямо к AIO. При включённом флаге fail closed.
`upstream_outcome_unknown` после crash не превращается в TransportError и не
порождает автоматическую новую попытку. Ограничены три попытки доставки одного
POST с неизменным key/body; GET retries всегда относятся к тому жеjob.

## Код, конфигурация и проверки

Канонический Task Manager repo:

- `app/integrations/aio/controller.py` — только advertiser read transport;
- `app/workers/aio_advertisers.py` — флаг, aliases, подключение транспорта и
  отдельные scheduled/manual producers;
- `app/workers/advertiser_scheduling.py` — поколения, активные leases по профилям,
  serialized database sections;
- `deploy/aio-advertisers.env.example` — выключенный флаг и backend-only конфиг;
- `tests/test_aio_controller.py` —16новых тестов.
- `tests/test_advertiser_priority.py` —8проверок interleave, simultaneous manual,
  coalescing, commit races и восстановления после ошибок.

Env names: `AIO_ADVERTISER_CONTROLLER_ENABLED=false`, `AIO_CONTROLLER_BASE_URL`,
`AIO_CONTROLLER_SERVICE_TOKEN`, `AIO_CONTROLLER_MAX_WAIT_SECONDS=600`.
При OFF сохраняется обязательный AIO_TOKEN и прямой прежний клиент. При ON
достаточно service credential; реальный AIO_TOKEN не требуется и не передаётся.
Неверный/недоступный контроллер не переключает worker обратно на прямой AIO.

Все157root unit tests проходят, Ruff E9/F чистый. Дополнительно Linux
`--network none`: адаптер→настоящий ASGI API/Policy/SQLite/Worker контроллера,
временная SQLite и synthetic upstream. Все3операции проходят; manual class,
heavy/concurrency headers и точная длинная дробная числовая лексема сохранены.
Контрольные запросы в AIO/Telegram и записи в production DB отсутствуют.

Private test log (без production данных):
`/opt/team-activity-prod/build/aio-controller-contract-20261214/conformance.log`.
Действующие контейнеры/конфиг/секреты/таймеры и Mini App не менялись этим кандидатом.

## Кандидат и rollback (ещё не подключён)

Подготовлен отдельный worker image:
`sha256:83e71ac4c7e01dece265106c32e920accf5652fb3793a1e4e9126567b6da3cd9`.
Baseline действующего advertiser-sync:
`sha256:41ba14f73c658327a21f9ae896bd26a3d2202d5548987f7c4f4f398b8c7d0187`.
Новый image сохраняет исходные слои/config/dependencies и меняет только
`app/integrations/aio/controller.py`, `app/workers/aio_advertisers.py`,
`app/workers/advertiser_scheduling.py`.
На этом реальном worker baseline прошли34Linux-теста(16adapter+8priority+10advertiser
regressions), `RUN --network none`. Подготовка image не запускала worker и
не подменяла production container; его ID/config/StartedAt отдельно сверены.

До включения необходимо: подтверждение публикации controller/HTTPS route;
consumer credential с правильной policy; private checkpoint прежнего service env
и image; разрешение на переключение именно advertiser-sync. Сейчас этого нет.
Безопасный rollout не должен затрагивать Mini App, bots, FTD или других consumers.

При будущей проверке классификации:

- `manual`: claimed профили из UI, включая совпадение со scheduled; discovery
  также manual; независимый task на профиль без ожидания конца scheduled cycle;
- `scheduled`: обычный12hзапуск и суточная reconciliation в существующем цикле;
- `bulk`: только явный backend-вызов `run_once(request_class="bulk")`; этот
  адаптер не создаёт новое расписание и не превращает daily full в ручную работу.

План отката после будущего подключения: остановить только новый advertiser-sync,
вернуть исходный immutable image и private checkpoint его env; убедиться, что
controller flagfalse, прежний AIO_TOKEN доступен и нет второй polling-копии worker.
Не откатывать PostgreSQL/catalog и не перезапускать другие consumers. Автоматического
прямого fallback при включённом контроллере нет; rollback — явное действие.

Build/test artifacts и CANDIDATE.json сохранены в отдельном закрытом каталоге
VM1000, код Dockerfile — в каноническом repo
`deploy/releases/aio-controller-adapter-20261214/`. Это не production deployment.
Новый build root: `/opt/team-activity-prod/build/aio-controller-worker-priority-20261214/`.
Предыдущий кандидат80c5a131 superseded; не использовать его для rollout.

Подключение к production заблокировано до подтверждения Explorer API, безопасной
передачи consumer credential и отдельной команды владельца на выпуск.
