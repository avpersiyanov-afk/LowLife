# API v1

Базовый путь /api/v1. Машинная схема доступна сотрудникам через GET /api/v1/openapi.json. Все POST требуют заголовок X-LowLife со значением 1. Обычный формат тела application/json. Размер запроса до 8 МиБ. Межсайтовые POST не принимаются. Серверный шлюз заполняет роль и имя из Windows. Не передавайте секрет шлюза приложениям.

| Операция | Назначение |
|---|---|
| GET /info, /overview | Пользователь, поля, связи, СУБД, версии, сводка |
| GET /rows/{entity} | Поиск q, sort, desc, offset, limit до 500, filters в виде JSON |
| GET /record/{entity}/{id}, /history/{entity}/{id} | Состояние и снимки |
| GET /dependencies/{entity}/{id} | Зависимые сущности, до 5 переходов и 501 строки на таблицу за шаг |
| POST /names | Объект из имён таблиц и массивов UUID в подписи |
| POST /changes?preview=true | Проверка массива изменений с откатом. Для записи уберите preview |
| GET /compare?start=1&end=2 | Разница выпусков. Без end сравнение с кандидатом |
| POST /publish?expected=... | SHA-256 из compare, публикация всех утверждённых изменений |
| POST /pin?project=...&number=2&expected=1 | Перевод проекта с проверкой предыдущего номера |
| POST /release_state?number=1&archive=true | Архивирование неиспользуемого старого выпуска |
| GET /sync?project=...&base=0 | Полный снимок или дельта от указанного выпуска |
| POST /resolve?mode=build | Факты для объяснения, работает по текущим записям |
| GET /conflicts | Возможные конфликты без анализа пересечения условий |
| POST /scan?project=...&model=... | Массив неизвестных типов |
| POST /recognize/{id}?version=1&symbol=... | Подтверждение привязки |
| GET /excel/{entity} | Таблица Excel |
| POST /import/{entity}?fmt=json&project=... | Бинарное тело application/octet-stream. Повторите с apply=true и expected из token |
| POST /backup | Ручная резервная копия администратора |

Создание нескольких связанных записей

```json
[
  {"entity":"projects","alias":"p","data":{"code":"LAB2","name":"Учебная площадка"}},
  {"entity":"project_models","data":{"project":"@p","code":"LAB2-M","name":"Модель 2"}}
]
```

Для обновления добавьте id и version. Для восстановления вместо data передайте restore с номером старой редакции и текущую version. Конфликт возвращает 409. Перечитайте запись и историю перед повтором. Ошибка проверки данных обычно даёт 422.

## Интеграции

Выделите агенту отдельную группу LL_AGENT_SID. Разрешены POST /agent/{operation} и GET /agent/compare_versions со start и end. Для чтения можно задать номер опубликованного выпуска в query number. Без него читается последний выпуск, поэтому для воспроизводимости передавайте номер явно.

Поиск и чтение — search_equipment, get_equipment, resolve_family, resolve_parameters, get_connection_rules, get_typical_solution, get_applicable_checks, get_requirements, get_project_profile, find_similar_issues. Обычный запрос принимает q и точные фильтры по полям. get_applicable_checks с product раскрывает класс и роль. get_dependencies принимает id и возвращает прямые ссылки. explain_mapping и resolve_schematic_family используют факты из [описания движка](mapping-engine.md).

propose_mapping, propose_check и propose_solution принимают поля новой записи. Сервер принудительно ставит статус proposed и источник agent. Публикация, утверждение и запись в Revit агенту недоступны. Внешних ИИ-вызовов нет.

## Запуски и знания

POST /runs принимает token (UUID повторяемой операции), release, model, system, started (ISO), keys и массив results. Для результата обязательны key, остальные поля — element_id, unique_id, sheet, view_name, expected, actual, description, severity. Доступны только зарегистрированные проверки, действующие в данном выпуске, модели и системе на дату запуска. Повтор того же тела тем же пользователем вернёт duplicate. Другое тело с тем же token вернёт 409. Изменять результаты через /changes или подменять через общий импорт нельзя. GET /runs/{uuid} показывает выпуск, редакции и повторную проверку фактического значения sheet.parameter. Для нативных проверок replay=null.

Через POST /agent/expand_solution с edition можно раскрыть состав утверждённой редакции, умножить количества и получить пути вложения, роли и допустимые варианты. Передайте факты проекта и системы для условий. POST /agent/select_cable принимает product, connection_role, system, project и факты для условий. POST /agent/applicable_requirements отбирает требования по контексту, дате date и исключениям. Для воспроизводимости передайте query number.

GET /rows/{entity}?lookup=true&limit=60 возвращает краткие записи без архивных. Для revit_family_types доступен фильтр purpose со значениями model, schematic и tag. Поиск обрабатывает запросы до 256 символов, использует text_search и не удерживает весь найденный набор в Python.

POST /api/v1/agent/audit_solution принимает edition и system (UUID), необязательный project, факты условий и inventory. В inventory ключом служит локальный идентификатор экземпляра, значением UUID изделия. Не более 10 000 экземпляров. Для заданного выпуска используйте query number. Ответ содержит parts с путями редакций и назначенными экземплярами, число недостающих единиц missing, списки нераспознанных unresolved и лишних unused. Нулевой дефицит не исключает нераспознанного оборудования. Без записи в БД.
