# Mephisto: новый рекламодатель и исходные URL

1 декабря 2026 владелец уточнил поведение: при выборе **Новый рекламодатель**
Mephisto собирает нейминг через OR, но передаёт URL из оффера без изменений и
без проверки параметров advertiser. У такого рекламодателя ещё нет настроенного
хвоста. Проверка placeholder до его настройки ошибочно блокировала создание задачи.

Пример Fonbet Batery: реальный OR успешно вернул продукт Batery, GEO IN и ставку
15$, но warning `unresolved_tracking_placeholder` заблокировал результат. В других
попытках пустой хвост приводил к `missing_placeholder_mapping`. Это проблема режима
нового рекламодателя; доступность OR и баланс не являлись причиной проверенного отказа.

## Граница режима

- Workflow сам выводит `DestinationFormatRequest.new_advertiser` из серверного типа
  `NewAdvertiser`. Дополнительного флага в HTTP payload нет.
- Только адаптер Mephisto передаёт `preserve_source_urls=True` в DestinationService.
  Kalisto сохраняет свой существующий passthrough для новых рекламодателей.
- Сервис допускает режим только с компонентами Mephisto, без настроенных хвоста и
  external_id_policy. Для обычного выбранного рекламодателя режим не включается,
  в том числе если его хвост пуст.
- Доверенный prompt context содержит `destination_url_policy=source_passthrough`.
  OR извлекает компоненты; URL из ответа модели не используются.
- `parse_mephisto_results(..., source_urls=...)` связывает каждый нейминг с исходной
  ссылкой по порядку и не блокирует её из-за tracking warnings. Макросы, заглушки,
  static values и encoding остаются как в сообщении. Число ссылок, JSON/schema,
  GEO/ставка/валюта и компоненты нейминга по-прежнему проверяются.

Все URL существующих рекламодателей проходят прежний tracking contract.
Каталог, параметры рекламодателя и важный комментарий не перезаписываются.
Сохраняется отметка **Новый рекл**. Новых миграций нет.

## Карта и проверки

`services/task-miniapp/src/dest_miniapp/use_cases.py`, `canonical.py` — выбор режима;
`app/services/destination_service.py`, `mephisto_naming.py` — серверная подстановка
исходных ссылок; `content/destination/system_prompt.md` — условное правило OR.
Tests: `tests/test_new_advertiser_passthrough.py`, `test_mephisto_naming.py`,
Mini App `test_canonical_adapter.py`, `test_use_cases.py` и PostgreSQL integration.
Публикация и реальные проверки фиксируются отдельно в `STATUS.md`.

Опубликовано только в Mephisto 1 декабря: release `21eeebb`, два сервиса healthy.
117 root, 185 Mini App и 48 PostgreSQL проверок пройдены. Реальный Fonbet Batery
вернул ожидаемый нейминг; исходный URL с `{partner_click_id}` сохранён посимвольно.
Production-тикет во время проверки не создавался. Receipt:
`/home/teamactivity/maintenance/new-advertiser-21eeebb/verified.json`.
