# Mephisto: удаление черновиков — production, 19 декабря 2026

**Выложено и проверено в 12:55 МСК.** Владелец подтвердил в настоящем Telegram
Desktop, что в @experementa1_bot после удаления черновиков список рекламодателей
работает, и прямо разрешил продвижение в рабочий Mephisto.

## Изменение и границы

Обновлён только `mephisto-web`, публичный адрес прежний:
https://team-activity.wisd.me/mephisto/. Подтверждение удаления теперь внутри
формы, с «Отмена»/Escape/Back, без системного window.confirm. Ожидание autosave,
свежая версия/CAS и защита повторного DELETE сохранены. Неинтерактивный toast
пропускает клики. После удаления не запускается синхронизация AIO.

Старая база image `3c65fa4528accf98531fc264012f9500f1d25710d0dd7a34b04a50501189c97a`.
Продвинут уже проверенный test image
`770d36279009db234257ff007b6ff547c122b063bf81f3d81ee90458cc3da87a`.
Файлы `/app` и установленного `dest_miniapp` сравнены целиком по SHA256:
отличаются только `web/index.html`, `web/assets/app.js`, `web/assets/styles.css`.
Docker layers — прежняя база плюс три COPY. Содержимое и зависимости candidate
совпали с реально работающим стендом, который проверил владелец. Другие локальные
изменения submit recovery в этот образ не включены.

Не менялись backend-код, зависимости web, схема/права/данные БД, runtime environment,
порты и mounts. Telegram bot, workers, Kalisto, тест, аналитика, мониторы и Caddy
не пересоздавались. Изменение private Compose — только `services.mephisto-web.image`.

## Проверки

- Перед выкладкой повторно прошли все132 Node-теста и синтаксис точного runtime JS.
  До staging прошли два isolated browser сценария и negative control старой сборки;
  пользовательский Desktop-тест теперь также положительный.
- Read-only image comparison: только три указанных файла; все зависимости совпадают
  со staging. Предыдущий аудит exact web image:21 пакет, уязвимостей0; новых зависимостей нет.
- Production web healthy, restart0, ошибок старта не обнаружено.
- HTTPS health Mephisto/Kalisto/test:200. Без сессии Mephisto me/drafts/advertisers:401.
- Все4 versioned публичных asset совпали с тестовой сборкой по SHA256.
- Остальные18 работавших контейнеров сохранили ID/image и продолжают работать.
- Для smoke не удаляли и не меняли реальные черновики, не создавали тикетов,
  не запускали AIO/model calls. Полезные данные и рабочие allowlist не изменялись.

Первое применение автоматически откатилось из-за избыточного сравнения opaque
Docker image identifiers: container и локальный image store представляли проверенный
образ разными ID. Старый образ/config и environment проверены после отката.
Проверка исправлена на полное соответствие файлов; повторное применение и финальный
HTTPS smoke успешны. Первый rollback не был отказом самого приложения.

## Карта файлов, квитанции и откат

| Объект | Путь |
|---|---|
| Runtime config | `/opt/team-activity-prod/compose.private.json` |
| Приватный deployment/rollback | `/opt/team-activity-prod/changes/mephisto-inline-confirm-20261219` |
| Предыдущий config | `compose.before.private.json` в deployment-каталоге |
| Квитанции | `PREFLIGHT.json`, `APPLIED.json`, `SMOKE_VERIFIED.json` |
| Проверенные manifests | `before-files.json`, `tested-files.json` |
| Тестовый source/release | `/opt/task-manager-test/releases/20261219-inline-confirm` |
| Канонический frontend | `services/task-miniapp/src/dest_miniapp/web/{index.html,assets/app.js,assets/styles.css}` |
| Регрессии | `services/task-miniapp/tests/draft_delete_confirmation.test.cjs`, `tests/browser/draft_delete.browser.cjs` |
| Одноразовые helpers | Explorer `.work/test-bot-20261219/{production_preflight,promote_production,verify_production}.py` |

Для отката после проверки отсутствия последующих изменений восстановить из private
копии только старое значение image у `mephisto-web` и пересоздать только этот сервис
с `--no-deps --no-build --pull never`. Повторить health/public assets/anonymous API.
Откат всей БД, удаление drafts или перезапуск остальных сервисов не нужны.
Private configs и сырой вывод Compose не печатать: там могут быть секреты/предупреждения
интерполяции. Источники и квитанции сохранены; commit/push в этой задаче не выполнялись.
