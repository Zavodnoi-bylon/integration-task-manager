# Полный нейминг Mephisto — 29 ноября 2026

С выпуска `c88743e` оба Mini App снова используют общий image и source. Временный
MEPHISTO_IMAGE_TAG убран из production runtime; актуальный выпуск — STATUS.
Ниже сохранено описание первоначального отдельного выпуска Mephisto.

В Destination и пересланном черновике появились две строки одиночного выбора:
FB / ASO / своё значение и Slots / Crash / своё значение. Свой ввод включается
переключателем. Значения и признаки ручного выбора сохраняются в черновике.

OR возвращает типизированные компоненты, backend собирает название:
Advertiser | Product | Source | Approach | GEO | Rate | CAP | optional Landing.
Без Product берётся выбранный Advertiser. Приоритет Source/Approach: ручной выбор,
явные данные оффера, затем FB/Slots. Пропущенные GEO/ставка/валюта блокируют создание, кроме явно выбранных исключений:
«Без ставки» (`no_rate=true`) полностью исключает компонент Rate;
«Мультигео» (`multigeo=true`) ставит `MULTIGEO`. Оба флага независимы, false
по умолчанию, передаются в naming_preferences и сохраняются в существующих
JSONB mephisto_naming/form_state черновика. Исходный текст оффера не меняется.
Выбор применяется backend независимо от ответа модели; новые SQL-миграции не нужны.
Невыбранные флаги не меняют прежний idempotency fingerprint.

URL проходит прежние проверки статических параметров, advertiser tail и tracking.

Ошибка подготовки в Mephisto больше не создаёт fallback-тикет. API возвращает 422
с отсутствующими полями либо 503 при техническом отказе. Форма остаётся заполненной,
пересланный черновик сохраняется доступным для исправления. Разрешено повторно
занять failed reservation черновика с исправленным payload; completed/processing
reservation с другим payload остаётся конфликтом. При отказе нет тикета, события,
outbox и расходования публичного номера.

Ошибки API разделены: `missing_offer_fields` (422, список недостающих полей),
`link_processing_failed` (502, проверка трекинга), `processing_configuration`
(503, настройки), `processing_result_invalid` (502, ответ обработки) и
`processing_unavailable` (503, временная недоступность). Совет подождать есть
только в последней категории. Отсутствие URL определяется до вызова OR;
GEO/ставка/валюта собираются по всем результатам. Inline-плашка сохраняет
переносы строк и выводит каждое отсутствующее поле отдельно. В журнал попадают
только фиксированная категория и имена полей, без исходного текста, URL и ключей.

## Карта файлов

- `app/services/mephisto_naming.py`: типизированный разбор и сборка.
- `content/destination/system_prompt.md`: отдельный response mode Mephisto.
- `services/task-miniapp/src/dest_miniapp/{dto,use_cases,api,canonical,postgres,postgres_uow}.py`:
  валидация, адаптер OR, отказ до транзакции создания, черновики и повтор.
- `services/task-miniapp/src/dest_miniapp/web/`: обе формы и inline error.
- `services/task-miniapp/migrations/0021_mephisto_naming_preferences.sql`: JSONB
  preferences в существующей таблице черновиков; новая сущность не вводится.
- `services/task-miniapp/compose.yaml`: override `MEPHISTO_IMAGE_TAG` для двух
  сервисов Mephisto. По умолчанию используется общий `IMAGE_TAG` как раньше.
- `docs/faq/mephisto/`: справка автора и технаря.

## Проверки и выпуск

107 root Python, 158 Mini App/API, 36 PostgreSQL integration и 20 Node checks
пройдены. Migration 0021 проверена на реальном restore production dump: данные
27 прежних таблиц ticketing сохранены, включая approved admission и роли.
Локальный Chrome: 18 проверок на каждой фактической ширине 320/360/390 CSS px;
обе строки помещаются, custom input включается, отказ сохраняет форму и диалог.

Production-выпуск ограничен `mephisto-web` и `mephisto-worker`. Общий `IMAGE_TAG`
и alias `source` остаются на прежнем выпуске Kalisto; отдельный `source-mephisto`
указывает исходники Mephisto. Перед запуском проверяются итоговые Compose images,
создаются dump/runtime backup. Migration 0021 добавочная и совместима с прежними
ботами. Для отката убрать override либо вернуть его прежнее значение, запустить
только два сервиса; колонку preferences и данные не удалять.

При следующем общем обновлении двух профилей нужно обновить либо убрать
`MEPHISTO_IMAGE_TAG`: установленный override приоритетнее общего `IMAGE_TAG`.

Фактический deployed release, health, контрольные суммы публичных assets и
сравнение остальных container IDs фиксируются после выкладки в `docs/STATUS.md`.
