# Поиск по номеру тикета

Оба Mini App принимают название и публичный номер: `292`, `#292`, `# 00292`.
Номер сравнивается точно, после удаления ведущих нулей. Поиск по видимому названию
сохраняется, включая Destination naming. Внутренний глобальный ticket_id и номер
деста AIO не являются номером тикета и этим изменением не добавляются в поиск.

SQL использует параметры и объединяет поиск названия/номера в скобках, внутри
прежних условий profile/scope/status/issued. Длинный числовой запрос не вызывает
bigint overflow. COUNT и страница используют одно условие. Миграций нет.

Проверки до выкладки:210локальных unit/API tests, Ruff;4Node tests на каждом
фактическом production JS baseline. Отдельная internal сеть и tmpfs PostgreSQL:
3integration tests на каждом candidate (в обоих профилях), включая недоступность
чужих задач, supervisor/buyer, одинаковые публичные номера разных профилей,
расхождение с internal ID, status, paging и литеральный поиск `%_`.
Синтетическая БД не использует production-данные или credentials.

Наборы Linux unit/API210 на исторических профилях сравнивались с теми же baseline:
новых отказов нет, новые search tests зелёные; старые расхождения других фич
(Kalisto24subtest/error entries, Mephisto2) не исправлялись и не скрываются.
Оба runtime набора зависимостей проверены свежим pip-audit,0known vulnerabilities.
Зависимости образов не меняются.

Кандидаты на14декабря2026:

- Kalisto: base40015b1a3435 → `sha256:2daa1d7e70e989033ec540157c61e9a8957c580f07bd581afb5f1636dd8a7281`.
- Mephisto: base25315067cbd8 → `sha256:d33c1578cb307596baf5777d863ad2d63031f0d0981cb38fac784c4af3eb5139`.

В каждом image меняются только `dest_miniapp/canonical.py` (блок query.search) и
`web/index.html` (label/placeholder). Остальной код каждого профиля сохраняется.
Нельзя копировать весь общий canonical.py поверх другого профиля: у них есть
различия независимо развёрнутых возможностей.

Build/test/audit: `/opt/team-activity-prod/build/ticket-number-search-20261214/`.
Production target: VM1000, только kalisto-web и mephisto-web, private Compose
`/opt/team-activity-prod/compose.private.json`. Env/ACL/БД/workers не меняются.
При выкладке сохраняется свежий private checkpoint. Откат — только этих2images
поверх текущего Compose, без восстановления БД и без запуска тестового стенда.
Deployment receipt будет дополнен после фактической проверки.
