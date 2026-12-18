# Карта интеграций

[Реестр](inventory.md) строится командой python -m apps.engineering.inventory из файлов Git. Зависимости определены по упоминаниям имён модулей, маркеры по тексту. Это статический анализ, включая комментарии. Он может пропустить динамический импорт. Если ниже нет явного указания на подключение, сохраняется прежний путь исполнения.

- PR #483, fdae1694. documentation_mapping.generate → propose → merge → проектный JsonStore → approved → candidates. Ключ узла состоит из обозначения, семейства, типа. У модели допустим фрагмент типа. Сохранять origin и редактированную подпись раздельно. hits и blank зависят от запуска. При переносе подтверждения в корпоративный контур требуется повторное утверждение.
- BuildScsSchematic, BuildSotSchematic и BuildSkudSchematic читают пары категория → локальные идентификаторы типов устройств и символ схемы. В СКУД дополнительно используются сигнатуры групп и точки прохода. Имена категорий значимы для существующей раскладки. Централизовать типы, не переносить числовые ключи между документами.
- scs.classify_element, маски fire_alarm и настройки СОТ дают кандидатов. Ключевые слова не подтверждают изделие. fop_catalog.CATALOG и settings_core.SavedSettings уже объединяют роли, повторяющиеся в отдельных окнах. Сохранять явные пустые значения и исключения. Масштаб, выбранные виды, раскладки, пути и личный интерфейс остаются локальными.
- equipment_tags группирует экземпляры по типу. tag_layout отвечает за геометрию. ugo_core хранит прямое членство в списках, не заменять эти данные каталогом схем. family_catalog отвечает за загрузку файлов.
- wire_catalog и circuit_builtins читают ключевую спецификацию. circuit_load выполняет расчёт. Общие данные включают марки и назначения подключений. cable_tray, tray_boxes, access_zones, opening_tasks используют проектные ограничения и локальную геометрию. Состояние размещения, DataStorage и ExtensibleStorage остаются в RVT.
- documentation_atlas.html и documentation_html дают автономный отчёт. documentation_history и json_snapshot сохраняют локальные результаты. settings_transfer и xlsx_io отвечают за обмен. pnotes использует HTTP, очередь и кеш Google. Для базы нужны проверка Windows и автономный снимок с SHA-256. Очередь Google, локальные резервные ветки обновления расширения и короткий MD5 снимка модели эту задачу не решают.

## Подключено в рабочем дереве

| Команда | Схема вызова | Объём |
|---|---|---|
| Engineering, ScanEngineering, SyncEngineering, CheckEngineering | engineering_ui.run → engineering_client.Cache и engineering_revit.Context | Подключение, чтение, обмен, предложения параметров |
| BuildScsSchematic, BuildSkudSchematic, BuildSotSchematic, BuildSpsSchematic | parameter_settings → scheme → существующая раскладка | Роли ФОП и одиночные символы по категории. Режимы SCS, SKUD, SOT, SPS |
| DocumentationCheck | documentation_check → documentation_rules → documentation_mapping.approved → candidates | Режим documentation. Режим checks подключает утверждённые версии проверок. Старый редактор остаётся локальным |
| Марки оборудования | equipment_tags.run → tags | Режим tags. Подстановка единственного типа для создаваемой марки |
| Легенды УГО | ugo_revit.catalog → legend_defaults → ugo_core.merge_catalog | Режим legends. Только отсутствующие значения, без самостоятельной записи реестра |
| doc-opened | engineering_ui.on_open → pnotes.core.run_detached | Опциональный фоновый запрос без Revit API в потоке |

Дополнительные потребители

- AssignCircuitsAndCables получает индекс проводников из wire_catalog.list_wire_catalog_rows и key_name. Решение принимает Catalog.cable с проверкой срока, области и исключений требования. При неоднозначности не выбирается первое совпадение.
- CheckLOI, TrayOpeningBoxes, ARTaskAnnotations и явный запуск OpeningVIS получают только разрешённые поля активного проектного профиля. Конкретный код задаётся в настройках подключения. Запись настроек в файлы инструментов не выполняется.
- DocumentationCheck использует исходные documentation_registry_core.REGISTRY, PENDING, SKIPPED, documentation_check_core.parameter_rule, custom_check_key и rule_matches. engineering_checks добавляет отбор по опубликованным редакциям. runs.py хранит идентичность запуска и снимок исходных фактов. Повторный запуск геометрии из браузера не выполняется.
- Сохранены circuit_load.conductor_parts, ugo_core.selected_rows, wire_catalog.find_wire_catalogs, text_search.score и query_variants. Новые таблицы легенд и профилей нужны для переносимых значений в привязке к модели. postgres_lab создаёт изолированный временный кластер, которого не было среди инструментов проекта.

Для остальных команд из inventory.md автоматическое переключение не реализовано. Название модуля в реестре обозначает зависимость, не обещает подключение. После добавления четырёх кнопок реестр содержит 188 сценариев и 806 файлов.

## Повторное использование

- settings_core.JsonStore, TextSettings, TextField, ChoiceField, read_shared — настройки и атомарное хранение. Для передачи расширен cloud_io.Transport._request с отдельным режимом Windows без автоматических перенаправлений. Для существующих вызовов режим выключен.
- documentation_history.digest, documentation_mapping.signature, load_rows, approved, documentation_check_core.contains, text_search.matches, grid_dimensions.matches_mask — SHA-256, пары, проверка и поиск.
- scs_settings.list_symbols_by_categories, get_schematic_category_symbols и get_schematic_category_device_type_ids модулей дисциплин, link_views.safe_name, element_ids.id_value, equipment_tags._builtin_category, wire_catalog.list_key_schedules и key_name, ugo_revit.load — чтение документа.
- fop_catalog.CATALOG, spec_systems, saved_name, ParamSpec.keys_for, params.get_param_any и get_string_param, documentation_check_settings.project_settings, equipment_tags_settings.load_settings — роли и значения.
- pnotes.core.run_detached, select_list.CommandSwitchWindow, i18n.tr, генераторы draw_icons, restyle_icons, winter — фоновые вызовы, команды и фирменные ресурсы.

Новые функции нужны для многослойного разрешения правил, графа зависимостей SQL, атомарных выпусков, проектного кеша с проверкой дельты и шлюза аутентификации. В локальных настройках и проектных парах отсутствуют эти механизмы. Для XLSX сервера выбран openpyxl, поскольку xlsx_io требует System.IO.Compression и среды .NET внутри Revit. Существующие алгоритмы расчётов не копировались.
