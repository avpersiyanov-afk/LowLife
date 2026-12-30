# lowlife — общая библиотека для кнопок LowLife.extension

## service_circuit_calculator.py и модули расчёта цепей

- `panel_circuit_ids` берёт исходящие системы через `level_assign._systems` и проверяет ID источника по `BaseEquipment`. `_loop_drop` проверяет допустимость общего подвода соседних адресных приборов на одном ребре перед вызовом `_spa_tap`. `return_runs` выявляет повторное прохождение тех же рёбер при смене направления.

- `assigned_spa_branch` проверяет связность и охват назначенных линий СПА. Использует `_assigned_graph`, `junction_candidates` и `Graph.with_junction`. `shared_run` при заданном рабочем наборе сравнивает полные пути через `find_path`. `_spa_tap` выделяет совпадающие направления от точки подключения, а `_drop_path` строит граф подводов для шлейфов и выходов.

- `prepare_document` готовит общую модель для обеих кнопок. Модуль `service_circuit_review.py` проверяет документ через `project_checks`, находит длинные участки через `inspect_path` и показывает их на плане через `show_preview`. Проверка полей использует `write_parameters(check_only=True)`. Предпросмотр передаёт проекцию рёбер в `create_route_line_segments(clear_previous=False)` и откатывает группу транзакций после просмотра.

- `calculate_document` собирает приборы, линии и шахты, считает пути по графу и применяет запас. `apply_route_stock` использует исходную разбивку длины, поэтому повторная обработка не умножает запас.
- `configure_fire_routes` читает состав цепей и адреса экземпляров через `param_to_text`. Используются `is_isolator`, `get_element_level` и `element_point`. Выходы СПА к исполнительным устройствам рассматриваются отдельно от шлейфа. Название поля адреса, пустые значения и неоднозначные совпадения попадают в `report_table`.
- `loop_span` расширяет разбор `parse_device_address` для многоканальных устройств. `expand_loops` разделяет магистраль и цепи изоляторов. `link_circuit_branches` находит ветви по ID источников и нагрузок до фильтрации выделения.
- `diagnose_route` получает ID линий у разрыва, расстояния до линии и сведения о шахтах из графа без изменения его связности.
- `mezzanine_pairs` выделяет пары уровней одного этажа для проверки местных переходов СПС в `junction_candidates` и `calculate_assigned_transition`. Маршрут и длины участков определяются через `attachment_options`, `route_sequence` и `classify_lengths`.

## scs_rack_core.py / scs_rack.py

`check_config` проверяет профиль, `selected_ports` считает порты выделения по семействам,
`block_count` округляет число блоков вверх и проверяет вместимость.
`panel_ports` группирует цепи данных по панели с выделением резерва.
`cabinet_choices` дополняет реальные типы условными габаритами из JSON.
`access_rows` отдельно рассчитывает число патч-панелей и коммутаторов, сохраняя организаторы.
`select_sample` отбирает фасады с патч-панелями, `read_sample` читает типы и координаты одного шкафа.
`infer_rows` преобразует позиции в U в постоянные ряды и изменяемую секцию доступа.
`catalog` ищет загруженные типы, `layout` рассчитывает ряды от верха и низа по юнитам,
`plan` проверяет габариты, `build` создаёт чертёжный вид и размещает семейства и марки в транзакции вызывающего кода.
`manage_profiles` управляет вариантами и JSON, `run` отвечает за диалоги и транзакцию. См. [инструкцию](../docs/scs-rack.md).

## room_tags.py

`run(doc, view, tag_type_id)` обновляет марки и добавляет недостающие.
Видимые марки основного вида учитываются и на зависимом плане независимо
от `OwnerViewId`; общий сбор дополнительно находит скрытые марки самого вида.
Привязки читаются через существующую `_tagged_room_key` до смены типа
(`_apply_type`), чтобы замена элемента Revit не приводила к дублированию.
Неудачное удаление сохраняет помещение в числе помеченных; успешное
освобождает его только после удаления последней марки. Новых рабочих функций
нет. Проверки с подставным API: `tests/test_room_tags.py`; они не заменяют
проверку загруженной связи в Revit.

## detail_tags.py

Кнопка «Марки элементов узлов» (`Schematic.panel/TagDetails`).
`place(doc, view, elements, type_id, gap_mm)` вызывается в транзакции.
`equipment_tags.symbol_rect` определяет габарит УГО в координатах вида,
`tag_layout.shift_above` вычисляет сдвиг по центру и зазор между краями.
После первого перемещения новой марки повторяем замер габарита в Revit.

## ugo_core.py / ugo_revit.py / ugo_ui.py

Кнопка «Списки УГО» (`Schematic.panel/UgoLegends`). Каталог всех типов
элементов узлов, правка подписей, системы и пользовательские списки;
дублирование пустой легенды и обновление только собственных элементов.
Инструкция — `docs/ugo-legends.md`, тесты — `tests/test_ugo.py`.

- `ugo_core.make_profile/seed_profile` переносят списки через локальный
  JsonStore без идентификаторов модели. `match_catalog` привязывает типы
  по точному имени при однозначном соответствии в обе стороны среди точечных
  типов. Неточные пары остаются раздельными до `resolve_proposal`.
  `free_targets` исключает занятые и зарезервированные типы. `require_reviewed`
  защищает экспорт, запись и построение. `engineering_revit.legend_defaults`
  заполняет оставшиеся типы.
  При записи в модель используется `cloud_io.dumps_ascii`. Локальный шаблон
  обновляется только по запросу после подтверждения транзакции Revit.
- `ugo_core.merge_catalog` сохраняет подписи и показывает удалённые типы;
  `selected_rows` объединяет прямое членство и совпадение систем;
  `rename_group` переносит членство, `validate` проверяет имена списков.
- `ugo_revit.load/save` — реестр в DataStorage, `catalog` — все типы,
  `legends` — доступные легенды, `build` — создание/обновление с метками
  принадлежности на виде и элементах. Все записи — в транзакции вызывающего.
- `ugo_ui.show` возвращает изменения без записи; `run` сохраняет и строит
  одной транзакцией, при ошибке возвращает введённые данные в редактор.

Повторно используются `scs_settings.list_symbols_by_categories`, `TypeOption`,
`_safe_element_name`, `text_search.matches`, `level_views_core.clean_view_name`,
`room_explication_core.unique_name`, `i18n.tr`. `slab_marks_core.split_words`
расширен необязательным `preserve_case=True` для имён систем/списков;
прежняя нормализация по умолчанию сохранена.

Новая логика нужна для членства одного типа в нескольких списках и системах,
независимого реестра УГО и проверки принадлежности удаляемых элементов.
Существующее хранилище `opening_tasks_storage` жёстко связано со схемой и
версиями заданий на отверстия, а очистка `room_schematic._clear_view` удаляет
всё содержимое вида; применять их для УГО нельзя. Создание текста СОТ
центрирует подписи и подавляет ошибки; здесь нужен текст фиксированной ширины
с выравниванием слева и откатом всей операции при ошибке размещения.

## pdf_merge.py

Кнопка «Объединить PDF» на панели «Выгрузка». `plan_merges(folder)` группирует
`имя_1.pdf`, `имя_2.pdf`, … в `имя.pdf`, сортируя суффиксы как числа; только
выбранная папка, группы минимум из двух файлов. `merge_group(output, sources)`
создаёт временный PDF через встроенную PyPDF2, проверяет страницы, публикует без
перезаписи существующего результата и затем удаляет только исходники группы.
Ошибки удаления возвращаются списком, итоговый PDF сохраняется. `run()` показывает
выбор папки, план и подтверждение удаления, затем отчёт. Повторно используются
`link_datums_core.natural_key`, `i18n.tr`, `settings_core.JsonStore`.
Новая реализация нужна: существующие `export_rename` / `rename_by_list`
переименовывают файлы и не умеют объединять PDF. Тесты: `tests/test_pdf_merge.py`.

Папка `lib/` лежит рядом с `LowLife.tab` на уровне расширения, поэтому pyRevit
сам добавляет её в `sys.path` — в любом `script.py` достаточно:

```python
from lowlife.geometry import get_point
```

Ниже — что лежит в каждом модуле, чтобы не искать нужный хелпер по файлам.
Список общих параметров, которые нужно завести в проекте/ФОП для работы
конкретных кнопок — в `lib/PARAMETERS.md`.

## xaml_i18n.py
Перевод подписей WPF-разметки без Revit API: `load(path)` читает XAML и переводит
литеральные `Title`, `Text`, `Content`, `Header`, `ToolTip` и текст `Hyperlink`;
`translate(source)` работает со строкой. Результат передаётся в
`forms.WPFWindow(..., literal_string=True)`. Привязки и значения условий не меняются.
Пометка `<!-- lowlife:i18n -->` включает извлечение подписей файла утилитой
`tools/i18n_tool.py`; `strings(source)` возвращает те же подписи для каталога.

## about.py
Данные окна «О программе» (`_Themes.panel/About`, панель LowLife): `REPO_URL`, `TAGLINE`,
`DISCIPLINES`, лицензия (`LICENSE_TEXT`, `LICENSE_URL`, `COPYRIGHT`) и версия расширения. `git_revision(root=None)` читает текущий
коммит прямо из файлов `.git` (HEAD → `refs/heads/…` или `packed-refs`,
detached HEAD — хеш в самом HEAD) и возвращает `(ветка, хеш)` или `None`;
`version_text()` — строка «ветка @ 1a2b3c4» либо «неизвестна».
`change_date_text()` читает дату коммита HEAD через Git-библиотеку pyRevit
и показывает её в местном времени. Если дата недоступна, выводится «неизвестна».
При открытии окна `background.in_background` через `cloud_io.Transport.get_text`
получает список ссылок Git по HTTPS без обращения к REST API GitHub.
`main_status` находит `refs/heads/main` и сравнивает полные хеши локально.
Расхождение само по себе не означает, что установленная версия старее.
`WORDMARK_LETTERS`/`WORDMARK_FONT`/`MAIN_COLOR`/`ACCENT_COLOR` — как набирать
название шрифтом: буквы, их преобразования (`"mirror_x"`, `"mirror_x_rot180"`
или угол поворота по часовой) и признак акцента (оранжевая «Γ», как в логотипе).
Без Revit API, покрыт `tests/test_about.py`.

## command_pane.py

При обновлении в оконном режиме `panel_themes.guard_window_reload` временно
скрывает группы вкладки LowLife, кроме служебной. `favorites.reload_pyrevit`
снимает свои подписки в finally, а `restore_on_idle` — перед восстановлением
темы. Если обновление запускает Reload внутри Idling, Revit запрещает подписку
на то же событие. Тогда `ribbon_focus.subscribe_restore` через одноразовый
ExternalEvent откладывает подписку для темы и языка до выхода из Idling.

Пока нет активного документа или Revit ещё создаёт зарегистрированное окно,
`command_pane.waiting_for_host(uiapp)` возвращает `True`. Команды остаются
на ленте. После закрытия последнего документа ожидание возобновляется.
Перед скрытием рабочих групп `switch` обновляет каталог и проверяет группы
команд и `IsShown()`. Если показ не удался, `restore_on_idle` оставляет
команды на ленте и повторяет попытку ещё до двух раз без изменения настроек.

Закрепляемое окно LowLife. `install` регистрирует его через `datum_filter_panel.install`
при загрузке расширения. `switch` показывает окно и переключает ленту после закрытия
«О программе». Флаг `window` в LowLifeTheme_settings.json независим от темы.
В шапке окна вместо слогана выводится `Document.Title`. При показе панели,
смене вида, закрытии документа и сохранении под новым именем `Pane.update_model`
читает активный документ через `param_autocomplete.active_doc(self.uiapp)`.
При перезагрузке pyRevit `startup.py` вызывает `install(uiapp, reload=True)`.
Revit сохраняет закреплённую страницу и её положение. `Pane.restore`
переносит поиск, фильтр и раскрытые группы в новое представление.
После успешной замены содержимого страницы новый обработчик команд доступен
через AppDomain, а прежний ExternalEvent освобождается. Подписки на события
модели через `_update_current` обращаются к текущей панели. При обычном
переключении между лентой и окном представление не заменяется.
`panel_themes.command_groups` собирает группы из каталога и своих панелей.
При первом раскрытии группы `Pane.populate` создаёт `WrapPanel`. При изменении
ширины `_fit_commands` делит строку поровну между кнопками, оставляя один
столбец в узком окне. Полное описание команды переносится по ширине подсказки.
В каждой пользовательской группе `_ButtonDrag` расширяет `list_drag.ListDragDrop`
для кнопок в `WrapPanel`. До начала переноса действует системный порог мыши.
В одном столбце точка вставки определяется по вертикали, в нескольких — по горизонтали.
Внешнее событие передаёт в `favorites_ui.move_on_panel` имя панели, исходную
и соседнюю команды и сторону вставки. `favorites_core.reorder_button` находит
их в сохранённом списке, включая скрытые позиции. Окно и редактор используют
`move_to_gap` для переноса в указанную позицию. Порядок сохраняется без запроса
на перезагрузку, на ленте он обновится при следующем Reload pyRevit.
Кнопки передают исходную запись через ExternalEvent в `ribbon_search.run_button`.
Для совместимости со старыми версиями `highlight=False` тоже выбирает
запуск из окна. Разметка `xaml/command_pane.xaml`
использует цвета `ui_theme.PALETTES` без подключения общего словаря к панели Revit.
Для окна `command_runner.execute_button` проверяет доступность и вызывает класс
команды из загруженной сборки pyRevit. Revit может принять PostCommand для
скрытой кнопки и отклонить её при обработке очереди.

## ribbon_catalog.py
Список панелей и кнопок вкладки по папкам расширения — для окон «Обратная связь»
(`pnotes/feedback.py`) и «Поиск» (`ribbon_search.py`). `list_panels(root=None, lang=None)` → `[(подпись панели, [подписи
кнопок]), ...]` в порядке ленты: подписи из `bundle.yaml` (`title:`), иначе
`__title__` из `script.py`, иначе имя папки; порядок — по `layout:`, остальное по
алфавиту; `.stack` раскрывается в свои кнопки, панели без кнопок пропускаются.
По умолчанию возвращаются исходные подписи; `lang='en'` даёт подписи для показа
из `title_en`, сохраняя порядок и подставляя исходное название, если перевода нет.
В «Обратной связи» показанные названия и сохраняемые значения разделены.
`read_bundle(folder)` → `(title, layout)` (внутри `_parse_bundle` разбирает ещё
`tooltip:`). Для кнопки «Поиск»: `list_buttons(root=None)` → все запускаемые кнопки
в порядке ленты — dict с `panel`/`button` (имена папок), `path` (папки от панели
вниз, через `.pulldown`), `title`/`panel_title`, `tooltip` (из `bundle.yaml`, иначе
`__doc__` скрипта); выпадающие списки раскрываются, `.combobox` пропускается.
Ячейки своих панелей («Мои панели», `MyPanel<N>.panel`) пропускаются; у кнопки есть ещё `folder` — её папка на диске.
`search(entries, query)` — все слова запроса должны найтись (без регистра, ё = е,
гласное окончание отбрасывается: «цепи» находит «цепей»); порядок — начало подписи,
подпись, панель, подсказка, внутри — порядок ленты; запрос пробуется и в другой
раскладке (`text_search.query_variants`: «wtgb» → «цепи», «вцп» → «dwg») — такое совпадение
идёт сразу после совпадения того же уровня в набранной.
Английские подписи: `item_title_en(folder)` (`title_en:` из `bundle.yaml`), `raw_bundle_text(folder)` — все четыре
текста как есть (с `\n`), `read_members_en(folder)` — блок `members_en:` списка (.combobox); у записей
`list_buttons` есть `title_en`/`panel_title_en`/`tooltip_en`, `localized(entry, key, lang=None)` берёт поле на
выбранном языке, `search` ищет по обоим языкам.
Без Revit API, покрыт `tests/test_ribbon_catalog.py`.

## i18n.py / ribbon_language.py
Язык интерфейса — русский (по умолчанию) или английский, кнопка «Язык / Language» на панели LowLife
(окно — `language_ui.py`).
`i18n.current()` → `"ru"`/`"en"` (из `LowLifeLanguage_settings.json`, перечитывается при изменении файла),
`i18n.save(lang)`, `i18n.tr(ru, en)` — строка на выбранном языке (нет перевода — русская), `i18n.pick(dict)`.
Без Revit API и clr.
`i18n.catalog(strict=False)` читает `locale/en.json` относительно `i18n.__file__`
и кеширует результат. При ошибке сохраняет русский интерфейс и один раз пишет
в logging путь, класс и текст исходной ошибки. `strict=True` поднимает
`RuntimeError` с этой диагностикой, в том числе после кеширования пустого
результата. Самопроверка LowLifeMail использует строгий режим; путь PyInstaller
берётся из штатного `__file__` внутри каталога распаковки.
`ribbon_language.apply_language(lang=None, capture=False)` — подписи/подсказки панелей, кнопок и участников списков
на ленте из `title_en`/`tooltip_en`/`members_en` (английский) или запомненные русские (их берёт с ленты при первом
переводе и держит в AppDomain; `capture=True` — запомнить заново, лента только что построена).
`switch(lang)` — из списка «Язык»; `restore_on_idle(app)` — из `startup.py`; `adwindows_panel(panel)` — Autodesk.Windows-
панель и после перевода заголовка (вместо `panel.get_adwindows_object()` pyRevit). Чистая часть — `english_tooltip`,
`panel_index` — покрыта `tests/test_i18n.py`.

## favorites_core.py / favorites.py / favorites_ui.py
«Мои панели» (кнопка «Создать мою панель» на панели LowLife — `_Themes.panel/Actions.stack/MyPanels`): свои панели пользователя из кнопок LowLife. Настройки —
`LowLifeFavorites_settings.json` (`{"panels": [{"title", "buttons": [{"panel", "path"}]}]}` — кнопка по
папкам, как в `ribbon_catalog.list_buttons()`).
`favorites_core` (чистая логика, `tests/test_favorites_core.py`): `normalize`, `button_ref`/`button_key`,
`slot_name`/`is_slot` (ячейки `MyPanel1`…`MyPanel{MAX_PANELS}`), `button_folder`/`parse_button_folder` (папка копии —
папки исходной через дефис; по ней `pnotes/usage.py` считает запуск исходной кнопки), `panel_bundle` (bundle.yaml
ячейки), `plan(data, entries)` (что в какую ячейку, проблемы), `title_problem`, `find_entry`, `can_add`
(не «Создать мою панель» — `EXCLUDED_BUTTONS` — и не копии), `add_button`, `remove_button`, `move`.
`favorites` (тесты `tests/test_favorites.py`): свои панели — обычные панели pyRevit. `write_panels(data=None,
root=None)` раскладывает их по папкам-ячейкам `LowLife.tab/MyPanel<N>.panel` (перечислены в `layout:` вкладки —
без этого pyRevit панель не создаёт; в git их нет, `.gitignore`): кнопка — копия папки исходной (`_mirror`
меняет только отличающиеся файлы), лишние ячейки и кнопки убираются; возвращает (изменилось ли — нужна
перезагрузка pyRevit, проблемы). `reload_pyrevit()`, `restore_on_load()` — из `startup.py` при каждой загрузке
(после обновления LowLife копии получают свежие скрипты). `load`/`save`, `reserved_titles()`. Ячеек нет в
`panel_themes.THEMES` — темы переключают обычные панели, а ячейки своих панелей показываются только в теме «Моя панель»; `ribbon_catalog` ячейки пропускает.
`panel_themes.apply_theme` ищет панели на вкладке LowLife по имени папки (pyRevit 7.1) с запасным поиском по `title` из `bundle.yaml` для прежних версий.
`favorites_ui`: окно `FavoritesWindow` (панели / кнопки панели / все кнопки с поиском; перетаскивание мышью
между списками — `_DragDrop`, сами изменения — методы окна `drop_*`), `run(uiapp)` — после «Сохранить»
предлагает перезагрузить pyRevit, `add_to_favorites(uiapp, entry)` — «На мою панель» из окна «Поиск»
и контекстного меню команды в отдельном окне. В своей группе меню вызывает
`remove_from_favorites(title, entry)`. Панель определяется по названию, поскольку
при удалении последней кнопки номера ячеек могут измениться. Обе функции возвращают
`True` после сохранения, и окно команд обновляет группы без перезагрузки pyRevit.
Для ввода названия используется `ask_title`.

## text_search.py / select_list.py
Общий поиск для всех полей «Поиск» LowLife. `text_search` (чистая логика, `tests/test_text_search.py`):
совпадение по части текста, без регистра, ё = е, несколько слов — все в любом порядке, запрос в
другой раскладке (QWERTY ↔ ЙЦУКЕН) — тоже. `matches(text, query)`, `score(text, query)` (точное,
начало, начало слова, вхождение, все слова; другая раскладка — сразу после того же уровня),
`rank(items, query, key=None, alphabetical=False, limit=None)`, `query_variants`, `normalize`,
`switch_layout`. Им ищут `ribbon_catalog.search`, `param_autocomplete.rank`, сводка заметок
(`pnotes/ui.py`), окно помещений дверей СКУД.
`select_list` — списки pyRevit с этим поиском: `SelectFromList` (подкласс `forms.SelectFromList`,
регулярные выражения pyRevit — как были), `CommandSwitchWindow`, `select_views(...)` (как
`forms.select_views`, без `use_selection`). Новые вызовы — `select_list.SelectFromList.show(...)`,
не `forms.SelectFromList.show(...)`.
`text_search.grouped(items, all_label, group_key, sort_key=None)` собирает общий
список и группы из одних и тех же объектов. Для сохранения отметок при смене
групп передавайте готовые `forms.TemplateListItem` и `sort_groups="unsorted"`.
`CommandSwitchWindow.show(..., show_filter=False)` скрывает фильтр в окне выбора
действия для экспорта. По умолчанию фильтр виден.

## ribbon_focus.py / ribbon_search.py
`ribbon_focus.activate_tab()` показывает и активирует вкладку LowLife через Autodesk.Windows,
а `ribbon_focus.install(uiapp)` после выполнения любой кнопки LowLife восстанавливает эту
вкладку одноразовым callback на `UIApplication.Idling`. `ribbon_search` использует тот же
общий helper для команды «Показать» из окна поиска.

`ribbon_search.py`
Кнопка «Поиск» (`_Themes.panel/Actions.stack/Search`): окно (`SearchWindow`, XAML строкой) со
строкой поиска и списком `ribbon_catalog.search`; стрелки в строке листают список.
`run_button(uiapp, entry)` — находит кнопку на ленте через обёртки pyRevit
(`get_current_ui()` → панель по подписи → `find_child` по `path`) и запускает её
`UIApplication.PostCommand` по `RibbonItem.Id` (Revit выполнит её сразу после
скрипта поиска, как клик; Shift+клик так не передать). Не вышло — `show_button`.
«На мою панель» — `favorites_ui.add_to_favorites`. `button_row(entry)` — строка списка кнопок (её же
показывает окно «Мои панели»).
`show_button(entry)` — открывает вкладку LowLife, делает кнопку и панель видимыми
(даже если тема их скрыла — до следующего переключения темы) и `flash_item` мигает
поверх кнопки оранжевой заливкой (`FLASH_TIMES` раз): элемент WPF кнопки ищется в
дереве ленты по `DataContext` = её `RibbonItem`, заливка — `Adorner` в слое украшений
(мыши не мешает), если слоя нет — прозрачный `Popup` того же размера; кнопку не нашли
на экране — штатная отметка `HighlightMode.New` на `HIGHLIGHT_SECONDS`. Мигание и снятие
идут по таймеру уже после окончания скрипта — поэтому у кнопки постоянный движок pyRevit.

## wordmark_wpf.py
`build_geometries(letters=None, font_family=None, gap_em=0.05)` — название
LowLife как пара WPF-`GeometryGroup` (обычные буквы, акцентные) из контуров букв
шрифта (`FormattedText.BuildGeometry`): каждая буква отражается/поворачивается
вокруг центра своего контура, повёрнутая на угол — центрируется по высоте
заглавных, буквы ставятся вплотную с зазором `gap_em`. `build_image()` — то же
как `DrawingImage` (белые буквы + оранжевая «Γ») для `Image.Source` окна
«О программе». Только IronPython/WPF.

## geometry.py
Геометрия элементов Revit, не привязанная к конкретной дисциплине.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `get_point` | `get_point(el)` | Точка `LocationPoint` элемента или `None` |
| `get_curve_data` | `get_curve_data(el, view)` | `(curve, p1, p2)` из `LocationCurve`; если её нет — диагональ bounding box в `view` |
| `point_key` | `point_key(p, tol)` | Ключ точки на сетке с шагом `tol` — для группировки близких точек в `dict` |
| `points_close` | `points_close(p1, p2, tol)` | `True`, если расстояние между точками `<= tol` |
| `is_point_on_curve` | `is_point_on_curve(curve, pt, tol)` | `(bool, projected_point)` — лежит ли точка на кривой с проекцией |
| `sort_points` | `sort_points(curve, points)` | Точки, отсортированные по расстоянию от начала кривой |
| `get_document_levels` | `get_document_levels(doc)` | Все уровни документа, отсортированные по высоте (`Elevation`) |
| `find_level_for_elevation` | `find_level_for_elevation(z, sorted_levels)` | Уровень, на котором физически находится точка с высотой `z` — ближайший снизу, иначе самый нижний; `sorted_levels` — результат `get_document_levels` (резервный вариант, если у элемента нет связанного уровня) |
| `get_element_level` | `get_element_level(doc, el)` | Уровень элемента через `Element.LevelId` — покрывает и параметр «Уровень» экземпляра (устройство/панель), и рабочую плоскость линейного элемента, не завися от языка интерфейса Revit; `None`, если не связан ни с каким уровнем |

## generic_model_lines.py
Преобразование выбранных линейных экземпляров «Обобщённые модели» в `DetailCurve` на активном виде.
`list_line_style_options(doc, keep_source_label)` возвращает поисковые варианты стилей линий из проекта.
`list_generic_model_type_options(doc)` возвращает поисковые варианты загруженных линейных типов
обобщённых моделей через общий `scs_settings.list_generic_model_symbols`.
`convert_to_detail_lines(doc, view, elements, target_style)` использует `LocationCurve` экземпляра,
создаёт линии в транзакции вызывающей кнопки, удаляет только успешно преобразованные исходные элементы
и возвращает `converted`, `skipped`, `skipped_details` и `errors` для отчёта кнопки. Если `target_style`
не задан, сохраняется стиль исходной линии.
`convert_detail_lines_to_generic_models(doc, view, elements, symbol)` создаёт экземпляры выбранного типа
по геометрии линий детализации на рабочей плоскости уровня вида, записывает смещение 3000 мм в
доступный числовой параметр отметки/высоты семейства, удаляет только успешно преобразованные исходные
линии и возвращает отчёт с ID созданных элементов, рабочей плоскостью и фактическими отметками.

## params.py
Чтение/запись параметров элемента по списку возможных имён (когда параметр
может называться по-разному в разных семействах/шаблонах).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `get_double_param` | `get_double_param(el, names)` | Первое числовое значение параметра из `names`, иначе `None` |
| `set_double_param` | `set_double_param(el, names, value)` | Записывает `value` в первый найденный числовой параметр из `names` |
| `set_string_param` | `set_string_param(el, name, value)` | Записывает строковое `value` в параметр `name` (только для параметров типа String) |
| `get_string_param` | `get_string_param(el, name)` | Строковое значение параметра: `AsString` для текстовых, иначе `AsValueString` |
| `get_param_any` | `get_param_any(el, name)` | Строковое представление значения параметра **любого** типа хранения (String/Integer/Double/ElementId) |
| `set_param_any` | `set_param_any(el, name, value)` | Записывает `value`, сама подбирая способ (`Set`/`SetValueString`) под тип хранения параметра |
| `param_to_text` | `param_to_text(p)` | Значение `Parameter` текстом «как видно в Revit» (`AsValueString` для чисел, имя для ссылки на элемент); пусто — `u""`. Пара к `set_param_text`, общая для обмена с Excel (`schedule_excel`) и JSON (`json_snapshot`) |
| `set_param_text` | `set_param_text(p, text)` | Пишет текст в `Parameter`: строка — `Set`, число с единицами — `SetValueString` (точка/запятая), целое/«Да-Нет» — да/нет/1/0; `ElementId` не пишет. `True`, если записалось |

## circuit_builtins.py
Штатные параметры электрической цепи, которые раньше спрашивались в
настройках по имени (их имена зависят от языка Revit и одинаковы во всех
проектах): `circuit_panel_name(circuit)` — «Панель»
(`RBS_ELEC_CIRCUIT_PANEL_PARAM`, запасной — `BaseEquipment`; задаётся
подключением цепи к панели, писать не нужно); `set_circuit_load_name(circuit,
value)` — «Имя нагрузки» (`RBS_ELEC_CIRCUIT_NAME`); `set_circuit_wire_type(doc,
circuit, row_id)` — «Проводник»: параметр = ключевой параметр спецификации
строки справочника кабелей (`KeyScheduleParameterName`, обычно «Проводник»).
`set_panel_name(panel, value)` — «Имя панели» электрооборудования
(`RBS_ELEC_PANEL_NAME`).

## name_mask.py / name_by_mask.py / name_by_mask_settings.py
Кнопки «Имя нагрузки» (`CircuitsGeneric.panel/WriteLoadName`) и «Имя
панели» (`CircuitsGeneric.panel/WritePanelName`): текст по маске из двух
параметров элемента. Чистая часть — `name_mask.py` (покрыта
`tests/test_name_mask.py`): маска — текст с маркерами `{1}`/`{2}`
(значения первого/второго параметра), `mask_tokens`, `validate_mask`,
`missing_tokens`, `render_mask(mask, {1: …, 2: …})`. Revit-часть —
`name_by_mask.py`: `selected_or_picked(uidoc, doc, prompt, keep)`
(выделенное до запуска, иначе выбор рамкой), `source_value` (экземпляр,
затем тип), `check_mask_params`, `name_for`; `device_circuits(el)` — цепи,
куда элемент входит нагрузкой; `write_load_names(doc, elements, settings)`
— пишет в параметр цепи `load_name_target_param` (пусто — штатное «Имя
нагрузки»), цепь, в которую выбранные элементы дают разные значения,
пропускает; `write_panel_names(doc, elements, settings)` — в штатное «Имя
панели». Обе возвращают `Result` (`written`, `unchanged`, `skipped`), менять
модель — внутри транзакции. Настройки — `name_by_mask_settings.LOAD_NAME`
(`LowLifeLoadNameMask_settings.json`: `load_name_first_param`,
`load_name_second_param`, `load_name_mask`, `load_name_target_param`) и
`PANEL_NAME` (`LowLifePanelNameMask_settings.json`: `panel_name_first_param`,
`panel_name_second_param`, `panel_name_mask`), `TextSettings`; поле маски
(`MaskField`) не сохраняется без `{1}`/`{2}`.

## change_clouds_core.py / change_clouds.py / change_clouds_settings.py / change_clouds_ui.py
Кнопка «Внесение изменений» (`Tools.panel/ChangeClouds`): облако изменений —
новый тип семейства по маске «имя_шифр_номер» с данными в параметрах типа
и экземпляра. Чистая часть — `change_clouds_core.py` (покрыта
`tests/test_change_clouds_core.py`): `today_text` (дд.мм.гг),
`build_type_name(template, family, cipher, number)` (маска с
подстановками `{family}/{cipher}/{number}`, умолчание `DEFAULT_TEMPLATE`),
`parse_type_name(name, family)` (шифр с подчёркиваниями — номер после
последнего `_`), `suggest_number(rows, cipher)` (max + 1 по шифру, иначе 1),
`parse_number` / `parse_date` (валидация ввода, дата → дд.мм.гг).
Revit-часть — `change_clouds.py`: `find_family` / `family_symbols`
(через `Family.GetFamilySymbolIds`, включая невставленные), `list_changes`
(строки типов с параметрами и числом экземпляров), `suggest_next_number`,
`create_change(doc, view, settings, cipher, number, date, code, content, point)`
(копия первого типа, запись параметров через `params.set_param_any`,
вставка экземпляра в заданную точку вида; своя транзакция),
`place_instance(doc, view, settings,
symbol_id, code, content, point)` — экземпляр уже существующего типа (двойной
клик по строке окна): параметры типа уже в нём, пишутся только
код/содержание/порядковый номер экземпляра; номер обоим даёт
`next_order_on_view` — максимум записанных `order_param` у экземпляров
этого типа на виде + 1 (ни одного нет — 1: у каждого изменения на листе
своя нумерация с единицы, она не сбивается облаком без номера). Настройки — `change_clouds_settings.SETTINGS`
(`LowLifeChangeClouds_settings.json`, `TextSettings`): семейство, маска
имени, параметры типа (`cipher_param`, `number_param`, `date_param`) и
экземпляра (`code_param`, `content_param`, `order_param`). Окно списка
изменений — `change_clouds_ui.show_changes_window` (вернёт `"new"`,
`"settings"`, None или `("instance", symbol_id)` при двойном клике по строке).

## selection.py
Работа с выделением элементов в Revit UI.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `get_single_selection` | `get_single_selection(doc, uidoc, empty_message=..., multiple_message=..., silent=False)` | Возвращает единственный выбранный элемент. При пустом или множественном выборе показывает предупреждение и останавливает скрипт. При `silent=True` возвращает `None` без диалога. |
| `pick_point` | `pick_point(uidoc, prompt)` | Точка, указанная кликом на виде (`uidoc.Selection.PickPoint`); `None`, если отменено (Esc) |

## view_crop.py / view_crop_dialog.py
Обрезка вида по двум точкам (`Tools.panel/CropView`, «Обрезать вид»).
Чистая часть (покрыта `tests/test_view_crop.py`): `crop_rect(p1, p2,
min_size)` — два угла в координатах вида (в любом порядке) → `(xmin, ymin,
xmax, ymax)`, `ValueError` для вырожденной рамки; `MODES` — что обрезать:
сам вид или копию (`Duplicate`/`WithDetailing`/`AsDependent`);
`copy_name(suffix, source_name, existing)` — имя вида + суффикс без
недопустимых символов, « (2)» при совпадении. Revit-часть:
`unsupported_reason(view)`; `check_points(view, pt1, pt2)` (углы рамки
кнопка берёт из `PickBox` — живой прямоугольник без привязок и без рабочей
плоскости; два `PickPoint` в тяжёлых видах подвисали); `available_modes(view)` — режимы,
разрешённые `CanViewBeDuplicated`; `duplicate_view(doc, view, mode, suffix)`;
`apply_crop(view, pt1, pt2)` — переводит точки в систему `CropBox`,
сбрасывает непрямоугольную рамку, задаёт новую (глубину Z не трогает),
включает подрезку вида и аннотаций с минимальным отступом аннотаций.
`view_crop_dialog.ask(modes, source_name)` — WPF-окно после выбора рамки
(режим + суффикс с предпросмотром имени); последний выбор — в
`LowLifeCropView_settings.json`.

## view_rotate.py
Поворот 3D вида под ось (`Tools.panel/Rotate3DView`, «Повернуть 3D вид»).
Чистая часть (покрыта `tests/test_view_rotate.py`): `plan_angle(v)` — угол
направления в плане (None для вертикали); `align_angle(current, axis)` —
наименьший поворот вокруг вертикали ((−45°, 45°]), после которого `current`
идёт вдоль или поперёк `axis`; `rotate_vector`/`rotate_point` (формула
Родрига); `camera_plan_direction(up, forward)` — forward, а для вида строго
сверху/снизу — up; `rotate_camera(eye, up, forward, origin, angle)` —
поворот камеры вокруг вертикали; `natural_key(name)` — сортировка имён
осей («2» раньше «10»). Revit-часть: `unsupported_reason(view)`
(не 3D вид, шаблон, заблокирован); `list_grid_axes(doc)` — прямые оси сетки модели и загруженных связей
(подпись + направление с трансформацией связи, сортировка `natural_key`);
`element_line(element)` — прямая линия
оси сетки, линии модели или линейной `LocationCurve`;
`selected_cable_tray(doc, uidoc)` — единственный выбранный кабельный лоток;
`create_view_aligned_to_element(doc, element, name)` — создание изометрического
3D вида и его разворот по прямому элементу внутри транзакции;
`make_pick_filter(doc, trays_only=False)` — единый фильтр для прямых элементов модели и связей
(`ObjectType.PointOnElement`), на плане только для лотков модели (`ObjectType.Element`); `picked_direction(doc, reference)` — направление оси в
координатах модели (с трансформацией связи); `view_pivot(view)` — центр
рамки 3D вида или `CropBox`; `align_view(view, direction)` — поворачивает
рамку 3D вида (стороны параллельно оси) и камеру, в открытой транзакции.

## dxf_text.py / dwg_transfer.py / dwg_transfer_settings.py
Кнопка `Tools.panel/DwgToDrafting` («DWG → чертёжный»): DWG-подложка →
линии детализации + текстовые примечания, в новый чертёжный вид или на тот же вид.

- `dxf_text.py` — без Revit API (тесты `tests/test_dxf_text.py`). Revit API не
  отдаёт текст импортированного DWG, поэтому текст читается из DXF того же
  чертежа. `read_dxf(path)`/`parse_dxf_bytes`/`parse_dxf_text` → `DxfDrawing`:
  `texts` (`DxfText`: текст с `\n`, точка, высота, поворот в радианах,
  выравнивание `left/center/right` × `bottom/middle/top`, сжатие, слой) — TEXT,
  видимые ATTRIB, постоянные ATTDEF в блоках, MTEXT, текст мультивыносок
  (MULTILEADER, `mleader_context`) пространства модели, рекурсивно через INSERT
  (масштаб, поворот, массивы), блоки DIMENSION и таблиц ACAD_TABLE; `counts()` —
  надписи по видам, `unsupported` — неразобранные типы объектов (для отчёта); слой «0» в блоке — слой вхождения;
  выключенные/замороженные слои пропускаются (`skipped_hidden`). `extents` —
  габарит линий/дуг/полилиний/эллипсов/сплайнов, `units_to_feet` — по `$INSUNITS`.
  Кодировка: AC1021+ — UTF-8, старее — `$DWGCODEPAGE`; `\U+XXXX`, `%%c/%%d/%%p`
  и коды форматирования MTEXT (`mtext_plain`, `mtext_height`) снимаются.
  `fit_mapping(dxf_extents, revit_extents, units_to_feet)` → `(scale, ox, oy, how)`:
  перевод координат DXF в координаты символа импорта по габаритам геометрии
  (точный масштаб — по `$INSUNITS`, если совпадает в пределах 5%); габариты
  несопоставимы — только `$INSUNITS` без сдвига (`"units_only"`).
- `dwg_transfer.py` — Revit-часть. `find_imports` (выделенные `ImportInstance`,
  иначе видимые на виде), `import_file_path` (путь связанного файла),
  `find_dxf` (DXF с тем же именем без учёта регистра в папке DWG, затем модели;
  относительный путь связи — от папки модели), `find_oda_converter`/`convert_with_oda` (ODA File Converter →
  DXF во временной папке). `collect_geometry(doc, imp, view)` → `ImportGeometry`:
  кривые в координатах модели со слоем (`GraphicsStyleCategory`), без слоёв,
  скрытых на виде; габарит в координатах символа для `fit_mapping`.
  `Placement` — перевод в плоскость целевого вида: `placement_drafting` (система
  вида-источника → XY, у плана X/Y сохраняются) и `placement_same_view`
  (проекция на плоскость вида). `LayerStyles` — стили линий «<префикс><слой>» с
  цветом/весом/образцом слоя импорта; `TextTypes` — копии исходного типа текста
  нужной высоты на бумаге (с шагом 0,1 мм) и сжатия, прозрачный фон.
  `transfer_lines`/`transfer_texts` → `TransferResult`; кривая, которую Revit не
  принял как линию детализации, переносится ломаной.
- `dwg_transfer_settings.py` — `TextSettings` (Shift+клик): стиль линий (пусто —
  по слоям) и префикс стилей слоёв, исходный типоразмер текста и префикс типов,
  путь к `ODAFileConverter.exe` (пусто — поиск в `Program Files\ODA`).

## line_bypass.py
Дуга обхода на пересечении линий детализации (`Tools.panel/LineBypass`) —
не привязано к дисциплине, работает на любом виде с линиями детализации.
Сценарий: диаметр и режим обхода запрашиваются один раз в начале запуска.
Базовые линии выбираются ОДНИМ `PickObjects` (многократный выбор — рамкой
и/или кликами, Enter/«Готово» подтверждает один раз) — многократный выбор
специально сохранён именно на этом шаге. Дальше — цикл (`run_line_bypass_tool`):
`PickObject` на ОДНУ вторую линию → сразу `PickPoint` на сторону обхода
именно для неё → клик стороны сразу строит и коммитит обход этой линии
(без предпросмотра/подтверждения) → цикл возвращается к выбору следующей
второй линии. Esc на шаге выбора второй линии заканчивает всю кнопку —
единственная явная точка выхода; Esc на шаге выбора стороны пропускает
только текущую линию, не завершая работу кнопки.

Честно про "живой предпросмотр, следующий за мышью": `uidoc.Selection.PickPoint`
в Revit API — блокирующий вызов без обратных вызовов на движение мыши, он
физически не даёт скрипту перерисовывать свою графику вслед за курсором
до клика — это ограничение платформы для обычных `IExternalCommand`, а не
недоделанная часть этого файла. Настоящий живой предпросмотр потребовал бы
совсем другого класса решения (свой `IDirectContext3DServer` и/или ловля
курсора через `Idling` с ручным пересчётом экран→модель, по сути отдельный
модлесс-инструмент) — непроверенная здесь механика, которую не стали
городить без живого Revit под рукой (см. CLAUDE.md). Вместо этого клик по
стороне сразу и строит, и коммитит дугу.

Режим (`ask_bypass_mode`) — явный выбор пользователя (`forms.alert(yes=True,
no=True)`, а не `forms.CommandSwitchWindow`/`TemplateListItem` — оба по
опыту этого же проекта капризничали в реальном Revit), НЕ автоматика по числу пересечений:
- «Одиночный» (`bundle_mode=False`) — если вторая линия пересекает
  несколько базовых, на КАЖДОМ пересечении отдельно строится своя
  маленькая дуга ровно введённого диаметра (несколько дуг подряд на одной
  линии, если пересечений несколько).
- «Множественный» (`bundle_mode=True`) — все пересечения этой второй
  линии с базовыми объединяются в ОДНУ большую дугу на весь пучок:
  вырезаемый участок растягивается от первого до последнего пересечения
  (по расстоянию вдоль второй линии) с запасом `radius_ft` по каждому
  краю — тем же diameter, что был бы диаметром дуги при одиночном
  пересечении.

Оба режима считаются ОДНОЙ и той же геометрией (`compute_line_plan` +
`build_curves_for_side`): различие только в `group_crossing_positions`
(группирует найденные пересечения либо в один общий "пролёт", либо по
одному пролёту на пересечение), дальше построение одинаковое. При ровно
одном пересечении оба режима дают одинаковый результат. Диаметр —
буквально диаметр дуги для одиночного пролёта: на второй линии вырезается
прямой участок длиной ровно `diameter`, а дуга — ровно полуокружность
этого диаметра (обе точки разрыва и выбранная «верхняя» точка обхода
равноудалены от центра пролёта на `radius_ft`, поэтому
`Arc.Create(c1, c2, bulge_point)` с тремя РАЗНЫМИ точками всегда даёт
открытую полуокружность, а не замкнутую окружность); при нескольких
пересечениях в «Множественном» режиме центр — уже середина между точками
разрыва, принцип и гарантия та же, хорда просто длиннее. В «Одиночном»
режиме соседние пролёты не должны накладываться — если для заданного
диаметра два пересечения слишком близко, вся вторая линия пропускается с
ошибкой, предлагающей уменьшить диаметр или переключиться на
«Множественный», а не тихо слипается в одну дугу.

Оригинальная вторая линия не правится на месте (не трогается
`GeometryCurve`) — удаляется и на её месте создаются новые `DetailCurve`
(прямая-дуга-прямая-дуга-...-прямая, по числу пролётов) со стилем линии
оригинала — тот же принцип delete+recreate, что и у марок узлов СКС/СОТ
(см. `scs_schematic.py` ниже). Каждая линия коммитится своей отдельной
транзакцией сразу после клика стороны (`build_and_commit_line`) — раньше
здесь пробовали держать одну общую транзакцию открытой поперёк нескольких
`PickPoint`/`forms.alert` ради предпросмотра с возможностью откатить и
перевыбрать сторону; от этого отказались в пользу текущего более простого
цикла «выбрал — сразу построилось».

| Функция | Сигнатура | Что делает |
|---|---|---|
| `ask_diameter_mm` | `ask_diameter_mm()` | Диалог ввода диаметра дуги, мм (при «Множественном» обходе — запас по краям общей дуги); `None`, если отменено |
| `ask_bypass_mode` | `ask_bypass_mode()` | Диалог выбора режима (см. выше); `True` — «Множественный», `False` — «Одиночный» (в т.ч. если окно закрыли без ответа — безопасный вариант по умолчанию) |
| `segment_intersection_xy` | `segment_intersection_xy(p1, p2, p3, p4, tol=1e-9)` | Точка пересечения отрезков `(p1-p2)` и `(p3-p4)` в плоскости XY; `None`, если параллельны/коллинеарны или пересекаются только на продолжении |
| `highlight_elements` | `highlight_elements(uidoc, elements)` | Выделяет элементы в модели (`SetElementIds`) — перед `ask_side_reference`, чтобы было видно, о какой линии речь |
| `ask_side_reference` | `ask_side_reference(uidoc, prompt)` | Один `PickPoint` — точка, определяющая сторону обхода для текущей линии; `None`, если отменено (Esc) |
| `collect_crossing_positions` | `collect_crossing_positions(a1, a2, dir_x, dir_y, base_lines)` | Расстояния (от `a1`, вдоль направления второй линии) всех точек пересечения `(a1-a2)` с любой из `base_lines` |
| `group_crossing_positions` | `group_crossing_positions(positions, bundle_mode)` | Группирует позиции в список "пролётов" — один на все позиции (`bundle_mode=True`) либо по одному на позицию (`bundle_mode=False`) |
| `compute_line_plan` | `compute_line_plan(base_lines, second_el, radius_ft, bundle_mode)` | Считает пролёты второй линии (без выбора стороны); `(line_plan, error)` — `line_plan` — геометрия, достаточная для `build_curves_for_side`, либо `None` с причиной пропуска (нет пересечений, диаметр/запас не помещается, пролёты пересекаются в «Одиночном» режиме) |
| `build_curves_for_side` | `build_curves_for_side(line_plan, side_pt)` | Строит список `Line`/`Arc` (прямая-дуга-...-прямая) для `line_plan` под точку стороны `side_pt` |
| `build_and_commit_line` | `build_and_commit_line(doc, view, line_plan, side_pt)` | `build_curves_for_side` + сразу коммит: удаляет исходную вторую линию, создаёт новые `DetailCurve` со стилем оригинала, всё в одной транзакции |
| `run_line_bypass_tool` | `run_line_bypass_tool(doc, uidoc, view)` | Весь сценарий кнопки: диаметр → режим → базовые линии (`PickObjects`) → цикл «вторая линия → сторона → сразу построить», пока не нажмут Esc на выборе линии |

## circuit_manager_core.py / circuit_manager.py / circuit_manager_ui.py

`circuit_panel_ui.PanelEditor` меняет столбцы основной таблицы менеджера на время
правки и восстанавливает их при выходе. Вне ExternalEvent используются только
данные `PanelData`. `check_current` проверяет снимок как перед предпросмотром,
так и перед записью. `slot_moves` планирует обмены с учётом перемещения соседей.
`circuit_panel.PanelChange` вызывает `PanelScheduleView.MoveSlotTo` и сверяет
фактические номера с результатами пробной транзакции. При необходимости
временная схема создаётся и убирается внутри этой операции.

Используются `snapshot`, `_parameters`, `Change.apply`, `param_to_text` и
`set_param_text`. Общие операции с таблицами и поиском вынесены в
`ui_theme.commit_grid`, `wire_catalog_ui.add_text_column` и `select_list.filter_dropdown`.
`select_list.show_dropdown(..., show_list=True)` показывает результаты поиска кабелей
под полем ввода. `list_drag.ListDragDrop` обслуживает перенос из списка параметров
цепей и списков «Мои панели». `PanelEditor` запоминает выделение при начале
правки и переносит значение на остальные строки при подтверждении строки.
`shift_slots` сдвигает выделенные группы по занятым позициям с сохранением порядка.

В режиме правки щита `PanelEditor._remove_fields` убирает дополнительные столбцы
по команде из меню заголовка или при выборе другой конфигурации. Именованные
конфигурации хранятся через `JsonStore` в `LowLifeCircuitManager_settings.json`
в профиле пользователя. Каждая запись содержит ключи столбцов в порядке показа,
их ширину и признак пропорциональной ширины. `circuit_manager_core.panel_layout`
сопоставляет параметры по подписи с ID, при смене ID — по уникальному имени.

Кнопка «Нагрузка цепей» вызывает то же окно через `show(uidoc, load_settings=...)`.
В этом режиме `snapshot` добавляет к строкам расчёт из `circuit_load.circuit_record`.
Слева выбирают панель, в центре — одну или несколько её цепей. Справа видны
нагрузки выбранных цепей или всей панели, если цепи не выделены. Выбор строки
нагрузки показывает её кабель и оборудование. `apply_mode` пересчитывает показания
из снимка, F5 перечитывает модель. Редактирование доступно в обычном менеджере.

В обычном режиме менеджер отслеживает одиночный выбор через `SelectionChanged`
(`Idling` в Revit 2022). `_follow_selection` пропускает повторы, показ из самого
окна и правку щита. `_show_selection` обслуживает и автопереход, и кнопку
«По выделению Revit». Без совпадений автопереход сохраняет выбранную цепь
для добавления устройства. При закрытии `_detach` снимает подписку через
ExternalEvent.

Команды менеджера работают с проектом через ExternalEvent. `snapshot(doc)`
строит строки Circuit и Member без объектов Revit. `filter_rows` учитывает
источник и нагрузки, `panel_groups` разделяет одноимённые панели по UniqueId.
`Change.prepare` собирает план для просмотра, `Change.apply` записывает пакет
в одной транзакции и проверяет результат до фиксации. `edit_members` проверяет
состав и защищает последнее устройство. После изменений извне нужен F5.

Общие функции для этой кнопки и существующих команд — `manual_circuits.choose_panel`,
`generic_circuits.create_groups`, `electrical_circuits.electrical_system_types`
и `change_members`, `wire_catalog.schedule_key_name`, `ui_theme.set_rows`,
`workset_manager_dialog.confirm_lines`. Флаг `params.set_param_text(..., project_units_only=True)`
запрещает запасную запись Double во внутренних единицах Revit.

## electrical_circuits.py
Создание электрических цепей Revit — без привязки к дисциплине. Вынесен из
`fire_alarm_circuits.py`, чтобы кнопки ручного построения цепей на панелях
CircuitsSCS/CircuitsSKUD/CircuitsSPA и цепи «изолятор-устройства» СПС
(`fire_alarm_isolator_circuits.py`) не копировали одну и ту же логику.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `detect_electrical_system_type` | `detect_electrical_system_type(el)` | `ElectricalSystemType`, под который сконфигурирован первый коннектор элемента с `Domain=DomainElectrical` (`Connector.ElectricalSystemType` — тип из семейства, а не тот, к которому коннектор фактически подключён сейчас). Ровно этот тип Revit сам подставляет при ручном создании цепи через UI; `None`, если электрических коннекторов нет |
| `resolve_system_type` | `resolve_system_type(name)` | `ElectricalSystemType` по имени из настроек (`"FireAlarm"`, `"Data"`, ...); при опечатке — ошибка со списком доступных. Через `getattr`, т.к. набор отличается между версиями Revit |
| `create_circuit` | `create_circuit(doc, panel_el, device_els, system_type_name)` | `system_type_name` — имя строкой (резолвится через `resolve_system_type`) или уже готовый `ElectricalSystemType` (например от `detect_electrical_system_type`, используется как есть). `ElectricalSystem.Create(device_els)` + `SelectPanel(panel_el)`; панель НЕ передаётся в список элементов цепи (иначе цепь выглядит "кольцевой" — панель одновременно источник и нагрузка). `Create()` требует, чтобы среди переданных элементов был хотя бы один коннектор, сконфигурированный именно под запрошенный `system_type_name` — иначе падает с `electComponents` (в т.ч. если единственный электрический коннектор устройства сконфигурирован под другой тип, например `Communication` вместо `Data` — тогда вручную через Revit UI цепь создаётся нормально, а через API с зафиксированным типом нет; см. `detect_electrical_system_type`). Также `electComponents` бывает при отсутствии среди элементов категории «Электрооборудование» (`OST_ElectricalEquipment`, например изолятор шлейфа СПС) — тогда повторяет попытку с панелью первым элементом. В этом случае перед `SelectPanel` пробует `system.Remove([panel_el.Id])`, чтобы убрать панель из состава элементов ДО назначения её источником — иначе `SelectPanel` падает с "circular connection" (панель одновременно и элемент, и источник), Remove до неё не доходит, и цепь остаётся без панели. `(цепь, текст ошибки)` |

## manual_circuits.py
СКС и «Цепь (общее)» используют `choose_panel_and_devices`. Панель выбирается на
плане или через `select_list.show_dropdown` по штатному имени
(`circuit_builtins.panel_name`). Для одинаковых имён в списке показывается ID.
`selection.pick_rectangle_then_clicks` сохраняет результат рамки и уточнений
одиночными кликами. Повторный клик снимает устройство, Esc пропускает рамку
или завершает уточнение. Подсказки идут в штатную строку состояния Revit.
Кнопка СКУД использует `run_manual_circuit_button` и совместный выбор панели
и устройств по категории «Электрооборудование».

| Функция | Сигнатура | Что делает |
|---|---|---|
| `choose_panel_and_devices` | `choose_panel_and_devices(uidoc, doc, strict=False)` | Отдельный выбор панели и устройств. `strict=True` применяет фильтр общей команды к устройствам |
| `pick_panel_and_devices` | `pick_panel_and_devices(uidoc, doc, prompt, strict=False)` | Совместный выбор панели и устройств для СКУД |
| `pick_system_type` | `pick_system_type(default_name)` | Диалог выбора `ElectricalSystemType` из доступных в текущей версии Revit, с предустановленным значением |
| `build_device_circuits` | `build_device_circuits(doc, panel_el, device_els, system_type_name, transaction_name)` | Создаёт по цепи на каждое устройство; `(created_count, errors)` |
| `run_manual_circuit_button` | `run_manual_circuit_button(discipline_title, default_system_type)` | Весь сценарий кнопки: выбор → создание → отчёт |

## scs_manual_circuits.py
Тело кнопки «Цепи СКС» (`CircuitsSCS.panel`): панель -> устройства, тип
цепи не запрашивается в диалоге (в отличие от СКУД/СПА) — определяется
автоматически по электрическому коннектору самого устройства
(`electrical_circuits.detect_electrical_system_type`), `CIRCUIT_SYSTEM_TYPE
= "Data"` — только запасное значение, если у устройства не нашлось
электрического коннектора. Раньше тип был жёстко зашит как `Data` для всех
устройств СКС, что ломало создание цепи (`electComponents`) для устройств,
чей коннектор в проекте сконфигурирован под другой тип системы (например
`Communication`/`Telephone` у розеток связи) — хотя вручную через Revit UI
цепь с той же панелью создаётся нормально, т.к. Revit сам берёт тип с
коннектора. Параметр «Проводник» (встроенный параметр
электрической цепи Revit, ссылка на строку ключевой спецификации) пишется
через `circuit_builtins.set_circuit_wire_type` — его имя не спрашивается
в настройках: это не project-specific параметр. Но само ЗНАЧЕНИЕ (какую строку
справочника кабелей проставлять) выбирается один раз в окне настроек
(«Параметры СКС», раздел «Проводник для цепей СКС», использует
`scs_settings.list_wire_catalog_items`/`WireTypeOption`) и читается из
`settings["conductor_type_id"]` при каждом запуске — аналогично подбору
типа проводника по категории устройства в СПС
(`fire_alarm_settings.get_category_wire_type_elem_ids`), только без
разбивки по категориям: у СКС один проводник на все цепи, создаваемые за
один запуск кнопки.

После создания каждой цепи также заполняется штатное «Имя нагрузки»
(`circuit_builtins.set_circuit_load_name`) — из параметра типа устройства
«Обозначение» (`settings["designation_param"]`) и параметра экземпляра
«Адрес устройства» (`settings["device_address_param"]`), см.
`scs_circuits.make_load_name`. Те же три настройки уже использует
SyncCircuitsAndLengths.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `get_conductor_id` | `get_conductor_id(doc, settings)` | `ElementId` проводника из `settings["conductor_type_id"]`; останавливает скрипт, если в настройках ничего не выбрано или элемент больше не существует в проекте |
| `build_scs_manual_circuits` | `build_scs_manual_circuits(doc, panel_el, device_els, conductor_id, settings)` | Создаёт по цепи на каждое устройство (тип — по `detect_electrical_system_type(dev)`, запасной `CIRCUIT_SYSTEM_TYPE`), проставляет «Проводник» и (если `designation_param`/`device_address_param`/`load_name_param` заданы) «Имя нагрузки»; `(created_count, errors)` |

## scs.py
Константы и логика, специфичные для СКС / телекоммуникационных трасс
(`SCS.panel`). Сюда добавлять только то, что относится именно к этой
дисциплине — общие геометрические/параметрические вещи должны идти в
`geometry.py`/`params.py`.

Категории точек, которые PlaceRouteNodes вставляет как отдельные
семейства — **панель**, **стояк**, **узел маршрута** (обычный проходной/
концевой узел трассы). Устройства отдельной точкой вставки не считаются
— реальным устройствам (розетки, датчики и т.п.) в SyncCircuitsAndLengths
назначается ближайший уже адресованный узел маршрута, без своего
маркера (см. `docs/scs-panel.md`).

Константы: `FAMILY_FILTER`, `CABLE_PARAM_NAME`, `ROUTE_PARAM_NAME`,
`ROUTE_PARAM_VALUE` (для панели/маршрута), `ROUTE_PARAM_VALUE_RISER`
(отдельное значение для стояков — например «Вертикальный» вместо
«Горизонтальный»), `DEVICE_CABLE_TYPE_VALUE` (форсированный тип
прокладки для панелей/стояков — имя оставлено историческим, к
устройствам как категории больше не относится), `PANEL_KEYWORDS`,
`PANEL_EXCLUDE_KEYWORDS`, `RISER_KEYWORDS`, `RISER_EXCLUDE_KEYWORDS`,
`RISER_ANNOTATION_KEYWORDS` (отдельные от `RISER_KEYWORDS` — узнают
типовую аннотацию стояка на виде, не реальное устройство; имя типа
аннотации обычно не содержит слова «стояк»), `OFFSET_PARAM_NAMES`,
`CATEGORY_PRIORITY` (`("riser", "panel", "route")`).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `detect_cable_type` | `detect_cable_type(el)` | Тип прокладки кабеля («Труба», «Труба открыто», «Лоток») по имени типоразмера/семейства **сегмента трассы** (линии) — этим определяется значение для примыкающего узла маршрута |
| `classify_element` | `classify_element(el, categories)` | `categories` — список `(name, keywords, exclude_keywords)`, проверяется по порядку; возвращает `name` первой подошедшей или `None` |
| `resolve_category` | `resolve_category(categories, priority=CATEGORY_PRIORITY)` | Из списка категорий объединённого узла выбирает одну по приоритету (riser > panel > route) |
| `merge_nodes` | `merge_nodes(nodes, tol, points_close_fn, existing_points=None)` | Объединяет узлы трассы ближе `tol` друг к другу в один, суммируя `categories`, `segment_ids`, `device`; `points_close_fn` обычно — `geometry.points_close`. Итоговая точка кластера выбирается **детерминированно** (не зависит от порядка обхода узлов, который может отличаться между запусками), по приоритету: (1) точка уже существующего на виде маркера из `existing_points`, если хоть один член кластера физически рядом с ним — иначе появление нового узла графа рядом с уже вставленным маркером (например, от только что добавленного сегмента) могло "утянуть" итоговую точку на новую координату, и дедуп в PlaceRouteNodes не находил старый маркер, создавая дубль рядом с ним; (2) точка помеченного узла (панель/стояк), если такая есть в кластере; (3) иначе — точка с наименьшими координатами (X, Y, Z) |
| `clear_stray_address_params` | `clear_stray_address_params(doc, param_names, allowed_type_ids, workset_filter_key=None)` | Ищет элементы (Обобщённые модели + категории устройств/панелей), у которых заполнен один из `param_names`, но тип не входит в `allowed_type_ids`, и очищает эти параметры. Нужно вызывать в RenumberAddresses/SyncCircuitsAndLengths перед сбором узлов — иначе застрявший адрес на устройстве (с прежних запусков или ручного ввода) может быть спутан с адресом реального узла маршрута. `workset_*` ограничивают очистку одним рабочим набором: СКС и СКУД делят одни и те же имена параметров адреса (параметры сегмента), и без этого запуск одной дисциплины стирал бы адреса другой. Вызывать внутри `revit.Transaction` |
| `is_excluded_device` | `is_excluded_device(el, excluded_keywords)` | Резервный (исключаемый из расчёта) порт — по ключевым словам в имени семейства. Общая для RenumberAddresses и SyncCircuitsAndLengths (обе ищут устройства через цепи целевых панелей) |
| `get_workset_name` | `get_workset_name(el)` | Имя рабочего набора элемента (штатный `ELEM_PARTITION_PARAM`) |
| `panel_matches` | `panel_matches(panel, workset_filter_key, norm_fn)` | Целевая панель — по ключевому слову в имени её рабочего набора (`norm_fn` — обычно `scs_circuits.norm`) |
| `collect_target_panel_devices` | `collect_target_panel_devices(doc, workset_filter_key, excluded_device_keywords, norm_fn)` | `(panel_devices, trunk_links)`. `panel_devices` — `[(panel_element, [device_element, ...]), ...]` — те же целевые панели и то же правило «устройство цепи» (первое неисключённое, кроме самой панели), что и в `SyncCircuitsAndLengths.pushbutton` — вынесено сюда, чтобы `BuildScsSchematic` (структурная схема) не дублировало этот поиск заново; панели без ни одного обычного устройства сюда не попадают. `trunk_links` — `[(panel_a, panel_b), ...]` — цепи, у которых вместо устройства оказалась **другая целевая панель** (например магистральная/оптическая линия шкаф-шкаф) — в `panel_devices` такая цепь не попадает, каждая пара панелей — не больше раза. `SyncCircuitsAndLengths` сам не переведён на эту функцию — рабочий код, трогать без необходимости не стали |

## scs_settings.py
**Одно общее окно настроек на все пять кнопок `SCS.panel`** (PlaceRouteNodes /
RenumberAddresses / SyncCircuitsAndLengths / BuildScsSchematic /
SetupParameters): выбор **типа для вставки** — не только категории
«Обобщённые модели» (панель/маршрут/стояк), но и, начиная со структурной
схемы, марка узла (`OST_DetailComponentTags`) — `TYPE_FIELDS` теперь
3-элементные кортежи `(key, label, categories)`, категории пикера свои у
каждого поля (см. `list_symbols_by_categories` ниже; раньше пикер был
жёстко на `list_generic_model_symbols`, категория подразумевалась одна
для всех полей) — из типов, загруженных в проект, включая ещё НЕ
вставленные) + текстовые параметры (`TEXT_FIELDS`, теперь 6-элементные
кортежи `(key, label, default, is_list, required, multiline)` — добавлен
`multiline` для многострочных полей вроде `schematic_device_categories_text`,
сгруппированы в окне по разделам через префикс `"[Раздел] Подпись"`) +
**таблица категорий структурной схемы** (`schematic_device_categories_text`
— список категорий по одной на строку, кнопка «Обновить список категорий»
ниже строит для каждой категории пару пикеров: схемное семейство для
вставки + реальные типы устройств/панелей модели этой категории — точно
тот же паттерн, что и у структурной схемы СОТ, см. `sot_settings.py`;
устройство/панель без сопоставленной категории на схему не попадает).
Хранится в обычном JSON-файле
`%APPDATA%\pyRevit\LowLifeSCS_settings.json` (не в `pyRevit_config.ini` —
не полагаемся на `pyrevit.script.get_config()`, он не гарантированно
расшаривает секцию между разными `script.py`) — **не в репозитории**:
имена параметров и семейств зависят от проекта пользователя, дефолты в
`scs.py` намеренно пустые. Требования к семействам/параметрам — см.
`docs/scs-panel.md`.

Кнопка «Цепи СКС» на `CircuitsSCS.panel` тоже читает эти настройки (через
`get_settings_silent()`, без показа окна) — ей нужны `conductor_type_id`
(проводник), `designation_param` и `device_address_param`
(для штатного «Имя нагрузки»), см. `scs_manual_circuits.py`.

**Форму (`get_settings_interactive`) показывает только кнопка
«Параметры СКС» (SetupParameters)** — она единственное место, где
значения редактируются. Остальные четыре кнопки читают уже сохранённое
через `get_settings_silent()`, без показа окна — если запустить их до
первой настройки, `require()` остановит скрипт и попросит сначала
запустить «Параметры СКС».

Так как настройки общие, `require()` в каждой кнопке проверяет только
свой набор ключей — у разных кнопок разный набор нужных полей
(RenumberAddresses не использует поля SyncCircuitsAndLengths и
наоборот). Имена параметров (`cable_param_name`, `addr_param_name` и
т.п.) кнопки вообще не требуют через `require()` — их наличие/привязку
в проекте проверяет и чинит сама «Параметры СКС»; остаются обязательными
только выбор типов (id) и содержательные значения/ключевые слова,
которые «Параметры СКС» проверить не может.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `get_settings_interactive` | `get_settings_interactive(doc)` | Показывает окно, сохраняет введённое и возвращает готовый словарь настроек (списки уже разобраны из строк через запятую, id типов — строки); `None`, если нажата «Отмена». Используется только в SetupParameters |
| `get_settings_silent` | `get_settings_silent()` | Без показа окна — уже сохранённые значения (или дефолты из `scs.py`), сразу через `to_runtime_settings`. Используется в PlaceRouteNodes/RenumberAddresses/SyncCircuitsAndLengths |
| `require` | `require(settings, keys)` | Проверяет, что перечисленные ключи заполнены (списки — что непусты); если нет — `forms.alert(exitscript=True)` со списком недостающих полей и предложением запустить «Параметры СКС» |
| `load_saved_values` | `load_saved_values()` | Сырые строковые значения из JSON-файла настроек, иначе — значения по умолчанию из `scs.py` |
| `save_values` | `save_values(values)` | Записывает словарь строковых значений в JSON-файл настроек |
| `show_settings_form` | `show_settings_form(doc, values)` | Само модальное окно (`ScrollViewer` + кнопки типов через `forms.SelectFromList`); используется внутри `get_settings_interactive` |
| `to_runtime_settings` | `to_runtime_settings(values)` | Строки → типы (списки через запятую → `list`); id типов не трогает |
| `list_generic_model_symbols` | `list_generic_model_symbols(doc)` | Все `FamilySymbol` категории «Обобщённые модели», загруженные в проект — обходом `Family`/`GetFamilySymbolIds()`, а не `FilteredElementCollector(...).OfClass(FamilySymbol)`, чтобы не пропустить типы без вставленных экземпляров |
| `list_symbols_by_categories` | `list_symbols_by_categories(doc, builtin_categories)` | То же, но для произвольного списка `BuiltInCategory` — включая типы без вставленных экземпляров (для выбора схемного семейства, которое ещё не размещено на схеме) |
| `list_used_symbols_by_categories` | `list_used_symbols_by_categories(doc, builtin_categories)` | Только типы, у которых в проекте есть хотя бы один **размещённый** экземпляр — для выбора «реальные типы устройств/панелей этой категории» в таблице категорий структурной схемы, чтобы не засорять список типами, которых нет на модели |
| `get_schematic_category_symbols` | `get_schematic_category_symbols(doc, settings)` | `{имя_категории: FamilySymbol}` — схемное семейство каждой категории из `schematic_device_categories_text`, у которой выбран существующий в проекте тип |
| `get_schematic_category_device_type_ids` | `get_schematic_category_device_type_ids(settings)` | `{имя_категории: set(int)}` — id реальных типов устройств/панелей каждой категории; читается кнопкой `BuildScsSchematic` в паре с `skud.category_by_type_id(el, ...)` для определения категории конкретного элемента |
| `_safe_element_name` | `_safe_element_name(el)` | `Element.Name.GetValue(el)` вместо прямого `el.Name` — в IronPython у некоторых Revit-элементов (в т.ч. `FamilySymbol`) `.Name` падает с ошибкой неоднозначного связывания, из-за чего в списке типов вместо имени типа показывался его `Id` |

Обычный сценарий использования в рабочей кнопке (не SetupParameters):
```python
from lowlife import scs_settings
from lowlife.scs_settings import get_settings_silent

settings = get_settings_silent()
if settings is None:
    forms.alert(u"Операция отменена.", exitscript=True)

scs_settings.require(settings, ["family_filter", "cable_param_name", "panel_type_id"])

FAMILY_FILTER = settings["family_filter"]
PANEL_KEYWORDS = settings["panel_keywords"]  # уже list
PANEL_TYPE_ID = ElementId(int(settings["panel_type_id"]))
panel_symbol = doc.GetElement(PANEL_TYPE_ID)
```

## settings_core.py
Общая обвязка настроек кнопок. Не импортирует при загрузке ни pyrevit, ни
WPF (только внутри функций окна), поэтому покрыт тестами вне Revit —
`tests/test_settings_core.py`.

**Хранилище — `JsonStore`.** Раньше каждый `*_settings.py` (и
`export_rename`, `filter_selection`, `family_catalog`, `sot_fov`,
`email_tasks_settings`) держал свою копию `_settings_file_path` /
`_read_all` / `_write_all`; теперь это три алиаса на один объект:

```python
_STORE = settings_core.JsonStore(SETTINGS_FILE_NAME, u"СКС")
_settings_file_path = _STORE.path
_read_all = _STORE.read
_write_all = _STORE.write
```

Формат файла прежний (`%APPDATA%\pyRevit\<file_name>`, UTF-8, кириллица
как есть, `indent=2`, `sort_keys`) — сохранённые у пользователей
настройки читаются без миграции.

| Имя | Сигнатура | Что делает |
|---|---|---|
| `settings_folder` | `settings_folder()` | `%APPDATA%\pyRevit`, создаётся при необходимости |
| `JsonStore` | `JsonStore(file_name, label=None, share=True, renames=None)` | `file_name` и `label` — строка или функция без аргументов (вычисляется при каждом обращении: у `fire_alarm_settings` файл зависит от текущей системы). `label` вставляется в сообщение об ошибке записи; `share` — участвовать в общих значениях между кнопками (ниже); `renames` — `{старый ключ: новый}`: `read`/`write` переносят значение (`rename_keys`), чтобы старые файлы настроек и выгрузки читались после переименования ключа |
| `rename_keys` | `rename_keys(data, renames)` | Переносит значения старых ключей в новые (непустой новый важнее), старые удаляет; на месте |
| `JsonStore.path` | `path()` | Полный путь к файлу |
| `JsonStore.read` | `read()` | Весь словарь (`SavedSettings`); пустой — файла нет, он пуст, битый или не JSON-объект |
| `JsonStore.write` | `write(data)` | Перезаписывает файл; `True`, иначе `forms.alert` (если pyrevit доступен) и `False`. Изменённые общие ключи запоминает в общем файле |
| `JsonStore.update` | `update(values)` | `read()` + `dict.update` + `write()` |
| `is_shared_key` | `is_shared_key(key)` | Ключ оканчивается на `_param`/`_param_name` и не в `SHARED_EXCLUDED_KEYS` (одно имя — разный смысл в разных кнопках) |
| `SavedSettings` | `dict` | Как `dict`, но `get(key, default)` для отсутствующего в файле общего ключа при пустом `default` возвращает значение, введённое в другой кнопке. `[]`, `in`, `items()` — только свой файл |
| `read_shared` / `remember_shared` | `()` / `(old, new)` | Общая память `%APPDATA%\pyRevit\LowLifeShared_settings.json`: `{ключ: последнее введённое значение}`; пишутся только непустые строки, изменившиеся относительно файла кнопки |

**Общие значения между кнопками.** Одинаковые настройки разных кнопок
(имена параметров проекта: `wire_mark_param`, `device_address_param`,
`level_param_name`, …) названы в файлах одинаково. Что пользователь ввёл
в одной кнопке, подставляется по умолчанию в остальные, где это поле ещё
не сохранялось: модули читают `saved.get(key, default)`, и `SavedSettings`
отдаёт запомненное значение вместо пустого `default`. Непустые умолчания
модуля (ключевые слова, коэффициенты, форматы) и собственные значения
кнопки не перекрываются; в файл кнопки подставленное значение попадает,
только когда пользователь сохранит её настройки. Явно сохранённое пустое
поле остаётся пустым и не заполняется из общей памяти. Новому ключу имени
параметра, который в разных кнопках значит разное, — место в
`SHARED_EXCLUDED_KEYS` (или другое имя ключа).

**Типовое окно — `TextSettings`.** Для кнопок, у которых настройки —
только текстовые и числовые поля: описание полей (`TextField`,
`NumberField`) вместо ~250 строк ручной WPF-вёрстки. Сейчас на нём
`room_lots_settings`, `room_finder_settings`, `room_info_settings`,
`equipment_tags_settings` («Марки оборудования», числа) и раздел настроек
`sot_fov` («Зоны обзора», 37 полей из `TEXT_FIELDS`, кнопка «Сбросить»);
их публичные функции (`load_saved_values`/`load_settings`, `save_values`,
`require`, `show_settings_form`, `get_settings_interactive`,
`get_settings_silent`) — алиасы на методы объекта `SETTINGS`, кнопки не
менялись.

| Имя | Сигнатура | Что делает |
|---|---|---|
| `TextField` | `TextField(key, section, label, hint=u"", default=u"", required=False)` | Поле: жирный заголовок раздела, подпись (у обязательных « *»), поле ввода, серое пояснение. Пустой `section` — поле продолжает предыдущий раздел; пустой `label` — подписью служит `section` |
| `NumberField` | `NumberField(key, section, label, hint=u"", default=0.0, required=False, minimum=None, integer=False)` | Числовое поле: в окне текст (запятая или точка), в файле и настройках — `float`/`int`. Нечисло или меньше `minimum` — «Сохранить» не закрывает окно; битое сохранённое значение при загрузке → `default` |
| `ChoiceField` | `ChoiceField(key, section, label, choices, hint=u"", default=None, required=False, legacy=None)` | Выбор из списка: в окне — выпадающий список подписей `choices` (`[(значение, подпись), ...]`), в файле и настройках — значение. Неизвестное сохранённое значение — через `legacy` (`{старое: новое}`), иначе `default` (по умолчанию — первый вариант) |
| `TextSettings` | `TextSettings(file_name, button_name, heading, transfer_label, fields, migrate=None, intro=None, reset_button=False, width=720, height=440)` | `button_name` — заголовок окна и подсказка «Shift+клик по кнопке …» в `require`; `transfer_label` — для «Выгрузить/Загрузить настройки…» и текста `require` («настройки <transfer_label>»); `migrate(saved, values)` — перенос старых ключей в новые после подстановки умолчаний; `intro` — серый текст под заголовком; `reset_button` — кнопка «Сбросить» (умолчания в окне, сохраняется по «Сохранить») |
| `.load_saved_values` / `.get_settings_silent` | `()` | Значения из файла, иначе умолчания полей (числа — числами, + `migrate`) |
| `.parse_form` | `(texts)` | `{ключ: текст из окна}` → `(значения, ошибки)` — проверка перед закрытием окна |
| `.save_values` | `(values)` | `JsonStore.update` — чужие ключи в файле не теряются |
| `.missing` | `(settings, keys)` | Подписи незаполненных полей из `keys` |
| `.require` | `(settings, keys)` | `forms.alert(exitscript=True)` со списком `missing` |
| `.show_settings_form` | `(values)` | Окно (с прокруткой) + «Выгрузить/Загрузить настройки…»; словарь, `settings_transfer.RELOAD` или `None` |
| `.get_settings_interactive` | `()` | Цикл окна (перезапуск после загрузки из файла), сохранение; возвращает настройки как `get_settings_silent`, `None` — «Отмена» |

Нестандартные окна (выбор типоразмеров и категорий через
`SelectFromList`, переключатели, флажки, таблицы, мнемосхемы, окно
«Задачи из почты» с выбором способа подключения ИИ и стандартным промптом из
файла) пока остаются в своих модулях и берут отсюда только `JsonStore`.

У `TextField` есть атрибут класса `param_spec` — подсказка под полем (см.
`param_autocomplete.py`): `"auto"` (по умолчанию) — по имени ключа
(`rule_for_key`), `None` — без подсказки (так у `NumberField`), иначе — свой
`spec` (например, у `ss1_easy_settings.LetterParamsField` — `(u";", u"=")`,
имя после «=» в каждой паре).

## param_autocomplete.py
Контекстный поиск имён параметров в окнах настроек: по мере ввода под полем
открывается список подходящих параметров модели — вхождение без учёта
регистра, «ё» = «е», несколько слов — все в любом порядке, набранное не в
той раскладке (QWERTY ↔ ЙЦУКЕН: «vfhrf» → «Марка») — тоже, чуть ниже в
списке; лучшие первыми (точное, начало имени, начало слова, вхождение). ↓/↑/PageUp/PageDown —
выбор, Enter/Tab или клик — подставить, Esc — закрыть; ↓ (в многострочном
поле Alt+↓) или Ctrl+Пробел — весь список. Это только подсказка — вписать
можно любое имя. Чистая логика покрыта `tests/test_param_autocomplete.py`.

Подключено ко всем окнам `TextSettings` (поля по имени ключа) и к ручным
окнам: СКС, СПС/СОУЭ/СПА (`fire_alarm_settings`), СКУД, «Зоны обзора»
(`sot_settings`), «Цепи (общие)», «Заполнение LOI» (список — по строкам),
«Заполнение этажа», «Проверка LOI» (параметр этажа), расстановка
компаньонов (в том числе пары «Источник=Приёмник»), двери СКУД (параметр
номера помещения), настройки «Обновление/проверка семейств».

Кроме имён параметров, по ключу поля (`EXTRA_RULES`) подсказываются:
- маска помещения `room_mask` («Имя (Номер)») — имена параметров, по имени
  под кареткой между `,`/`(`/`)`;
- `schematic_view_name` — имена видов; `view_name_prefixes` — начала имён
  видов («20» из «20_План», список через запятую);
- `family_filter`, `wire_line_family_filter` — имена семейств (фильтр по
  части имени — лишнее можно стереть);
- `circuit_system_type` — типы электрических цепей Revit;
- `cabinet_category_name` — строки поля «Категории устройств схемы» того же
  окна (а если его в окне нет — из сохранённых настроек), чтобы имя точно
  совпало;
- `route_param_value`/`route_param_value_riser` — значения в модели
  параметра из поля `route_param_name`; `device_cable_type_value` и
  `install_*_key` — значения параметра из `cable_param_name`.

Ключевые слова (рабочих наборов, изоляторов, стояков, типов цепей) и маска
маркировки из букв («A.B.C») подсказки не получают.

| Имя | Сигнатура | Что делает |
|---|---|---|
| `spec_for_key` | `spec_for_key(key)` | `SINGLE` (всё поле — одно имя) для `*_param`/`*_param_name`, `LIST` (через `,`/`;`/строки) для `*_params`/`*_param_names`/`*param_names_text`, иначе `None` |
| `rank` | `rank(names, query, limit=300)` | Подходящие имена, лучшие первыми, в том числе по запросу в другой раскладке (`switch_layout`); пустой запрос — все по алфавиту |
| `token_span` / `current_token` | `(text, caret, spec=SINGLE)` | Границы/текст имени под кареткой; `spec = (разделители, символ-начало или None)`: `(u";", u"=")` — только часть после «=»; `None` — каретка не на имени |
| `replace_token` | `(text, caret, name, spec=SINGLE)` | Подставляет имя вместо имени под кареткой → `(текст, каретка)`; после `,`/`;` добавляет пробел |
| `collect_parameter_names` | `collect_parameter_names(doc, budget_ms=4000, include_links=True)` | Имена параметров модели и загруженных связей: все `ParameterElement` и привязки параметров проекта + параметры экземпляра и типа с одного элемента на пару категория+тип, пока не истечёт `budget_ms` (на больших моделях список может быть неполным, но окно не зависает) |
| `NameSource` | `NameSource(doc=None, names=None, collect=None, hint=HINT)` | Имена для одного окна, собираются `collect(doc)` (по умолчанию `collect_parameter_names`) один раз при первой подсказке (курсор-ожидание), а не при открытии окна; `doc=None` — активный документ (`pyrevit.revit.doc`); `hint` — `ToolTip` поля |
| `DependentSource` | `DependentSource(get_text, collect, doc=None, hint=HINT, wait=True)` | Имена, зависящие от текста другого поля: `collect(doc, get_text())`, запоминается для каждого текста |
| `rule_for_key` / `EXTRA_RULES` | `rule_for_key(key)` | `(что подсказывать, spec, ключ поля-зависимости)` или `None`: `EXTRA_RULES`, иначе имена параметров по `spec_for_key` |
| `source_for_rule` | `source_for_rule(rule, params_source, boxes=None, values=None)` | Источник для правила: имена параметров — общий `params_source` окна, остальное — новый `NameSource`/`DependentSource` на его `doc`; поле-зависимость — из `boxes`, иначе из `values` |
| `collect_family_names` / `collect_view_names` / `collect_view_name_prefixes` / `collect_system_type_names` | `(doc)` | Имена семейств, видов (без шаблонов), начал имён видов (`view_name_prefix`), типов `ElectricalSystemType` |
| `collect_param_values` | `collect_param_values(doc, param_name, budget_ms=3000)` | Разные непустые значения параметра у экземпляров (или их типов), пока не истечёт `budget_ms` |
| `text_lines` / `view_name_prefix` | `(text)` / `(name)` | Непустые строки без повторов; начало имени вида до пробела/`_`/`-`/`.` |
| `attach` | `attach(box, source, spec=SINGLE)` | Подключает подсказку к `TextBox` (`Popup` с `ListBox` под полем; ничто в нём не берёт фокус); `source` — что угодно с `.names()`. Ошибка подключения не ломает окно. Пустая подсказка `ToolTip` поля заполняется `source.hint` |
| `attach_by_keys` | `attach_by_keys(boxes, source, overrides=None, values=None)` | Для словаря `{ключ: TextBox}` — `attach` к полям, для которых есть `rule_for_key`; `overrides = {ключ: spec имён параметров или None}`; `values` — сохранённые настройки для полей-зависимостей, которых нет в окне |

## settings_transfer.py
Общий для **всех** окон настроек (`scs_settings` / `skud_settings` /
`fire_alarm_settings` / `sot_settings` / `room_info_settings`) хелпер
«перенести настройки на другой проект». Каждая дисциплина хранит все свои
настройки одним JSON-файлом в `%APPDATA%\pyRevit\` (`_read_all` /
`_write_all` в её `*_settings.py` — алиасы на `settings_core.JsonStore`); этот модуль просто копирует такой файл
наружу (`forms.save_file`) и обратно (`forms.pick_file`), поэтому
переносится сразу всё — текстовые поля, выбранные типы, таблицы категорий
схемы. Не импортирует ничего из `lowlife.*` (нет риска циклического
импорта).

| Функция / имя | Сигнатура | Что делает |
|---|---|---|
| `RELOAD` | `unicode`-константа | `show_settings_form` возвращает её вместо словаря значений, когда пользователь загрузил настройки из файла — `get_settings_interactive` в ответ перечитывает сохранённые значения и открывает окно заново (цикл `while True`) |
| `add_transfer_buttons` | `(buttons_panel, read_all, write_all, discipline_label, on_imported)` | Вставляет в начало нижнего ряда кнопок окна пару «Выгрузить настройки…» / «Загрузить настройки…». `on_imported` — колбэк, который должен закрыть окно так, чтобы `show_settings_form` вернул `RELOAD` (обычно `result["values"] = settings_transfer.RELOAD; win.Close()`) |

Загрузка **перезаписывает** совпадающие ключи (`data.update(imported)`),
недостающие в файле — оставляет; спрашивает подтверждение и предупреждает,
что выбор типов из проекта (`*_type_id`, строки справочника кабелей,
шаблоны видов) почти наверняка придётся переназначить — `ElementId`
на другом проекте другие.

## scs_addressing.py
Логика кнопки **RenumberAddresses** («Адреса узлов»): классификация точек
относительно линий трассы (`classify_point` → `NODE_STRICT`/`NODE_ON_LINE`/
`NODE_NEAR_ENDPOINT`/`OFFSET_MARKER`/`UNCONNECTED`), построение соседства
узлов на линии, кратчайший путь до корня (панели/стояка) через Дейкстру
и порядок нумерации через обход в глубину (DFS), код этажа из имени
уровня/вида. Работает с обычными dict-записями `{"point": (x,y), ...}`,
не с Revit-элементами — вызывающий скрипт сам заполняет флаги
`is_riser`/`is_panel` (по `ElementId` типа и по ключевым словам
соответственно) перед вызовом `classify_point`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `build_shortest_path_tree` | `build_shortest_path_tree(nodes_by_id, roots, all_nodes, dist_fn=dist2, fallback_roots=None)` | Многоисточниковый Дейкстра: `parent_id` каждого узла — ближайший по **реальному расстоянию** сосед (не по числу шагов графа, как раньше при BFS). После основного обхода из `roots` пробует `fallback_roots` (например, стояки, не попавшие в `roots` из-за приоритета панели — см. `select_root_sources`) — но только для узлов, которых `roots` не достиг, чтобы не разрывать уже связанную с `roots` сеть. Узлы, всё ещё вне досягаемости (отдельная связная компонента без явного корня рядом), добираются локальными "корнями" без родителя. Возвращает `(visited_ids, effective_roots)` — `effective_roots` включает и такие fallback/локальные корни |
| `depth_first_order` | `depth_first_order(nodes_by_id, roots)` | Обход построенного дерева в глубину (итеративно, без рекурсии): одна ветка получает подряд идущие номера, затем следующая — вместо чередования веток, как при обходе в ширину |
| `select_root_sources` | `select_root_sources(panels, risers, real_nodes, margin)` | Выбирает источники корней обхода: панели в приоритете, но только те, что физически попадают в область реальных узлов маршрута (+`margin`) — иначе панель, случайно подошедшая по ключевым словам, но находящаяся в другом конце проекта, "прилипала" бы к ближайшему узлу без ограничения расстояния. Если ни одна панель не попала в область — пробуются стояки по тому же правилу. Возвращает `(root_sources, far_sources, fallback_risers)` — `fallback_risers` это стояки в области, не попавшие в `root_sources` только из-за приоритета панели; передаются в `build_shortest_path_tree(fallback_roots=...)`, чтобы физически отдельная от панели ветка трассы (например, второй стояк на этаже) не оставалась без корня |
| `find_real_nodes_near_root` | `find_real_nodes_near_root(root, lines_by_id, real_nodes, tol)` | По одному ближайшему реальному узлу с КАЖДОЙ линии, физически проходящей рядом с root (в пределах `tol`) — не только с единственной "ближайшей" линии (`root["nearest_line_id"]`, которую помнит `classify_point`, даже если рядом несколько). Нужно, когда к одной панели/стояку физически сходится несколько отдельных участков трассы (например, стояки слева и справа здания, оба в одну панель) — иначе только один из них получал бы привязку, а второй оставался бы без пути. Если ни одна линия не в пределах `tol` — как раньше, просто ближайший узел по прямому расстоянию |
| `attach_roots` | `attach_roots(root_sources, lines_by_id, real_nodes, offset_tol)` | Привязывает панели/стояки (`root_sources`, из `select_root_sources`) к ближайшим реальным узлам через `find_real_nodes_near_root` — получившиеся реальные узлы и есть корни для `build_shortest_path_tree`; одна панель может привязаться сразу к нескольким узлам. Реальный узел, уже занятый более ранним вызовом, второй раз не занимается — этим свойством пользуется связка "сперва основные `root_sources`, потом `fallback_risers`" |
| `compute_prev_address_values` | `compute_prev_address_values(real_nodes, real_nodes_by_id, all_points_by_id)` | Проставляет `node["parent_addr"]`/`node["write_value"]` (то, что пишется в «Предыдущий адрес») после `build_shortest_path_tree` и присвоения `addr`. `write_value` — это `parent_addr` плюс любые физические соседи (`neighbor_ids`), не покрытые деревом (не родитель и не ребёнок) — на обычной цепочке/дереве ничего не добавляет, но на этаже с несколькими панелями восстанавливает связность через границу их поддеревьев (без этого `SyncCircuitsAndLengths`/`CalcSkudLengths`, которые строят граф только по этому параметру, не находили путь для устройств за такой границей) |
| `get_floor_code_for_level` | `get_floor_code_for_level(view, all_levels)` | Код этажа вида `F3`/`F-1` из имени уровня вида. Если в проекте несколько уровней с одинаковым именем на разной отметке (например, два уровня "Этаж -1" в разных секциях), различает их суффиксом по порядку отметки среди одноимённых: самый нижний — `F-1`, следующий — `F-1.1`, следующий — `F-1.2` и т.д. — иначе оба получили бы один и тот же код и адреса узлов совпадали бы между этажами. `all_levels` — результат `geometry.get_document_levels(doc)` |

Остальные ключевые функции: `classify_point`, `add_neighbor`,
`find_nearest_real_node`, `find_best_real_node_for_offset`,
`point_to_segment_distance_xy`, `line_parameter_xy`, `matches_keywords`.

## scs_circuits.py
Логика кнопки **SyncCircuitsAndLengths** («Синхронизация цепей»): граф по
адресам узлов (`build_graph`, использует `addr_prev_param_name` —
параметр может содержать несколько адресов через запятую, отсюда
`split_multi_value`), поиск кратчайшего пути A* (`astar_path`), длины по
способу прокладки (`calc_lengths`, `balance_round_parts`), классификация
и подписи цепей (`classify_circuit_type`, `make_load_name`,
`build_segment_list_text`), диагностика обрывов графа (`bfs_component`,
`find_closest_pair_between_sets` — используются, чтобы показать, где
именно у цепи нет пути до панели).

`find_nearest_segment_id(point, segments)` — ближайший адресованный
узел маршрута к панели/устройству, **только по XY, без Z**: панель или
устройство подводится к линии трассы в плане, а разница в высоте
подключения (розетка на 300мм, узел маршрута на потолке и т.п.) не
должна перебивать правильный выбор узла. Вертикальная составляющая
длины кабеля считается отдельно (`raw_vertical_ft` в самом скрипте
кнопки) — здесь она игнорируется только для выбора узла, не для расчёта
длины. Само вычисление и запись параметра «Ближайший узел маршрута» для
панелей/устройств происходит в **RenumberAddresses** (сразу после
нумерации адресов, пока функция уже нужна) — SyncCircuitsAndLengths
только читает уже записанное значение, ничего не досчитывает.

## scs_schematic.py
Логика кнопки **BuildScsSchematic** («Структурная схема»): раскладка по
этажам/помещениям, схемные семейства+марки и инкрементальное обновление
между запусками полностью переиспользованы из `sot_schematic.py`
(`sync_levels`/`sync_rooms_in_level`) — импортируются напрямую, не
скопированы: эти функции уже не завязаны на настройки СОТ конкретно,
только на переданные `category_symbols`/`category_for_device`. Категории
устройств/панелей для схемы настраиваются той же таблицей, что и у
СОТ (`scs_settings.py` → `schematic_device_categories_text` +
`get_schematic_category_symbols`/`get_schematic_category_device_type_ids`,
`category_for_device` в кнопке — `skud.category_by_type_id`) — но список
**кандидатов**, которые вообще попадают на схему (какие устройства/панели
считать «нашими»), берётся не из категорий, а через
`scs.collect_target_panel_devices` (те же цепи/панели, что и «Расчёт
длины цепи»); категория здесь отвечает только за то, какое схемное
семейство ставить каждому уже отобранному элементу. Уровни
(`sot_levels.py`) и хранение раскладки в параметре вида
(`sot_layout_state.py`) — тоже общие модули, импортируются как есть.

Чего нет у СОТ и что есть только здесь — несколько панелей на одной
схеме, каждая своей независимой цветной шиной (третья версия этой
логики: сначала были "N независимых шин" 1-в-1 как у СОТ, потом — один
общий коллектор на всех, по требованию пользователя вернулись к
независимым шинам на панель, но теперь ещё и цветным, и разнесённым по
Y, чтобы совсем не путались): на каждом этаже, где у панели есть
устройство, — свой горизонтальный коллектор (только её собственные
устройства-отростки), дотянутый до её собственного стояка. Коллекторы
разных панелей на одном этаже стоят на разной высоте (`panel_collector_y`
— следующая панель дальше от рамки), стояки разных панелей — на разных
X (`panel_riser_x`) — ничего не накладывается. Отростки, коллектор и
стояк одной панели красятся в один и тот же автоматически создаваемый
Line Style (без настроек, по имени панели) — по цвету видно, какое
устройство идёт к какому шкафу, даже если линии разных панелей
визуально пересекаются на схеме.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `panel_riser_x` | `panel_riser_x(panel_index)` | X стояка панели с этим порядковым номером (0, 1, 2...) — левее рамок помещений, панели расставлены слева направо по возрастанию номера, чтобы стояки разных панелей не накладывались. Чистая функция без Revit API |
| `panel_collector_y` | `panel_collector_y(panel_index, level_y)` | Y горизонтального коллектора панели с этим номером на этаже с данным `level_y` — первая панель на `BOUNDARY_MARGIN_MM` ниже узлов, каждая следующая ещё на `BUS_DROP_SPACING_MM` дальше, чтобы коллекторы нескольких панелей на одном этаже шли параллельно, не перекрываясь. Чистая функция без Revit API |
| `panel_color_rgb` | `panel_color_rgb(panel_index, panel_count)` | `(r, g, b)` 0-255 для панели с этим номером — равномерно по кругу HSV (`colorsys.hsv_to_rgb`), а не плавным градиентом, чтобы соседние по индексу панели тоже были хорошо различимы. Чистая функция без Revit API |
| `_get_or_create_line_style` | `_get_or_create_line_style(doc, name, rgb, weight=None)` | Line Style (подкатегория категории «Линии» с этим именем) — переиспользуется, если уже существует с прошлого запуска (обновляет цвет и толщину), иначе создаётся (`Categories.NewSubcategory`). `weight` (1-16, `Category.SetLineWeight`) — только для магистралей (`TRUNK_LINE_WEIGHT`), для линий отдельной панели не задаётся. Возвращает `GraphicsStyle` для `DetailCurve.LineStyle`, либо `None` при любой ошибке API — тогда линия останется цвета по умолчанию, не критично |
| `sync_panel_buses` | `sync_panel_buses(doc, view, new_state, old_bus_line_ids, panels_order, panel_device_uids, panel_names)` | По одной независимой цветной шине на каждую панель (`panel_device_uids[panel_uid]`, должен включать и сам `panel_uid`) — свой коллектор на каждом её этаже, свой стояк через все её этажи (`panel_riser_x(index)`, `index` — ГЛОБАЛЬНЫЙ номер панели в `panels_order`, не зависит от этажа), всё в одном `Line Style` (`panel_names` — `{panel_uid: имя}`, для его подписи). Y коллектора (`panel_collector_y(local_index, level_y)`) считается по ЛОКАЛЬНОМУ индексу — позиции панели среди панелей, реально присутствующих именно на этом этаже, а не по её глобальному номеру во всей схеме — иначе на этаже, где у панели с меньшим номером устройств нет, между реально нарисованными коллекторами появлялся бы разрыв в несколько `BUS_DROP_SPACING_MM` вместо одного. Как и у СОТ (`sync_cable_connections`), эти линии не диффятся — полностью удаляются и рисуются заново на каждом запуске (выводятся из уже посчитанных `sync_levels` позиций, диффить незачем). Возвращает `(line_ids, panel_anchors)` — `line_ids` для `state["bus_line_ids"]`; `panel_anchors` — `{panel_uid: (panel_x, panel_level_y, panel_drop_top_y)}` (X узла панели, Y её этажа, Y нижней границы её УГО) для панелей, у которых реально нарисован хоть один участок шины и найден их собственный узел — нужен `sync_trunk_links`, чтобы вести магистральные линии от СОБСТВЕННОГО узла панели, а не через её шину устройств |
| `trunk_lane_x` | `trunk_lane_x(component_index, panel_count)` | X отдельной вертикальной "дорожки" магистральной ЦЕПОЧКИ с этим номером — на `BOUNDARY_MARGIN_MM` (то же число, что и у остальных границ) дальше стояка последней панели, а не вплотную к нему (иначе переход к дорожке выглядел как маленький отросток у стояка панели, а не как отдельная линия); между собой дорожки разных цепочек — с обычным шагом `RISER_SPACING_MM`. Чистая функция без Revit API |
| `trunk_drop_y` | `trunk_drop_y(panel_count, level_y)` | Y строки магистрального отвода конкретного шкафа на этаже с данным `level_y` — на `panel_count`-й "виртуальной" позиции `panel_collector_y` (сразу за последним реальным индексом панели 0..panel_count-1), БЕЗ отдельного увеличенного зазора сверх этого — ровно на один `BUS_DROP_SPACING_MM` дальше от этажа, чем шина устройств любой панели схемы (между всеми линиями кабелей на этаже одно и то же расстояние, магистраль не исключение). Чистая функция без Revit API |
| `group_trunk_components` | `group_trunk_components(trunk_links)` | Union-find группировка `trunk_links` (`[(panel_uid_a, panel_uid_b), ...]`) в связные цепочки — если A-B и B-C делят панель B, это одна цепочка `[A, B, C]`, а не две независимые пары. Нужна затем, чтобы у всей цепочки была ОДНА общая дорожка (`trunk_lane_x`/`trunk_component_segments`), а не отдельная дорожка на каждую пару — иначе дорожки соседних пар вставали бы почти вплотную друг к другу (шаг `RISER_SPACING_MM`) и визуально сливались в подобие "коробки". Возвращает `[[panel_uid, ...], ...]`, порядок компонент и членов внутри них — по первому появлению в `trunk_links` (детерминированно между запусками, пока список магистралей не меняется). Чистая функция без Revit API |
| `trunk_component_segments` | `trunk_component_segments(member_points, lane_x)` | Отрезки магистральной цепочки: короткий горизонтальный отвод от каждой точки цепочки (`member_points` — `[(x, y), ...]`, по одному на панель-члена — X/Y отвода каждого шкафа, см. `sync_trunk_links`) до общей дорожки (X=`lane_x`), плюс ОДИН общий вертикальный участок дорожки, покрывающий весь диапазон Y цепочки (только если членов >= 2 и их Y различаются). Вырожденные (нулевой длины) отводы (`x == lane_x`) не включаются. Возвращает `[(x1,y1,x2,y2), ...]`. Чистая функция без Revit API |
| `sync_trunk_links` | `sync_trunk_links(doc, view, new_state, old_trunk_line_ids, trunk_links, panel_anchors, panel_count)` | Магистральные связи шкаф-шкаф (`trunk_links` — `[(panel_uid_a, panel_uid_b), ...]`, из `scs.collect_target_panel_devices`) отходят от СОБСТВЕННОГО узла каждого шкафа (`panel_anchors`, из `sync_panel_buses`), не от его шины устройств (была так раньше — переход начинался ровно в верхней точке стояка шины, читался как "продолжение" той же линии): свой вертикальный отвод, сдвинутый по X от узла на `TRUNK_STUB_OFFSET_MM` (не сливается с вертикальным отростком шины устройств того же узла — тот идёт от той же точки, но строго по X узла), вниз до своей строки (`trunk_drop_y`, глубже шины устройств любой панели), дальше горизонтально до общей дорожки цепочки. Связи группируются в цепочки (`group_trunk_components`) и каждая цепочка ведётся по своей ОДНОЙ общей дорожке (`trunk_lane_x`/`trunk_component_segments`), не по отдельной дорожке на каждую пару связей (давало "боксовый"/ступенчатый вид при цепочках из 3+ панелей); панель без записи в `panel_anchors` просто исключается из отводов своей цепочки, на остальных членах это не сказывается. Общий фиксированный **яркий и жирный** стиль (`TRUNK_COLOR_RGB` — ярко-красный, не серый: серый на сложной чёрно-белой схеме легко теряется на глаз; `TRUNK_LINE_WEIGHT` — жирная линия), не цвет какой-то одной панели. Тоже не диффится — удаляется и рисуется заново каждый запуск. Возвращает `(line_ids, skipped)` — `line_ids` для `state["trunk_line_ids"]`; `skipped` — `[(panel_uid_a, panel_uid_b, reason), ...]` для исходных пар `trunk_links`, у которых хотя бы одна панель не размещена на схеме (`reason` — `"no_riser_a"`/`"no_riser_b"`) — диагностика для отчёта кнопки |

`RISER_BASE_OFFSET_MM` (13мм = `LEVEL_LINE_1_OFFSET_MM`(5мм у СОТ) +
`BOUNDARY_MARGIN_MM`(8мм) — первый стояк на `BOUNDARY_MARGIN_MM` ЛЕВЕЕ
(дальше от помещений) первой линии рамки этажа, а не ровно на ней —
раньше совпадал с ней в точности, что и выглядело как "стояк сидит
прямо на границе рамки"), `RISER_SPACING_MM` (8мм между стояками разных
панелей — масштаб схемы, не 300мм, как было в первой версии: с шагом
300мм при масштабе схемы "20мм между устройствами" коллектор до
дальнего стояка тянулся через явно пустой промежуток, а стояк оказывался
физически за пределами уже нарисованной рамки этажа), `RISER_CORRIDOR_WIDTH_MM`
(20мм — то же число, что `LEVEL_LINE_2_OFFSET_MM` у СОТ: ширина коридора
МЕЖДУ ПЕРВОЙ И ВТОРОЙ линией рамки, которая уже есть под стояки/дорожки
без дополнительного расширения — см. `extra_left_mm` ниже; НЕ общая
ширина рамки из трёх линий — коридор за второй линией занят подписью
этажа, отдельный, фиксированной ширины `LEVEL_LINE_3_OFFSET_MM`=10мм, и
для стояков/дорожек не предназначен), `ROOM_BOTTOM_MM`
(10мм — то же число, что `-BOTTOM_LINE_MM` в `sot_schematic.py`: сама
рамка помещения уходит на столько ниже `level_y`; первая линия кабеля
отсчитывается от ЭТОЙ границы, а не от `level_y` напрямую — иначе линия
рисуется поверх/внутри рамки помещения, а не под ней, что и произошло,
когда `BOUNDARY_MARGIN_MM` уменьшили до 8мм без учёта этой границы),
`BOUNDARY_MARGIN_MM` (8мм — по требованию пользователя ОДНО И ТО ЖЕ
число и для отступа от границы рамки помещения до первой линии кабеля,
и для запаса от самой глубокой линии кабеля до нижней границы рамки
этажа — не два разных подобранных на глаз значения) и `BUS_DROP_SPACING_MM`
(4мм — насколько дальше от рамки
уходит каждая следующая линия кабеля на одном этаже относительно
предыдущей — между ЛЮБЫМИ двумя соседними линиями, включая магистральный
отвод, не только между коллекторами шин устройств) — константы
раскладки, не настройки проекта.

### Место под шину внутри рамки этажа (`sot_schematic.sync_levels`/`_draw_level_frame`)

У СОТ под рамкой этажа зарезервировано фиксированное место
(`RESERVED_BOTTOM_MM = -BOTTOM_LINE_MM + LEVEL_SEPARATOR_OFFSET_MM`, тоже
новый экспортируемый из `sot_schematic.py` символ) — этого не хватает,
если у СКС на одном этаже стоят друг под другом несколько линий шины.
`sync_levels`/`_draw_level_frame` (оба в `sot_schematic.py`, общие с
СОТ) получили новый **опциональный** параметр `extra_bottom_mm=0.0`:
растягивает нижнюю границу рамки этажа вниз на это число мм (верх рамки
не трогается — привязан к рамкам помещений над ним), и настолько же
увеличивает шаг до следующего этажа (`y_cursor -= (LEVEL_STEP_MM +
extra_bottom_mm) * MM_TO_FT`), чтобы рамки не наехали одна на другую.
При `extra_bottom_mm=0.0` (СОТ не передаёт этот аргумент вовсе) —
поведение побайтово то же, что раньше, обратная совместимость сохранена.
`extra_bottom_mm` — один общий на все этажи (не по этажам отдельно,
проще и одинаковая высота строк), и `sync_levels` сравнивает его с
сохранённым в `state["extra_bottom_mm"]` — если он изменился с прошлого
запуска, все рамки этажей форсированно перерисовываются заново (иначе
рамка, которую в этот раз просто подвинули без redraw, осталась бы со
старым отступом).

`BuildScsSchematic.pushbutton/script.py` считает нужный `extra_bottom_mm`
из худшего случая — как если бы все панели схемы оказались на одном
этаже (`BOUNDARY_MARGIN_MM + (len(panels_order)-1) * BUS_DROP_SPACING_MM`,
плюс запас `BOUNDARY_MARGIN_MM`, а если есть хоть одна магистральная
связь — тем же способом ещё и для магистрального отвода, `BOUNDARY_MARGIN_MM
+ len(panels_order) * BUS_DROP_SPACING_MM` — на один шаг дальше самой
глубокой шины устройств), минус уже зарезервированные `RESERVED_BOTTOM_MM`.
Запас (`BOUNDARY_MARGIN_MM`) — одно и то же число и сверху (между узлами
и первой линией), и снизу (между самой глубокой линией и границей
рамки) — не два разных подобранных на глаз значения.

### Место под стояки/дорожки слева от рамки этажа (`sot_schematic.sync_levels`/`_draw_level_frame`)

Тот же принцип, что и "Место под шину" выше, только по X, а не по Y —
но с важной оговоркой: у СОТ между первой и второй линией рамки этажа —
фиксированный коридор для содержимого (`LEVEL_LINE_2_OFFSET_MM = 20мм`,
см. `RISER_CORRIDOR_WIDTH_MM` в `scs_schematic.py`), а между второй и
третьей — ОТДЕЛЬНЫЙ коридор фиксированной ширины (`LEVEL_LINE_3_OFFSET_MM
= 10мм`) для подписи этажа. У СКС стояков панелей и дорожек магистралей
может быть больше, чем помещается в первые 20мм с запасом
`BOUNDARY_MARGIN_MM` с каждой стороны. `sync_levels`/`_draw_level_frame`
получили новый **опциональный** параметр `extra_left_mm=0.0`: расширяет
именно ПЕРВЫЙ коридор (между первой и второй линией) на это число мм —
первая линия (ближе к помещениям) не трогается, а вторая и третья линия
(и подпись этажа между ними, в своём коридоре неизменной ширины)
сдвигаются влево ВМЕСТЕ, на то же число мм. Так подпись этажа не
"размазывается" по внезапно расширившемуся коридору и не остаётся
слишком близко к разросшимся стоякам/дорожкам — она просто отъезжает
дальше от них, оставаясь в коридоре той же ширины, что и всегда (первая
версия этого механизма расширяла третью линию напрямую, оставляя
вторую на месте, — из-за этого подпись "растягивалась" по выросшему
коридору вместо второй линии, а стояки/дорожки при достаточном их числе
всё равно залезали за вторую линию, в коридор подписи). При
`extra_left_mm=0.0` (СОТ/СПС не передают этот аргумент вовсе) —
поведение побайтово то же, что раньше, обратная совместимость
сохранена. Как и `extra_bottom_mm` — общий на все этажи, сравнивается с
сохранённым в `state["extra_left_mm"]`, форсирует полную перерисовку
рамок при изменении.

`BuildScsSchematic.pushbutton/script.py` считает нужный `extra_left_mm`
из худшего случая — как если бы у одной панели было `len(panels_order)`
"соседей" по X (`RISER_BASE_OFFSET_MM + (len(panels_order)-1) *
RISER_SPACING_MM`, плюс запас `BOUNDARY_MARGIN_MM`), а если есть хоть
одна магистральная связь — тем же способом ещё и для самой дальней
дорожки (число дорожек — не число связей, а число независимых ЦЕПОЧЕК
после `group_trunk_components`, у цепочки одна дорожка на всех), минус
уже доступные без расширения `RISER_CORRIDOR_WIDTH_MM`.

### Порядок помещений слева направо по плану (`sot_schematic.sync_levels`/`sync_rooms_in_level`)

По умолчанию (СОТ, СПС — этот аргумент не передают) помещения на схеме
идут в порядке `_room_sort_key` — по номеру/имени помещения, не по
реальному расположению на плане. СКС хочет порядок как на плане (слева
направо) — новый **опциональный** параметр `room_sort_values` в обеих
функциях (`sync_levels` принимает `{level_key: {room_key: число}}`,
`sync_rooms_in_level` — уже развёрнутый на конкретный этаж `{room_key:
число}`): если передан, ПОЛНОСТЬЮ заменяет `_room_sort_key` (не
вперемешку) для помещений этого этажа; ключ без записи — в конец
(`float('inf')`). При `None` (по умолчанию) — поведение то же, что
раньше.

`BuildScsSchematic.pushbutton/script.py` считает `room_sort_values` как
реальный минимальный X (по модели, не по схеме — считается ДО раскладки)
среди устройств/панелей каждого помещения, отдельно на каждом этаже
(та же строка-имя помещения на разных этажах физически может быть в
разных местах плана — раздельный подсчёт на этаж это учитывает).

### Марки узлов при сдвиге — delete+recreate, не TagHeadPosition (`sot_schematic.sync_rooms_in_level`)

Тоже в общем с СОТ `sot_schematic.py`, но НЕ за опциональным параметром
— меняет поведение по умолчанию (для обеих дисциплин): в ветке "набор
устройств помещения не изменился, только сдвинулось" марка (`IndependentTag`
без выноски) раньше просто переезжала вместе с узлом через
`translate_elements` (`TagHeadPosition += vector`) — на практике
оказалось ненадёжно (марка оставалась на старом месте). Теперь при
реальном сдвиге узла (`room_moved`, `dx`/`level_dy` не нулевые) старая
марка удаляется и ставится заново на новом месте через
`place_node_annotation` — тем же путём, что уже использовался для
"добора" марок, отсутствовавших на предыдущем запуске. Итоговая позиция
та же, что и раньше задумывалась — просто через более надёжный путь;
`translate_elements` для остальных элементов помещения (линии, текст,
сами схемные семейства) не тронут.

### Текст помещения по центру строки — VerticalAlignment.Middle (`sot_schematic.create_room_text`)

Тоже общее с СОТ, тоже не за опциональным параметром. `TEXT_Y_MM = 23.0`
подобран как раз середина `TOP_LINE_MM..HEADER_TOP_LINE_MM` (`(20+26)/2`),
но `TextNote.Create` по умолчанию анкерит текст СВЕРХУ — заданный Y был
верхней границей текста, а не её серединой, поэтому текст визуально
сидел ниже реального центра строки на половину своей высоты. Теперь
`create_room_text` дополнительно ставит `VerticalAlignment =
VerticalTextAlignment.Middle` (тем же приёмом, что и `HorizontalAlignment
= Center` — сразу после `TextNote.Create`, в своём `try/except`) — Y
теперь и есть визуальный центр текста, без изменения самой константы.

### Смена типа узла на месте при "перенесли, не перерисовали" (`sot_schematic.sync_rooms_in_level`)

Тоже общее с СОТ, тоже не за опциональным параметром. В ветке "набор
устройств помещения не изменился, только сдвинулось" код резолвит
СУЩЕСТВУЮЩИЙ экземпляр по `instance_id` и просто переносит его — раньше
вообще не трогал `FamilySymbol` этого экземпляра, даже если сопоставление
"категория устройства -> схемное семейство" (настройки) с прошлого
запуска поменялось: набор `UniqueId` устройств помещения не изменился,
поэтому в ветку "изменилось — удалить и нарисовать заново" код не попадал
никогда, и старый (уже неверный) тип оставался навсегда, пока в
помещении не появится/не пропадёт хоть одно устройство. На практике это
выглядело как "если выбрать несколько разных типов одного семейства для
разных категорий — на схему вставляется только один тип": первый запуск
(ещё без настроенного сопоставления по категориям, или с ошибочным)
расставлял всем один и тот же символ, и после исправления настроек
повторный запуск эти уже стоящие узлы не перетипировывал. Теперь при
"перенесли" код дополнительно сверяет `instance.Symbol.Id` с тем `symbol`,
который сейчас даёт `category_symbols`/`category_for_device` для этого
устройства — и если он изменился, активирует новый тип (если не активен)
и переприсваивает `instance.Symbol = symbol` на месте, не пересоздавая
сам экземпляр (адрес/помещение/марка остаются как есть).

### Перенос помещений по строкам при превышении ширины (`sot_schematic.sync_rooms_in_level`/`sync_levels`)

Новый **опциональный** параметр `max_row_width_mm=0.0` (0 — не
ограничивать, как раньше; и у `sync_rooms_in_level`, и у `sync_levels`,
тем же значением по умолчанию — при 0/не переданном аргументе поведение
побайтово то же, что раньше). Без ограничения все помещения этажа шли в ОДНУ строку слева
направо без конца — при большом числе помещений лист получался очень
длинным по ширине (запрос пользователя — ограничить распространение
схемы вправо). С заданным `max_row_width_mm`: `sync_rooms_in_level`
сначала (без единого Revit-вызова) прогоняет уже отсортированный список
помещений через `_room_group_width_ft` (вынесена как чистая функция и
из `_place_room_group`, чтобы не дублировать формулу ширины) и решает,
на какую СТРОКУ попадёт каждое — как перенос текста по словам: следующее
помещение, которое не помещается в текущую строку (`ROW_WRAP_GAP_MM`
между помещениями и между строками не путать — первый горизонтальный,
второй вертикальный), переносится на новую строку НИЖЕ, на
`ROW_WRAP_STEP_MM` (высота одной строки + зазор) дальше от этажа — сам
порядок помещений (слева направо/по `room_sort_values`) не меняется,
меняется только на сколько строк он разбит. `x_cursor` сбрасывается в
0 на каждой новой строке.

`sync_rooms_in_level` возвращает **пятое** значение —
`row_wrap_extra_mm` (0.0 без переноса) — на сколько мм нужно растянуть
рамку этажа по высоте под ВСЕ строки, не только под одну.
`sync_levels` добавляет его к `extra_bottom_mm` **для этого конкретного
этажа** (`level_extra_bottom_mm = extra_bottom_mm + row_wrap_extra_mm`)
перед вызовом `_draw_level_frame` и перед шагом `y_cursor` до следующего
этажа — в отличие от `extra_bottom_mm`/`extra_left_mm` (общих на все
этажи), число строк своё у каждого этажа, поэтому и `level_record`
теперь хранит `"row_wrap_extra_mm"` персонально по этажу — если оно
изменилось с прошлого запуска (у ЭТОГО этажа), рамка этажа форсированно
перерисовывается заново, как и при изменении `extra_bottom_mm`/
`extra_left_mm`.

Диффинг отдельного помещения (`room_record`) теперь хранит и его
собственный `"y"` (не только `"x_left"`/`"x_right"`) — при переносе
только по X (не по строкам) сдвиг помещения раньше считался только как
`level_dy` (сдвиг всего этажа); теперь помещение может сдвинуться по Y
ещё и из-за смены СВОЕЙ строки (например что-то раньше по порядку
похудело/распухло, и последующие помещения перетасовались по строкам) —
`dy` считается как разница между новым и старым `"y"` помещения, а не
только между этажами. Старые (сохранённые до этой версии) записи без
`"y"` считаются строкой 0 прежнего положения этажа — так они и стояли
на самом деле.

Все три дисциплины, что переиспользуют `sync_levels` (СКС, СОТ, СПС),
передают `max_row_width_mm` — своё поле `[Схема]`/`[Структурная схема]
Максимальная ширина строки помещений на этаже, мм` в соответствующих
настройках (`scs_settings.py`/`sot_settings.py`/`fire_alarm_settings.py`),
читается и передаётся тем же приёмом, что и `node_label_offset_mm`,
в `BuildScsSchematic`/`BuildSotSchematic`/`BuildSpsSchematic.pushbutton`.
Пусто или 0 (значение по умолчанию у всех трёх) — без ограничения, как
раньше.

### Ширина подписи в ширине рамки помещения (`_room_group_width_ft`)

Ширину подписи одно время убирали из `_room_group_width_ft` совсем
(рамка для ОДНОГО устройства в помещении с длинным именем становилась
неоправданно широкой) — но без нижней границы по тексту соседние узкие
помещения (мало устройств, длинное имя) вставали почти впритык, и
подписи налезали друг на друга нечитаемой кашей — особенно при переносе
по строкам (`max_row_width_mm`), где узких однодевайсных помещений в
ряд обычно много (конкретный кейс, который это выявил). Вернули: снова
`max(nodes_width, text_required_width)`, как до удаления.

### Отзеркаленные строки при переносе — подпись/марка снизу, линия сверху

Изначально каждая строка помещений (при переносе по ширине) рисовалась
одинаково — подпись и марка узла сверху, соединительная линия
"устройство -> шкаф/панель" от нижнего края узла вниз, к коллектору под
рамкой. При 2+ строках на одном этаже это ломалось: коллектор верхней
строки и подпись нижней строки оказывались в одном и том же узком
зазоре между ними и накладывались друг на друга, а линии нижней строки,
тянущиеся к коллектору верхней (при исходном багe — общий Y на весь
этаж вместо Y своей строки, см. ниже), пересекали текст.

Теперь **нечётные строки** (`row % 2 == 1`) отзеркалены: подпись
помещения — под нижней линией рамки (`TEXT_Y_BELOW_MM = BOTTOM_LINE_MM
- TEXT_MARGIN_MM`, а не `TEXT_Y_MM`), марка узла — под узлом
(`place_node_annotation(below=True)`, новый опциональный параметр, по
умолчанию `False` — поведение как раньше), соединительная линия — от
ВЕРХНЕГО края узла (`_node_top_y` — новая функция, зеркало
`_node_bottom_y`, `bbox.Max.Y` вместо `bbox.Min.Y`), а коллектор — выше
рамки, а не ниже. Чётные строки (0, 2, 4…) — как раньше, без изменений.
Так соседние строки сходятся линиями в ОДИН общий зазор между ними
(чётная сверху шлёт линии вниз, нечётная снизу — вверх, в тот же зазор),
а не расходятся каждая в свою сторону через подпись соседней. Зазор
между строками (`ROW_WRAP_GAP_MM`) увеличен с 10 до 30мм — под линии,
сходящиеся туда с обеих сторон, места должно хватать с запасом (единый
шаг на все строки, не разная ширина зазора через один — проще, дороже
местом только у "чисто подписных" зазоров, но без риска накладок).

`_place_room_group`/`place_node_annotation` получили новый опциональный
параметр `flipped=False`/`below=False` — при `False` (СОТ/СПС/СКС без
переноса, `row=0`) поведение побайтово то же, что раньше. `room_record`
дополнительно хранит `"flipped"` — при смене стороны между запусками
(строка помещения поменялась с чётной на нечётную или наоборот) код
форсирует полную перерисовку помещения (как при смене набора устройств),
а не просто "подвинуть" — у нового и старого положения разная геометрия
(не только позиция), обычный `translate_elements` дал бы неверный
результат.

### Линии "устройство -> шкаф/панель" — Y своей строки, не всего этажа (`_iter_state_devices`)

`_iter_state_devices` раньше отдавала для каждого устройства Y ЭТАЖА
целиком (`level_record["y"]`) — при появлении переноса по строкам это
стало багом: у разных помещений одного этажа теперь разный
действительный Y (`room_record["y"]`), а линии-коллекторы
(`sot_schematic.sync_cable_connections`/`scs_schematic.sync_panel_buses`)
группировали и тянули их как будто все устройства этажа на одной высоте
— в реальности линии нижних строк тянулись на большое расстояние вверх,
к коллектору, посчитанному от Y верхней строки, пересекая по дороге всё
подряд, включая чужие подписи. Теперь `_iter_state_devices` отдаёт
`room_record.get("y", level_y)` — Y СОБСТВЕННОЙ строки помещения (со
откатом на Y этажа для старых записей без `"y"`, сохранённых до переноса
по строкам — тогда все и так были на Y этажа). Заодно отдаёт и
`flipped` (пятый элемент кортежа, был четырёхэлементным) — оба
вызывающих кода (`sync_cable_connections`, `sync_panel_buses`) её
используют, чтобы выбрать `_node_bottom_y`/`_node_top_y` и знак отступа
коллектора для каждой группы устройств.

`scs_schematic.py` получил зеркальные версии по тому же принципу, что и
`ROOM_BOTTOM_MM`/`panel_collector_y`/`trunk_drop_y`: `ROOM_TOP_MM` (=
`TOP_LINE_MM` у СОТ), `panel_collector_y_up`, `trunk_drop_y_up`.
`sync_panel_buses`'s `panel_anchors` стал 4-элементным — добавился
`panel_flipped`, чтобы `sync_trunk_links` знал, в какую сторону вести
магистральный отвод той же панели (в ту же, что и её шина устройств).

## scs_parameters.py
Логика кнопки **SetupParameters** («Параметры СКС»): таблица `PARAM_SPECS`
(ключ настроек → категории Revit → instance/type → источник →
**обязателен ли**) для каждого параметра, который читают/пишут кнопки
СКС, и функции проверки/привязки этих параметров из **уже подключённого
к проекту** файла общих параметров (ФОП,
`Application.SharedParametersFilename`). Последний элемент кортежа —
`required` — добавлен вместе со структурной схемой: её параметры
(`layout_param_name`/`room_param_name`/`device_uid_param_name`)
`required=False`, чтобы `SetupParameters` не блокировался их пустыми
значениями для тех, кто структурной схемой не пользуется — сама привязка
всё равно происходит, если значение всё-таки заполнено (`require()` в
`SetupParameters.pushbutton` теперь фильтрует по этому флагу). Ничего не
выдумывает — если определения параметра нет ни в проекте, ни в файле
ФОП, `ensure_binding` возвращает `missing_definition=True`, и кнопка
только сообщает об этом, не создавая новых определений в файле ФОП.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `find_existing_binding` | `find_existing_binding(doc, name)` | `(definition, binding)` параметра с именем `name`, если он уже привязан хоть к чему-то в проекте |
| `find_shared_definition` | `find_shared_definition(sp_file, name)` | Определение параметра `name` в открытом файле ФОП (`Application.OpenSharedParameterFile()`), перебором всех групп |
| `ensure_binding` | `ensure_binding(doc, app, sp_file, name, categories, binding_kind)` | Добавляет параметру `name` привязку ко всем `categories`, которых ему не хватает; `dict` с `added_categories`/`already_ok`/`missing_definition`/`error` |

## fop_catalog.py / fop_setup.py / fop_parameters_ui.py
Кнопка «Адаптация для LL» → «Параметры проекта и ФОП» (`Tools.panel/FopParameters`): создать в файле общих
параметров (ФОП) параметры, нужные кнопкам LowLife, и привязать их к категориям.

- `fop_catalog.py` — без Revit API, покрыт `tests/test_fop_catalog.py`. `CATALOG` —
  роли параметров (`ParamSpec`: ключ настроек кнопок, подпись, пример имени без
  префикса, тип данных `TEXT`/`LENGTH`/`NUMBER`, `INSTANCE`/`TYPE`, категории
  строками `BuiltInCategory` **по системам** `SYSTEMS` — СКС, СКУД, СПС, СОУЭ, СПА,
  СОТ, у каждой свой файл настроек; `aliases` — другие частые названия для поиска
  в ФОП; `is_list` — список имён через запятую; `system_keys` — если в системе
  одна роль лежит под несколькими ключами (на разных элементах): адрес у СКУД —
  `device_address_param` + `schematic_address_param` на значке схемы, марка СКУД —
  `device_marking_param` + `controller_marking_param`. Такая роль — одна строка
  окна, имя пишется во все её ключи, `keys_for(system)`). Штатных параметров Revit
  («Панель», «Имя нагрузки», «Проводник» цепи) в каталоге нет — их не создают и
  не пишут в настройки.
  `build_rows(system_ids, settings_by_system, shared, prefix)` → `Row` для окна:
  категории — объединение категорий выбранных систем, имя — из настроек систем,
  иначе из общих настроек, иначе пример. `match_fop(rows, fop_defs)` подставляет
  вместо примеров похожие определения ФОП (`FopDef`; `similarity`: все слова
  примера или alias есть в имени, грубо без окончаний, лишних слов, отличающих
  другую роль, нет; одно определение — одной строке, сначала с тем же типом данных),
  имена из настроек и правленые не трогает; `update_status(rows, fop_defs, write_fop)` —
  столбец «В ФОП».
  `change_prefix` меняет префикс у
  примеров и нетронутых имён; `validate` — пустые/недопустимые/повторяющиеся имена;
  `settings_updates` → `{система: {ключ: имя}}` для файлов настроек (список имён —
  своё первым). Новый ключ, который кнопки читают как имя параметра модели,
  добавляйте сюда же (тест проверяет, что ключ есть в модуле настроек системы).
- `fop_setup.py` — Revit API: подключённый ФОП (`connected_file`), смена
  (`open_file`) и создание нового (`create_file`, заголовок как у Revit);
  `read_definitions(app, path)` — определения любого ФОП для окна (подключение
  на время чтения переключается и возвращается);
  `add_and_bind(doc, app, sp_file, group, rows, write_fop=False)` — определение
  берётся из ФОП (в любой группе, имя без учёта регистра — в настройки идёт имя как
  в ФОП) или из уже привязанного параметра проекта, иначе создаётся в группе `group`
  — только при `write_fop` (флажок окна «Записывать в ФОП», по умолчанию выключен),
  без него строка пропускается (`Report.skipped`, имя в настройки не пишется); затем
  привязка к категориям строки (к существующей привязке категории добавляются,
  экземпляр/тип не меняется — ошибка). Типы данных: `SpecTypeId`/`GroupTypeId`
  (2022+), иначе `ParameterType`/`BuiltInParameterGroup`.
- `fop_parameters_ui.py` — окно: системы, файл ФОП («Выбрать файл…»/«Создать
  новый…»), группа, префикс примеров, «Вписать имена в настройки кнопок», таблица
  с редактируемым столбцом «Имя параметра».

## route_nodes.py
Общее тело кнопки «Узлы трассы» для **любой** дисциплины: расстановка
панелей/узлов маршрута/стояков по линиям сегментов трассы. Дисциплина
задаётся конфигом (ключевые слова, типы семейств, рабочий набор), а не
копией скрипта — узлы СКС ведут до шкафа СКС, узлы СКУД от устройств до
контроллера, дальше появятся СПС/СОУЭ, а логика одна.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `place_route_nodes` | `place_route_nodes(doc, view, config, symbols_by_category, document_levels)` | Полный проход: сбор сегментов, граф линий, панели/стояки, слияние, вставка/обновление маркеров. Транзакцию НЕ открывает — вызывающий оборачивает сам |
| `collect_segments` | `collect_segments(doc, view, family_filter)` | Линейные элементы-сегменты трассы на виде |
| `build_line_graph` | `build_line_graph(segments)` | `(node_points, graph, segment_ids_by_node)` — линии режутся на участки в точках примыкания других линий |
| `collect_marked_points` | `collect_marked_points(doc, view, node_points, classify_rules, workset_filter_key)` | Панели/стояки по ключевым словам **и** (если задан) по рабочему набору — то, чем дисциплины отличаются на одном плане |
| `build_insert_nodes` | `build_insert_nodes(node_points, segment_ids_by_node, marked_points)` | Узлы для вставки: точки графа + помеченные точки, слитые по допуску |
| `find_existing_markers` | `find_existing_markers(generic, placed_type_ids)` | Уже вставленные маркеры по ключу точки — чтобы повторный запуск обновлял, а не плодил копии |
| `resolve_node_values` | `resolve_node_values(doc, node, segments_by_id, marked_points, config, document_levels)` | Значения параметров и уровень для одного узла |

## route_addressing.py
Общее тело кнопки «Адреса узлов» для любой дисциплины. Сам алгоритм
(классификация точек, Дейкстра до корня, обход в глубину) живёт в
`scs_addressing.py` и от дисциплины не зависит; здесь — сборка элементов
из документа, применение алгоритма и запись результата.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `renumber_addresses` | `renumber_addresses(doc, view, config, renumber_existing)` | Полный проход нумерации; возвращает dict со всем нужным для записи и отчёта (или `{"error": ...}`). В документ не пишет |
| `write_addresses` | `write_addresses(route_points, config, renumber_existing)` | Пишет «Адрес узла»/«Предыдущий адрес»; `(changed, skipped)`. Внутри транзакции |
| `write_nearest_nodes` | `write_nearest_nodes(doc, route_points, targets, config)` | Пишет «Ближайший узел маршрута» переданным панелям/устройствам (по XY); уже заполненное не перезаписывает. Внутри транзакции |
| `collect_lines_and_points` | `collect_lines_and_points(doc, view, config)` | Линии и точки на виде; панель дополнительно фильтруется по рабочему набору дисциплины |
| `link_nodes_along_lines` | `link_nodes_along_lines(lines, real_nodes)` | Соседство узлов вдоль каждой линии |
| `assign_addresses` | `assign_addresses(ordered_routes, floor_code, renumber_existing)` | Проставляет адреса: всем заново либо только пустым |

`attach_roots` теперь живёт в `scs_addressing.py` (см. выше) — раньше был
своей копией здесь, но код идентичен и не зависит от дисциплины, поэтому
переехал к `select_root_sources`/`build_shortest_path_tree`.

Кнопки `SCS.panel` в основном используют свои копии этой логики (СКС
работает и её не трогали ради рефакторинга) — при следующей правке СКС их
стоит перевести на эти модули. Исключение: подбор корней обхода
(`select_root_sources`/`attach_roots`/`build_shortest_path_tree`) СКС уже
вызывает напрямую из `scs_addressing.py`, не дублируя — это тот код,
который чинил баг с "отрезанной" веткой второго стояка на этаже.

## xlsx_io.py
Мини чтение/запись `.xlsx` **без сторонних пакетов** (openpyxl не нужен, Excel
запускать не надо). `.xlsx`/`.xlsm` — это zip с XML (различие `.xlsm` — только
блоб макросов, парсеру не нужный, поэтому `.xlsm` читается тем же кодом);
работаем через `System.IO.Compression.ZipArchive` на IronPython 2. Запись — один лист, без
стилей/формул. Чтение — любой лист книги по имени (через `workbook.xml` +
`workbook.xml.rels`), по умолчанию первый. Значения на чтении — `unicode`
или `None` (числа тоже приходят строкой — конвертация на совести
вызывающего кода, см. `tray_section.py`). Используется кнопками
`Tools.panel/ScheduleToExcel`, `ScheduleFromExcel` и `ToolsTraySection.panel/TraySection`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `write_xlsx` | `write_xlsx(path, rows, sheet_name=u"Лист1", col_widths=None)` | Пишет `rows` (список списков: str/число/None) одним листом; строки — `inlineStr`. `col_widths` — ширины столбцов в «символах» Excel (по столбцу; None/0 — по умолчанию), пишутся в `<cols>` |
| `read_xlsx` | `read_xlsx(path, sheet_name=None, keep_formulas=False)` | Список строк (список ячеек) листа `sheet_name` (`None` — первый лист книги; лист с таким именем не найден — `[]`); потоковый `XmlReader`, понимает `inlineStr`, `sharedStrings` и формулы (`<f>` возвращается как строка `"=..."`, при записи снова пишется как `<f>`); при сбое — резервный разбор регулярками |
| `read_xlsx_col_widths` | `read_xlsx_col_widths(path)` | `{индекс столбца (0-based): ширина}` из `<cols>` первого листа; `{}` если нет |
| `list_sheet_names` | `list_sheet_names(path)` | Имена листов книги по порядку, как в Excel; `[]` если не прочиталось |

## schedule_excel.py
`manual_header_rows(sched)` — генератор `(строка, LLH-токен снимка, тексты)`
многострочной ручной шапки без обхода элементов модели. Общий для Excel и
проверки орфографии; запись ячеек — через `rows_to_model` с проверкой снимка.
Сериализация снимка — `cloud_io.dumps_ascii`, обход ошибки кириллицы
в `json.dumps(ensure_ascii=True)` IronPython.

Выгрузка спецификации в таблицу и обратная загрузка правок в модель. Ключ
связи строки с элементом — столбец `«Revit ID»`; остальные столбцы —
параметры экземпляра по имени поля спецификации и параметры типа с префиксом
`[Type] `. Многострочная ручная шапка экспортируется в столбцы `[Cell] N`;
служебный `LLH:` в `Revit ID` хранит UniqueId спецификации, строку, структуру,
объединения и исходный текст для проверки перед записью через `SetCellText`.
Пишутся только не-read-only и не-`ElementId` параметры;
пустые ячейки пропускаются. Используется кнопками `Tools.panel/ScheduleToExcel`
(экспорт) и `ScheduleFromExcel` (импорт, вызывающий код оборачивает в транзакцию).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `list_schedules` | `list_schedules(doc)` | Спеки проекта, включая ключевые (без шаблонов и штамповых), отсортированы по имени |
| `schedule_name` | `schedule_name(el)` | Имя вида через `Element.Name.GetValue` (обход неоднозначного связывания IronPython) |
| `schedule_to_rows` | `schedule_to_rows(doc, sched)` | `(rows, число_строк_данных, число_столбцов, ширины_столбцов)`; `rows[0]` — заголовок `["Revit ID", <поля>…]`; строки элементов и ручной шапки; ширины в единицах Excel |
| `merge_export` | `merge_export(new_rows, new_widths, existing_rows, existing_widths=None)` | Совмещает свежую выгрузку с уже существующим файлом: значения полей спеки обновляются, добавленные пользователем столбцы/их ширины и ручные строки (без Revit ID) сохраняются. `(rows, widths, stats)`; если файл не наш (нет столбца Revit ID) — вернёт выгрузку без изменений (`stats["merged"]=False`) |
| `rows_to_model` | `rows_to_model(doc, rows)` | Применяет правки; возвращает dict `changed/unchanged/no_element/no_param/read_only/errors`. **Вызывать в транзакции** |

## json_snapshot.py / json_snapshot_settings.py
Снимок модели в JSON и обратная загрузка правок (кнопки
`ToolsSchedules.panel/ModelToJson` и `JsonToModel`, подробно — `docs/json-snapshot.md`).
Ключ связи с элементом — `UniqueId` (запасной — `Id`). Обратно пишется только
`"params"` (записываемые параметры экземпляра); `"readonly"`, `"type_params"`,
`"circuit"`, `"location"` — только для анализа. Поле `"h"` — отпечатки
значений `"params"` на момент выгрузки, по параметру: значение, которое в
файле не правили, не пишется (не откатывает изменения модели после
выгрузки), а правка поверх изменившегося в модели значения — конфликт.
Значения — через `params.param_to_text`/`set_param_text`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `collect_elements` | `collect_elements(doc, uidoc, options)` | Элементы по области (`SCOPE_VIEW`/`SCOPE_SELECTION`/`SCOPE_ALL`) и фильтру категорий по имени; `(elements, ошибка или None)`. Обобщённые модели и помещения не отсекаются (в отличие от `selection.is_pickable_model_element`) |
| `add_circuits` | `add_circuits(doc, elements)` | Добавляет электрические цепи, где элементы — устройство или панель (коллектор по виду цепей не видит) |
| `element_record` | `element_record(doc, el, options)` | Запись одного элемента: id/uid/категория/семейство/тип/уровень, `params`, опционально `readonly`/`type_params`/`location`, `circuit` у цепей, `h` (`{параметр: отпечаток}`) |
| `build_snapshot` / `write_snapshot` | `build_snapshot(doc, elements, options)` / `write_snapshot(path, snapshot)` | Весь снимок (шапка с документом, настройками выгрузки и правилами формата `readme`) / запись UTF-8 JSON |
| `list_model_category_names` / `list_param_names` | `(doc)` / `(doc, category_names, per_category=200)` | Подсказки для окна настроек: категории с элементами; `[(имя параметра, записываемый ли)]` |
| `read_snapshot` | `read_snapshot(path)` | `(data, ошибка или None)` — с проверкой `"format"`/версии |
| `plan_changes` | `plan_changes(doc, data)` | Сравнение с моделью без записи: `changes` (`Change`: элемент, параметр, было/станет, `conflict`; конфликтные — первыми), `unchanged`, `not_edited`, `no_element`, `no_param`, `read_only`, `bad_value` |
| `apply_changes` | `apply_changes(changes)` | Вызывает `Change.apply()` у каждой правки; `(записано, [ошибки])`. **Вызывать в транзакции** |

`json_snapshot_common.py` — общие кирпичики (класс правки `Change` с
подписью/конфликтом/`apply()`, `fingerprint`, `xyz_mm`/`mm_xyz`,
`find_element`), чтобы модули-расширения не импортировали `json_snapshot`
(цикл). `json_snapshot_geometry.py` — положение: `location_record(el)`
(`point_mm`+`rotation_deg` / `start_mm`+`end_mm` / `tag_head_mm` у марок),
`plan_location(doc, el, rec, hashes, res)` → `Change` с перемещением
(`ElementTransformUtils.MoveElement`/`RotateElement`, `LocationCurve.Curve`,
`TagHeadPosition`), `collect_tags(doc, elements, view=None)` — марки
выгружаемых элементов. `json_snapshot.collect_all(doc, uidoc, options)` —
элементы + цепи + марки по настройкам.

`json_snapshot_rooms.py` — помещения и пространства текущей модели и всех
связей (`RoomIndex(doc)`: координаты связи через `GetTotalTransform`,
отсев по bbox в Python до вызовов `IsPointInRoom`/`IsPointInSpace`).
`RoomIndex.find(host_point, "room"|"space")` — как `room_info._find_room`
(внутри, проба +300 мм, иначе контур ≤ `ROOM_TOLERANCE_MM`), но с учётом
смещения связей. `rooms_section(index, used_uids, level_elevations_ft,
param_names)` — раздел `"rooms"` (площадь/объём/высота/контуры в мм);
`list_room_param_names(doc)` — для окна настроек.

`json_snapshot_create.py` — создание элементов из раздела `"new"`:
`catalog_section(doc, category_names)` — раздел `"catalog"` (семейство, тип,
`FamilyPlacementType`, число экземпляров, `example_uid`; типоразмеры — через
`Family.GetFamilySymbolIds`); `plan_new(doc, items, res)` → `Change` на
каждую запись: `family`+`type` через `companion_placement.create_companion_instance`
или `copy_of` через `ElementTransformUtils.CopyElement`, затем
`json_snapshot_geometry.apply_location` (точно в `point_mm` + поворот) и
параметры. Дубли (тот же типоразмер в `DEDUPE_RADIUS_MM`) — в `res["exists"]`.
Частичный успех (создан, но не все параметры) — `json_snapshot_common.Partial`.

`json_snapshot_settings.py` — окно Shift+клика и файл
`%APPDATA%\pyRevit\LowLifeJsonSnapshot_settings.json`: `scope`,
`categories_text`, `param_names_text` (по строке на имя, пусто — все) и флаги
`include_readonly`/`include_type_params`/`include_empty`/`include_circuits`/
`include_location`/`include_tags`/`include_rooms`/`include_catalog`, `room_param_names_text`. `to_options(settings)` превращает их в `options` для
`json_snapshot`. Обязательных полей нет — без настройки выгружается активный
вид целиком.

## tray_section.py
Тело кнопки `ToolsTraySection.panel/TraySection` — сечение кабельного
лотка с фактической раскладкой кабелей на чертёжном виде, по данным из
Excel (лист `«Сводный»`, столбцы как у исходного скрипта Dynamo: марка,
диаметр, участок, кол-во, система, % заполнения, высота/ширина лотка).
Чтение — через `xlsx_io` (не `openpyxl`, недоступен на IronPython 2).

Укладка кругов (`arrange_cables`) — не перебор по сетке (как было в
Dynamo), а точная «гравитационная» упаковка: каждый следующий кабель (от
большего диаметра к меньшему) опускается в самую низкую точку касания
пола/стенки/уже уложенного кабеля; кандидаты X — стены, X над каждым
уже уложенным кругом, X одновременной опоры на пол+один круг и на пары
БЛИЗКИХ по X кругов (см. докстринг функции — без опоры «пол+один круг»
между кабелями на полу оставались большие пустые клинья, это давало
почти вдвое худшее заполнение при проверке). Кабели, которым не хватило
места по высоте лотка, возвращаются отдельно, а не пропускаются молча.

Кнопка: список участков с галочками (`forms.SelectFromList` `multiselect=True`)
+ режим (`Сечение и таблица` / `Только сечение` / `Только таблица`). Отмеченные
участки строятся стопкой сверху вниз от одной точки по общему левому краю;
скрипт сам считает нижнюю границу нарисованного блока и опускает следующий
на `SECTION_GAP_MM` (+ `TITLE_BAND_MM` под подпись, если есть сечение).
Марки (`renumber_cables`) у каждого участка свои, с 1.

**Масштаб и разные виды.** Контур лотка и кружки рисуются в реальном размере
(масштабируются видом). Таблица, подписи и зазоры — «бумажные» мм, умноженные
на `view.Scale` (`paper_to_model`), поэтому читаются одинаково при любом
масштабе. Рисование разбито на `plan_section` (раскладка без геометрии),
`draw_section` и `draw_table` — сечение и таблицу можно положить на **разные
чертёжные виды**, запустив кнопку дважды (на одном виде «Только сечение», на
другом «Только таблица»).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `find_data_sheet` | `find_data_sheet(sheet_names)` | Имя листа «сводные данные для плагина» среди многих (регистр/пробелы/«пагина» не важны); `None`, если не нашёлся |
| `read_cables` | `read_cables(path, sheet_name=None)` | `(cables, error)` — список `CableData` с листа `sheet_name` (без него — `find_data_sheet`, иначе первый лист). Столбцы жёстко по номеру (0 марка, 1 диаметр, 2 участок, 3 кол-во, 5 система, 6 %, 7 высота, 8 ширина). Участок протягивается вниз по объединённым ячейкам |
| `list_sections` | `list_sections(cables)` | Уникальные участки в порядке первого появления |
| `renumber_cables` | `renumber_cables(cables)` | Проставляет `.mark` = "1,2,3..." по порядку появления в переданном списке |
| `arrange_cables` | `arrange_cables(cables, tray_width_mm, tray_height_mm)` | `(placed, unplaced)` — одна bottom-left-fill куча (`_blf_pack`), все кабели вперемешку |
| `plan_section` | `plan_section(cables, tray_width_mm, tray_height_mm)` | `(placed, unplaced, fill_percent)` — раскладка без рисования |
| `group_for_table` | `group_for_table(placed)` | Строки сводной таблицы: группировка по (марка, система, диаметр) |
| `paper_to_model` | `paper_to_model(mm, scale)` | мм на бумаге → футы в модели на виде с масштабом 1:scale |
| `draw_section` | `draw_section(doc, view, section_name, tray_width_mm, tray_height_mm, placed, insertion_point, show_marks=True, scale=1.0)` | Контур лотка (реальный размер) + подпись + кружки. `insertion_point` — левый нижний угол лотка. **В транзакции** |
| `draw_table` | `draw_table(doc, view, section_name, tray_width_mm, tray_height_mm, placed, fill_percent, top_left, scale=1.0)` | Сводная таблица («бумажные» размеры × scale); `top_left` — левый верхний угол; возвращает Y нижней нарисованной точки. **В транзакции** |

## family_catalog.py
Тело двух кнопок `ToolsFamilies.panel`: `UpdateFamiliesFromCatalog`
(«Обновление/проверка семейств» — актуальность + обновление) и
`LoadFamiliesFromCatalog` («Загрузить семейства»). Работа с загружаемыми семействами из папки-каталога `.rfa`. Путь к
каталогу общий, хранится в `%APPDATA%\pyRevit\LowLifeFamilyCatalog_settings.json`
(тот же подход, что `scs_settings.py`); у обеих кнопок есть `config.py` —
Shift+клик меняет папку. Обе кнопки принимают **несколько категорий**
(`UpdateFamiliesFromCatalog` — `forms.SelectFromList(multiselect=True)` по
категориям Revit; `LoadFamiliesFromCatalog` — по папкам каталога, т.к. у ещё не
загруженного `.rfa` категорию не узнать без открытия файла).

Похожесть имён — свой коэффициент Сёренсена—Дайса по буквенным биграммам
нормализованных имён (без `difflib` и прочих зависимостей от полноты стандартной
библиотеки движка). Ключевой приём обновления семейства с **другим** именем
файла: `.rfa` копируется во временный файл, переименованный в имя семейства
модели, — `Document.LoadFamily` сопоставляет семейство по имени файла, поэтому
обновляется нужное, а не создаётся новое (для загрузки нового семейства
`apply_loads` грузит `.rfa` напрямую, без переименования). `LoadFamily` управляет
своей транзакцией и вызывается **вне** транзакции — каждая перезагрузка отдельный
шаг отмены.

После загрузки в сам элемент `Family` пишется скрытая метка (ExtensibleStorage,
схема `SCHEMA_GUID`, все поля строковые — чтобы у `SimpleField` не требовать
единицы/спецификацию) с датой изменения файла `.rfa` в каталоге. `SetEntity` и
`Family.Name` требуют транзакции — поэтому переименование и метки идут отдельным
проходом после всех `LoadFamily` (см. `apply_updates` / `apply_loads`, транзакция
через `Autodesk.Revit.DB.Transaction`, а не `revit.Transaction`, чтобы модуль не
тянул `pyrevit.revit`).

`show_status_form` — единое окно кнопки «Обновление/проверка семейств»: `DataGrid`
(галочка, имя, категория, статус цветом, даты, похожесть), сортировка по клику на
заголовок — своя (`grid.Sorting` сортирует `List[object]` по `SortMemberPath`,
т.к. WPF не разрешает пути к python-объектам для сортировки), цвет строки — через
`LoadingRow`, галочка — `DataGridCheckBoxColumn` TwoWay, двойной клик по строке
или «Файл…» — вручную выбрать другой файл каталога. Отмеченные уходят в тот же
`apply_updates`. `show_load_form` — аналогичная таблица кнопки «Загрузить
семейства» (файл, папка, «в модели», дата); при флажке «выбрать типоразмеры»
скрипт кнопки открывает отмеченные `.rfa` (`read_family_type_names`) и показывает
`show_type_picker` с галочками по типам, затем `apply_loads` грузит через
`LoadFamilySymbol` только выбранные (или `LoadFamily` целиком, если отмечены все).
Общие помощники таблиц: `_text_col` / `_check_col` / `_star` / `_attach_row_coloring`
/ `_attach_datagrid_sorting`.

| Функция / класс | Сигнатура | Что делает |
|---|---|---|
| `resolve_catalog_root` / `pick_catalog_root` | `resolve_catalog_root(force_pick=False)` / `pick_catalog_root(current=None)` | Путь к каталогу для рабочих кнопок: сохранённый, иначе (или при Shift/`config.py`) — спросить папку и сохранить |
| `load_monitor_enabled` / `save_monitor_enabled` | `load_monitor_enabled()` / `save_monitor_enabled(v)` | Флаг тихого мониторинга при открытии проекта (в том же JSON настроек). Переключается в `config.py` кнопки; читается хуком `hooks/doc-opened.py` |
| `check_stale_against_catalog` | `check_stale_against_catalog(doc)` | Быстрая проверка БЕЗ сканирования каталога: для каждого семейства модели со скрытой меткой берёт путь+epoch из самой метки и делает один `os.path.getmtime`. `(stale, checked, [имена≤20])` |
| `load_catalog_root` / `save_catalog_root` | `load_catalog_root()` / `save_catalog_root(path)` | Чтение/запись сохранённого пути к корню каталога |
| `similarity` | `similarity(a, b)` | Похожесть имён `0..1` (Дайс по биграммам нормализованных имён); точное совпадение после нормализации — `1.0`, вхождение целиком — не ниже `0.9` |
| `file_mtime` | `file_mtime(path)` | `(epoch_float, "ГГГГ-ММ-ДД ЧЧ:ММ")` либо `(None, None)` |
| `scan_catalog` | `scan_catalog(root)` | Все `.rfa` из `root` и подпапок (без резервных копий `Имя.0001.rfa`; папки с «архив» в имени — `EXCLUDED_DIR_KEYWORDS` — пропускаются целиком) — список `CatalogEntry` (`.path`, `.name`, `.rel`, `.mtime`, `.mtime_iso`) |
| `list_family_categories` | `list_family_categories(doc)` | `CategoryOption` (`.cat_id`, `.name` с числом) для категорий с загружаемыми (не in-place) семействами |
| `list_families_in_categories` / `list_families_in_category` | `list_families_in_categories(doc, cat_ids)` / `list_families_in_category(doc, cat_id)` | Загружаемые семейства из набора категорий / одной категории (`cat_id[s]` — `ElementId` или int) |
| `project_family_names` | `project_family_names(doc)` | `set` имён всех загружаемых семейств проекта — для «уже в модели?» в окне загрузки |
| `build_matches` | `build_matches(families, entries)` | `[MatchRow(family, family_name, entry|None, score, stamp, status)]`; статус по метке (порог достоверности имени `MATCH_FLOOR`); сортировка: сперва устаревшие/без метки |
| `read_stamp` / `write_stamp` | `read_stamp(family)` / `write_stamp(family, mtime_epoch, mtime_iso, catalog_file)` | Чтение/запись скрытой метки на `Family`. `write_stamp` **требует транзакции** |
| `stamp_status` | `stamp_status(stamp, entry)` | `STATUS_*` по метке и текущей дате файла каталога (`STALE_TOLERANCE_SEC` запас на расхождение часов) |
| `find_family_by_name` | `find_family_by_name(doc, name)` | `Family` по имени (запасной путь, если `LoadFamily` не вернул элемент) |
| `OverwriteFamilyLoadOptions` | `OverwriteFamilyLoadOptions(overwrite_parameter_values=True)` | `IFamilyLoadOptions`: `overwriteParameterValues` = аргумент (True = «Перезаписать существующую версию и значения параметров» как в диалоге браузера; False = только определение семейства, значения параметров у имеющихся типоразмеров сохраняются). Определение семейства/набор типоразмеров обновляются всегда; отсутствующие в файле типоразмеры Revit не удаляет. Для shared-семейств `source = FamilySource.Family` |
| `reload_family` | `reload_family(doc, src_path, target_family_name, temp_dir, options)` | Копирует `.rfa` в `temp_dir` под именем `<target_family_name>.rfa` и `doc.LoadFamily`; `("loaded", family)` — перезагружено, `("unchanged", family)` — `LoadFamily` вернул False (содержимое совпало, **не ошибка**), `("error", "текст")` |
| `rename_family` | `rename_family(doc, family, new_name)` | Переименовывает семейство модели (напр. по имени файла каталога, когда его переименовали в каталоге). **Требует транзакции.** `(True, None)` либо `(False, "причина")` — имя совпадает / занято / отклонено. `Element.Name` под IronPython пишется через `_set_element_name` (рефлексия, как `_safe_element_name` для чтения) |
| `show_status_form` | `show_status_form(rows, catalog_root, entries)` | Единое окно «Обновление/проверка семейств»: сортируемый `DataGrid` (галочка, имя, категория, статус цветом, даты, файл, похожесть) + флажки «заменять значения параметров» и «переименовывать» + «Файл…» (или двойной клик — сменить файл строки) + «Отметить требующие обновления» / «Снять все» / «Обновить отмеченные» / «Закрыть». `(jobs, do_rename, overwrite_params)` для отмеченных строк либо `None` |
| `show_load_form` | `show_load_form(entries, present_names, catalog_root)` | Окно «Загрузить семейства»: сортируемый `DataGrid` (галочка, файл, папка, «в модели», дата файла) + флажки «заменять значения параметров» и «выбрать типоразмеры»; зелёным — новые, серым — уже в модели. `(entries, overwrite_params, choose_types)` либо `None` |
| `read_family_type_names` | `read_family_type_names(app, path)` | Имена типоразмеров в `.rfa` через `app.OpenDocumentFile` → `FamilyManager.Types` → `Close(False)`. `[]` при сбое. **Вне транзакции** |
| `show_type_picker` | `show_type_picker(type_map)` | `type_map` — `[(entry, [имена])]`. `DataGrid` (галочка, семейство, типоразмер). `{entry: set(отмеченные)}` (семейства без галочек выпадают) либо `None` |
| `apply_updates` | `apply_updates(doc, jobs, do_rename, overwrite_params=True)` | Конвейер обновления: `reload_family` каждого (вне транзакции) → одна `Transaction`: `rename_family` при `do_rename` и различии имён + `write_stamp`. dict: `updated / unchanged / renamed / rename_failed / failed / stamp_failed` |
| `apply_loads` | `apply_loads(doc, jobs, present_names, overwrite_params=True)` | `jobs` — `[(entry, type_names)]`: `None` → `doc.LoadFamily` (семейство целиком), список → `load_catalog_symbols` (`doc.LoadFamilySymbol` на каждый тип с проверкой результата; если не загрузился ни один — повтор из временной копии с каталогом `.txt`, перекодированным в UTF-16 LE). Частично загруженное семейство попадает и в `loaded`/`updated`, и в `failed` со списком незагрузившихся типов. → `Transaction`: `write_stamp`. dict: `loaded` (новые) / `updated` (уже были) / `failed` / `stamp_failed` |
| `render_result_md` / `result_summary_lines` | `(output, result)` | Отчёт `apply_updates` в окно вывода / сводка для `forms.alert` |
| `render_load_result_md` / `load_summary_lines` | `(output, result)` | То же для `apply_loads` |

## skud.py
Константы и логика, специфичные для СКУД (контроль доступа, `SKUD.panel`) —
по образцу `scs.py`, но независимый модуль (своя дисциплина).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `is_controller` | `is_controller(el, workset_keyword, type_keyword)` | Контроллер — рабочий набор содержит `workset_keyword` **и** имя типа (`Symbol.Name`) содержит `type_keyword` |
| `parse_category_names` | `parse_category_names(text)` | Текст вида `"контроллер\nсчитыватель\nзамок"` → список имён категорий устройств (по одной на строку) — общие категории для схемы (BuildSkudSchematic) и подбора проводника (AssignCircuitsAndCables) |
| `category_by_type_id` | `category_by_type_id(el, category_type_ids)` | Категория реального устройства по точному совпадению `ElementId` его типа с одним из `category_type_ids` (`{имя: set(int)}` из настроек) — заменяет сопоставление по ключевым словам |
| `collect_controller_devices` | `collect_controller_devices(doc, workset_kw, type_kw, excluded_kw)` | `[(контроллер, [устройства])]` — единая точка сбора «устройств контроллера» (по всем его цепям, без самого контроллера и исключённых, дедуп по `ElementId`) для `BuildSkudSchematic`/`AssignSkudRooms` |
| `hypotenuse_length_ft` | `hypotenuse_length_ft(pt_a, pt_b)` | `|dx|+|dy|+|dz|` между двумя точками (в футах) — длина "по катетам" для устройств рядом с контроллером |
| `is_near_controller` | `is_near_controller(controller_pt, device_pt, threshold_ft)` | `True`, если прямое 3D-расстояние между контроллером и устройством меньше порога |

## skud_settings.py
Окно настроек СКУД (все кнопки `SKUD.panel`) — независимая копия структуры
`scs_settings.py` (свой JSON `%APPDATA%\pyRevit\LowLifeSKUD_settings.json`,
свои `TEXT_FIELDS`/`TYPE_FIELDS`, свои `get_settings_interactive`/
`get_settings_silent`/`require`). Реэкспортирует
`list_generic_model_symbols`/`_safe_element_name`/`TypeOption` из
`scs_settings.py` — эти функции не специфичны для СКС по факту реализации.
Поддерживает многострочные текстовые поля (`schematic_device_categories_text`)
— `AcceptsReturn`/`TextWrapping` на `TextBox`, в отличие от однострочных
полей `scs_settings.py`.

Категории из `schematic_device_categories_text` — общая таблица для
структурной схемы (BuildSkudSchematic) и подбора типа проводника
(AssignCircuitsAndCables): один список категорий, одно сопоставление
«категория → реальные типы устройств». Для каждой категории окно хранит
(отдельно от `TEXT_FIELDS`, прямыми ключами в JSON):
`schematic_category_type_ids` (схемное семейство для вставки — из
категории Detail Items, `list_symbols_by_categories`; нужно и для чтения
состава типовых групп, и для резервной раскладки),
`schematic_category_device_type_ids` (список реальных типов устройств
модели, отнесённых к категории — мультивыбор из `OST_SecurityDevices` +
`OST_ElectricalEquipment`; «ключ идентичности») и
`schematic_category_wire_type_ids` (тип проводника). Per-category
координаты раскладки убраны — основной путь работает через типовые
группы, резервная раскладка (no-match) ставит устройства простым
столбиком с шагом `schematic_layout_step_mm`.

Параметр цепи «Проводник» (штатный, `circuit_builtins.set_circuit_wire_type`) хранится как
`StorageType.ElementId`, но ссылается НЕ на
`Autodesk.Revit.DB.Electrical.WireType`, а на строку ключевой
спецификации — справочник кабельной продукции проекта (в наблюдаемом
проекте: отдельный вид спецификации со строками-«изделиями», у каждой
свои параметры вроде «Марка»/«Наименование»). Ключевое имя
строки читается через `BuiltInParameter.REF_TABLE_ELEM_NAME` — общий для
ВСЕХ ключевых спецификаций документа, поэтому `list_wire_catalog_items`
(в `scs_settings.py`, реализация — `wire_catalog.py`) ищет не перебором
всех элементов, а от самих ключевых спецификаций категории «Электрические
цепи» (строки — элементы, принадлежащие виду спецификации).
`wire_catalog_marker_param` (например «Марка») теперь необязателен —
лишь сужает выбор, если таких спецификаций несколько. Запись — `params.set_element_id_param`
(`p.Set(ElementId)`), не `set_param_any`/`SetValueString` — тот путь
для ElementId-параметров молча не срабатывал.

Форму показывает только кнопка «Параметры СКУД» (`SetupParameters` в
`SKUD.panel`) — остальные кнопки читают уже сохранённое через
`get_settings_silent()`, тот же принцип, что в СКС.

Раздел «Типовые группы точек прохода» окна: мультивыбор групп деталей
(по одной на типовой состав точки прохода) — источник
`scs_settings.list_detail_group_types` (только `OST_IOSDetailGroups`),
обёртка `GroupTypeOption`; прямой ключ JSON `passage_point_group_ids`
(список), с `load_*`/`save_*`. У контроллера типового узла-группы нет —
его схемное семейство берётся из таблицы категорий по строке «контроллер»
(`schematic_category_type_ids`).
Текстовое поле `passage_point_param` («Номер точки прохода») —
необязательное: пусто у устройства → одна точка прохода на контроллер.
Поля `schematic_view_name` (имя чертёжного вида схемы, дефолт
«Структурная схема СКУД»), `layout_param_name` (служебный текстовый
параметр вида для JSON-состояния схемы — привязать к категории «Виды») и
`device_uid_param_name` (служебный текстовый параметр схемных
Detail-семейств для `UniqueId` исходного устройства) — по образцу
`schematic_view_name` / `layout_param_name` / `device_uid_param_name` в
`sot_settings.py`.

## skud_parameters.py
Таблица `PARAM_SPECS` для параметров СКУД + проверка/привязка из ФОП.
Логика привязки (`ensure_binding`, `find_existing_binding`,
`find_shared_definition`, `get_category`, `binding_has_category`) не
специфична для СКС — импортируется напрямую из `scs_parameters.py`, здесь
только своя таблица `PARAM_SPECS` (категории — контроллеры
`OST_ElectricalEquipment`, устройства СКУД, `OST_ElectricalCircuit`,
`OST_GenericModel` для узлов трассы/схемы).

## skud_schematic.py
Логика кнопки **BuildSkudSchematic** («Структурная схема»): контроллер —
одиночное схемное семейство (категория «контроллер»), а на каждую его
точку прохода подбирается группа деталей, чей состав устройств (по
категориям) совпадает с составом точки прохода; при отсутствии совпадения —
резервная раскладка отдельными схемными семействами (`device_layout_point`).
Модуль импортирует `lowlife.params` лениво и с запасным вариантом
(`_param_value` читает из `el.params` у fake-элемента), поэтому чистые
функции импортируются и тестируются вне Revit (`tests/test_skud_schematic.py`).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `category_of_from_type_map` | `category_of_from_type_map(type_id_to_category)` | Возвращает `category_of(el) -> имя|None` по плоской карте `{int(id типа): категория}` |
| `invert_category_device_type_ids` | `invert_category_device_type_ids(category_to_ids)` | `{категория: set(int)}` → `{int: категория}` (для `category_of` реальных устройств) |
| `invert_category_type_id_strings` | `invert_category_type_id_strings(category_to_id_str)` | `{категория: "id"}` → `{int: категория}` (для `category_of` схемных элементов) |
| `passage_points_of` | `passage_points_of(devices, passage_point_param, address_param)` | `OrderedDict{ключ: [устройства]}` — разбивка устройств контроллера по значению параметра «Номер точки прохода» (пусто → `"1"`); внутри — сортировка по адресу, ключи по первому появлению |
| `signature_of` | `signature_of(devices, category_of)` | `(signature, uncategorized_count)` — сигнатура = кортеж отсортированных пар `(категория, количество)` |
| `group_by_category_ordered` | `group_by_category_ordered(devices, category_of)` | `[(категория, [устройства])]` в порядке первого появления категории; без категории — отбрасываются |
| `passage_point_changed` | `passage_point_changed(prev_pp, desired_uids, matched_group)` | `True`, если точку прохода надо перерисовать: не было раньше / сменился набор устройств (по `UniqueId`) / изменилась подобранная группа. Чистая, тестируется |
| `classify_members` | `classify_members(doc, member_ids, category_of)` | `(by_category, signature)` для членов группы / разгруппированных элементов; члены без категории (рамка, линии) отбрасываются |
| `group_signature` | `group_signature(doc, group_type, category_of)` | `(signature, by_category)` по первому размещённому экземпляру типа группы, либо `(None, None)` если экземпляров нет |
| `match_group_name` | `match_group_name(signature, group_signatures)` | Имя группы с точно такой же сигнатурой, либо `None` |
| `signature_text` | `signature_text(signature)` | `"считыватель x2 + замок + геркон"` — человекочитаемо |
| `majority_value` | `majority_value(values)` | Самое частое непустое значение; при равенстве — первое по порядку; `""` если все пустые. Реэкспортируется `skud_room_info` |
| `layout_points_by_level` | `layout_points_by_level(base_point, level_elevations, gap_ft)` | Точки вставки контроллеров по этажам: этаж — сплошной ряд по X с шагом `gap_ft`, следующий этаж — сдвиг вверх по Y |
| `passage_point_layout_point` | `passage_point_layout_point(insert_pt, index, gap_ft)` | Точка origin группы точки прохода — под контроллером, каждая следующая ниже |
| `device_layout_point` | `device_layout_point(pp_pt, index, step_ft)` | Резервная раскладка (no-match): устройства столбиком вниз от точки вставки точки прохода, шаг `step_ft` на каждое следующее |

Группы точек прохода выбираются в окне «Параметры СКУД» → «Типовые группы
точек прохода» (только группы деталей, `scs_settings.list_detail_group_types`);
ключ JSON `passage_point_group_ids`. Схемное семейство контроллера — из
таблицы категорий (строка «контроллер»).

Раскладка идёт от начала координат вида. Синхронизация — в
`skud_schematic_sync.py`, состояние — в `skud_schematic_manifest.py`.

## skud_schematic_sync.py
Инкрементальная синхронизация структурной схемы СКУД — аналог
`sot_schematic.sync_levels`/`sync_rooms_in_level`. Работает с Revit API
напрямую, вне Revit не импортируется, юнит-тестами не покрыт.

`sync_schematic(doc, view, desired_controllers, previous_state, cfg)` →
`(new_state, report)` (внутри уже открытой транзакции). Единица
неизменности — **точка прохода**: тот же набор устройств (по `UniqueId`)
и та же подобранная группа → геометрию не трогает, обновляет только
адрес/марку; иначе — удаляет и рисует заново; пропавшие удаляет, новые
размещает; пропавший контроллер убирает целиком. Линии контроллер→точка
прохода пересоздаются каждый запуск, якорь — `_anchor_of` (среднее
`Location.Point` фактических элементов). `desired_controllers` строит
кнопка (`uid`/`address`/`elevation`/`passage_points[…].{key, signature,
matched_group, devices[…]}`); `cfg` — dict с параметрами/типами групп/
callables. `report` — счётчики `pp_unchanged/pp_redrawn/pp_created/
pp_removed/controllers_created/controllers_removed/stale_refs` + список
`no_match`.

## skud_schematic_manifest.py
JSON-состояние (v2) структурной схемы СКУД в текстовом параметре
чертёжного вида (`layout_param_name` из настроек), а не в файле — тот
же приём, что `sot_layout_state.py` для СОТ/СПС. Вид ищется по имени
(`schematic_view_name`). Ключи по `UniqueId` контроллеров/устройств,
внутри дублируются `IntegerValue` id для быстрого резолва.

| Функция | Что делает |
|---|---|
| `find_schematic_view(doc, view_name, manifest_param_name)` | `(view, manifest, name_conflict)` — вид-ViewDrafting с этим именем + его состояние (или пустое); `name_conflict=True` если вид есть, но не чертёжный; `(None, None, False)` — вида нет |
| `load_manifest(view, param_name)` | `dict` состояния v2 из параметра вида, либо `empty_manifest()` (в т.ч. если там v1 — несовместимо) |
| `raw_manifest(view, param_name)` | сырой `dict` без проверки версии — для миграции (достать `placed_element_ids` из старого v1) |
| `save_manifest(view, param_name, data)` | `(ok, reason)` — пишет JSON в параметр вида (внутри транзакции); `reason` объясняет, почему не удалось |
| `empty_manifest()` | `{"schema_version": 2, "line_ids": [], "controllers": {}}` |

## skud_room_info.py
Имя помещения для устройств СКУД (**AssignSkudRooms**) — надстройка над
`room_info.py`: по каждой точке прохода берётся одно (самое частое,
`majority_value`) значение помещения и пишется всем её устройствам. Имена
параметров — из `room_info_settings` (общие с СПС/СОТ, не дублируются).
`device_room_value(doc, el, room_number_param)` — значение для одного
элемента; `assign_rooms_by_passage_point(doc, passage_points, target_param,
room_number_param)` — запись по точкам прохода, возвращает строки отчёта.

## skud_door_layout.py / skud_door_placement.py / skud_door_placement_settings.py / skud_door_rooms_form.py
Кнопка **PlaceDoorAccessPoints** («Точки доступа на двери», `SKUD.panel`) —
расстановка элементов точки доступа на все двери выбранных помещений.
- `skud_door_layout.py` — чистая часть (тесты: `tests/test_skud_door_layout.py`):
  `ROLES`/`SIDES`/`ANCHORS` мнемосхемы, `slot_local_position(s)` (место -> мм
  относительно двери; у замка/геркона `slot_count` до 2, второй — зеркально
  относительно оси), `viewer_right`/`world_point` (-> координаты модели),
  `composition_items` (состав типа точки доступа по местам + записи, чьё
  семейство с места убрано), `find_access_type`, фильтр дверей
  `parse_keywords`/`door_passes_filter` (по имени помещения за дверью).
- `skud_door_placement_settings.py` — JSON `%APPDATA%\pyRevit\LowLifeSkudDoorPlacement_settings.json`
  (`slots` по ключу `side_role`, семейства — по ИМЕНИ; `access_types` — типы
  точек доступа `{name, composition: {slot_key: {family, type}}}`;
  `room_types` — последний выбранный тип по помещению) и окно мнемосхемы
  с типами точек доступа (Shift+клик).
- `skud_door_rooms_form.py` — таблица «помещение -> тип точки доступа» (поиск, «всем показанным»).
- `skud_door_placement.py` — помещения активного вида (текущая модель + связи на
  уровне плана) и их двери (`GetRoomAtPoint` по обе стороны от двери; сторона в
  помещение — «внутри»), `SymbolIndex` (типоразмер по именам семейства/типа),
  `place_access_point` — создание экземпляров по `FamilyPlacementType` (на стену /
  на грань стены, в т.ч. связи / по уровню + поворот), защита от дублей `ExistingIndex`;
  `DoorEntry.other_room` — помещение за дверью, `door_included` (фильтр + ручная
  правка), `draw_door_markers`/`remove_door_markers` — подсветка «Показать на плане».

## ss1_easy_core.py / ss1_easy.py / ss1_easy_settings.py
Кнопка «СС1-8Mile» (`SS1.panel/SS1Easy`, тема «СС1») — расстановка
оборудования сетей связи:
- **Кроссы** — в каждой шахте СС (экземпляры «Обобщённой модели» заданного
  семейства, у типа (или экземпляра) которых отмечена выбранная галочка —
  параметр Да/Нет «СС»; у шахт других систем отмечены «СБ», «СПЗ»…) на
  каждом отмеченном уровне, через который шахта проходит по высоте габарита (`shaft_spans_level`, уровни по `ProjectElevation`), —
  два кросса на заданных высотах в центре шахты, повёрнутые по шахте
  + 90° (`CROSS_ROTATION`: лицом от шахты и ещё на 90° по часовой, чтобы
  УГО стояло прямо), в параметр «Помещение» — «Ниша СС». Две шахты СС в одной точке
  на одном уровне кроссы не дублируют (`dedupe_key`).
- **Кабельные подводы** — у дверей связи АР между целевым помещением
  («Прихожая») и соседним («Коридор»/«Вестибюль»), по последней стадии
  связи (`door_target_side`). У двухуровневой квартиры (одно имя лота на
  разных уровнях) — только нижняя прихожая (`lowest_room_per_lot`);
  прихожие без имени лота не группируются: подвод ставится в каждую, в
  отчёт — «ВНИМАНИЕ». Уровень модели — по отметке уровня двери с учётом
  сдвига связи по Z (`match_level`, допуск из настроек); в «Помещение» —
  имя лота. Подвод ставится на грань стены со стороны квартиры (плюс отступ
  из настроек) и поворачивается лицом в прихожую (`apartment_side`: точки
  в 300 мм от граней по обе стороны двери на высоте 1 м проверяются
  `GetRoomAtPoint`, где прихожая — туда и ставим; не определилось — по оси
  стены без поворота, в отчёт). Грань — из геометрии стены
  (`HostObjectUtils.GetSideFaces` + `ss1_easy_core.face_distance`), а не
  половина толщины: точка двери лежит на линии привязки стены, а та бывает
  и по грани — тогда половина толщины уводила подвод в стену или в
  коридор. Итоговая точка ещё раз проверяется (`GetRoomAtPoint` в 50 мм
  дальше от неё должна быть прихожей, иначе подвод уходит на 300 мм от
  грани).
- **Цепи** — по электрической цепи на каждый подвод от кросса №1 шахты СС
  того же уровня (`build_circuits`): той же секции, ближайшей из них
  (`ss1_easy_core.pick_shaft`; параметры секции помещения в связи и шахты —
  в настройках, если не заданы оба — ближайшая шахта уровня). Тип цепи —
  из главного окна настроек (выпадающий список значений
  `ElectricalSystemType` с русскими пояснениями, ключ `circuit_system_type`,
  по умолчанию Data — «данные»); цепь создаёт
  `electrical_circuits.create_circuit`.
- **LOI** — поставленным кроссам и подводам копируются параметры «Форм»
  (корпус, секция, этаж…) по настройкам кнопки «Заполнение LOI»
  (`fill_loi` → `loi_settings`/`loi_fill.find_forms`/`classify_elements`/
  `apply_values`); элемент в нескольких формах — первая, ни в одной — в
  отчёт.
- **Маркировка (адрес устройства)** подводов по маске (`fill_addresses`):
  маска и параметр для каждой её буквы задаются в настройках — строка
  «A=Этаж; B=Секция; C=Номер квартиры» (`ss1_easy_core.parse_letter_params`,
  проверяется при «Сохранить»; букв сколько угодно, буква — один символ,
  русские двойники латинских = та же буква). `format_address` заменяет
  буквы маски значениями, остальные символы оставляет. Значения — у самого
  подвода (после LOI), иначе у прихожей в связи. Старые поля A/B/C
  (этаж/секция/квартира) переносятся в строку сами (`_migrate`).
- **Повторный запуск** — перед расстановкой все экземпляры выбранных
  типоразмеров кросса и подвода на отмеченных уровнях удаляются
  (`delete_old`), всё в одной транзакции (Ctrl+Z откатывает целиком).
- **Высота** — `NewFamilyInstance(точка, тип, уровень)` с Z точки = смещению
  от уровня (как в исходном скрипте пользователя, проверено на его
  семействах).

Настройки — `%APPDATA%\pyRevit\LowLifeSS1Easy_settings.json`. Shift+клик —
окно с выпадающими списками по загруженным семействам (`list_families`):
шахта СС — семейство «Обобщённой модели» → галочка (`list_yes_no_params` —
параметры Да/Нет типов и экземпляров семейства; «СС», если такая есть,
выбирается сама), кросс и подвод — семейство → тип, тип электрической цепи
(выпадающий список); у каждого списка семейств слева поле
поиска по части имени (`ss1_easy_core.filter_names`: все слова запроса, без
учёта регистра; единственное найденное выбирается само); из него —
типовое окно `settings_core.TextSettings` с остальными полями (помещения,
параметры, высоты, отступ подвода, допуск, адрес). Имена семейств/параметров по умолчанию пустые.
`ss1_easy_core.py` — чистая логика, покрыта `tests/test_ss1_easy_core.py`.

## soue_floor_core.py / soue_floor.py / soue_floor_settings.py / soue_floor_rooms.py
Кнопка «СОУЭ - расстановка типовой этаж» (`SOUE.panel/PlaceTypicalFloor`,
тема FAS) — расстановка оповещателей по всем помещениям связей АР (и модели)
на отмеченных уровнях (по умолчанию отмечены все); сделана по образцу
«СС1-8Mile» (берёт из `ss1_easy` создание экземпляра на уровне со смещением,
поворот лицом по нормали, удаление старого, чтение помещений):
- **Роли** (`soue_floor_core.classify_rooms`): квартира — в каждом лоте одно
  помещение из списка «Прихожая, …» (по приоритету, из равных — с
  минимальной отметкой, т.е. у двухуровневой — нижнее; без имени лота —
  само по себе, «ВНИМАНИЕ» в отчёт); остальные помещения лота квартиры не
  оснащаются. Все прочие помещения, кроме исключённых в таблице
  помещений, — `ROLE_ROOM`.
- **Таблица помещений объекта** (`soue_floor_rooms.py`, хранится в
  настройках под `room_table`): уникальные имена помещений всех связей →
  категория справочника, шум N (вручную или по категории), «исключить».
  Окно с поиском и фильтром «без уровня шума», выгрузка в Excel и загрузка
  обратно (`lowlife.xlsx_io`; `core.table_to_sheet`/`table_from_sheet`,
  столбцы по заголовку). Новые имена заполняются подсказкой по части имени
  (`core.guess_category`, `CATEGORY_KEYWORDS`; `guess_exclude` — шахты,
  ниши, лоджии…). При запуске новые имена и имена без шума показываются
  для подтверждения/ручного ввода (`soue_floor.missing_noise_rows` →
  `ask_missing_noise`); оставшиеся без шума пропускаются.
- **Справочник и постоянные расчёта зашиты в код** (`soue_floor_core`,
  «Расчёт СОУЭ.xlsx»): `NOISE_CATEGORIES` (шум по категориям), превышение
  15 дБ, ослабление на границе ШДН 6 дБ, ΔLпр 0, расчётная точка 1,5 м.
  `core.room_reach`: P0 = SPL + 10·lg P, Nтр = N + 15,
  rmax = 10^((P0 − 6 − ΔLпр − Nтр)/20), в плане R = √(rmax² − (h − 1,5)²).
- **Автоподбор оповещателя** (`soue_floor.collect_speakers`): кандидаты —
  все загруженные типы проекта, у которых есть параметр SPL (у типа, иначе
  у стоящего экземпляра); отводы — все числа параметра мощности
  («1,5 / 3 / 6», `core.parse_numbers`), исполнение — параметр исполнения,
  иначе имя семейства/типа (`core.speaker_kind`: настенный/потолочный;
  подвесной пока не используется). Для помещения перебираются все
  (тип, отвод) нужного исполнения (`_options`, заведомо худшие — меньше
  дальность при не меньшей мощности — отброшены `core.reduce_options`);
  лучший — `core.option_score`: меньше неозвученных точек, меньше штук,
  меньше суммарная мощность. Выбранный отвод пишется в параметр мощности
  экземпляра, если он записываемый. Тип для квартир выбирается вручную.
- **Установка** (`CeilingProbe`): из точки помещения луч вверх
  (`ReferenceIntersector` по временному 3D-виду, `FindReferencesInRevitLinks`;
  вид удаляется в той же транзакции). Первым «Потолок» — подвесной потолок:
  потолочный тип в его плоскость; иначе (перекрытие, ничего) — настенный
  на высоте из настроек — на стены и на грани колонн (`OST_Columns`,
  `OST_StructuralColumns` связи, `RoomSource.columns`; колонны,
  ограничивающие помещение, уже в его границе — берутся только те, чей
  центр внутри помещения, `core.column_faces`). Квартиры — установка и
  высота из настроек (на потолок — высота по лучу).
- **Расчёт количества и мест** (`plan_best`): расчётные точки — узлы
  сетки внутри помещения (`room_grid`, шаг 0,5 м, не больше 1500 точек —
  `core.sample_step`); кандидаты — узлы сетки (потолок) или точки вдоль
  стен и граней колонн вне зон дверей/окон с нормалью наружу от стены
  (`core.wall_candidates`, шаг — шаг сетки); пары «кандидат — точка»
  считаются один раз на наибольшую дальность (`core.coverage_pairs`),
  для каждого варианта — `core.sets_within`;
  точку озвучивает оповещатель не дальше R, в прямой видимости
  (`SampleGrid.visible` — не через угол; у прямоугольного помещения не
  проверяется) и, у настенного, перед стеной (`core.coverage`). Набор —
  `core.greedy_cover` (сначала самая «трудная» точка; лишние в конце
  убираются); у потолочных пробуется регулярная сетка `core.lattice`
  (шаг R·√2 / ряд) — берётся, если озвучивает всё и выходит не больше.
- **Уровень** — по отметке уровня помещения с учётом сдвига связи по Z
  (`match_level`, допуск из настроек). Высота — смещение от уровня.
- **Повторный запуск** — если на отмеченных уровнях уже стоят экземпляры
  типов кнопки (`speaker_symbols`: тип квартир + все типы автоподбора;
  `existing_points`), кнопка спрашивает: удалить их и расставить заново
  (`ss1_easy.delete_old`, `run(replace=True)`) или не удалять и пропустить
  помещения, где оповещатель уже стоит (`_room_has_speaker`: точка
  экземпляра внутри помещения связи, `replace=False`). Всё в одной
  транзакции.
- **Отчёт** — таблица по помещениям (уровень, категория, N, установка, h,
  R, количество, неозвученные точки) и диагностика.

Настройки — `%APPDATA%\pyRevit\LowLifeSOUEFloor_settings.json`. Shift+клик —
окно по образцу «СС1-8Mile»: оповещатель квартир — семейство (с поиском) →
тип, установка и высота; высота настенных в остальных помещениях; кнопки
«Помещения объекта: шум и исключения…», «Оповещатели проекта…» (что
найдено для автоподбора) и «Параметры и отступы…» (`TextSettings`:
помещения квартир, параметр имени лота, имена параметров SPL / отводов
мощности / исполнения, мощность без параметра, отступы, допуск, параметр
«Помещение»).
`soue_floor_core.py` покрыт `tests/test_soue_floor_core.py`.

## slab_marks_core.py / slab_marks.py / slab_marks_settings.py

Кнопка «Извещатели на перекрытие» (`SPS.panel/DetectorsToSlab`, инструкция —
`docs/detectors-to-slab.md`). Вызывать внутри одной транзакции.

- **`SlabProbe`** — что над и под точкой, по геометрии, без 3D-вида: один раз на
  запуск габариты всех перекрытий/крыш/потолков модели и связей — в
  `slab_marks_core.BoxGrid`; для точки элементы над ней (±`PROBE_UP_MM`/`PROBE_DOWN_MM`)
  берутся из сетки, их горизонтальные грани (`core.FlatFace`, читаются один раз на
  элемент) проверяются `core.vertical_hits`; элементы с наклонными гранями —
  `Solid.IntersectWithCurve`. Снесённые элементы не учитываются. Раньше — `ReferenceIntersector`
  по 3D-виду: создание вида, скрытие категорий и регенерация на большой модели
  со связями занимали ~30 с на запуск. `probe(x, y, origin_z, level_z)` →
  `slab_marks_core.Probe`: высота низа перекрытия от пола (пол — ближайшее
  перекрытие под точкой, нет — уровень), высота подвесного потолка (если он ниже
  перекрытия), отметки. Перекрытие — категории «Перекрытия»/«Крыши», потолок — «Потолки».
- **`collect_detectors` / `move_detectors`** — извещатели категории «Пожарная
  сигнализация» по словам в имени семейства/типа (`slab_marks_core.is_detector`);
  сдвиг по Z параметром смещения от уровня/рабочей плоскости, иначе
  `ElementTransformUtils.MoveElement`; после `Regenerate` проверяется, что элемент
  реально сдвинулся (размещённые на грани — в отчёт).
- **`annotate_view`** — на плане с уровнем: помещения связей и модели этого уровня
  (`soue_floor.room_sources`), несколько точек на помещение, `TextNote` типа
  `TEXT_TYPE_NAME` с высотой перекрытия, «Δ» от типовой (самой частой) высоты на
  виде и «ПП» с высотой потолка; при потолке — `FilledRegion` по контуру помещения
  с меткой `REGION_TAG` в «Комментариях». Повторный запуск удаляет подписи этого
  типа, помеченные области и линии стиля `STEP_LINE_STYLE` на виде (`clear_view`).
- **`draw_steps`** — перепады плиты: края нижних граней перекрытий/крыш модели и
  связей между уровнем вида и следующим (`slab_bottom_edges`) →
  `slab_marks_core.step_segments` (параллельные края с разной отметкой не дальше
  `step_search_mm`, линия — посередине) → проверка по геометрии видимых граней по обе стороны (`slab_marks_core.RegionIndex.z_at` + `step_confirmed`, без лучей) →
  линия детализации стиля `STEP_LINE_STYLE` (красная, толщина `step_line_weight`).

`slab_marks_core.py` покрыт `tests/test_slab_marks_core.py`.

## parking_marks_core.py / parking_marks.py / parking_marks_settings.py

Кнопка «Отметки парковки» (`Tools.panel/ParkingMarks`, инструкция —
`docs/tools-panel.md#отметки-парковки`). Вызывать внутри одной транзакции.

- **`core.GROUPS`** — группы по порядку проверки (зона светильников, проезд,
  машиноместо) и `core.OTHER`: ключ (префикс ключей настроек `<ключ>_words`,
  `<ключ>_text_format`, `<ключ>_fill`), слова, шаблон подписи, штриховка, цвет.
  `core.classify` — первая группа, чьё слово есть в тексте.
- **`collect(doc, view, settings)`** → `Collected`: элементы категории «Парковка»
  всех загруженных связей, и скрытых на виде тоже (`ParkingItem`: верх/низ в футах
  модели по горизонтальным граням — `HFace`, иначе по габариту; группа — по
  `match_text`: «Комментарии», рабочий набор, семейство и тип). Элемент делится
  на зоны (`make_items`): тела геометрии (`element_bodies`, составные — через
  `SolidUtils.SplitVolumes`), пересекающиеся в плане, — одна зона
  (`core.group_boxes`), штриховка — по самой большой грани каждого тела, кроме
  лежащих в плане внутри другого (`core.outer_boxes`). Берёт элементы
  между уровнем плана и следующим этажом (`view_z_range` → `core.floor_range`:
  уровни ближе `MIN_FLOOR_MM` — части того же этажа, верх не ниже верха
  секущего диапазона вида, допуск `LEVEL_TOLERANCE_MM`) и в подрезке,
  остальные — в `Collected.skipped` с отметками от уровня и причиной.
- **`annotate_view(doc, view, items, settings, note_type)`** → `ViewResult`:
  `TextNote` типа `TEXT_TYPE_NAME` с отметками от уровня плана (`core.label`,
  поля `{top}`/`{bottom}`), подписи ближе `MERGE_MM` на листе склеиваются
  (`core.cluster`); у групп со штриховкой — `FilledRegion` по самой большой
  горизонтальной грани (иначе прямоугольник габарита), тип «LowLife — <группа>»
  (`fill_type`), метка `REGION_TAG` в «Комментариях». Повторный запуск удаляет
  подписи этого типа, помеченные области и высотные отметки типа
  `SPOT_TYPE_NAME` первой версии кнопки (`clear_view`).
- Общие с «Извещателями на перекрытие»: `slab_marks.is_plan`, `text_type`,
  `region_type`, `hatch_pattern`.

`parking_marks_core.py` (группы, подписи по шаблону, диапазон, склейка подписей)
покрыт `tests/test_parking_marks_core.py`.

## link_datums_core.py / link_datums.py / link_datums_settings.py

Кнопка «Оси и уровни КФП» (`Tools.panel/CompareLinkDatums`, инструкция —
`docs/tools-panel.md#оси-и-уровни-кфп`). Сравнение — только чтение;
после отчёта доступно копирование недостающих элементов.

- **`link_datums.compare(doc, link, tolerance_mm)`** → (строки уровней, строки
  осей): собирает уровни (`ProjectElevation`, отметка от базовой точки проекта
  модели, мм) и оси (`Grid.Curve` в плане, мм) модели и связи — у связи через
  `GetTotalTransform()` — и сравнивает в `link_datums_core`.
  `loaded_links`/`matching_links(links, keyword)` — выбор связи по слову в
  имени экземпляра или файла.
- **`link_datums_core.compare_levels`/`compare_grids(model, link, tolerance)`**
  → `[Row]` (`model`/`link` — словари или None, `status`, `delta` мм, `angle`
  °, `note`). Пары: то же имя (среди повторяющихся — ближайшие) → имя без
  регистра/пробелов (`loose_name`) → положение в пределах допуска (статус
  `RENAMED`); остальные — `MISSING_IN_MODEL`/`MISSING_IN_LINK`. Расхождение
  прямых осей — наибольшее расстояние от концов одной до прямой другой
  (`grid_deviation`), дуг — центр + радиус. `problems_first`,
  `count_by_status`/`summary_text`, `format_mm`/`format_angle` — для отчёта.
- **`link_datums_settings`** — `TextSettings`: `link_name_filter` (по умолчанию
  «КФП»), `tolerance_mm` (1 мм).

`link_datums_core.py` покрыт `tests/test_link_datums_core.py`.

`link_datums_copy.missing_rows(levels, grids)` отбирает только `MISSING_IN_MODEL`.
`configure_copies(doc, link, choices, original_ids, tolerance)` повторно сравнивает
модель со связью и назначает тип, рабочий набор и закрепление только новым
копиям выбранных элементов с подтверждённым штатным мониторингом нужной связи.
Ошибка откатывает настройки элемента, сохраняя его штатную копию и мониторинг;
результат — `(configured_ids, errors)`. Обычное API-копирование не используется.
`link_datums_native.start(uiapp, link, choices, tolerance, report)` запускает
`PostableCommand.CopyMonitorSelectLink`, ждёт завершения штатного режима и
вызывает обработку копий/обновление отчёта. Постоянный движок кнопки сохраняет
обработчики; они снимаются после завершения или закрытия документа.
После выбора связи `link_datums_native_ui.MultipleSelection` автоматически включает
штатные «Копировать» и «Несколько». Элементы выбираются рамкой на виде;
автоматическая передача строк списка в штатный инструмент не реализована.
Адаптер использует идентификатор команды и Win32-контрола, проверяет состояние
флажка и останавливается после подготовки, завершения сеанса, смены/закрытия
документа или через пять минут. При неподдерживаемом интерфейсе остаётся ручной
выбор. Подготовка проверена в Revit 2024. Общего помощника для Win32-флажков
в библиотеке нет; WPF/pyRevit-обходы ленты здесь неприменимы.
Тесты ограничений сеанса: `tests/test_link_datums_native_ui.py`.
`link_datums_copy_dialog.show` — выбор элементов, типов и рабочих наборов в одном
окне. Переиспользованы `link_datums.compare`, `cable_tray.find_worksets`,
`fire_boxes.assign_workset`, `link_views.safe_name`, `text_search.matches`, `i18n.tr`.
Новые функции отвечают за ранее отсутствовавшие окно выбора, сеанс штатного
инструмента и обработку его результата. Тесты с подставным API:
`tests/test_link_datums_copy.py`. В Revit 2024 проверены запуск сеанса, ручное
штатное копирование оси и автоматическая обработка после завершения:
мониторинг и закрепление подтверждены API. В Revit 2024.1 также проверены
3D-копирование уровня, копирование оси на отдельном плане и переход между видами;
отмена следующего сеанса снимает обработчики. Окно выбора в Revit пока не проверено.

`link_datums_views.prepare(doc, link, choices)` создаёт отдельные контрольные
виды: уровни — `View3D`, оси — `ViewPlan`, возвращает `[(view, choices)]`.
Фильтр по `DATUM_TEXT` скрывает имена вне выбора и применяется к связи через
`ByHostView`; сохранённый выбор скрывает существующие элементы модели и другие
экземпляры связей. Новые виды без шаблона, без подрезки, дисциплина Coordination.
Создание атомарно; используются новые уникальные имена, чужие виды не меняются.
Это снимок выбора, не постоянная динамическая проверка наличия копий.
`activate(uidoc, view, link, choices)` открывает вид; план приближается по
трансформированным кривым выбранных осей. Общий `ZoomToFit` захватывает габарит
всей связи даже при скрытых элементах, поэтому для плана он не подходит.
Переиспользованы `loi_check._three_d_type`, `_hide_other_categories`
(новый необязательный `include_annotations`, прежний LOI-режим сохранён),
`_hide_by_filter`, `level_views.document_levels` / `_plan_types`,
`family_section.unique_name`, `opening_tasks_names.safe_name`,
`link_views.safe_name`, `room_finder.zoom_to_bbox`.
Новые функции нужны для отсутствовавших фильтров по выбранным именам связи
и подготовки разных типов видов. Существующий `NativeSession` расширен параметром
`pending`: один комплект обработчиков обслуживает последовательность видов.
Переход — `RequestViewChange`, запуск следующей команды — после фактической
активации на Idling. Повторная подписка на Idling внутри Idling запрещена Revit.
Тесты фильтра и очереди: `tests/test_link_datums_views.py`,
`tests/test_link_datums_native.py`.

## detector_access_core.py / detector_access.py / detector_access_settings.py

Кнопка «Доступ к извещателям» (`SPS.panel/DetectorAccess`, инструкция —
`docs/detector-access.md`). Вызывать внутри одной транзакции (лучи —
`slab_marks.SlabProbe` — по геометрии, без 3D-вида).

- **`assess(doc, detectors, settings, probe)`** → `([Check], [(извещатель, причина)],
  [не найденные категории])`. Извещатели группируются по уровню; на каждый уровень
  препятствия собираются один раз (`collect_obstacles`: модель и связи,
  `ElementMulticategoryFilter` категорий `OBSTACLE_CATEGORIES` + имена из
  `extra_obstacle_categories`, `BoundingBoxIntersectsFilter` по коробке вокруг
  извещателей уровня). Прямые участки сетей (`MEPCurve` с линией) — прямоугольник
  вокруг оси шириной сечения + изоляция, остальное — выпуклая оболочка габарита.
  Лучи (`SlabProbe.probe`) дают пол (`Probe.floor_found`), перекрытие и подвесной
  потолок; помещение — `RoomLocator` (помещения связей и модели, `IsPointInRoom`).
- **`Check`** — `status` (`detector_access_core.OK/BLOCKED/NO_FLOOR/ABOVE_CEILING/
  TOO_HIGH/NOT_MOUNTED/NO_SLAB/NEAR_WALL`), `wall_mm`, `reason`, `zone_blockers`/`detector_blockers`
  (`core.Obstacle`), `height_mm`, `room`, `spot` — новое место (футы) для
  `BLOCKED`/`NO_FLOOR`: `core.find_spot` кольцами вокруг, `accept` проверяет то же
  помещение, пол и ту же поверхность установки (`core.same_surface`); новое место
  не ближе `min_wall_distance_mm` к границе помещения (`allowed`).
- **Расстояние до стены** — `_RoomEntry.wall_distance`: до отрезков
  `GetBoundarySegments` помещения (`core.segments_distance`); ближе
  `min_wall_distance_mm` — `NEAR_WALL` (у перекрытого — вторая причина в `reason`).
- **`draw(doc, view, checks, settings, note_type, line_styles)`** — на плане с уровнем:
  круги зоны доступа (стили `ZONE_STYLE`/`BLOCKED_STYLE`), подпись причины, у
  нового места — круг, стрелка (`MOVE_STYLE`) и подпись; стили — через
  `slab_marks.line_style`, тип текста `TEXT_TYPE_NAME` — `slab_marks.text_type`.
  Повторный запуск удаляет на виде подписи этого типа и линии этих стилей (`clear_view`).

`detector_access_core.py` (многоугольники в плане, `ObstacleIndex`, `blockers`,
`classify`, `ring_offsets`/`find_spot`, тексты) покрыт `tests/test_detector_access_core.py`.

## fire_alarm.py
Константы и разбор адресов для **СПС и СОУЭ** (`SPS.panel`/`SOUE.panel`).
Отличие от СКС/СКУД: отдельных маркеров узлов нет — узлом шлейфа служит
само устройство, длинных участков нет, а изоляторы начинают ветвь.

Адресация: у панели «Обозначение» = `ARK` и «Адрес устройства» = `3`
(итого `ARK3`); у устройства «Адрес устройства» = `3.1.2` — панель 3,
шлейф 1, номер 2.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `parse_device_address` | `parse_device_address(address)` | `"3.1.2"` → `(3, 1, 2)`; `None`, если частей не три или они нечисловые |
| `parse_panel_address` | `parse_panel_address(address)` | `"3"` → `3`; `None`, если это не одно целое число |
| `make_full_mark` | `make_full_mark(designation, address)` | `"BTH"` + `"3.1.2"` → `"BTH3.1.2"` |
| `is_isolator` | `is_isolator(el, isolator_keyword)` | Изолятор/ответвитель — по ключевому слову в имени семейства |
| `is_riser` | `is_riser(el, riser_keyword)` | Стояк — по ключевому слову в имени семейства (аналогично `is_isolator`) |
| `group_devices_by_loop` | `group_devices_by_loop(devices, address_by_id)` | `{(панель, шлейф): [устройства по порядковому номеру]}` |

Константы: `ISOLATOR_KEYWORD` (`"изолятор"`), `RISER_KEYWORD` (`"стояк"`) —
дефолты полей `isolator_keyword`/`riser_keyword` в `fire_alarm_settings`.

## fire_alarm_loops.py
Построение шлейфа и расчёт его длины по координатам (без Revit API —
как `scs_addressing`).

**Ветви от изоляторов**: нумерация `K` сквозная по шлейфу, поэтому по
номеру нельзя отличить продолжение магистрали от устройства на ветви.
Решает геометрия — каждое следующее устройство цепляется к ближайшему из
кандидатов (предыдущее по порядку либо любой уже размещённый изолятор).
При равном расстоянии предпочитается изолятор, затем меньший `id`, чтобы
результат не зависел от порядка перебора. `build_loop_tree` про этажи и
стояк ничего не знает — дерево строится так же, как раньше; про них знает
только `calc_loop_length_ft` (ниже).

**Переход между этажами и кольцо** — оба необязательные (по умолчанию
выключены/не влияют на результат, если не переданы соответствующие
аргументы): если у ребра разные `node["floor"]` — участок считается через
ближайший `риск` на каждом из двух этажей (`_edge_length_ft`), независимо
выбранный для каждого конца (без явного сопоставления шахт между
этажами). `ring_loop=True` добавляет обратный участок от последнего узла
МАГИСТРАЛИ (родитель — непосредственно предыдущий по адресу узел, не
изолятор веткой) до ближайшего стояка на его этаже — резерв: прямой
участок до панели. Ветви изоляторов в кольцо не входят.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `build_loop_tree` | `build_loop_tree(nodes, panel_point=None)` | Проставляет `parent_id` каждому узлу; возвращает узлы в порядке обхода |
| `calc_loop_length_ft` | `calc_loop_length_ft(ordered_nodes, panel_point=None, panel_floor=None, risers_by_floor=None, ring_loop=False)` | Длина по дереву: каждое ребро один раз (через стояк, если этажи разные), ветви назад не возвращаются; `ring_loop=True` — + обратный участок от последнего узла магистрали |
| `build_route_text` | `build_route_text(ordered_nodes, address_text_by_id)` | `"3.1.1 -> 3.1.2; 3.1.2 -> 3.1.5"` — вторая пара показывает ветвь. Переход через стояк/кольцо в тексте НЕ отражается — только сам граф по адресам |
| `previous_address_by_id` | `previous_address_by_id(ordered_nodes, address_text_by_id)` | `{id: адрес родителя}` — для записи «Предыдущего адреса» на устройства |
| `manhattan_ft` | `manhattan_ft(pt_a, pt_b)` | `|dx|+|dy|+|dz|` между точками |
| `_edge_length_ft` | `_edge_length_ft(pt_a, floor_a, pt_b, floor_b, risers_by_floor)` | Длина ребра — напрямую (`manhattan_ft`) или через ближайший стояк на каждом из двух этажей, если этажи различаются и стояки нашлись на обоих |
| `_nearest_riser` | `_nearest_riser(risers, pt)` | Ближайший (по `manhattan_ft`) риск из списка к точке, либо `None` |

## fire_alarm_circuits.py
Поиск панелей/устройств СПС/СОУЭ/СПА в документе, создание электрических
цепей и запись длин. Категории устройств берутся через `getattr` —
набор `BuiltInCategory` отличается между версиями Revit, и отсутствующее
имя иначе уронило бы модуль на импорте.

`_SYSTEM_EXCLUDED_CATEGORY_IDS` — категории `DEVICE_CATEGORIES`,
исключаемые из `find_devices` для конкретной системы (ключ — `config["_system"]`,
проставляется `fire_alarm_settings.to_runtime_settings`). Сейчас только СПА:
`OST_ElectricalFixtures` («Электроприборы») исключена — рядом с устройствами
СПА стоят сопутствующие electrical fixtures-устройства (РМ/АМ/МДУ, см.
`companion_placement.py`), физически подключённые к устройствам СПА, но не
являющиеся адресными устройствами шлейфа.

`resolve_system_type`/`create_circuit` здесь больше не определены — они
переехали в `electrical_circuits.py` (не специфичны для СПС/СОУЭ), но
по-прежнему импортируются в этот модуль для обратной совместимости
(`fire_alarm_buttons.py` берёт `create_circuit` отсюда же).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `find_panels` | `find_panels(doc, config)` | `{номер панели: элемент}` — по рабочему набору и «Обозначению» |
| `find_devices` | `find_devices(doc, config)` | `(devices, address_by_id, address_text_by_id, skipped)`; `skipped` — с неразбираемым адресом. Категории, исключённые для `config["_system"]` (`_SYSTEM_EXCLUDED_CATEGORY_IDS`), из сбора пропускаются целиком |
| `existing_circuits_by_number` | `existing_circuits_by_number(doc, config)` | Уже созданные цепи по «Номеру цепи» — чтобы не пересоздавать |
| `circuit_membership_map` | `circuit_membership_map(doc, number_param)` | `{id элемента: (номер цепи, id цепи)}` по ВСЕМ цепям документа — устройство, уже входящее в цепь, нельзя добавить в другую |
| `device_category_id` | `device_category_id(el)` | `int(BuiltInCategory)` устройства, если это одна из `DEVICE_CATEGORIES`, иначе `None` — для подбора типа проводника по категории |
| `build_loop_nodes` | `build_loop_nodes(doc, device_els, address_by_id, isolator_keyword, level_param_name=None)` | Узлы для `build_loop_tree` из элементов Revit; каждому узлу проставляет `"floor"` (`sot_levels.get_level_display_name`) |
| `write_loop_length` | `write_loop_length(circuit, ordered_nodes, panel_point, panel_floor, risers_by_floor, ring_loop, config)` | Считает (`calc_loop_length_ft`) и пишет длину и способ прокладки |
| `find_risers` | `find_risers(doc, config)` | `[{"id":, "pt":, "floor":}, ...]` — экземпляры стояка (`config["riser_keyword"]` в имени семейства) в рабочем наборе системы; категории поиска `RISER_CATEGORIES` (`DEVICE_CATEGORIES` + `OST_GenericModel`). `[]`, если ключевое слово не задано |
| `group_risers_by_floor` | `group_risers_by_floor(risers)` | `{этаж: [риски, ...]}` из `find_risers` — вход для `calc_loop_length_ft` |

## fire_alarm_settings.py
Настройки СПС/СОУЭ/СПА. Один модуль на все три системы, но **разные
файлы**: `set_system("SPS")`, `set_system("SOUE")` или `set_system("SPA")`
в начале скрипта кнопки выбирает, какой JSON читать/писать. Функции те же,
что в `scs_settings`/`skud_settings` (`get_settings_interactive`,
`get_settings_silent`, `require`, ...).

У системы могут быть свои значения по умолчанию (`SYSTEMS[...]["defaults"]`)
— они перекрывают общие из `TEXT_FIELDS`. Так задаётся, например, тип
электрической цепи: шлейф СПС/СОУЭ создаётся как пожарная сигнализация
(`FireAlarm`), а СПА — как `Controls`. `to_runtime_settings` также кладёт
в результат `settings["_system"]` (текущий ключ системы) — читает
`fire_alarm_circuits.find_devices` для исключения категорий, специфичных
для одной системы (см. выше).

## fire_alarm_buttons.py
Тела кнопок СПС/СОУЭ/СПА — общие для всех систем, чтобы `script.py`
остался тонким (выбрать систему и вызвать функцию). У СПА используются
`build_loop_circuits` и `calc_loop_lengths` («Цепи»/«Длины шлейфов СПА»,
`CircuitsSPA.panel`) — без структурной схемы/изолятор-цепей.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `build_loop_circuits` | `build_loop_circuits(doc, settings)` | Кнопка «Цепи шлейфов»: цепь на каждый шлейф + подключение к панели. Устройства, уже состоящие в другой цепи документа (`fire_alarm_circuits.circuit_membership_map` — обычно уже подключены к изолятору отдельной цепью), в магистраль не включаются |
| `calc_loop_lengths` | `calc_loop_lengths(doc, settings)` | Кнопка «Длины шлейфов»: длина по координатам, марка и «предыдущий адрес» на устройствах; заодно (если настроено) подписывает номером цепи линии проводки рядом с устройствами шлейфа (`fire_alarm_wire_marks.mark_wire_lines`) |

## fire_alarm_isolator_circuits.py
Тело кнопки «Цепи изолятор-устройства СПС» (`CircuitsSPS.panel`): в отличие
от `build_loop_circuits` (весь шлейф целиком по адресации), состав каждой
цепи здесь выбирается вручную — сначала устройства пожарной сигнализации
(категория `OST_FireAlarmDevices`), затем изолятор (`OST_ElectricalEquipment`).

Правила группировки: каждое устройство ручного пуска (ИПР, слово «ручной»
в имени типа) — отдельная цепь; остальные выбранные устройства — одна
общая цепь. Если так получается больше `MAX_CIRCUITS_PER_ISOLATOR` (2)
цепей — жёсткий лимит: ничего не создаётся, кнопка показывает
предупреждение.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `pick_devices_and_isolator` | `pick_devices_and_isolator(uidoc, doc)` | Один `PickObjects` на устройства и изолятор вместе (фильтр по обеим категориям); при отмене (Esc) возвращает `(None, None)`, при неверном составе (не ровно один изолятор / нет устройств) просит повторить выбор |
| `is_manual_device` | `is_manual_device(el)` | Устройство ручного пуска — по слову «ручной» в имени семейства/типа |
| `split_manual_devices` | `split_manual_devices(device_els)` | `(ручные, остальные)` |
| `build_isolator_device_circuits` | `build_isolator_device_circuits(doc, device_els, isolator_el, settings)` | Строит цепи по правилам группировки, проставляет «Панель», «Имя нагрузки», «Проводник», длину/способ прокладки; заодно (если настроено) подписывает собственным именем Revit цепи (`circuit.Name`) линии проводки рядом с устройствами/изолятором; `(created_circuits, error_message)` |

## fire_alarm_wire_marks.py
Подпись линий проводки СПС/СОУЭ (line-based Generic Model, тем же способом,
что и трассы СКС — `route_nodes.collect_segments`) номером/именем цепи.
Провод рисуется в модели вручную; эти функции только находят уже
нарисованные линии рядом с устройствами цепи (по геометрической близости
конца линии к точке устройства) и подписывают им параметр «Марка» —
ничего сами не рисуют. Используется из `fire_alarm_buttons.calc_loop_lengths`
и `fire_alarm_isolator_circuits.build_isolator_device_circuits`.

Константа: `DEVICE_MATCH_TOLERANCE_FT` (1.0 фут ≈ 300 мм) — допуск
«конец линии рядом с устройством».

| Функция | Сигнатура | Что делает |
|---|---|---|
| `collect_member_points` | `collect_member_points(devices, extra_el=None)` | Точки устройств цепи (+ панели/изолятора, если задан) |
| `mark_wire_lines` | `mark_wire_lines(doc, view, member_points, label, family_filter, mark_param)` | Находит на `view` линии (имя семейства содержит `family_filter`) с концом рядом с одной из `member_points`, пишет им `label` в `mark_param`; `0`, если `family_filter`/`mark_param`/точки не заданы |

## cable_tray.py
Тело кнопок «Лоток ...» на панелях `Tray*.panel` (Лестничный/Неперфорированный/
Перфорированный/Проволочный/Лотки на кровле). Кабельный лоток — системное
семейство (`Autodesk.Revit.DB.Electrical.CableTrayType`), а не загружаемое —
типы перечисляются через `FilteredElementCollector(doc).OfClass(CableTrayType)`,
а не через `Family.GetFamilySymbolIds()` (тот путь — для загружаемых семейств,
см. `scs_settings.list_generic_model_symbols`). Подстрока имени типа лотка
(своя у кнопки) и ключевое слово рабочего набора (общее для всех кнопок,
по умолчанию «КНК») хранятся в `cable_tray_settings.py` и меняются по
Shift+клику; `script.py` кнопки — один вызов `run_tray_button`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `find_cable_tray_types` | `find_cable_tray_types(doc, name_filter)` | Все `CableTrayType`, у которых `name_filter` входит в имя |
| `find_worksets` | `find_worksets(doc, name_filter)` | Все пользовательские `Workset` (`WorksetKind.UserWorkset`), у которых `name_filter` входит в имя |
| `find_trays_and_fittings` | `find_trays_and_fittings(doc)` | Все экземпляры категорий `CableTray` и `CableTrayFitting` в текущей модели |
| `assign_all_trays_workset` | `assign_all_trays_workset(doc, workset_name)` | В одной транзакции назначает рабочий набор из настроек всем лоткам и соединительным деталям; запись рабочего набора переиспользует `fire_boxes.assign_workset` |
| `run_assign_all_trays_workset_button` | `run_assign_all_trays_workset_button(doc)` | Shift+клик открывает общее окно настроек лотков; обычный запуск читает `cable_tray_settings.ASSIGN_WORKSET_KEY` и вызывает `assign_all_trays_workset` |
| `set_active_workset` | `set_active_workset(doc, workset)` | `WorksetTable.SetActiveWorksetId` — новые элементы будут создаваться в этом рабочем наборе |
| `run_create_cable_tray_button` | `run_create_cable_tray_button(doc, uidoc, tray_type_filter, workset_filter=DEFAULT_WORKSET_FILTER)` | Весь сценарий кнопки: находит ровно один подходящий тип лотка и ровно один подходящий рабочий набор (иначе `forms.alert(exitscript=True)` с пояснением), переключает активный рабочий набор, затем `UIDocument.PostRequestForElementTypePlacement(tray_type)` — запускает штатный интерактивный инструмент вставки лотка Revit уже с этим типом, без имитации кликов по селектору типов. Если API `PostRequestForElementTypePlacement` недоступен (старая версия Revit) — сообщает, что рабочий набор уже переключён, и просит запустить инструмент «Лоток» вручную |
| `run_tray_button` | `run_tray_button(doc, uidoc, panel_folder, button_folder)` | Тело `script.py` кнопки: Shift+клик — общее окно настроек всех кнопок лотков (`cable_tray_settings.SETTINGS`); обычный клик — сохранённые значения (или умолчания) → `run_create_cable_tray_button` |

## cable_tray_settings.py
Общие настройки всех 20 кнопок «Лоток ...» — одно окно (`SETTINGS`,
`settings_core.TextSettings`) и один файл `%APPDATA%\pyRevit\LowLifeCableTray_settings.json`.
Shift+клик по любой кнопке лотка открывает окно целиком: общий рабочий
набор (`workset_filter`, умолчание «КНК») и подстроки типов всех кнопок по
панелям (`tray_type_<Панель>_<Кнопка>`). Список кнопок — `PANELS` × `SYSTEMS`,
умолчания — подстроки, которые раньше были зашиты в `script.py`
(«<Система>_<хвост панели>», например `СБ_ЛЛ_1.5_СЦ`). Без Revit API —
покрыт тестами.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `tray_type_key` | `tray_type_key(panel_folder, button_folder)` | Ключ подстроки типа кнопки в файле |
| `default_tray_type` | `default_tray_type(panel_folder, button_folder)` | Подстрока по умолчанию, например `СБ_ЛЛ_1.5_СЦ` |
| `button_title` | `button_title(panel_folder, button_folder)` | Имя кнопки для сообщений: «Лоток СБ (Лестничный лоток)» |
| `get_settings_interactive` / `get_settings_silent` / `missing` | — | Методы `SETTINGS`: окно (Shift+клик), сохранённые значения, незаполненные поля |

## media_keys.py
Эмуляция нажатий медиаклавиш Windows (`Music.panel`).

Константы: `VK_MEDIA_NEXT`, `VK_MEDIA_PREV`, `VK_MEDIA_PLAY_PAUSE`,
`VK_VOLUME_DOWN`, `VK_VOLUME_UP`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `press_key` | `press_key(key)` | Имитирует нажатие и отпускание виртуальной клавиши `key` через `ctypes`/`user32` |

## email_tasks_core.py / email_tasks_run.py / email_outlook.py / email_ai*.py / email_claude.py / email_codex.py / email_tasks_excel.py / email_tasks_xlsx.py / email_tasks_settings*.py / email_app_core.py
Кнопка «Задачи из почты» (`Mail.panel/EmailTasks`), подробности — `docs/email-tasks.md`.
Те же модули использует отдельное приложение без Revit (`apps/mail`,
`docs/email-tasks-app.md`): в нём нет `clr`, и `email_ai_net`/`email_outlook`
сами берут stdlib/pywin32 вместо .NET; Excel пишет `email_tasks_xlsx`.

- `email_tasks_run.py` — весь сценарий: `run(settings, prompt_text, engine,
  progress, excel, test_emails_file)` → `RunResult` (письма, задачи, ошибки
  пачек, фатальная ошибка, отмена, путь к Excel). `progress` — объект окна
  прогресса (`title`/`progress`/`busy`/`cancelled`), `excel` — модуль записи
  (`email_tasks_excel` в Revit, `email_tasks_xlsx` в приложении);
  `table(rows)`/`TABLE_COLUMNS` — таблица для показа, `fmt_date`.
- `email_tasks_core.py` — чистая логика без .NET/COM (покрыта тестами):
  `trim_body` (обрезка истории переписки, ≤4000 символов), `format_email`,
  `make_batches` (пачки ≈30k символов), `build_request` (промпт + дата +
  письма), `parse_tasks_json` (устойчивый разбор ответа модели, `ParseError`),
  `normalize_task`, `sort_rows` (приоритет → срок → дата письма),
  `load_test_emails`; таблица Excel — `COLUMNS`, `STATUSES`, `table_rows`,
  `cell_text`, `output_file_name`.
- `email_outlook.py` — `read_inbox(days, unread_only, subfolder, tick)`:
  чтение «Входящих» классического Outlook через COM (только чтение;
  подключение — .NET `Activator` в Revit, pywin32 в приложении),
  SMTP Exchange-отправителя через `GetExchangeUser()`; `OutlookError`.
- `email_ai.py` — выбор способа подключения ИИ по `settings["provider"]`:
  `prepare(settings, system_prompt=None)` → `Engine` (`.run(text, tick)`, `.name`,
  `.description`) или `AIError` (программа не найдена / нет ключа).
- `email_ai_core.py` — чистая логика без .NET (покрыта тестами):
  `PROVIDERS`, `DEFAULT_MODELS`, `resolve_key` (поле или переменная
  окружения), `mask_key`; `anthropic_request`/`parse_anthropic_response`,
  `openai_request`/`parse_openai_response`, `classify_http_error`;
  `codex_arguments`, `classify_codex_failure`; исключения `AIError`
  (`fatal` — дальше пачки не слать) и `Cancelled`.
- `email_ai_net.py` — выбирает обвязку: `run_process` (запрос через stdin в
  UTF-8, ожидание с `tick()`) и `post_json` (HTTP в фоновом потоке, ожидание
  с `tick()`) из `email_ai_clr.py` (.NET, есть `clr`) или `email_ai_std.py`
  (subprocess/urllib); `find_executable`, `quote`, `work_dir` — из
  `email_ai_proc.py` (без .NET).
- `email_claude.py` — `find_claude(path)` (настройка → PATH →
  `~\.local\bin` → `%APPDATA%\npm`), `run_claude(path, model, text, tick)`:
  `claude -p --output-format json ...`, таймаут 3 мин; `ClaudeError` —
  прежнее имя `AIError`.
- `email_codex.py` — `find_codex(path)` (настройка → PATH →
  `%APPDATA%\npm` → `~\.local\bin`), `run_codex(path, model, text, tick)`:
  `codex exec ... -o <файл> -`, таймаут 5 мин.
- `email_tasks_excel.py` — `save_tasks(rows, path)`: книга Excel через COM
  (выпадающий статус, условное форматирование, закреплённая шапка,
  автофильтр), `default_output_path()`.
- `email_tasks_xlsx.py` — та же книга через openpyxl для приложения:
  `build_workbook(rows)`, `save_tasks(rows, path, open_file=True)`,
  `default_output_path()` (папка «Документы» через Shell API), `open_path`.
- `email_tasks_settings_core.py` — настройки без окон: `DEFAULTS`, `load()`,
  `save()`, `effective_prompt`, `stored_prompt`, `parse_days`, `settings_path()`.
- `email_tasks_settings.py` — реэкспорт `email_tasks_settings_core` +
  `edit_interactive(default_prompt)`: WPF-окно Shift+клика
  (блок «Подключение ИИ» — `ai_settings.ConnectionSection`, общий с
  «Проверкой орфографии»).
- `email_app_core.py` — приложение `apps/mail`: `settings_folder_name(appdata)`
  (файл кнопки в `%APPDATA%\pyRevit`, если он есть, иначе `%APPDATA%\LowLife`),
  `app_text(text)` — сообщения без «Shift+клик по кнопке».

## ai_settings.py / ai_settings_core.py
Общее подключение ИИ для «Задач из почты» и «Проверки орфографии»;
хранение без окон — `ai_settings_core.py` (его же читает приложение
`apps/mail`), `ai_settings.py` реэкспортирует его и добавляет окно:
`DEFAULTS`/`KEYS` (способ, пути к claude/codex, ключи API, модели),
`normalize(values)`, `validate(values)`, `key_hint(provider)`, `load()`/`save(values)` — эти ключи лежат в
`%APPDATA%\pyRevit\LowLifeEmailTasks_settings.json` (`save` дописывает
только их, остальные настройки файла не трогает). `ConnectionSection(root,
values, shared_note)` — блок окна настроек «Подключение ИИ» (`read()`,
`validate()`), плюс мелкие WPF-хелперы `label`/`hint`/`link`/`textbox`/
`password`/`checkbox`. Вызов ИИ — `email_ai.prepare(settings,
system_prompt=...)`: системный промпт передаётся параметром (по умолчанию —
разбор писем).

## greeting.py
Кнопка «Приветствие» (`Tools.panel/Greeting`). `part_of_day(hour)` — «Доброе
утро/день/вечер», «Доброй ночи» по часу; `greeting_lines(hour, name)` — две
строки окна в верхнем регистре (приветствие и имя, без имени — одна строка
с «!»). `off_hours_warning(hour, weekday)` — случайная шутка из
`NIGHT_WARNINGS`/`WEEKEND_WARNINGS`/`NIGHT_WEEKEND_WARNINGS`, если Revit
запущен ночью (часы «Доброй ночи») или в субботу/воскресенье, иначе `None`
(`weekday` — как `datetime.weekday()`); `morning_wish(hour, weekday)` —
пожелание из `MORNING_WISHES` утром в будни; `extra_line` — строка под
приветствием (шутка важнее пожелания); `evening_warning` — «пора домой» из
`EVENING_WARNINGS` вечером в будни; `late_joke` — шутка про опоздание из
`LATE_JOKES` днём в будни. `shout_for(names)` — персональный
выкрик из `SHOUTS` (подстрока имени пользователя Revit или Windows без
учёта регистра), окно выводит его внизу жирным красным. Чистая логика, тесты —
`tests/test_greeting.py`.

`greeting_window.py` — само окно: `show(uiapp)` (кнопка) и
`show_on_startup(uiapp)` из `hooks/app-init.py` — приветствие при запуске
Revit, на первом `Idling`, один раз за сеанс (флаг в `AppDomain`,
перезагрузка pyRevit его не повторяет), и только если включено галочкой
«Показывать приветствие при запуске Revit» в окне «О программе»
(`startup_enabled`/`set_startup_enabled`, ключ `show_on_startup` в
`LowLifeGreeting_settings.json`; по умолчанию выключено).

## documentation_check.py / documentation_check_core.py / documentation_check_settings.py / documentation_check_results.py

Кнопка «Проверка документации» (`Tools.panel/DocumentationCheck`).

- Схемы читаются один раз на чертёжный вид, индекс устройств общий для запуска.
  SCH-101 ищет оборудование без совместимого узла. SCH-103 сравнивает количество устройств
  и узлов по ключу сопоставления до фильтрации типов семейств.
- В результатах поиск принимает несколько слов в любом порядке. В HTML динамика
  фильтруется отдельно, доступны сброс и переход к ограничениям запуска.
  Поиск и фильтры влияют на показ, экспорт сохраняет все результаты.
- `documentation_report.result_cards` даёт окну, HTML и Excel одинаковые уровни
  важности и действия. «Ошибка» выделяет прямые расхождения, «Проверить» требует
  оценки проектировщика, «Недостаточно данных» указывает на пробелы в исходных данных.
  Статус запуска критерия и динамика замечания от важности не зависят.
- `documentation_report.grouped_indices` выбирает первую видимую строку по важности
  после фильтрации. Номер группы относится к текущему запуску. Устройства без
  комплекта объединяются в пределах одного вида, комплекта листа и семейства.
  При раскрытии доступны отдельные ID. Excel всегда содержит полный список.
- `documentation_history.check_scopes` учитывает только подтверждённые пары справочника
  для схем. Пропущенные и неполные проверки не закрывают старые замечания.
  При изменении критерия SCH-103 исчезнувшие записи прошлого формата помечаются
  как непроверенные до сопоставимого запуска.

- `documentation_check_settings.project_settings` ищет в папке настроек pyRevit сначала
  `LowLifeDocumentationCheck_<имя модели>.json`, затем профиль по начальному номеру проекта,
  затем общие настройки. Путь виден при запуске. Shift+клик редактирует выбранный профиль.
- «Готовность модели» показывает количество размещённых планов, таблиц и чертёжных видов,
  состояние связей и недостающие настройки. Дополнительные GEN, SCH и CAB выбираются вручную.
  Для CAB проверяются все электрические цепи модели. Длина без источника считается недоступной.
  Проводник читается так же, как в менеджере цепей, через `circuit_load.conductor_label`.
  GEN-103 сравнивает уровень с ближайшим снизу, GEN-109 ищет повтор марки или адреса в комплекте.
  Оба результата требуют оценки проектировщика. GEN-106 следует запускать на целом комплекте.
- `documentation_history` хранит состояние замечаний и сводки 30 запусков локально по файлу модели.
  Исчезнувшее замечание закрывается только при полном сопоставимом охвате. В Excel есть лист
  «Динамика». Общий номер группы связывает зависимые записи, сохраняя переход к каждой.
- Кнопка HTML в окне результатов через ExternalEvent формирует автономный файл с полными
  изображениями листов Revit, включая рамки и штампы. Временные PNG удаляются после чтения.
  В отчёте можно скрыть маркеры и распечатать текущий лист без интерфейса и замечаний.
  Для MCP используйте `documentation_html.atlas(..., images=False)` только для метаданных.
  Через `capture_view(mode="export", view=str(sheet_id), width=2400)` получите PNG каждого
  листа и передайте его в `page["image"]` как base64 перед `render`. Сверяйте ID и пропорции.
  При отсутствии изображения отчёт не записывается. Координаты даёт `sheet_graphics.sheet_transform`.
  Прежде чем менять модель, сохраните отчёт, так как графика читается при экспорте.

`documentation_check.py`. `collect_sheets` читает
комплект, номер и имя листа. `run` проверяет нумерацию, размещения, обязательные виды,
наложения, экспликации, марки помещений и сопоставление узлов с устройствами. `register_findings`
сравнивает количество и имена листов с двумя столбцами XLSX. Обложка и титульный лист
входят в экспорт, а из проверки исключаются по маскам. Настройки — `TextSettings`.

- Перед запуском отметьте нужные проверки. Для сверки Excel отметьте «Количество и
  имена листов по Excel», чтобы выбрать файл. Выгрузка реестра доступна отдельной командой.
- Окно результатов показывает все выбранные проверки и число замечаний в каждой.
  В группе сопоставления доступен список совпадений узлов и устройств. Отчёт со ссылками
  открывается из окна результатов. Для группировки `run` заполняет необязательный
  словарь `findings_by_check` по ключу проверки.
- «Пересечения габаритов на листе» проверяет габариты видов, подписей и сегментов таблиц
  через `rect_intersection`. Допуск задаётся в миллиметрах листа, по умолчанию 2 мм.
- «Фактические наложения графики» включаются отдельно. `sheet_graphics` получает
  штрихи и заливки поддерживаемых видов со скрытыми линиями через 2D-контекст Revit
  в память, переводит их в координаты листа и считывает доступные линии сетки таблиц. `sheet_graphics_core`
  сравнивает только графику в пересечении габаритов. Охват частичный там, где Revit
  не передаёт контуры текста, маски, отдельные виды или оформление таблиц.
- «Сверка экспликации с планом» читает видимые строки и заголовок таблицы через
  `schedule_excel.rendered_rows`, сопоставляет помещения с `collect_fragment_rooms`
  по номеру и проверяет названия, площади и доступные категории. Параметры помещения
  берутся из видимых полей обычной спецификации и настроек «Экспликации фрагмента».
  При сравнении площадей учитывается точность видимого значения в таблице.
  Номер этажа берётся из настроенного параметра плана или уровня, иначе из имени
  уровня, плана или листа. Сегменты одной таблицы проверяются один раз на листе.
  Можно ограничить источники помещений фрагментами имён связей.
- «Сопоставления» в меню проверки и Shift+клик открывают редактор пар семейств.
  `documentation_mapping.generate` собирает узлы размещённых чертёжных видов по фильтру
  листов и подбирает варианты из активной модели. «Совпало» считает разные адреса в
  комплекте, «Без комплекта» показывает кандидатов для ручной проверки. Нули означают,
  что точного подтверждения по адресу нет. Повторный сбор сохраняет редактированные строки.
  Справочник `LowLifeDocumentationMappings_<номер проекта>.json` хранится локально рядом с
  настройками. Если нет числового префикса, используется имя модели.
  Только отмеченные и сохранённые пары уточняют проверку схем и SCH-101/103.
  Для одного типа узла можно разрешить несколько вариантов. Семейства и тип узла должны
  совпадать точно, тип модели задаётся фрагментом без учёта регистра или пустым для всех типов.
- Сопоставление узлов читает выбранный параметр и одноимённый параметр комплекта
  на видовых семействах размещённых чертёжных видов и на моделируемых устройствах.
  `device_match_key` сравнивает полный комплект и выбранный параметр. Если в профиле
  задан `designation_param`, узел и устройство должны также совпасть по непустому обозначению.
  SCH-101 и SCH-103 считают каждое обозначение отдельно. GEN-109 различает одинаковые
  адреса с разными обозначениями, а повторы марки по-прежнему проверяет в комплекте.
  Отчёт показывает найденные соответствия и все
  варианты при неоднозначности. Дополнительные параметры сверяются в однозначных парах.
- «Пользовательские проверки» сохраняет правила для листа или размещённого вида.
  Можно ограничить правило именем листа и проверить имя объекта или значение его параметра.
  Доступны условия «Заполнено», «Точно совпадает», «Содержит текст» и «Начинается с текста».
  Совпадение проверяется с учётом регистра, вхождение и префикс — без учёта регистра.
- Чтобы добавить проверку через код, зарегистрируйте `CodeCheck` в
  `documentation_check.code_checks()`, как сделано для проверки нумерации.
  `CheckOption` задаёт уникальный ключ, подпись через `tr` и обязательные поля настроек.
  Обработчик получает `(doc, rows, settings)` с выбранными листами после исключения обложек
  и возвращает элементы `Finding`. Проверка появится в списке автоматически.
- Тесты чистой логики — `tests/test_documentation_check_core.py`.

### Реестр проверок документации

В настройках «Префиксы выпускаемых комплектов» можно задать начала шифров через
точку с запятой. Префиксы действуют вместе с фильтром по фрагменту и применяются
к модели и реестру Excel. Если комплектов несколько, кнопка предлагает отметить
нужные для текущего запуска. Проверки всей модели от выбора листов не зависят.
Для KNS-002 фрагменты имён семейств и типов исключаются до пересечения тел.
Пустой список оставляет все элементы. В шапках распознаются формы «−1-го этажа»
и «на 2-м этаже». Знак номера сохраняется.

`documentation_registry_core.py` содержит снимок принятых ID из реестра. Отбор по столбцу H
«Статус проверки», условия из J, темы из S. В разделе ПБ список разделён по системам.
Реестр встроен в расширение. При запуске исходный XLSX не требуется. Пункт сверки листов
с Excel по-прежнему принимает отдельную двухколоночную ведомость.

- Общий список и тематические списки используют одни и те же флажки. Итоговое окно
  позволяет переключаться между темами. Правила из реестра включаются по запросу.
  Позиции с вопросом, пустой областью или недоступным источником получают пояснение
  в `status_by_check`. Для них окно скрывает сообщение об отсутствии замечаний.
- `documentation_scope.py` проверяет размещённые виды и листы выбранных комплектов.
  Для размеров нужны ссылки на две разные оси, в том числе из связанных файлов.
  Категории оборудования берутся из `fire_alarm_circuits.device_category_id`.
  Для сравнения обозначений СПС и СПА используется тот же ключ пары, что и у схемы.
- `documentation_registry.py` проверяет модель независимо от фильтра листов. Помещения
  берутся из модели и загруженных связей. Принадлежность прибора определяется
  по точке в объёме помещения. Площади помещений жилого лота складываются по номеру
  в пределах одного экземпляра связи. За порогом 150 м² нужны минимум два оповещателя.
  Для КР габариты отбирают кандидатов, затем сравнивается объём пересечения тел.
- `documentation_systems.py` проверяет цепи приборов СПС с ветвями изоляторов.
  В каждой цепи учитываются уникальные устройства. Максимум 168 из 240.
  Элементы связей сопоставляются на том же уровне по расстоянию в плане до 500 мм
  с преобразованием координат связи. В отчёт попадают имя источника и ID элемента.
- Имена параметров и фрагменты имён семейств и типов хранятся в локальных настройках
  кнопки. Настройки доступны по Shift+клику. Логика без Revit проверяется в
  `tests/test_documentation_registry.py`.

## spellcheck_core.py / spellcheck.py / spellcheck_settings.py
Кнопка «Проверка орфографии» (`Tools.panel/SpellCheck`), подробности —
`docs/spellcheck.md`.

- `spellcheck_core.py` — чистая логика (покрыта тестами): `collect_items`
  (одинаковые тексты — один пункт), `make_batches` (≈6000 символов),
  `build_request`, `parse_fixes` (`{"fixes":[{"id","text"}]}`, `ParseError`),
  `review_fix` (`FIX_OK`/`FIX_SAME`/`FIX_EMPTY`/`FIX_REWRITE` — сходство
  ниже `MIN_SIMILARITY`), `split_text`/`full_text` (разделитель строк
  Revit `\r` и пробелы по краям), `replacement_spans` (минимальные замены
  по словам, длина ≥ 1), `apply_spans`, `describe_changes`, `SYSTEM_PROMPT`.
  `comparison_runs(old, new)` — фрагменты `(текст, изменён)` для двух
  столбцов сравнения на основе тех же `replacement_spans`, без нового diff.
- `spellcheck_ui.py` — `review(proposals, targets)`: изменяемое по размеру
  окно «Было / Как будет», ошибки слева красным, исправления справа зелёным,
  перенос строк, галочки, выбор всех и счётчик; источники в подсказке.
  Возвращает отмеченные предложения либо None при отмене. WPF загружается лениво.
- `spellcheck.py` — Revit: `collect_text_notes(doc, scope, view, selected)`,
  `selected_text_notes`, `plain_text`, `skip_reason` (группа, чужой или
  устаревший элемент совместной модели), `apply_fix` — замены в
  `FormattedText` (`SetPlainText(TextRange, …)`), при неудаче —
  `TextNote.Text` целиком.
  `collect_targets(doc, scope, view, selected, kinds)` собирает `TextTarget`:
  заметки, названия листов (`SHEET_NAME`), видов и спецификаций (`VIEW_NAME`), а также заполненные доступные для записи
  строковые параметры только штампов и типовых аннотаций. Категория фильтруется
  в Revit до чтения параметров; оборудование не обходится. Типы — один раз,
  неразмещённые и связи исключены. `TextTarget.field`/`label` показывают место
  записи; `plain_text`/`skip_reason`/`apply_fix` принимают и старые TextNote,
  и новые цели. Параметры читаются/пишутся через `params.param_to_text` /
  `set_param_text` по точному объекту Parameter, имена — `link_views.safe_name`.
  Перед записью повторно проверяются доступность и исходный текст.
  Ручные таблицы — через `schedule_excel.manual_header_rows`, запись через
  `rows_to_model` с проверкой структуры/объединений/исходного текста. Тело
  спецификаций и параметры их элементов не читаются. Поддерживаются открытая
  спецификация, размещения на активном листе, выделенные размещения и вся модель.
  Тесты адаптера с подставным API — `tests/test_spellcheck_targets.py`.
- `spellcheck_settings.py` — `load()` (подключение из `ai_settings` + свой
  `prompt` в `LowLifeSpellCheck_settings.json`), `save`,
  `effective_prompt`, `edit_interactive(default_prompt)`.

## export_rename.py
Тело кнопки `Tools.panel/RenameExportFiles` («Переименование выгрузки»).
После экспорта листов из Revit/ModPlus переименовывает выгруженные файлы,
заменяя в имени одну подстроку на другую (по умолчанию «0000» → «000»,
меняются **все** вхождения) — обход конфликта имён, когда два листа идут
под одним номером, но с разными именами.

Папку выгрузки программно не определить (ModPlus в этой среде нет, его
конфиг не читаем), поэтому это полуавтомат:
- **кнопка** (обычный клик) → `run_after_export` спрашивает папку с
  подставленным прошлым путём (`last_folder`);
- **слежение за Проводником** (`export_watcher.py` из `startup.py`) →
  `rename_folder_interactive` по папке только что открытого окна.

Дальше одинаково: показать список пар «старое → новое», подтверждение,
`os.rename`. В модели Revit ничего не меняется — транзакция не нужна.
Коллизии (целевое имя уже занято) в план попадают со статусом
`"collision"` и пропускаются.

Автозапуск по команде (хук) — TODO (нужен id команды ModPlus, см.
`docs/rename-export-files.md`); `command_matches` и ключи под будущий
`hooks/command-after-exec[<id>].py` уже есть.

Настройки — обычный JSON `%APPDATA%\pyRevit\LowLifeExportRename_settings.json`
(тот же подход, что `scs_settings.py`): `watch_explorer` (авто-режим,
**выключен по умолчанию** — только кнопка вручную; включить Shift+клик),
`enabled` (взвод по клику на кнопку экспорта), `trigger_substrings`
(подстроки Id/Text/Cookie кнопки, регистр не важен; по умолчанию
`["mprsheetexport"]`), `from_token`/`to_token`, `extensions`
(`[".dwg", ".pdf"]`), `recursive`, `export_root` (стабильный корень
выгрузки ModPlus — внутри него ModPlus создаёт подпапку с датой-временем),
`notify_nothing` (показывать окно, когда в выгрузке нет файлов с
`from_token`; по умолчанию нет), `last_folder`, `last_seen_command`
(справочно). Shift+клик по кнопке — `configure()`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `load_config` / `save_config` | `load_config()` / `save_config(cfg)` | Настройки из JSON поверх `DEFAULTS` (с нормализацией типов) / запись изменённых ключей |
| `command_matches` | `command_matches(command_id_text, cfg=None)` | `True`, если текст идентификатора команды содержит любую из `trigger_substrings` |
| `plan_renames` | `plan_renames(folder, cfg=None)` | Список `(src, dst, status)` (`"ok"`/`"collision"`) по файлам папки; при `cfg["recursive"]` — и подпапки |
| `apply_renames` | `apply_renames(plans)` | Переименовывает пары со статусом `"ok"`; `(renamed, errors)` |
| `rename_folder_interactive` | `rename_folder_interactive(folder, cfg=None, source_label=None, quiet_if_empty=False)` | Готовая папка → план → подтверждение → переименовать → toast. `quiet_if_empty` — не всплывать, если менять нечего (для авто-режимов) |
| `run_after_export` | `run_after_export(command_id_text=None, cfg=None)` | То же, но сначала спрашивает папку (`_ask_folder`). Вызывается из кнопки (и из будущего хука `command-after-exec[<id>]`) |
| `configure` | `configure()` | Окно настроек (Shift+клик) |

## export_watcher.py
Автозапуск `export_rename`. `install()` зовётся из `startup.py`,
`hooks/doc-opened.py` и из скриптов кнопок (`ensure_installed()`);
идемпотентность — на весь процесс Revit (словарь в `AppDomain.CurrentDomain`,
не `sys` — у каждого движка pyRevit свой sys; иначе каждый движок
подписывался на статический `ItemExecuted` и окно спрашивало дважды) +
атомарный lock-файл на запуск поллера
— переживает перезагрузку движка pyRevit; висящие подписки старых версий
снимает только перезапуск Revit).

Подписка на **`Autodesk.Windows.ComponentManager.ItemExecuted`**
(`AdWindows`): клик по кнопке ленты, чьи `Id`/`Text`/`Cookie` подходят под
`command_matches`/`trigger_substrings` (дефолт `mprSheetExport`, нужен
`enabled`), **сразу** (до открытия модального окна экспорта) запускает
фоновый STA-поток `_poll_and_rename`. Тот раз в `POLL_INTERVAL` (2 с)
через `_bases_to_watch` (`export_root` + папка рядом с `last_folder`)
ищет новую подпапку (`_newest_subdir_since` — только `listdir`+`stat`),
ждёт стабилизации `_folder_sig` (`STABLE_CYCLES`=3 без изменений и
≥`MIN_SETTLE`=8 с с появления) = ModPlus дописал, затем
`plan_renames` → WinForms `MessageBox` да/нет → `apply_renames` →
итоговый `MessageBox` (`_do_rename`). Всё — вне UI-потока Revit (на
сетевой шаре секунды, на UI-потоке подвешивало Revit); поиск идёт
параллельно экспорту. Нет папки за `ARM_WINDOW` (15 мин) —
`FolderBrowserDialog`.

`Idling`-подписка (`_tick`) осталась только для снятия зависшего флага
`worker_running` (`WORKER_STUCK_AFTER` = 10 мин).

Всё пишется в `%APPDATA%\pyRevit\LowLifeExportRename_watcher.log`.
`status_text()` — сводка (для диагностической кнопки). Аварийный
выключатель — файл `%APPDATA%\pyRevit\LowLifeExportRename_OFF`. Штатный —
`watch_explorer` в настройках.

## command_probe.py
Тело кнопки `Tools.panel/CaptureExportCommand` («Поймать id команды») —
диагностика: узнать точный id кнопки «Экспорт» ModPlus, раз журналы Revit
не пишутся. `arm()` (обычный клик) подписывается на
`Autodesk.Windows.ComponentManager.ItemExecuted` (`clr.AddReference
("AdWindows")`) — статическое событие, срабатывает на клик по любой кнопке
ленты, в т.ч. сторонних плагинов, даёт `RibbonItem` с `Id`/`Text`/`Cookie`.
Каждый пойманный элемент дописывается строкой в
`%APPDATA%\pyRevit\LowLifeExportRename_commands.log` после строки-маркера
`=== armed <ts>`; `show_results()` (Shift+клик) показывает всё после
последнего маркера и, если в строке есть `modplus`/`экспорт`, кладёт её
`Id` в `export_rename` `last_seen_command`. Подписка на статическое
событие переживает перезапуск движка pyRevit между нажатиями (ценой
возможной висящей подписки до перезапуска Revit — для разовой диагностики
ок).

## rename_by_list.py
Тело кнопки `ToolsExport.panel/RenameByList` («Переименование по списку»).
Универсальный ручной парный переименователь — в отличие от `export_rename.py`
(фиксированная замена одной подстроки), здесь список пар «старое → новое
имя» произвольный и его составляет пользователь в таблице.

Сценарий: выбранная папка должна содержать две подпапки первого уровня
(если их больше двух — `forms.SelectFromList` с multiselect просит выбрать
ровно две). Из файлов этих двух подпапок собирается объединённое множество
имён БЕЗ РАСШИРЕНИЯ (`_stems`) — типовой случай: DWG- и PDF-выгрузка с
одинаковыми номерами листов в разных подпапках. Список показывается в
WPF `DataGrid` (тот же приём, что `family_catalog.show_status_form`):
левый столбец — текущее имя, только для чтения; правый — редактируемый
(`Binding` с `Mode=TwoWay`, `UpdateSourceTrigger=PropertyChanged`),
изначально равен левому. ОК проверяет новые имена на недопустимые символы
файловой системы (`INVALID_FILENAME_CHARS`) и возвращает только
ИЗМЕНЁННЫЕ строки как `{старое: новое}`.

`plan_renames(root, mapping)` затем обходит **всю** выбранную корневую
папку рекурсивно (`os.walk`, не только те две подпапки, откуда собирался
список) — каждый файл, чьё имя без расширения совпадает с ключом mapping,
планируется к переименованию с сохранением расширения; коллизия (целевое
имя уже занято) — статус `"collision"`, пропускается. В модели Revit
ничего не меняется, транзакция не нужна.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `collect_names` | `collect_names(root)` | `(stems, folder_a, folder_b)` — имена без расширения из двух подпапок первого уровня, либо `None` (с `alert`) |
| `plan_renames` | `plan_renames(root, mapping)` | `[(src, dst, status)]` по всей папке `root` рекурсивно, `status` `"ok"`/`"collision"` |
| `apply_renames` | `apply_renames(plans)` | Переименовывает пары со статусом `"ok"`; `(renamed, errors)` |
| `run` | `run()` | Сценарий кнопки: папка → `collect_names` → таблица → `plan_renames`/`apply_renames` → итоговый `alert` |

## sot_sections.py

Деление структурной схемы СОТ (BuildSotSchematic) на блоки «Корпус →
Секция» — чистая логика без Revit API. Объект делится на корпуса, корпус —
на секции, у каждой секции свой стояк и свой шкаф, поэтому каждая пара
(корпус, секция) — отдельный блок схемы: заголовок «Корпус 1, секция 2»,
под ним этажи этой секции, свой стояк и линии к шкафу этой секции. Без
параметров корпуса/секции в настройках — один блок без заголовка (прежняя
схема).

| Функция | Сигнатура | Что делает |
|---|---|---|
| `split_into_groups` | `split_into_groups(items, building_of, section_of)` | Блоки `[{"key", "label", "building", "section", "items"}]` сверху вниз: по корпусу, внутри — по секции, естественный порядок; пустое значение — блок «(без корпуса)»/«(без секции)» в конце; `None` от функции — измерение не используется |
| `group_label` | `group_label(building, section)` | «Корпус 1, секция 2» (слово не дублируется, если уже есть в значении) |
| `group_key` | `group_key(building, section)` | Ключ блока в JSON раскладки; без корпуса и секции — `u""` |

Рисует блоки `sot_schematic.sync_section_groups(doc, view, groups,
previous_state, unmatched_report, stats, **аргументы sync_levels)`: каждый
блок — `sync_levels` со своим state и своим `y_start` (новый необязательный
аргумент `sync_levels`, по умолчанию 0 — СКС/СПС не затронуты; в state
пишется `y_end`), заголовок — над рамкой первого этажа блока. Раскладка
вида — `{"v": 2, "levels": {}, "groups": {key: state блока}, "cable_line_ids": [...]}`;
старая раскладка (`{"levels": ...}`) читается как один блок с ключом `u""`
(`previous_section_groups`), так что схема без корпусов/секций после
обновления не перерисовывается. Стояк и линии к шкафу — `sync_cable_connections`
на state каждого блока отдельно (свой шкаф — среди устройств блока).

## sot_fov.py
Тело ДВУХ кнопок `SOT.panel` — «Зоны обзора» (`CameraFov`, только читает
параметры и рисует зону) и «Навести на помещение» (`AimCameras`, только
подбирает и ЗАПИСЫВАЕТ наклон, ничего не рисует) — обе **отдельно от
структурной схемы СОТ**: это не `sot_schematic.py`, поэтому и логика, и
общее окно настроек живут здесь, со своим файлом
`%APPDATA%\pyRevit\LowLifeCameraFov_settings.json` (приём «своя
дисциплина — свой файл», как у `room_info_settings.py`).
`CategorySelectionFilter(allowed_ids)` — общий `ISelectionFilter` для
фильтра выбора камер в обеих кнопок (категории из `camera_categories`,
резолвятся `resolve_category_ids`).

- `_find_param(doc, el, name)` — параметр камеры по имени: сначала
  параметр ЭКЗЕМПЛЯРА (`el.LookupParameter`, который параметры ТИПА не
  видит в принципе), и только если там нет значения — тот же параметр у
  типа (`doc.GetElement(el.GetTypeId())`). Все геттеры параметров камеры
  (дальность, высота, наклон, поворот, фокусное расстояние, формат
  матрицы) идут через эту функцию — на практике одни из этих
  характеристик естественно держать параметром типа (дальность — общая
  характеристика модели камеры), другие — экземпляра (высота установки,
  наклон — у каждой камеры свои; фокусное расстояние — почти всегда
  экземпляра у вариофокального объектива, подстроенного по месту), а
  часть проектов держит их иначе — функция не требует знать заранее, где
  что лежит.
- `_optical_fov(doc, fi, settings)` — горизонтальный И вертикальный угол
  обзора: они **всегда** расчётные (не параметр камеры, а результат
  `θ = 2·arctg(размер_матрицы / 2f)`) из `focal_length_param_name` +
  формат матрицы (`sensor_format_param_name` на камере, иначе общий
  `sensor_format` из настроек; диагонали форматов в `_SENSOR_DIAGONALS`, кадр 16:9 по умолчанию /
  `_parse_sensor`, длины через `_length_param_mm`). Возвращает
  `(hfov, vfov, reason)` — `reason` не None, только если расчёт не
  получился (какой из двух входов не нашёлся/не распознан) — уходит в
  статус `no_optics` у `_one_camera`.
- `build_fov_zones(doc, cameras, view, settings)` — главный вход, вызывается
  скриптом кнопки внутри транзакции. По каждой камере: угол обзора из
  `_optical_fov` (см. выше); дальность — из параметра камеры; направление
  — `_look_direction` (FacingOrientation → Transform.BasisY → BasisX →
  HandOrientation⟂, возвращает вектор + текстовое пояснение источника)
  плюс `rotation_param_name` (индивидуальный разворот параметром ВНУТРИ
  семейства — в том числе на вложенном общем семействе, см.
  `_subcomponents`/`_find_param`, по шкале `rotation_zero_deg`/`rotation_clockwise` —
  `_rotation_spec`) плюс общий `direction_offset_deg`. Всё это собрано в
  `_camera_azimuth` — общей для зон, автонаведения, вида с камеры и
  диагностики; обратное преобразование (азимут -> значение параметра в
  пределах `rotation_range_deg`) — `_rotation_value_for_azimuth`.
  Возвращает `[(camera, status, detail)]` со `status`
  `ok`/`ok_no_room`/`ok_clip_failed`/`no_location`/`no_optics`/
  `no_distance_param`/`bad_geometry`/`create_failed`/`no_fill_type`; для
  построенных зон `detail` — сводка (азимут, угол, R, конус (`cone_note`
  — «h=… наклон=… верт.угол=…» либо какого из двух не хватает —
  вертикальный угол теперь всегда есть, если есть hfov), источник
  направления, режим обрезки), для отказов — числа/векторы для
  диагностики. `script.py` печатает `detail` построчно на каждую камеру в
  окне вывода pyRevit с `output.linkify`.
- `resolve_category_ids(doc, text)` — множество int-id категорий для
  фильтра выбора камер в `script.py` (токены — имена `BuiltInCategory`
  и/или русские имена категорий). Дефолт настройки — `OST_SecurityDevices`;
  если камеры проекта в другой категории, пользователь дописывает её в
  поле `camera_categories`.
- Учёт высоты установки: `_mounting_height_ft` (из параметра или из отметки
  точки вставки над уровнем), `_near_far_radius` — проекция конуса на
  плоскость расчёта (вертикальный угол уже посчитан `_optical_fov`):
  `near = h / tg(наклон + вертикальный/2)`,
  `far = h / tg(наклон − вертикальный/2)` (при `наклон ≤ вертикальный/2`
  дальняя граница = дальность). Без высоты и/или наклона — плоский сектор
  `(0, дальность)`, как в исходном Dynamo-скрипте.
- Обрезка по помещению из связи: `room_rings_for_point(doc, точка_с_Z,
  режим)` перебирает загруженные `RevitLinkInstance`, для каждого `Room`
  тесселлирует контур (`Finish`, откат на `Center`), переводит в
  координаты хоста и делает **2D-тест «точка внутри по XY»** (не
  `IsPointInRoom` — тот отсекал камеру под потолком, т.к. чувствителен к
  Z). При нескольких попаданиях по XY (этажи стопкой) выбирает по
  вертикальному габариту `Room` (`get_BoundingBox` в координатах связи,
  Z камеры туда же); вне контура — ближайший в пределах 90 мм. Возвращает
  `(контуры|None, пояснение)` — пояснение уходит в отчёт (нет связей / не
  загружены / нет помещений / точка вне всех контуров / из скольких по
  XY выбрано). Если `GetBoundarySegments` не отдал ни одного пригодного
  контура (разомкнутая/повреждённая граница) — `_room_boundary_rings`
  откатывается на `_room_solid_rings`: реальная геометрия, работает для
  помещений любой формы.
- Общая 3D-геометрия (нужна только как резерв для помещений):
  `_element_solids(el, opts)` — солиды элемента, включая геометрию внутри
  `GeometryInstance` (семейства); `_horizontal_face_rings(solid, tf)` —
  контур нижней горизонтальной плоской грани тела в координатах хоста
  (для призмы это и есть контур в плане). Тени от колонн отдельно НЕ
  считаются: колонна с отделкой, отмеченной «граница помещения» (обычная
  практика в АР), уже вырезает свой контур внутри границы `Room`, и
  `GetBoundarySegments` отдаёт его дополнительным внутренним контуром —
  этого достаточно, отдельная обработка категорий колонн из модели
  убрана как избыточная (и как источник собственных багов — камера,
  смонтированная на колонне, или Revit, «сшивающий» geometry колонны с
  соседним перекрытием, портили контур).
- `_zone_curveloop` строит звёздный многоугольник от точки камеры (или
  кольцевой сектор при мёртвой зоне), обрезая **каждый луч** по
  `_clip_distance` по ВСЕМ контурам помещения (внешнему и внутренним —
  «дырам» от колонн — одинаково) — работает с вогнутыми помещениями и
  несколькими «дырами» сразу. Соседние точки контура склеиваются порогом
  `_MIN_SEG_FT` (~3 мм, с запасом выше `Application.ShortCurveTolerance`
  Revit) — раньше здесь стоял порог на два порядка меньше минимальной
  длины кривой, которую примет `Line.CreateBound`, и при частой сетке
  вершин (сложная граница помещения с несколькими внутренними контурами)
  один такой отрезок обрывал построение всего контура; теперь проблемный
  отрезок пропускается, не отменяя остальное. Если обрезка всё равно
  выродила контур — `_one_camera` строит зону без неё (статус
  `ok_clip_failed`) вместо отказа.
- Идемпотентность: одна `FilledRegion` на камеру, в «Комментарии» пишется
  `<zone_tag>|<Id камеры>`; `_delete_previous` удаляет прежние зоны
  выбранных камер на этом виде (и дуги DORI — по имени стиля линии
  `«<line_subcategory> · DORI»`) перед перестроением.
- Зоны DORI (EN 62676-4) — `_draw_dori`, необязательно: дуги на расстояниях
  идентификации/распознавания/наблюдения/обнаружения (250/125/63/25 пикс/м),
  `d = H_res / (2·пикс/м·tg(угол/2))`.
- Окно настроек (`get_settings_interactive` / `get_settings_silent` /
  `require`, `TEXT_FIELDS`) — тот же каркас, что у `room_info_settings.py`,
  с `settings_transfer.add_transfer_buttons` (метка «зон обзора»); общее
  для обеих кнопок панели.
- `auto_aim_cameras(doc, cameras, view, settings)` / `_auto_aim_one` —
  тело кнопки «Навести на помещение», внутри транзакции ПИШЕТ параметры
  и поворачивает экземпляры (единственное место в модуле, которое это
  делает). Настройки разбираются один раз в словарь `o`. Порядок:
  помещение (`room_rings_for_point`) и дальность `R`
  (`distance_param_name`, обязательна) → веер лучей (`_ray_table`) и веса
  (`_ray_weights`: площадь сектора в пределах `R`, покрытое другими
  камерами — с весом `_AIM_COVERED_WEIGHT`) → поворот, только при
  `auto_rotate` (`_best_azimuth` — середина «плато» максимума в окне
  самого широкого угла, запись через `_rotate_camera`) → `L = min(до
  стены, R)` → фокусное по `auto_focal_mode` (`_focal_mode`: площадь —
  `_coverage_half_steps`; DORI — кадр `_camera_h_res(...) / _dori_ppm(...)` (параметр
  `camera_h_res_param_name`, иначе общий `camera_h_res_px`)
  на `L`; авто — DORI, если стена дальше `R`) → `h = высота −
  target_level_offset_mm` → наклон по `auto_tilt_mode`. Учёт других
  камер (`auto_consider_others`): `_other_cameras_in_view` +
  `_coverage_record` (сектор камеры по её текущим параметрам, лучи
  обрезаны помещением), выбранные камеры добавляются после наведения
  (`doc.Regenerate()` перед чтением). Наклон/фокусное/поворот ищутся
  через `_instance_param` (голый `LookupParameter`, НЕ `_find_param`) —
  намеренно: пишутся per-instance, параметр типа не трогается.
  `_mm_to_param_value`/`_radians_to_param_value` — обратные к
  `_length_param_mm`/`_param_radians`: значение в единицах, которые
  примет конкретный параметр (футы/радианы для «Длины»/«Угла», иначе
  мм/градусы или радианы по `angle_unit`).

Фильтр выбора камер (`CategorySelectionFilter` по `camera_categories`,
по умолчанию `OST_SecurityDevices` — «Охранная сигнализация») и проверка
типа вида (`ViewPlan`/`ViewDrafting`) — в `script.py` каждой кнопки, не
здесь.

## room_schematic.py / room_schematic_core.py / room_schematic_picker.py
Кнопка `Schematic.panel/BuildRoomSchematic` («Рыба структурной схемы») —
скелет схемы по помещениям, без устройств. `room_schematic_picker.show` —
одно WPF-окно: слева этажи, справа таблица помещений этажа с редактируемым
столбцом «На схеме» (пусто — не показывать; одинаковая подпись у нескольких
помещений этажа — один общий бокс). Типовой этаж (тот же набор имён
помещений, что у заполненного) заполняется сам. Подписи запоминаются по
`UniqueId` помещения, на каждый файл модели свои
(`LowLifeRoomSchematic_settings.json`). Логика без WPF/Revit — в
`room_schematic_core.py` (тесты — `tests/test_room_schematic_core.py`),
отрисовка вида — `room_schematic.py`.

| Функция | Сигнатура | Что делает |
|---|---|---|
| `floor_signature` | `floor_signature(rows)` | Набор имён помещений этажа (с повторами, без учёта регистра/пробелов) — для поиска типовых этажей |
| `has_labels` | `has_labels(rows)` | Есть ли на этаже хоть одна непустая подпись |
| `copy_labels_by_name` | `copy_labels_by_name(src_rows, dst_rows)` | Переносит подписи по имени помещения: i-е по номеру помещение с этим именем получает подпись i-го с тем же именем на образце; возвращает число перенесённых |
| `find_typical_source` | `find_typical_source(level_order, rows_by_level, level_name)` | Ближайший по порядку заполненный этаж с тем же `floor_signature`, либо `None` |
| `boxes_for_floor` | `boxes_for_floor(rows)` | Боксы этажа: по одному на каждую различную подпись, в порядке первого появления |
| `build_boxes` | `build_boxes(level_order, rows_by_level)` | `OrderedDict(level_name -> [box, ...])` для `room_schematic.rebuild`, только непустые этажи |

## room_explication.py / room_explication_key.py / room_explication_core.py / room_explication_settings.py
Кнопки «Экспликация фрагмента» и «Обновить экспликацию»
(`ToolsRooms.panel/FragmentExplication`, `UpdateExplication`). Таблица
свободная — без параметров в модели.

- `room_explication_core.py` (без Revit API, покрыт
  `tests/test_room_explication_core.py`): `COLUMNS` — графы, заголовки и
  ширины по умолчанию (форма 2 ГОСТ 21.501: 15/80/20/10 мм), высоты
  `HEADER_HEIGHT_MM`/`ROW_HEIGHT_MM` (20/8 мм); `build_rows(rooms, decimals)`
  — строки таблицы, сортировка номеров с числами внутри (`natural_key`),
  площадь с запятой (`format_area`; `area_text` — и для текста из своего
  параметра площади), без повторов; `schedule_name`/
  `build_table(rooms, decimals, levels)` — сортировка/группировка как в
  спецификации Revit: `levels` — `[(по убыванию, заголовок), ...]` до
  `SORT_LEVELS` = 4 уровней («Сортировать по», «Затем по»…), значения — в
  `r["keys"]`; пустое значение — после заполненных (заголовок `NO_GROUP`),
  числа внутри значений — как числа, последний ключ — номер по возрастанию;
  результат — `("group", (уровень заголовка, текст))` и `("row", строка)`;
  `table_rows`; `unique_name` — имя спецификации по виду (без недопустимых символов, с
  « (2)» при совпадении).
- `room_explication.py` (Revit API):
  - `unsupported_reason(view)` — нужен план с включённой подрезкой;
    `collect_fragment_rooms(doc, view, params)` — помещения модели и
    видимых связей, чья точка размещения в рамке подрезки (X/Y вида) и
    которые Revit показывает на этом плане (`FilteredElementCollector(doc,
    view.Id[, link.Id])`, для связей — Revit 2024+); если Revit этого не
    сказал — точка в секущем диапазоне плана. Возвращает помещения по
    источникам, число отброшенных с площадью 0 и `RoomStats` по каждому
    источнику (всего / в рамке / на этаже) — для сообщения, если не нашлось
    ничего.
  - Таблица: спецификация помещений с пустым телом (фильтр по номеру,
    под который ничего не подходит, заголовки граф скрыты); её четыре
    поля — встроенные параметры помещения — задают только графы и их
    ширины. Сама экспликация — текст в ячейках ШАПКИ (`fill_table`;
    недостающие столбцы шапки добавляются `InsertColumn`, объединённые ячейки
    новых строк разъединяются, при отказе Revit — ошибка с раскладкой шапки):
    строка названия, строка заголовков граф и по строке на помещение, с
    заданной высотой строк. `build_explication` — создать/пересобрать.
  - Метка ExtensibleStorage на спецификации (`SCHEMA_GUID`): UniqueId плана
    и выбранные источники; `list_explications`, `explications_of_view`,
    `explications_to_update(doc, uidoc)` (для Shift+клика по «Обновить»:
    выделенные → открытая → открытого плана → открытого листа; обычный клик
    обновляет все). `rebuild(doc, view, sources, settings,
    schedule)` — общий сценарий обеих кнопок.
  - `find_legacy`/`delete_legacy` — уборка за первой версией кнопки
    (ключевые спецификации и параметры `LL_Экспликация_*` по их GUID).
- `room_explication_key.py` — вид таблицы «ключевая спецификация»: строки
  свободные, но столбцы в Revit обязаны быть параметрами, поэтому
  `ensure_params` заводит помещениям четыре текстовых общих параметра
  `LL_Экспликация_*` с фиксированными GUID (`PARAMS`) через временный ФОП;
  `create(doc, name)` — `ViewSchedule.CreateKeySchedule`, `fill(...)` —
  поля/заголовки/ширины, строки (`InsertRow` в тело, «Ключевое имя» 001, 002…
  скрыто, по нему сортировка), высота строк через `SetRowHeight` (если Revit
  не принял — замечание в отчёт); `uses_params(schedule)`. Какой вид у
  экспликации — `room_explication.kind_of` (по `IsKeySchedule`), вид новой —
  настройка `kind`. Уровни с заголовком — скрытые параметры
  `LL_Экспликация_Группа`…`Группа4` (`GROUP_PARAMS`, заводятся только для
  нужных уровней) и `ScheduleSortGroupField` с заголовком и порядком уровня,
  затем сортировка по ключевому имени (в нём — весь порядок `build_table`;
  порядок самих групп Revit сортирует по тексту).
- `room_explication_settings.py` — `TextSettings` (Shift+клик по «Экспликации
  фрагмента»): вид таблицы (`kind`, `ChoiceField`: «Ручная спецификация» (таблица в шапке) /
  ключевая спецификация; старые 1/2 переводятся), название таблицы, заголовки и ширины граф, высота шапки и
  строк, параметры номера/имени/площади (пусто — встроенные) и категории,
  знаки площади, сортировка/группировка (`room_sort1..4_param`/`_order`/
  `_header`; прежние `room_group_param`/`room_sort_param` переносятся в уровни
  1/2); `sort_levels`, `room_params`, `title`, `columns`, `heights`;
  настройки со старыми умолчаниями ширин (60/15) переводятся на 80/10.

## room_lots.py / room_lots_settings.py
Анализ помещений связанной модели по лотам — кнопка `ToolsRooms.panel/RoomLots`
(«Двухуровневые лоты»). Берутся только помещения связей (без самой модели),
повторные экземпляры одной связи схлопываются. Имена параметров лота/секции —
проектные, хранятся в `%APPDATA%\pyRevit\LowLifeRoomLots_settings.json`
(окно — Shift+клик по кнопке, по образцу `room_finder_settings`), в коде не зашиты.

| Функция | Что делает |
|---|---|
| `get_link_sources(doc)` | Загруженные связи с помещениями (`LinkSource`: `doc`, `name`), без повторов |
| `collect_rooms(sources, lot_param_name, section_param_name)` | `(rooms, skipped)` — `LotRoom` для размещённых помещений; неразмещённые только считаются |
| `room_sort_key(r)` | Имя лота → секция → номер помещения (натуральная сортировка, без лота — в конце) |
| `group_by_level(rooms)` | `[(уровень, отметка, [LotRoom])]`, уровни снизу вверх |
| `group_by_lot(rooms)` / `multilevel_lots(rooms)` | `Lot` по имени лота в пределах связи / только лоты на ≥2 уровнях (`Lot.is_multilevel()`) |

## loi_check.py / loi_check_core.py / loi_check_settings.py / loi_appendix.py
Этапы проверки по приложению «Требования к LOI»: `loi_appendix.read_appendix(path)`
разбирает таблицу Excel, сохранённую как «Таблица XML 2003» (SpreadsheetML, с
объединёнными ячейками), — разделы, элементы (группа, категория Revit, классы с
кодами по классификатору), параметры и для каждого столбца «Подэтап проверки ПЧ/НЧ»
каждой стадии — с какого подэтапа параметр обязателен (`Б-2` → 2). Столбцы находятся
по заголовку, имена параметров и категорий — только из файла (в коде их нет). Выбранные
разделы сохраняются в настройках (`appendix`). При запуске кнопка спрашивает этап
(`loi_check_core.Stage`: стадия · часть · подэтап, обязательны параметры с подэтапом
`<=` выбранного) или «свой список»; `CategoryPlan` — столбцы категории (объединение
параметров её классов) и обязательные параметры элемента по его коду (код уточняет класс
— «A.05.10.20» относится к «A.05.10»; без кода — общие параметры классов категории; код
не из загруженных разделов — элемент не проверяется и упоминается в отчёте).

Кнопка `LOI.panel/CheckLOI` («Проверка LOI»): проверяет заполнение параметров из
настроек у всех экземпляров выбранных категорий (значение — у экземпляра, иначе у
типа) и строит по каждой категории спецификацию `LOI проверка — <категория>`:
«Тип», «Семейство», «Этаж» и по столбцу на строку списка (заголовок — строка
списка), сортировка этаж → семейство → тип. Спецификация одна на категорию (у
многокатегорийной не ограничить набор категорий) и показывает все элементы —
«хотя бы один пуст» фильтром спецификации не выразить, поэтому незаполненные
перечислены в отчёте кнопки и сгруппированы по параметрам на отдельных 3D-видах
`LOI проверка — незаполненные — <имя параметра>`
(изометрия без шаблона, после проверки — выбор вида для открытия; на виде выключены все категории,
кроме проверяемых (модельные, связи, импорт DWG), а заполненные элементы проверяемых категорий
спрятаны независимым фильтром вида «LOI проверка — заполненные — <имя параметра>» (сохранённый выбор, `SelectionFilterElement`);
поштучного `HideElements` нет — скрытие тысяч элементов по одному роняло Revit; вложенные семейства
незаполненных не прячутся; прежний вид при повторном запуске пересоздаётся, а если он открыт —
с него снимается поштучное скрытие прежних версий). Повторный запуск
пересобирает спецификацию с тем же именем и категорией. Настройки — `%APPDATA%\pyRevit\LowLifeLOICheck_settings.json`
(Shift+клик): `category_names`, `labels_text` (список построчно), `param_map`
({строка: параметр модели}, пусто — сама строка), `floor_param_name` (пусто —
параметр «Заполнения этажа», иначе уровень элемента).

| Функция | Что делает |
|---|---|
| `loi_check_core.parse_labels(text)` / `build_rows(labels, param_map)` / `clean_param_map(labels, param_map)` | Строки списка; пары (строка, параметр) с подстановкой строки; соответствия для сохранения. Без Revit API, покрыто `tests/test_loi_check_core.py` |
| `loi_check_core.status_of(found, value)` / `CategorySummary` | `FILLED`/`EMPTY`/`ABSENT` и подсчёт по категории |
| `loi_check.list_categories(doc)` / `resolve_categories(doc, names)` | Модельные категории с экземплярами (для выбора) / имена → `Category` |
| `loi_check.read_param(doc, el, name)` | `(найден, текст)` — экземпляр, потом тип |
| `loi_check.check_category(doc, cat, rows, floor_param, plan=None, code_param=None)` | `CategoryResult`: итог и строки незаполненных элементов; с `plan` — по этапу приложения |
| `loi_check.resolve_plan_categories(doc, plans)` | `[(Category, CategoryPlan)]` и ненайденные имена (без регистра и «ё») |
| `loi_appendix.build_grid(rows)` / `parse(values, origins)` / `select_sections(...)` | Сетка с учётом объединений / разбор / выбор разделов. Без Revit API, покрыто `tests/test_loi_appendix.py` |
| `loi_check_core.list_stages` / `find_stage` / `plans_for_stage` / `CategoryPlan.required_for(code)` | Этапы приложения и требования к элементу на этапе |
| `loi_check.build_schedule(doc, cat, rows, floor_param, elements=None)` | `(спецификация, [(строка, причина)])` — поле ищется по имени без учёта регистра/«ё»/пробелов, затем по Id параметра у элементов категории; причина — не общий параметр семейства, не выводится в спецификацию или нет ни у одного элемента; в транзакции |
| `loi_check.build_3d_view(doc, elements, categories, view_name, filter_name)` | `(вид, спрятано фильтром, выключено категорий)` — 3D-вид, где видны только `elements`; `(None, 0, 0)` — нечего показывать; в транзакции |
| `loi_check.build_3d_views(doc, results)` | Отдельный вид и независимый фильтр для каждого обязательного пустого/отсутствующего параметра; имя вида включает имя параметра. Возвращает `[(параметр, вид, элементов, скрыто, выключено категорий)]`; в транзакции |

## level_assign.py
Кнопка `LOI.panel/UpdateLevelName` («Обновить имя уровня»): назначает опорный
уровень выбранным экземплярам семейств без уровня (`LevelId` пуст) и без основы.
Сначала — параметром «Уровень» (`FAMILY_LEVEL_PARAM`/`INSTANCE_REFERENCE_LEVEL_PARAM`),
если он редактируемый, с возвратом элемента в исходную точку; иначе — пересозданием
(`NewFamilyInstance(point|curve, symbol, level, NonStructural)`): поворот/отражение,
редактируемые параметры экземпляра, электрические цепи (`AddToCircuit`/`SelectPanel`)
переносятся, старый удаляется, всё — в `SubTransaction` на элемент. Revit API
импортируется лениво, поэтому `pick_level_by_elevation` тестируется вне Revit.

| Функция | Что делает |
|---|---|
| `pick_level_by_elevation(z, levels_with_elevation, tol)` | Уровень с наибольшей отметкой `<= z + tol` из `[(отметка, уровень)]`; ниже всех — самый нижний; `None` — уровней нет |
| `classify(doc, el)` | `None` — элементу нужен уровень; иначе причина пропуска (`SKIP_*`: уже есть уровень, не семейство, на основе, вложенное, в группе, нет точки/линии) |
| `can_assign_by_param(el)` | Редактируемый ли у экземпляра параметр «Уровень» (иначе — только пересоздание) |
| `levels_with_project_elevation(doc)` / `level_for_element(el, levels)` | Уровень по высоте: `Level.ProjectElevation` — та же система, что Z элементов |
| `create_on_level(doc, symbol, point, level)` | Новый экземпляр сразу с уровнем: `NewFamilyInstance(point, symbol, level)`, иначе на плоскость уровня (`Level.GetPlaneReference()`, для семейств на основе рабочей плоскости) с подъёмом до `point`; `None` — не вышло. Используют `companion_placement.create_companion_instance` (а через неё JSON-создание) и `skud_door_placement.create_slot_instance` |
| `ensure_level(doc, inst, level)` | Только что созданному без уровня экземпляру — уровень параметром (`assign_by_param`); `True` — уровень есть |
| `assign_by_param(doc, el, level)` | Уровень параметром + возврат на место; `False` — откатилось |
| `recreate_with_level(doc, el, level)` | `(новый, None, предупреждения)` или `(None, ошибка, [])` |
| `copy_instance_params(old, new)` | Копия редактируемых параметров экземпляра (кроме уровня/смещений/типа); число неудачных |
| `assign_levels(doc, elements, fixed_level, allow_recreate)` | Всё вместе → `AssignResult` (`by_param`, `recreated`, `levels`, `failed`, `warnings`) |

## bottom_elevations.py

`mapping` определяет два GUID по именам общих параметров, `collect` собирает
экземпляры из выделения, по маркам вида, на всём виде либо в модели.
`pending` вычисляет центр по `absolute_elevation.solid_points` и
`height_marks` относительно уровня экземпляра и нуля и возвращает изменяемые
поля в футах Revit. `update` записывает пару в отдельной подтранзакции
для каждого экземпляра и откатывает общую транзакцию при отмене.

## absolute_elevation.py / absolute_elevation_ui.py

`measure` возвращает отметки верха, середины высоты и низа в общих координатах
активной площадки (мм) и признак применения габарита экземпляра вместо тел.
`shift_mm` переводит целевую отметку в метрах в сдвиг. `move` сверяет замер,
вызывает общий `slab_marks.shift_instance_z` и проверяет результат до фиксации.
Немодальное окно использует `xaml_i18n.load_window` и `ui_theme.activate_window`
совместно с менеджером цепей. Через Idling отслеживает выбор, через DocumentChanged
помечает данные для обновления. Только «ОК» запрашивает запись через ExternalEvent.

## family_section.py / family_section_settings.py
Разрез по экземпляру семейства — кнопка `Tools.panel/FamilySection`
(«Разрез по семейству»). Разрез смотрит на лицевую сторону семейства
(`FacingOrientation`) и сразу обрезан: по высоте — от базового уровня
семейства до следующего этажа того же корпуса (по имени уровня и шаблону имени уровня из настроек, `level_name_template.py`), по ширине — габарит геометрии ± 2000 мм,
по глубине — сечение в 100 мм перед геометрией, дальняя граница в 1000 мм за
ней (отступы — настройки). Шаблон вида, типоразмер разреза (по имени) и маска
имени хранятся в `%APPDATA%\pyRevit\LowLifeFamilySection_settings.json`
(Shift+клик — маска имени и геометрические настройки; при первом запуске окно открывается само).
Перед каждым построением `family_section_settings.ask_run_options(doc, count)`
спрашивает шаблон вида и типоразмер разреза из текущего проекта, режим
(общий разрез / по одному на элемент — только при нескольких элементах) и
опускание низа ниже уровня; ответы запоминаются по прежним ключам.
При отсутствии сохранённого шаблона/типа в проекте выбирается «Без шаблона» /
«Тип по умолчанию в проекте». Отмена не сохраняет ответы и не создаёт виды.
Маска поддерживает `{Семейство}`, `{Тип}`, `{Марка}`, `{Уровень}`, `{Id}`;
окно настроек ограничено высотой экрана и прокручивается.

| Функция | Что делает |
|---|---|
| `element_points(el)` | Точки тела элемента в координатах модели (рёбра солидов, кривые, сетки); запасной вариант — углы BoundingBox |
| `is_sectionable(el)` | Модельный элемент текущего документа с геометрией — семейства и системные элементы (лотки, короба, трубы, стены) |
| `facing_direction(el)` | Сторона наблюдателя: линейный элемент — нормаль к оси (с юга / с запада); семейство на вертикальной грани — ось Z экземпляра, иначе `FacingOrientation`; на стене — сверка с осью стены; иначе `-Y`; `flip` — наоборот |
| `base_level(doc, el, fallback_z)` | Базовый уровень (LevelId → ReferenceLevel → уровневые параметры → основа → по отметке) |
| `parse_level_name(level, template)` | `(корпус, этаж, комментарий)` по шаблону имени уровня (по умолчанию `{Дисциплина}_{Корпус}_{Отметка}_{Этаж}_{Комментарий}`), иначе `None` |
| `level_above(doc, level, template)` | `(уровень, пояснение)` — ближайший выше того же корпуса с другим этажом; имя не по шаблону — из всех уровней |
| `other_building_level_ids(doc, level, template)` | Уровни других корпусов — скрываются на созданном разрезе |
| `compute_section_box(doc, elements, side_mm, front_mm, back_mm, flip, bottom_mm, level_template)` | `BoundingBoxXYZ` для `ViewSection.CreateSection` + уровни + предупреждения; несколько элементов — общий разрез по крайним точкам, направление по первому; `bottom_mm` — низ ниже базового уровня |
| `build_view_name(doc, el, level, mask)` / `unique_name(name, taken)` | Имя по маске (`{Семейство}`, `{Тип}`, `{Марка}`, `{Уровень}`, `{Id}`) / без коллизий « (2)» |
| `create_family_section(doc, elements, ...)` | Создаёт один разрез по элементу или группе, назначает шаблон и имя (внутри транзакции), ошибки — в `SectionResult.error` |

### level_name_template.py
Шаблон имени уровня для «Разреза по семейству» (чистая логика, без Revit API): текст с подстановками `{Корпус}`, `{Этаж}` (обязателен), `{Комментарий}` (в конце — необязателен) и любыми пропускаемыми `{...}`; текст между ними сравнивается буквально. Хранится в настройках кнопки (`level_name_template`, Shift+клик).

| Функция | Что делает |
|---|---|
| `LevelNameTemplate(template)` | Разобранный шаблон; `.error` — текст ошибки или `None` |
| `LevelNameTemplate.parse(name)` | `(корпус, этаж, комментарий)` — корпус/этаж в нижнем регистре; `None`, если имя не по шаблону |
| `validate(template)` | Текст ошибки шаблона или `None` |

## view_range.py
Выравнивание секущего диапазона планов — кнопка `Tools.panel/AlignViewRange`
(«Секущий диапазон»). Низ и глубина вида — уровень плана, смещение 0; секущая
плоскость — уровень плана +1200 мм (до следующего этажа меньше 1400 мм — +900 мм); верх — следующий этаж −200 мм (нет его —
«Неограниченно»). Следующий этаж — `family_section.level_above` с шаблоном
имени уровня из настроек кнопки (`view_range_settings`, Shift+клик). Планы
потолков и планы, чей диапазон задаёт шаблон вида, пропускаются.

| Функция | Что делает |
|---|---|
| `is_plan(view)` | План этажа/несущих конструкций/зонирования, не шаблон |
| `align_view_range(doc, view, level_template)` | Ставит диапазон (внутри транзакции) → `RangeResult` (`top_level`, `error`, `note`) |

## view_range_ui.py

isible_slabs собирает габариты Floor на плане и в видимых загруженных связях в координатах проекта. choose_range показывает схему одного плана и возвращает уровни и смещения для lign_view_range или None при отмене. Четыре ручки меняют верх, секущую, низ и глубину с привязкой к уровням и границам плит. «Автоподбор» сбрасывает ручные изменения. Для наклонных плит используются экстремумы габарита.

## view_range_settings.py
Настройки «Секущего диапазона» (`settings_core.TextSettings`,
`LowLifeViewRange_settings.json`): одно поле — шаблон имени уровня
(`level_name_template`, формат `level_name_template.py`; неверный шаблон окно
не сохраняет). Пока здесь ничего не сохранено — берётся шаблон из настроек
«Разреза по семейству», если и там пусто — шаблон по умолчанию.

| Функция | Что делает |
|---|---|
| `get_settings_silent()` / `get_settings_interactive()` | Сохранённые значения / окно (Shift+клик) |
| `LevelTemplateField` | `TextField` с проверкой шаблона при сохранении и при загрузке |

## level_views.py / level_views_core.py / level_views_settings.py / level_views_dialog.py
Кнопка `Tools.panel/LevelViews` («Виды по уровням»): в окне отмечаются шаблоны
видов планов (этажа, потолка, несущих), у каждого — «Группы вида и назначения» (по одной на строке, на каждую — свой вид), и задаётся
маска имени; для каждого отмеченного шаблона на каждом уровне модели создаётся
план (`ViewPlan.Create`, первый по имени тип того же вида, что шаблон) с этим
шаблоном. С галочкой «Выровнять секущий диапазон» (`align_view_range`, по умолчанию включена) диапазон ставится `view_range.align_view_range` (как у «Секущего диапазона»; не заполнена его настройка — перед созданием открывается её окно; планы потолков и виды, чей диапазон задаёт шаблон, — с пояснением в отчёте); связи и видимость задаёт сам шаблон. План с тем же именем на
том же уровне не создаётся заново — ему назначается шаблон; имя, занятое видом
другого уровня или уже выданное в этом запуске, — ошибка в отчёте.

| Модуль / функция | Что делает |
|---|---|
| `level_views_core` | Чистая логика (`tests/test_level_views_core.py`): подстановки `{Уровень}`, `{Группа вида и назначение}` (прежнее `{Значение}` тоже понимается), `{Шаблон}`, `{Отметка}` («+3.300»), `{Этаж}`/`{Корпус}`/`{Комментарий}` (по шаблону имени уровня); `build_view_name(mask, level_values, template_name, value)`, `split_values`/`join_values` (группы по строкам), `validate_mask`, `mask_warning(mask, pairs)` (совпадающие имена), `normalize_settings` |
| `level_views.build_views(doc, levels, items, mask, level_template)` | Создаёт виды (внутри транзакции), `items` — `[(шаблон, значение)]` → `[ViewResult]` (`name`, `action`, `error`) |
| `level_views_dialog.pick_levels(template_name, levels, remembered)` | Галочка «Выбирать уровни для каждого шаблона»: список уровней модели для шаблона (отмечены выбранные в прошлый раз, иначе все) → `[уровни]`, `None` — отмена; `build_views(..., levels_by_template)` создаёт виды шаблона только на них, выбор — в `template_levels` |
| `level_views.align_ranges(doc, results, level_template)` | Выравнивает секущий диапазон созданных/обновлённых видов → `ViewResult.range_note` |
| `level_views.list_plan_templates` / `document_levels` / `level_values` | Шаблоны планов, уровни по отметке, подстановки уровня |
| `level_views_settings` | `LowLifeLevelViews_settings.json`: маска, значения по шаблонам, отмеченные шаблоны, галочка диапазона (`load`/`save`); `view_range_configured()` — сохранён ли шаблон уровня у «Секущего диапазона»; `level_template()` — шаблон имени уровня из настроек «Секущего диапазона» |
| `level_views_dialog.show(doc, templates, levels, settings, level_template, store)` | Окно: маска, список шаблонов (галочка + группы), предпросмотр имён на первом уровне; кнопки «Сохранить» (без создания видов), «Выгрузить/Загрузить настройки…» (`settings_transfer`, перед выгрузкой сохраняется то, что в окне) → `{"action": "run"/"save", mask, items, values, checked, align}`, `settings_transfer.RELOAD` или `None` |

## linked_elements.py

Элементы модели и загруженных связей одним списком — для «Зум к элементу»
(`Tools.panel/ZoomToElement`). `Item(element, doc, link=None)` — элемент, его
документ и экземпляр связи (`to_host(point)` переводит точку через
`link.GetTotalTransform()`, `reference()` — ссылка для `SetReferences`,
`label()` — подпись для списка выбора).

| Функция | Что делает |
|---|---|
| `loaded_links(doc)` | Экземпляры связей с загруженным документом |
| `selected_items(uidoc)` | Выбранные элементы модели и элементы связей (`Selection.GetReferences()`, Revit 2023+); экземпляр связи, через который выбран её элемент, пропускается |
| `find_by_id(doc, int_id)` | Все `Item` с этим ID — в модели и в каждой загруженной связи |
| `select_items(uidoc, items)` | Выделяет элементы; при элементах связей — через `SetReferences` |
| `Visibility(doc, view, items).is_visible(item)` | Видим ли элемент на виде: `FilteredElementCollector(doc, view.Id[, link.Id])`, суженный `ElementIdSetFilter` до `items` (один сбор на модель/связь, не все элементы вида) (для связей — Revit 2024+, иначе — не скрыт ли сам экземпляр связи) |
| `target_point(item, view)` | Точка для зума в координатах модели: LocationPoint → середина оси → центр габарита |
| `level_name(item)` / `elevation_m(item)` | Уровень элемента (в его документе) и отметка середины габарита в координатах модели, м — для подсказки «куда переключиться» |

## visibility_diagnostics.py / visibility_diagnostics_core.py

`visibility_diagnostics_ui.main()` обслуживает кнопку `Tools.panel/VisibilityDiagnostics`
и ручной запуск из `tools/diagnose_visibility.py`. Для текста таблиц диагностики
и СКУД используется `report_cells.table_cell`.
`diagnose(doc, view, items)` читает список `linked_elements.Item`
и возвращает причины с уровнем достоверности,
источником (хост/экземпляр/вид/документ связи) и рекомендациями.
`Visibility.collector_membership(item)` возвращает True/False/None без
запасных эвристик зума; принадлежность сбору не означает отрисовку.
Режимы рабочих наборов читает общий `view_visibility_queries.workset_visibility`,
углы габарита — `equipment_tags_links.bbox_points`.
Сценарии, ограничения и запуск — [docs/visibility-diagnostics.md](../docs/visibility-diagnostics.md).

## link_trays.py
Кабельные лотки из связанных моделей, видимые на активном виде, — кнопка
`Tools.panel/LinkTraysToExcel` («Лотки связи в Эксель»). В Revit 2024+ видимость
берётся через `FilteredElementCollector(doc, view.Id, link.Id)`; в более старых —
запасной отбор `BoundingBoxIntersectsFilter` по подрезке/диапазону вида,
переведённым в координаты связи.

| Функция | Что делает |
|---|---|
| `visible_links(doc, view)` | Загруженные `RevitLinkInstance`, не скрытые на виде |
| `collect_trays(doc, view, link)` | `(лотки, used_fallback)` — лотки связи, видимые на виде |
| `tray_row(link_doc, tray, link_name)` | Строка: ID, имя типа, модель (`ALL_MODEL_MODEL`), отметка середины в мм (`RBS_OFFSET_PARAM`), базовый уровень, связь |
| `build_rows(doc, view, links)` | `(rows с заголовком HEADER, [(связь, число)], used_fallback)` для `xlsx_io.write_xlsx` |

## wire_catalog.py
Поиск справочника кабелей — ключевой спецификации, на строки которой
ссылается параметр цепи «Проводник». Используется `scs_settings.list_wire_catalog_items`
(все окна выбора проводника СКС/СКУД/СПС/СОУЭ/СПА/общих цепей/сопутствующих
элементов) и кнопками панели `ToolsCables.panel` («Кабели»): `WireCatalog`
(«Справочник кабелей» — отчёт по всем ключевым спецификациям и строкам
найденного справочника), `WireCatalogEdit` (окно-таблица правки/добавления,
см. `wire_catalog_ui.py`), `WireCatalogExport`/`WireCatalogImport` (обмен
с `.xlsx` через `xlsx_io`, перенос справочника между проектами).

Раньше строки искались перебором всех элементов документа с
`REF_TABLE_ELEM_NAME` + параметром-признаком — в список попадали строки
чужих ключевых спецификаций. Теперь: ключевые спецификации категории
`OST_ElectricalCircuit` → из них с ключевым параметром «Проводник» (если
есть) → из них с параметром-признаком (если задан и сужение что-то
оставляет); строки — через `ElementOwnerViewFilter(schedule.Id)` (запасной
путь — `FilteredElementCollector(doc, schedule.Id)`).

| Функция | Что делает |
|---|---|
| `list_key_schedules(doc)` | Все ключевые спецификации (`KeySchedule`: `schedule`, `rows`, `name`, `key_param_name`, `is_circuit`, `field_names()`) |
| `pick_wire_catalogs(key_schedules, marker_param_name=None, key_param_name=u"Проводник")` | Отбор справочников кабелей по правилам выше |
| `find_wire_catalogs(doc, ...)` / `list_wire_catalog_rows(doc, ...)` | То же от документа / плоский список строк без дублей |
| `key_name(row)`, `param_text(el, name)` | «Ключевое имя» строки / значение параметра строкой |
| `count_circuit_usage(doc, key_param_name)` | `{id строки: число цепей}`, где строка проставлена в параметре цепи |
| `writable_fields(ks)` | `{поле: можно ли писать}` — вычисляемые/read-only/ElementId-поля только для чтения |
| `catalog_to_table(ks)` | `(rows, widths)` для `write_xlsx`: заголовок `«Ключевое имя»` + поля спецификации |
| `add_row(doc, ks)` | Новая строка ключевой спецификации: `TableSectionData.InsertRow` в теле таблицы (перебор допустимых индексов), новый элемент — по разнице строк до/после. **В транзакции** |
| `write_row(row, values, writable)` | Пишет `{столбец: текст}` (только изменившиеся значения; «Ключевое имя» — через `REF_TABLE_ELEM_NAME`), `(число изменений, ошибки)` |
| `apply_entries(doc, ks, entries)` | `entries` = `[(строка или None, {столбец: текст})]`; проверка уникальности ключевых имён, добавление новых строк, запись. **В транзакции**. `added/updated/changed/unchanged/errors` |
| `table_to_entries(ks, table)` | Строки `.xlsx` → `(entries, неизвестные столбцы)`; сопоставление по ключевому имени (ID в другом проекте другие), строки не удаляются |

`wire_catalog_ui.py` — `choose_catalog(doc, title)` (выбор, если справочников
несколько; пустая ключевая спецификация цепей тоже годится для правки/загрузки),
`show_edit_window(doc, ks)` (таблица на `System.Data.DataTable` со служебными
именами столбцов `c0..cN` — имена параметров с точками/скобками ломают путь
привязки; возвращает только изменённые/новые строки как `entries`),
`report_stats(stats, title)`.

## ar_task_annotations.py / ar_task_annotations_settings.py

«Маркировка задания для АР» — TextNote с текстом по типоразмеру на активном плане.
Переиспользует `equipment_tags.run` с необязательным адаптером `annotation`
(`create/prepare/head/place`), поэтому геометрия УГО, замеры, препятствия и
`tag_layout.layout` остаются общими с IndependentTag. Без адаптера поведение
оборудования сохранено. Ошибки адаптера передаются внешней транзакции для отката.

`symbols_on_view(doc, view)` собирает `FamilyInstance` только с активного плана,
оставляет модельные элементы через `equipment_tags.is_equipment` и дедуплицирует
их по `type_key`. Поэтому список настроек содержит ровно одну строку на тип УГО,
который реально есть на плане; неразмещённые типы из каталога семейства туда не
попадают. Выбор выполняется через `select_list.SelectFromList`, а текст и
расстояния редактируются через `settings_core.TextSettings`. Динамические поля
типов и `selected_types` используют тот же `JsonStore`, что и кнопка, поэтому
стандартная выгрузка/загрузка переносит список и общий текст каждого типа.
Хранение — файл `LowLifeARTaskAnnotations_settings.json`.
`type_key` отличает категорию/семейство/тип без привязки к ElementId проекта;
ID категории приводится к Python `int` перед сериализацией (Revit 2024+ отдаёт
`System.Int64`, который JSON IronPython не принимает напрямую). Используется
общий `cloud_io.dumps_ascii` для безопасной кириллицы без изменения старых ключей.
`text_for` учитывает включённые типы и переносы строк.

`TextAnnotation` — новый адаптер, поскольку IndependentTag не хранит произвольный
текст. `schema`/`owned_notes` хранят UniqueId источника на TextNote и находят свои
подписи на конкретном виде, включая скрытые. Существующие схемы заданий отверстий
требуют собственный версионированный JSON, а схема `tag_leader_follow` — IndependentTag
и трансформацию источника: менять их контракт ради подписи нельзя. Своя минимальная
схема обеспечивает обновление без дублей. Закреплённые подписи и отключённые типы
сохраняются. Слежение за перемещением выполняется повторным запуском кнопки.
Тесты — `tests/test_ar_task_annotations.py`; нативный Revit не запускался.

## tag_layout.py / equipment_tags.py / equipment_tags_settings.py
Марки оборудования без пересечений (`Tools.panel/TagEquipment`, подробно —
`docs/equipment-tags.md`).

- `tag_layout.py` — чистая 2D-раскладка, **без Revit API** (покрыта
  `tests/test_tag_layout.py`). `layout(items, obstacles, offset, gap, shelf,
  cluster_dist)` принимает `TagItem(key, anchor, elem_rect, size,
  attach_dv, group)` в координатах вида (одинаковый `group` — всегда
  одна кучка, без разбиения на части) и возвращает `Placement` (габарит марки,
  излом и конец выноски, точка подхода к марке). `attach_dv` — высота
  точки, где Revit подводит выноску к марке, относительно центра
  раскладываемого габарита (у марки с одним верхним этажом — черта между
  этажами): полка выноски ставится на неё, без излома у марки.
  `extrapolate_rect` — габарит вложенного УГО по габаритам элемента при
  двух крупных масштабах (аннотация растёт с масштабом, тело — нет). Кучки оборудования ближе `cluster_dist`
  раскладываются блоком: «столбик» — колонкой сбоку на одном отступе
  (плотный столбик — двумя колонками по обе стороны, без «веера» выносок),
  «рядом по горизонтали»/одиночное — стопкой сверху/снизу с прямоугольной
  выноской-полкой (длинный ряд — двумя стопками в разные стороны);
  «сетка» — лучшее по штрафу из разбиений: ряды, столбцы, крайние ряды
  стопками наружу + середина колонками по бокам, поодиночке, целиком.
  Сторона/отступ выбираются перебором по штрафу (наложения марок,
  пересечения и наложения выносок, наклонные выноски и круче 45°).
  `count_conflicts` — для отчёта.
- `equipment_tags.py` — Revit-часть: `ViewFrame` (XYZ ↔ 2D вида),
  `resolve_elements` (выбор → оборудование, марки → их элементы; режим
  «Поставить марки»), `resolve_tag_pairs` (выбор → пары элемент–марка;
  режим «Разложить марки», новые марки не создаются), `tags_by_element`,
  `family_group`, `tag_types_for_category`/
  `default_tag_type_id` (типы марок категории + мультикатегорийные),
  `run(doc, view, entries, settings)` — entries `[(элемент, марка или None,
  тип марки)]`: создать недостающие, измерить, разложить ровно эти марки
  (ключ — id марки), записать голову/конец/излом выноски (API выносок
  2022+ и старый, через AttributeError). `symbol_info` — габарит УГО на
  виде и есть ли оно: символьные линии из геометрии либо вложенная
  аннотация из `probe_annotation_rects` (в геометрию она не попадает;
  копия вида без шаблона в подтранзакции, масштабы 1:1000/1:2000,
  откат); у элемента без УГО марка ставится к самому семейству:
  габарит семейства на виде, выноска к точке вставки (`family_anchor`),
  конец выноски привязан к элементу (`Attached`).
- `elements_for_family_group` / `example_entries` — поиск экземпляров
  семейства на выбранном виде и подготовка существующих/новых марок для
  режима «Маркировка шахт по примеру». `plan_views_for_level` /
  `matching_plan_view` подбирают план уровня по типу, шаблону и префиксу имени.
- `equipment_tags_settings.py` — JSON `%APPDATA%\pyRevit\LowLifeEquipmentTags_settings.json`:
  `offset_mm`, `gap_mm`, `shelf_mm`, `cluster_mm` (мм на листе);
  `load_settings()`, `get_settings_interactive()` (Shift+клик).
- `tag_leader_follow.py` — свободный конец выноски у УГО следует за
  прибором: `remember(tag, el, end)` пишет конец в координатах прибора в
  Extensible Storage марки (`forget` — убрать), `LeaderFollowUpdater` (DMU,
  необязательный) при изменении геометрии `FamilyInstance` ставит конец в
  `GetTransform().OfPoint(local)`, при ручной правке марки — перезаписывает
  `local`. `install(app, force)` — регистрация: `hooks/app-init.py`
  (force), запасной путь — `hooks/doc-opened.py` и сама кнопка.
- `equipment_tags_form.py` — `choose_tag_entries` предлагает типоразмеры без марки
  на виде или в выделении, затем таблицу марок для выбранных типов.
  `equipment_tags_core.group_by_type` использует общий с заданиями АР `type_key`
  (категория, семейство, тип). Выбор хранится по типам с резервом по семейству в
  `%APPDATA%\pyRevit\LowLifeEquipmentTags_types.json` (`load_saved`/`save_choice`).

## tray_tags_core.py / tray_tags.py / tray_tags_settings.py
Марки кабельных лотков (`Tools.panel/TagTrays`, подробно — `docs/tray-tags.md`):
та же раскладка `tag_layout.layout`, что у «Марок оборудования».

- `tray_tags_core.py` — чистая геометрия, **без Revit API** (покрыта
  `tests/test_tray_tags_core.py`): `slope_deg`/`is_sloped` (наклон оси),
  `clip_segment` (обрезка рамкой вида), `anchor_rect` (кусок полосы лотка
  у точки марки — «прямоугольник элемента»), `strip_pieces` (полоса
  кусками — препятствия, без одного огромного габарита у косого лотка),
  `strip_exit` (конец выноски на краю полосы), `stagger_anchors`
  (параллельные лотки рядом → точки марок лесенкой вдоль трассы и общая
  `TagItem.group`, чтобы марки встали одним блоком).
- `tray_tags.py` — Revit-часть: `is_tray` (только `CableTray`, соединительные
  детали — нет), `TrayFilter`/`TrayTagFilter`, `is_sloped`,
  `resolve_trays`/`resolve_tag_pairs`, `tray_strip` (ось на виде в рамке
  подрезки, полуширина — проекция сечения), `run(doc, view, entries,
  settings)` — как `equipment_tags.run`, конец выноски `Free` на краю лотка.
- `tray_tags_settings.py` — JSON `%APPDATA%\pyRevit\LowLifeTrayTags_settings.json`:
  `offset_mm`, `gap_mm`, `shelf_mm`, `cluster_mm`, `max_slope_deg`;
  последний выбранный тип марки — `LowLifeTrayTags_types.json`
  (`load_tag_type_label`/`save_tag_type_label`).

## tray_bypass_core.py / tray_bypass.py

Кнопка `Tools.panel/TrayBypass` обходит сети из загруженных связей
горизонтальным лотком активной модели. Для прямых сетей `route_crossing`
обрезает ось по габариту сечений через `tray_tags_core.clip_segment`.
Горизонтальные участки обходятся по высоте, стояки в плане.
`automatic_routes` пробует углы 45°, 60°, 30° и 15° по порядку. Для каждого
угла сохраняет до четырёх вариантов с наименьшей суммой смещений, выбирая
сторону для каждой группы отдельно. Расчётный зазор составляет 50 мм.
Общий расчёт с `plan_bypass` резервирует место через `tray_connection_core.offset_run`.
Если исходный лоток пересекает колонну и горизонтальные сети, то
`_blocking_columns` находит колонны по пересечению тел во всех источниках.
`_combined_routes` добавляет боковое смещение перед подъёмом или спуском,
возвращает лоток на исходную ось после колонны и учитывает соседние ярусы
прямых коммуникаций. Фитинги в плане и по высоте строятся раздельно.
Кнопка проверяет готовый маршрут целиком. Колонна сама по себе не запускает обход.

Перед обрезкой `_measure_bends` для каждого угла проверяет оба знака нужных
направлений. Для `vertical` это вверх и вниз, для `side` вдоль локальной
поперечной оси лотка и против неё. Каждая проба `_probe_bends` создаёт
независимые участки исходного типа и сечения в отдельной транзакции.
После регенерации она возвращает только размеры и откатывает транзакцию.
Ошибка создания, соединения или измерения исключает одну пару `(mode, sign)`.
Отмена, критическая ошибка Revit и незавершённый откат прерывают перебор.

`automatic_routes` получает от `measure(angle)` словарь по парам. Значение
`None` или отсутствующий ключ в непустом словаре исключает направление.
Пустой словарь означает тип без фитингов, а `None` вместо словаря пропускает
угол. Для совместимости `_direction_trims` принимает пару подрезок по имени
режима для симметричных отводов. Если для группы нет доступной стороны,
на этом угле маршрут не строится.

`BendTrims` хранит по ходу трассы подрезку исходной прямой, суммарную
подрезку входного наклона, подрезки начала и конца средней прямой,
суммарную подрезку обратного наклона и подрезку конечной прямой.
К границам препятствия с зазором добавляются половина высоты лотка
(в плане половина ширины) и соответствующая подрезка средней прямой.
Снаружи резервируются проекция наклона и подрезка примыкающей прямой.
На каждом наклоне после подрезки оставляем минимум половину высоты лотка.
При группировке учитываем минимально возможные выход и вход соседних
обходов независимо. Для каждого пути затем проверяем фактический запас.
`_build_first_valid` проводит каждую попытку в отдельной транзакции.
После отката пробует следующий вариант, после первого успеха выделяет сегменты.
`linked_sources` и `find_linked_crossings` по-прежнему ищут исходные препятствия
в инженерных связях. Для итоговой проверки `_validation_sources` использует
`slab_marks.model_sources(strict=True, skip_unloaded=True)`. Источники включают
текущую модель и каждый экземпляр загруженной связи независимо от названия.
Выгруженные связи пропускаются. Ошибка чтения связи или её преобразования
прерывает команду до первой транзакции.

`_replace_route` сохраняет первый участок, восстанавливает подключение
последнего и после регенерации передаёт участки, отводы и переходы в
`_check_route` до фиксации транзакции. `documentation_registry._clashes` со
`strict_options` читает тела через `tray_boxes._solids` в детализации Fine.
Ключ кеша на одну попытку включает документ, экземпляр связи и ID элемента.
Габариты отбирают кандидатов из `_VALIDATION_CATEGORIES`, затем
`opening_tasks_neighbors.overlaps_volume` проверяет пересечение тел с учётом
реальных вырезов. Задание на отверстие само по себе прохода не даёт.
При сбое булевой операции с телом связи проверка повторяется на одинаково
увеличенных копиях через `overlaps_volume(retry_scaled=True)`. Недоступная
геометрия, сетка или неустранённая ошибка отклоняют вариант.

`_local_contact` разрешает объёмное пересечение только у физически соединённых
прямоугольных коннекторов текущей модели. `_inside_port` проверяет весь объём
в координатах каждого порта с допуском 1 мм по глубине и краям сечения.
Касания нулевого объёма коллизией не считаются. Итоговая проверка не измеряет
минимальное расстояние до всех соседей. Сценарии приведены в
[tests/README.md](../tests/README.md#обход-лотка-в-revit-2024).

## tray_connection_core.py / tray_connection.py

Кнопка `ToolsTraySection.panel/TrayConnection` соединяет участки лотков или воздуховодов
на разных отметках. Для группы `connection_pairs` проверяет совместимость и угол,
а `mutual_pairs` выбирает взаимно ближайшие свободные концы без равнозначных
вариантов. Оба конца одного участка могут участвовать в разных соединениях. `tray_connection_core.plan_points` считает
наклонный участок под заданным углом к горизонту и при необходимости добавляет
горизонтальный хвост. `tray_connection.create_connection` создаёт участки
через `fire_boxes.create_curve` и соединяет их штатными фитингами через
`fire_boxes.join`. У выбранных участков должны совпадать форма и размеры
сечения, а у воздуховодов ещё и тип системы. Новые участки наследуют тип
элемента, сечение и тип системы первого выбранного участка.

## tray_boxes_core.py / tray_boxes.py / tray_boxes_settings.py
[Координационные боксы](../docs/tray-opening-boxes.md) для ручной передачи видов.

- Обе команды используют `opening_tasks_ui.prepare_routes` (схема EIR/ЗНП, `pick_routes`, `opening_tasks_mep.Route`) и `choose_placement` (тип и рабочий набор).
- `tray_crossings` и `coalesce_crossings` объединяют участки оси внутри одной конструкции отдельно для каждого экземпляра связи. `placement_box` применяет `box_for`, запасы и проверку габарита по итоговому контуру. `in_scope` проверяет центр.
- Только в ручном режиме `_clipped_passage` пересекает габарит прямой коммуникации с наклонной конструкцией. `tray_boxes_core.passage_box` строит охватывающий бокс. `_clip_prism` также используется для уточнения глубины и высоты по увеличенному контуру. Тесты в `tests/test_coordination_boxes.py`, `tests/test_roof_opening_geometry.py` и `tests/test_tray_boxes_core.py`.
- `coordination_plans.refresh` проверяет соседние конструкции через `opening_tasks_neighbors.check_sources`, обновляет собственные планы по роли `coord_plan` и уровню. `PositionLabels` расширяет `TextAnnotation` для `equipment_tags.run`. При отсутствии подходящей марки остаётся выноска с текстом.
- Для ВИС и ручной расстановки `PositionLabels.strict_layout` включает `tag_layout.layout(strict=True)`. Функция `_clear_layout` учитывает проекции всех боксов и измеренные в Revit размеры марок и пояснений. Она ищет свободную колонку и при необходимости перестраивает мешающие подписи вместе. Для поиска пересечений используется `slab_marks_core.BoxGrid`. Метод `TextAnnotation.center_leaders` задаёт привязку выноски к середине текста.
- `tray_boxes_settings.BoxSettings` наполняет список `box_plan_tag` при открытии формы через `find_box_types` и `equipment_tags.tag_types_for_category`. Обе команды хранят подпись `tag_type_label` в своих настройках. Пустая строка включает автоматический подбор по позиции. `tray_boxes_core.accept_plan_tag` проверяет результат выбранной марки отдельно для каждого экземпляра.
- `tray_boxes_core.Positions` резервирует позиции после фиксации бокса. `position_prefix` использует шаблон уровня. `plan_members` собирает уникальные боксы затронутых этажей. `placement_groups` использует `pipe_groups` и `merge_geometry` для сечений до ЗНП, затем для итоговых объёмов до устранения пересечений. В `BoxPlacer.place` передаётся готовый бокс.
- `run(doc, routes, symbol, settings, progress, workset, link=None, draft=None)` возвращает `Result` с созданными, обновлёнными, оставленными без изменений боксами и ошибками. `BoxPlacer.apply_geometry` проверяет параметры размеров экземпляра или типа. Ручной режим записывает через `opening_tasks_storage` привязку с ролью `coordination` и позицию, а в текстовый параметр экземпляра — позицию. `coordination_key` сопоставляет оригинал с участком, конструкцией и экземпляром связи. Роль `draft`, выдача и реестр остаются в ВИС.
- `tray_boxes_settings.py` сохраняет параметры команды отдельно в `LowLifeTrayBoxes_settings.json`. Выбор модели `box_source_model` допускает `SOURCE_HOST`, `SOURCE_ALL` или имя файла загруженной связи.

## pnotes/ (отдельный пакет рядом с `lowlife/`) — «Заметки по проекту»
Панель `Notes.panel` (кнопки «Заметка», «Сводка», «Настройка») и напоминания
в конце `hooks/doc-opened.py`. Заметки хранятся в общей Google Таблице через
веб-приложение Apps Script (`docs/notes/Code.gs`), подробности и установка —
`docs/notes-panel.md`. Импорт: `from pnotes import ui` / `from pnotes import core`.

- `pnotes/core.py` — без окон: подключение (`load_config`/`save_user_config`/
  `is_configured`; адрес и токен — `%APPDATA%\pyRevit\ProjectNotes\config.json`,
  необязательный общий `config.json` в корне расширения, не коммитится),
  `call(action, payload)` — POST JSON в Apps Script через `HttpWebRequest`
  (`ApiError` с понятным текстом), настройки команды с листа «Настройки»
  (`get_settings` с локальным кэшем, `save_mapping`), «Сведения о проекте»
  (`list_project_params`, `read_param` по ссылке «Имя [BUILTIN]» или имени,
  `file_key` — имя файла центральной модели), `view_label`/`find_view` (подпись
  вида или листа в заметке и обратный поиск), `get_context` (код/название
  проекта, вид, выбор, автор), заметки (`new_note`, `add_note` — сначала в
  локальную очередь `queue.json`, потом отправка; `flush_queue`, `load_notes`
  с кэшем на случай отсутствия связи, `set_status`, `update_note` — правка полей, `set_answer` — столбец
  «Решение»), фильтры (`is_overdue`, `is_mine`, `reminders`, `is_question`/
  `needs_answer` — вопрос без ответа нельзя закрыть, то же правило в `Code.gs`).
- `pnotes/ui.py` — WPF-окна `NoteWindow`, `SummaryWindow` (также режим
  напоминаний), `AnswerWindow` (ответ / решение), `SetupWindow` (разметка в `pnotes/xaml/*.xaml`) и точки входа
  кнопок/хука: `run_new_note(uidoc)`, `run_summary(uidoc)`, `run_setup(doc)`,
  `run_open_reminders(doc)` (раз за сеанс Revit на проект, без сети — молча выходит).
- `pnotes/usage.py` — статистика запусков кнопок: `install(uiapp)` (из `hooks/app-init.py`) подписывается
  на `ComponentManager.ItemExecuted` (одна подписка на процесс, ключ в AppDomain; после перезагрузки pyRevit
  заменяется) и дописывает запуск кнопки LowLife в `%APPDATA%\pyRevit\LowLifeUsage\queue.json`;
  `record_entry(uiapp, entry)` — запуск из «Поиска» (PostCommand клика по ленте не даёт).
  Накопленное уходит пачками в фоне (`send_detached`/`flush_queue`, действие `usage` веб-приложения
  обратной связи, лист «Запуски»). `is_enabled()`/`set_enabled(value)` — галочка в окне «О программе».
  Чистая логика — `lowlife/usage_core.py` (`parse_item_id`, `find_entry`, `new_event`, `should_flush`,
  `batch_id`, `trim_queue`, `is_duplicate`; тесты `tests/test_usage_core.py`).
- `pnotes/feedback.py` — кнопка «Обратная связь» (`_Themes.panel/Feedback`, панель LowLife):
  `FeedbackWindow` (панель → кнопка из `lowlife.ribbon_catalog` → проблема/предложение →
  описание, разметка `xaml/feedback.xaml`), `run(uiapp)`. Отправка — `core._post` на
  `FEEDBACK_URL` (отдельная таблица автора, `docs/feedback/Code.gs`, только запись;
  личный адрес для проверки — `%APPDATA%\pyRevit\LowLifeFeedback\config.json`),
  сначала в локальную очередь `queue.json`, потом `flush_queue`. Ответы автора: каждое
  сообщение остаётся в `sent.json`; `fetch_replies()` (действие `replies` по ID своих
  сообщений) вписывает статус и ответ, вкладка «Мои сообщения» их показывает;
  `check_replies_detached()` (хуки `app-init`/`doc-opened`, не чаще раза в
  `feedback_core.CHECK_HOURS` часов) проверяет в фоне и досылает неотправленное,
  `notify_unread()` — уведомление о непрочитанном ответе (без сети). Чистая логика —
  `lowlife/feedback_core.py` (тесты `tests/test_feedback_core.py`). Подробности —
  `docs/feedback-panel.md`.

## link_views.py / link_views_dialog.py

Кнопка `Tools.panel/LinkViews` («Выбрать виды для связанных моделей»), Revit 2024+: настройка нескольких
экземпляров связей отдельно для каждого выбранного основного вида. `availability(doc, view)` объясняет
ограничения API, вида и шаблона; `collect_rows` возвращает связи, текущее отображение
и доступные виды того же типа; `link_views_dialog.show(host_views, rows_by_host)` возвращает
`[(host_view, [(RevitLinkInstance, View)])]` или `None` при отмене.
В окне отдельные блоки основных видов и копирование отмеченных назначений на другие виды.
`apply_assignments(doc, assignments)`
проверяет набор и сам открывает единую транзакцию с полным откатом при ошибке.
Настройки пишутся на экземпляры, с сохранением прочих свойств существующих
переопределений; типы связей и документы связей не изменяются.
Тесты без Revit — `tests/test_link_views.py`; ручная проверка — [инструкция](../docs/link-views.md).

## link_worksets.py / link_worksets_dialog.py

Кнопка `Tools.panel/LinkWorksets` («Рабочие наборы связей») открывает одно окно
с загруженными связями и флажками пользовательских рабочих наборов (открыт/закрыт).
`collect_rows(doc)` объединяет экземпляры по типу связи; `restriction(link_type)`
объясняет ограничения перезагрузки; `source(link_type)` сохраняет исходный абсолютный
ModelPath или ExternalResourceReference. `apply(doc, choices, progress=None)`
перезагружает только изменённые типы через `LoadFrom`, без транзакции, и возвращает
`(changed_names, errors)`: частичный успех не откатывается. Документы связей не сохраняются.
Перезагрузка очищает Undo Revit; окно предупреждает об этом до применения.
Вложенные связи, связи в нескольких открытых проектах и несохранённые изменения
общих координат блокируются с объяснением. Поиск и массовые действия работают
по видимым строкам; скрытые поиском состояния сохраняются.
Переиспользованы `linked_elements.loaded_links`, `cable_tray.find_worksets`,
`link_views.safe_name`, `text_search.matches`, `i18n.tr`.
Тесты — `tests/test_link_worksets.py`; ручная проверка — в `docs/link-worksets.md`.

## Куда добавлять новое

- Новый хелпер, полезный **вне зависимости от дисциплины** (геометрия, параметры, UI) → существующий общий модуль (`geometry.py`, `params.py`, `selection.py`) или новый общий модуль рядом с ними.
- Логика, специфичная **для одной дисциплины/панели** (СКС, потом — например, ОПС/СБ) → отдельный модуль по образцу `scs.py` (например `fire_alarm.py`, `security.py`).
- Скрипт кнопки (`script.py`) должен остаться последовательностью вызовов этих функций, без копирования их тел.


## link_hide_core.py / link_hide.py / link_hide_settings.py

«Скрыть в связи» (`Tools.panel/HideLinkedElements`, Revit 2024+):
пользовательское текстовое условие по семейству, типу, параметру или рабочему
набору, выбор экземпляров связей и категорий, просмотр совпадений перед скрытием.
`link_hide_core` — проверка условия и сравнение без Revit; `link_hide` — сбор
элементов связей на текущем виде, чтение параметров и постановка штатной команды
`HideElements` в очередь через ссылки `CreateLinkReference`/`SetReferences`.
`link_hide_settings.SETTINGS` — общий `TextSettings`, JSON
`LowLifeLinkHide_settings.json`. Это разовое скрытие, не живой фильтр; документы
связей не изменяются. Тесты — `tests/test_link_hide.py`, инструкция и ручная
проверка — [docs/hide-linked-elements.md](../docs/hide-linked-elements.md).

## Подсчёт прокладки

`route_quantities.py` — разбор обозначений труб и лотков и суммирование длин
по комплекту электрических цепей; `route_quantities_settings.py` — три имени
текстовых параметров (комплект, прокладка с запасом, прокладка без запаса).
Кнопка «Подсчёт прокладки» на панели «Кабели» показывает две независимые
ведомости в окне pyRevit; Shift+клик открывает настройки. Размеры лотков
объединяются, размеры труб считаются отдельно. Поддерживаются десятичные
точка и запятая, формат `ПВХл20-12,5`. Числа берутся из текста как метры,
геометрия цепей и модель не изменяются. Отдельный счётчик показывает
заполненные цепи без единого распознанного обозначения; неизвестный текст
не входит в итог. Чистая логика покрыта `tests/test_route_quantities.py`.


## grid_dimensions.py / grid_dimensions_settings.py

«Размеры осей» (`Tools.panel/DimensionGrids`): автоматический сбор прямых осей текущей модели на плане по маске имени (`*`, `?`, диапазоны `[]`, альтернативы через `;`). `collect_groups` использует координаты вида и видовые концы осей, разделяет параллельные направления; дуги пропускаются. `GridGroup.chain` сортирует по положению, `extremes` — по естественному порядку маркировки (2 < 10). `create_dimensions` создаёт цепочки и общие размеры в транзакции. Настройки `TextSettings`: `LowLifeGridDimensions_settings.json`, маска, отступ цепочки и общего размера; Shift+клик. Маски и геометрия покрыты `tests/test_grid_dimensions.py`.

## Огнезащитные короба

`lowlife/fire_boxes_core.py` — расчёт сечений FIREBOX/ОСК, компоновка
внутренних лотков, проверка габаритов и геометрия пересечения смещённых осей.
`fire_boxes_settings.py` — локальные настройки через `JsonStore`.
`fire_boxes_ui.py` — редактор с общей вкладкой «Короб и лотки»: конструкция,
огнестойкость, компоновка, отдельные тип, ширина и высота каждого лотка в одной
строке и монтажные зазоры. Вкладка «Настройки» содержит рабочие наборы, отметку
оси, тип короба, систему воздуховода и имена параметров. `show` открывает общую
вкладку первой; существующие `field`, `combo`, `workset_field`, `rebuild_rows`
используются повторно, новые функции не добавлены.
`fire_boxes_diagram.py` — разрез в масштабе
с панелями, лотками, шпильками, траверсами и размерами по АТР FIREBOX и
ОСК-90/150/180; координаты совпадают с построением в модели.
Мнемосхема показывает габариты, стенки, размеры в свету, строки и промежутки,
боковые/вертикальные зазоры, цепочки «стенка — ось шпильки — лоток», шаг осей,
высоту каркаса и размеры траверс. Используются существующие `horizontal`,
`vertical`, `rectangle`; `horizontal` расширена аргументом положения подписи.
FIREBOX — одно свободное пространство с `firebox_width_mm`/`firebox_height_mm`;
`layout` использует внутренний расчётный прямоугольник без типов/ярусов лотков.
`normalize` переносит старый габарит с запасом в новые поля, сохраняя состав ОСК.
`description` пишет размер кабельного пространства, `add_trays` отклоняет FIREBOX.
Обратное построение по лоткам обновляет поля пространства по фактическому габариту.
Для FIREBOX `mounting_section` добавляет к данным разреза наружные шпильки М12
и траверсу 30×30 мм по А7-ФБ, листы 3–5. От наружной ширины X считаются
минимальные расстояние между осями X + 70 и длина траверсы X + 140 мм.
`draw` использует общие для ОСК и FIREBOX `rods`, `crossbars`, `crossbar_length`
и `crossbar_height`. Регулировка боковых расстояний доступна только для ОСК.
Подвес FIREBOX не меняет габарит короба и не создаётся в модели.
ОСК-150 — по АТР А5-ОСК150 (листы 2–4, 9): стенка 35 мм (25 + 10),
каркас днища 50 мм, траверса 30 мм, дополнительная шпилька при ширине >1200 мм.
`fire_boxes_core.OSK_MOUNTING` хранит параметры подвесов для всех поддержанных
ОСК; `layout` и `mounting_section` используют одну таблицу. Для EI 150 авторазмеры
дают прибавки 200/220 мм. Боковой зазор 65 мм отмечен звёздочкой в АТР.
Нижний отступ 50 мм включает встроенную траверсу (лист 5, разрез 2–2).
Сверху принято 100 мм.
`ratings`, `allowances`, `layout`, `mounting_section`, `fits` и `description`
расширены без отдельной реализации расчёта EI 150.
`fire_boxes.py` — построение трассы короба, внутренних лотков и деталей, обратная операция `add_boxes` создаёт короб по выбранным лоткам,
признак Да/Нет, примечание, Extensible Storage и защита от повторной вставки.
Перед записью `fire_boxes.editable_marks` проверяет только изменяемые элементы через `params.worksharing_conflict(doc, element)`. Эта общая проверка для ОКК и орфографии возвращает `owned`, `updated`, `deleted` или `None`. В отчёте ОКК функция `_mark_summary` группирует пропущенные ID по причине.

`mark_targets(doc, settings, progress=None, list_trays=False)` проверяет всю модель через `overlaps_volume` и возвращает пары (элемент, новое значение) для изменившихся отметок ОКК. При `list_trays=True` возвращает все пересекающие короб лотки без чтения флажков. Кандидатов без объёмной геометрии пропускает без изменения флажка и без вывода в отчёт. Геометрия самого короба обязательна.

При сбое булевой операции обе команды ОКК повторяют проверку на одинаково увеличенных в 10 раз временных копиях тел (`retry_scaled=True`). Если и она не удалась, запись не начинается. `select_enclosed_trays(uidoc, hits)` передаёт снимок ID, типов и UniqueId в немодальное окно `fire_box_tray_window.TrayWindow`. Оно использует `ui_theme.settings_window`, `ui_theme.set_rows`, `text_search.matches` и `opening_tasks_window.SelectionHandler` для выделения через ExternalEvent. Повторный запуск заменяет окно и освобождает старое событие.
`fire_boxes.run` открывает настройки перед моделированием; ОК запускает команду,
отмена и Shift+клик не запускают моделирование.
`fire_boxes_placement.start(doc, uidoc, settings)` — асинхронный запуск штатного
моделирования через Create Similar: временный образец передаёт рассчитанное сечение
и отметку, документный `IUpdater` записывает настройки новым участкам и деталям.
При повторном запуске вместо образца использует последний созданный участок
после проверки параметров и ориентации; в кэше хранится только UID, обхода модели нет.
После выхода из команды отключает события/updater и удаляет образец.
Руководство: [docs/fire-enclosures.md](../docs/fire-enclosures.md).

### Opening tasks (VIS → KR / AR)

`opening_tasks_core.py` — versioned issue/withdrawal snapshots, comparison, merge geometry.
`opening_tasks_mep.py` — trays/ducts/pipes/conduits envelope adapter for `tray_boxes` geometry.
`opening_tasks_storage.py` — JSON parameter writes and model DataStorage/Extensible Storage.
`opening_tasks_revit.py` — draft placement, publication, native KR openings and VIS confirmations.
`tray_boxes.placement_groups` groups all supported MEP crossings per host, link and resolved level.
`_Source.wall_openings` caches rectangular Revit openings and door heads from
`parking_marks.solid_faces` and generating door IDs in host coordinates transformed into the active model.
`tray_boxes_core.opening_alignment_warning` checks the final width and bottom elevation
within a 1,000 mm horizontal edge gap. It returns only a warning and never adjusts the box.
Placement stores conflicts on each managed box for partial plan refreshes.
`opening_tasks_neighbors.kr_review` builds `tray_boxes_core.KRRules` for walls and
slabs of links identified by the KR title token. Calculations use millimetres
along the opening axes relative to its center. The rules add clearance checks,
preferred wall positions, projected support zones and review messages only.
`suggest_move` combines these boundaries with `detector_access_core.ring_offsets`.
`proposed_move` checks the original host and calls `check_sources` with a
translated envelope in each source frame. `coordination_plans._guidance` uses
the plan frame, `detector_access._arrow` and `envelope_loop` for the target,
then passes the same text to the leader layout and coordination report.
`MoveRoutes` checks proposed positions only, using `tray_boxes.sources` for the
active document and every loaded link instance, independent of host selection.
It combines `detector_access.OBSTACLE_CATEGORIES` with the layers and fabrication
categories shared with tray bypass validation. `_other_routes` skips the original
`source_ids` and their layers only in the active model. The link shortlist
covers the box half-diagonal plus 1 m and is rebuilt outside that margin.
`check_sources` checks the exact candidate using strict solids and link-local
offsets. An unreadable solid disqualifies that candidate.
`opening_tasks_core.MoveTargets` indexes accepted destinations in model mm with
`slab_marks_core.BoxGrid`. Grouping and reservations share the oriented
separating-axis test. Reservations also compare heights and enforce peer
spacing with `opening_rect` and `KRRules.peer_gap` on a common KR host.
`coordination_plans.refresh` replaces the current plan's `targets` in the
same subtransaction as its annotations. Other plans retain their targets,
including those in other modes. Legacy plans acquire targets on refresh.
Only plan-owned labels and detail curves are replaced on refresh.
See [scope and limitations](../docs/en/tray-opening-boxes.md).
`opening_tasks_core.pipe_groups` projects EIR rectangles to the host face and uses
`parking_marks_core.group_boxes` for connected components. `merge_geometry` supplies
the envelope before ZNP. After sizing, repeat with `volumes=True` to enclose intersecting solids without applying ZNP twice. Placement opts into `rotate_floors` to test both sets of
rectangle axes before grouping and to project the group into its first member's frame. Only final sizing enables `rotate_walls`. Where level mappings differ at the same structural elevation, `Resolver.resolve` probes the merged center.
Explicit merging of issued tasks keeps the original orientation check. `source_ids` reads legacy source_uid and grouped source_uids.
`opening_levels_core.level_pairs` parses per-model exact level overrides before mask matching.
`opening_tasks_settings.py` / `opening_tasks_ui.py` — scoped settings and three role windows.
`opening_tasks_core.model_id` uses the central GUID on Revit Server. For file-based
worksharing it passes the central path to `engineering_revit.profile_token` so local
copies and links match. Standalone files keep their local path key.
`model_paths.central_model_path` reads the native ModelPath and `model_paths.model_path`
resolves the display path for both opening tasks and project notes.
`opening_tasks_review.record_review` records agreement or a neutral comment.
`events` and `timeline` join issue, decision, confirmation and comment history by source and GUID.
`opening_tasks_revit.project_review` reads each loaded document once for
`opening_tasks_summary`, the read-only lead engineer report.
See [workflow](../docs/opening-tasks.md).

### opening_tasks_journal.py

Automatic Google journal publication after committed VIS/KR/AR decisions. Durable
local queue preserves release order and retries silently every minute through
a process-wide .NET timer, independent of task windows. Startup/document hooks
resume queued deliveries. Background JsonStore writes suppress alerts. The on-demand
status reads the queue under the same lock and reports session enqueue failures per
project/model/role; it does not contact Google. Pure project/model
snapshot assembly plus lazy Windows DPAPI credential storage through a non-shared
JsonStore. Connection settings are available to every user and stored in their Windows profile; Apps Script separately enforces
department token grants across projects (legacy project/model grants remain supported).
`discover_connection` uses the shared request transport to obtain department and role
from the token; installers ask only for URL and token. Captures Revit data in ExternalEvent and sends it
on a background .NET thread. Server and provisioning: docs/opening-journal/.

### opening_tasks_parts.py

Google catalog cache and model/role-scoped selection for НЧ/ПЧ and building/section
labels. Loads the authenticated project's catalog asynchronously, reuses cached
choices offline and validates placement/release selections. Project Information
uses the shared params.read_project_parameter reader and its own parameter setting.

### opening_tasks_browser.py / opening_tasks_window.py

Окно ВИС остаётся видимым при вызове ExternalEvent. Пока есть активная команда,
dispatch блокирует только содержимое окна, а on_closing защищает событие от
освобождения до завершения обработки. finish_action восстанавливает доступ
после выполнения, ошибки или отказа Revit принять команду. КР и АР сохраняют
прежний режим скрытия.

`select_rows` excludes missing VIS boxes unless `include_removed` is set.
`TaskWindow.update_filters` scopes both filter options and displayed rows without
changing the issue history used by the journal. Window references are shared
by role across pyRevit engines. Reopening VIS refreshes the current model.

### opening_levels.py / opening_levels_core.py

`issue_stage` classifies VIS-local wall centres against project zero and KR slab
levels with the first-floor exception. `opening_tasks_ui.choose_stage` counts
boxes or plans. `box_revisions.stage_plans` scopes snapshots and keeps the
other stage intact during freeze. `export_plans` uses `hide_excluded` in a
rolled-back transaction group for mixed plans and delegates to `export_task_dwgs`.

`opening_tasks_ui.place_drafts` serves both the VIS window and the Tools shortcut.
`tray_boxes.scope_bounds` aligns the crossing test with the Revit scope edges.
The automatic stage filter uses the merged opening, including ZNP.
`snapshot_item` records issued VIS geometry in the same transaction as the release.
`issued_plans` reads that history by building and level instead of using DWG as
a revision baseline. `opening_tasks_revit.linked_geometry` also handles older
issues in recipient coordinates. Only the revision command advances KR revisions.

Shared box-level resolver for VIS/KR/AR tasks and tray boxes. Pierced floor level
or downward solid intersection with floors/foundations from the same selected source.
Assigned source level names are parsed by the existing shared mask from
`level_views_settings.level_template()` (View Range settings, with the existing
Family Section fallback). The existing mapping remains primary. Only if it fails, an identity-only fallback
uses building/floor from that mask, preferring an AR level without an auxiliary
comment. That fallback ignores elevation and normalizes numeric zero padding.
Successful primary choices are retained. Missing/ambiguous identity matches fail
explicitly rather than assigning a different floor.
Unassigned support levels still use the actual surface hit elevation; ties fail. The opening height never replaces the host elevation.
Checks and updates actual instance level while preserving position; provenance
enters task JSON and level corrections participate in reissue detection.

Opening box placement reuses level_assign.create_on_level / assign_by_param.
Opening level rays reuse slab_marks.SlabProbe with optional sources/categories
scope and floor_hits_below. Defaults for existing detector tools are unchanged.

Opening task catalog loading and connection verification both reuse
background.in_background with a dedicated cloud_io.Transport. Attached requests are cancellable; the periodic
journal sender remains detached and silent when windows close.


### cloud_io.py / background.py

Shared HTTP transport, ASCII-safe JSON encoding, AppDomainLock and UI background
worker extracted from the existing Notes implementation. Notes keeps compatible
adapters; opening tasks uses its own transport and credentials with no pnotes
imports. Cancellation state is isolated between the tools. CLR imports are lazy.


`slab_marks.SlabProbe.floor_hits_below` verifies floor contour misses using
the cached solid intersection on the same vertical, within the existing source
scope. The fallback also includes a ray origin inside a slab; `_sloped_hits`
keeps its original behaviour unless `include_inside=True` is explicitly passed.


`opening_tasks_views.highlight(uidoc, role, project, rows)` resolves selected
VIS boxes or KR/AR receipt opening IDs. With `coordination=True` the VIS button
uses `coordination_plans.managed_plans` to match original coordination plans by
mode and box membership, then verifies visibility. Other callers retain control
views and previews. The command selects and zooms without creating a view.

`opening_tasks_manifest.vis_context(rows)` determines VIS actions for the entire
selection from issue and review states. `opening_tasks_views.show_remark_group`
expands a group from the unfiltered table and calls `highlight` for one split
plan. It shares `coordination_plans.vis_plan_members` with remark annotations.
On these plans only the note is colored, preserving the box clash overrides.
`coordination_plans.report_pages` uses the same geometric checks as placement
in read-only mode. It calls `box_report.pages_for` for existing wall and slab
plans and leaves optional KR review, relocation and plan creation separate.

`opening_tasks_core.in_primary_model` checks Revit design option membership
for VIS–KR selection, grouping, local MEP obstacles and issue validation.
Recalculation may drop secondary routes from a shared draft while preserving its
identity. A partial selection of the remaining routes still blocks replacement.
`pick_routes` stores selected VIS level IDs for this run only. `placement_groups`
checks each mapped crossing before grouping. `opening_tasks_browser.search_text`
caches marks, Revit IDs and task metadata after recipient feedback is merged.


Opening task window refresh reuses each box metadata and geometry result within
one refresh. Recipient state is evaluated once per row; VIS feedback reads only
needed linked models, once per linked model, and accepts a preloaded local registry.
Search text is built after feedback during refresh, not on every keystroke.
No model-derived data is retained across refreshes. Preselected KR/AR actions reuse
records revalidated by the ExternalEvent handler instead of rebuilding the picker.


Inclined VIS passage envelopes reuse `tray_boxes_core.wall_box` (`section_x`) and
`floor_box` (`allow_sloped`), sharing `_oblique_spans` for section projection and
through-thickness drift. The MEP adapter retains connector BasisX and round shape
with insulation. Calculation is constant-size vector algebra, without boolean
Revit operations. Legacy tray calls preserve their old slope checks. VIS supports
rolled rectangular sections; slanted walls are rejected before issuance because
the current native-opening creation path cannot cut them.


### opening_tasks_remarks.py / opening_tasks_remark_views.py

Pure grouped-review decisions: `create` copies the registry and assigns one
receiver/project-scoped number and GUID across selected task keys/revisions.
Preserves existing merged-opening receipts and requires selecting all members.
`latest_by_task`, `state` and `group_state` retain history and distinguish correction,
reissued review, acceptance and withdrawal. `recipient_feedback` validates group
opening geometry with a per-refresh cache.

`sync` reconciles labelled leader notes and overrides on tool-owned VIS control
views. Uses `tag_layout.find_clusters` and `layout`; stores only owned note UIDs,
override references, members and a fingerprint in the model registry. Missing
receiver links preserve affected prior labels. Unchanged fingerprints skip model
edits. Unlocked managed isometric 3D views are locked for TextNotes; annotation
errors are reported without preventing the table from refreshing.

### model_filter_revit.py / model_filter_panel.py / model_filter_settings.py

«Фильтр наборов и связей» переиспользует `datum_filter_panel.FilterDefinition`, WPF/XAML,
`datum_filter_core.group_datums`, `selection_targets`, `visibility_changes`, `MaskField`,
`datum_filter_presets` (настраиваемые ключи масок, независимые ключи разделов),
`datum_filter_revit.live_items` и общую транзакцию `set_visibility`.
`snapshot` собирает рабочие наборы через `cable_tray.find_worksets` и все экземпляры Revit-связей,
включая незагруженные (поэтому `loaded_links` для этого списка не подходит).
Глобальная видимость наследуется через `WorksetDefaultVisibilitySettings`;
`link_views.template_controls` проверяет управление шаблоном. Рабочие наборы меняются через
`View.SetWorksetVisibility`, экземпляры связей — Hide/UnhideElements за одну транзакцию.
`_template_controls_worksets` учитывает временные свойства вида при чтении
и повторно перед записью. В этом режиме источником видимости служит сам вид.
Панель имеет собственный GUID и `JsonStore` в `LowLifeModelFilter_settings.json`.

### workset_manager_core.py / workset_manager.py / workset_manager_dialog.py

Редактор правил из панели фильтра: создание, переименование, перенос экземпляров между наборами.
`core.normalize_rules` проверяет импорт/ввод, `core.plan` строит последовательный план.
Маски повторно используют `datum_filter_core.compile_mask`; подстановка назначения —
`name_mask.render_mask` (`{1}` — полное исходное имя, `{2}` — первая захваченная часть).
`prepare` проверяет наборы и доступность элементов и моделирует цепочки переносов без записи;
`apply` сравнивает актуальный план с просмотренным и выполняет всё одной транзакцией с откатом.
Назначение набора — существующая `fire_boxes.assign_workset`; имена наборов из связей —
`link_worksets.collect_rows`; хранение — `settings_core.JsonStore`; JSON-перенос —
`settings_transfer.add_transfer_buttons`; поиск — `text_search.matches`, списки — `select_list`.
Новые адаптеры нужны для Workset API и предварительного планирования: существующий фильтр
осей управляет только скрытием элементов, а `link_worksets` перезагружает связи.
Тесты: `test_model_filter.py`, `test_workset_manager.py`. Ручные сценарии — [инструкция](../docs/model-filter.md).

### datum_filter_core.py / datum_filter_revit.py / datum_filter_panel.py / datum_filter_presets.py

«Фильтр осей и уровней» — закрепляемая немодальная панель в «Инструментах».
Обычные виды показывают оси текущей модели, 3D — уровни. Галочка снимает
индивидуальное скрытие, снятая галочка скрывает группу только на текущем виде.
Смешанная группа отмечена серым квадратом; первый щелчок показывает всю группу.
Категории, шаблоны, обрезка и элементы связей не изменяются.
Ctrl+клик добавляет группы к выделению (подсветка), Shift+клик выделяет
диапазон от последней нажатой — действие применяется ко всем выделенным
за одну транзакцию (`datum_filter_core.selection_targets` работает по
отображаемым строкам, поиск не ломает диапазоны).

Кнопка «На виды…» переносит текущие маски и видимость групп на выбранные
виды модели: список видов с поиском (`select_list.select_views`), на каждом
виде группы собираются заново по маскам и выставляются через
`datum_filter_revit.apply_visibility_map` вне зависимости от того, открыт
вид сейчас или нет.

Shift+клик или «Настройки» задают две независимые маски полного имени:
`*` — любой текст, `?` — символ, `{корпус}_{секция}_*` — группировка по
частям в скобках. Любые непустые уникальные названия частей допустимы.
Без скобок каждое совпавшее имя — отдельная строка; вне маски элементы
не меняются. Поиск действует по группам и полным именам элементов.

Пользовательские группы настроек (пресеты) хранятся отдельно для каждой
модели в `LowLifeDatumFilter_settings.json` (ключ `presets`, модель — по
полному пути файла, иначе по имени): имя, маски осей/уровней и видимость
групп по именам. Выбор в списке панели сразу переключает маски и выставляет
сохранённую видимость на текущем виде (одна транзакция,
`datum_filter_revit.apply_visibility_map`); «Сохранить»/«Сохранить как…»
запоминают текущие маски и видимость групп, «Удалить» убирает группу без
изменения видов. Чистая логика — `datum_filter_presets.py` (нормализация,
запись/удаление, `plan_changes` повторно использует
`datum_filter_core.visibility_changes`), тесты — `tests/test_datum_filter.py`.

`startup.py` регистрирует скрытую панель, кнопка открывает её. Провайдер
и обработчики хранятся в AppDomain между движками/Reload pyRevit; изменения
кода самой панели и первая установка требуют перезапуска Revit. Все действия WPF проходят через
ExternalEvent с проверкой документа и вида; Idling обновляет видимую панель
после смены вида, изменений модели и Undo. Настройки: `TextSettings`,
`LowLifeDatumFilter_settings.json`. Чистая логика — `tests/test_datum_filter.py`.
Сбор осей и уровней использует существующие `link_datums.collect_grids` /
`collect_levels`, сортировка — `link_datums_core.natural_key`; настройки,
поиск и перевод — `settings_core`, `text_search` и `xaml_i18n` / `i18n`.


`tray_boxes._host_categories(settings, include_roofs=True)` is used by both placement commands. `_Source.horizontal_host` caches the flat-slab
fast path. `fit_vertical_host` clips source solids with the final vertical opening
prism after EIR/ZNP and disposes transient geometry; VIS requires vertical routes for non-flat hosts. It updates box Z extent/center without rotating it along the roof slope.
`geometry.get_element_level` falls back to the built-in roof base/reference level. Native
Floor/RoofBase openings use NewOpening(..., False), explicitly vertical as documented
by Autodesk; KR plan ranges include accepted roof hosts.


Opening control compatibility: `opening_tasks_focus` reuses
`loi_check._unhide_all(doc, view)` (element `IsHidden(view)`, not a
nonexistent View.GetHiddenElementIds) for both dedicated previews.
`opening_tasks_views.build` checks filterable parameters for each category;
family-only parameters fall back to selection filters via the existing
`loi_check._selection_filter`. `sync_selection_filters(doc, settings, registry=None)`
refreshes only these saved selections once per placement/issue/withdrawal batch,
without rebuilding views or touching other projects. This batch helper is needed
because selection filters do not evaluate parameter changes themselves. A schedule
failure rolls back only its subtransaction, preserving graphical control views.


`opening_tasks_visibility.configure(doc, view, elements, structures=False, cache=None, source_ids=None)`
configures owned control views: boxes only in general 3D, structures and openings
on control plans/sections. Reuses `loi_check._hide_other_categories`,
`_keep_with_nested` and `_hide_by_filter` to exclude unrelated families in the
same category and keep nested box geometry. Views are excluded before checking
hideability. `structural_categories` is shared with the dedicated box preview.


Opening schedules filter by a nonempty dedicated issue status after checking
`ScheduleDefinition.CanFilterByValue`, not by substring search in multiline
JSON. The JSON column remains hidden. The status parameter must be a normal
(single-line) schedulable text instance parameter; no extra parameters are added.


Opening preview performance: `opening_tasks_visibility.isolate_preview(doc, view, elements, crop)`
uses a native bounding-box query within the active section box and the existing
`_hide_by_filter` selection filter. It keeps nested components via `_keep_with_nested`.
It does not convert temporary isolation across the whole document.
`configure(..., cache=None)` uses a native multicategory collector and a
build-scoped cache for repeated control views. No cache survives the command.
Previews save the registry only when registering a new view and use existing
`route_preview.zoom_to_fit_points` with the known crop instead of redundant
RefreshActiveView/ZoomToFit. Control views use shading with edges and explicitly
visible solid status fills.


For coordination plans, `source_ids` retains each explicit host instance.
The build cache adds loaded AR/KR instances selected by
`tray_boxes_core.is_architecture_or_structure_model`, the same title-token
test used by tray bypass routing. This only broadens display. Placement,
task ownership and neighbor checks keep their original source sets.

`opening_tasks_visibility.transparent_structures(doc, view, links=None, categories=None)` unifies
structural category and link-instance transparency at 70% across control plans,
sections, structural source views and focused previews. Existing override settings
are preserved; box overrides are untouched. `configure` shares a native link
collector snapshot through its build-scoped cache. General box-only 3D views
keep structural categories hidden.


Focused preview graphics are versioned in the existing view ExtensibleStorage
(`role=box_preview`). Reopening the same box updates its crop and bounded
isolation, skipping category, link, fill and transparency assignments when
the owner/source/link/structural-view identity has not changed. No process-wide
cache or new storage schema is introduced.


`opening_tasks_neighbors.check(doc, elements)` is an on-demand, read-only check
of final box dimensions against neighboring walls in the selected host link.
It reuses `opening_tasks_revit.host_geometry` for current size/orientation and
link coordinates, `tray_boxes._solids` for cached wall bodies and existing
bounding-box helpers. `envelope_solid(g)` creates the logical sized box because
a family may contain only symbolic lines or arbitrary nested geometry. A native
bounds filter precedes exact positive-volume intersection; original host and
face-only contact are excluded. Transient solids are disposed. `run(uidoc)`
shows a separate searchable selection list with box and neighboring-wall IDs;
unloaded links and geometry failures are reported separately. No new parameters
or background checks are introduced.


`opening_tasks_revit.delete_boxes(doc, elements)` validates original local task
identity before one native batch deletion, inside the caller's transaction.
Other existing schematic deletion helpers suppress failures and lack ownership
validation, so they cannot safely serve this workflow. Issued registry snapshots
are never deleted. `opening_tasks_ui.delete_boxes_from_list` goes directly to exact-ID confirmation
for preselected table rows; only an empty selection opens the existing `choose`
list. Cancellation does not write.

Repeated focused preview resolves its view directly through the optional
`preview_uid` in existing box ExtensibleStorage. Legacy registry mappings remain
a fallback and are preserved; the full issued-task registry is not read on
the direct-reference path. No new Revit parameter or storage schema is needed.


Opening control cleanup hides annotation categories explicitly while retaining
OST_TextNotes for generated group remarks. Grids, levels, section/elevation
markers, scope boxes and section-box boundaries are excluded. General 3D views
reuse `opening_tasks_kr_views.projected_box` with actual box bounds and a 500 mm
margin, so status views frame only matching boxes instead of the whole model.


Preview schema recovery: view configuration uses `schema=opening_tasks_core.VERSION`
separately from its graphic `version`. `opening_tasks_storage.read` treats only
the known legacy `box_preview/version=2` record without schema as unconfigured;
focus rebuilds it using the existing view. Other invalid schemas still raise.
`write` rejects incompatible/missing schema before mutating ExtensibleStorage,
without reparsing valid large registry payloads.


`opening_tasks_schedule.build` extracts the former per-category schedule builder
into one model-wide itemized register. It reuses `loi_check._schedulable_index`,
`_first_by_bips`, `_add_field` and existing view naming. One row remains per box,
with dimensions/status/count, optional issue fields and native totals. JSON
is neither required by the schedule nor displayed. The caller isolates failures
in a subtransaction and retains control views.

`tray_boxes_result.show(..., preflight=False, initial_increase=0)` now supports
a before-placement mode using the same diagram and EIR/ZNP logic, with an
explicitly illustrative section and cancel/continue actions. The legacy result
dialog keeps its default behaviour. `opening_tasks_ui.pick_routes(settings)`
adds a scope selector before reusing `selected_elements`/`RouteSelectionFilter`
for manual selection; whole-project and scope modes use native category/bounds
filters. No existing scope-box selection implementation was found to reuse.
Selected bounds are runtime-only settings; final opening centers are checked
before creating/updating a box. No new model parameter is introduced.


Intersection batch optimization: `slab_marks_core.BoxGrid.overlapping(bbox)`
extends the existing XY bounds grid with rectangle queries, retaining insertion
order and avoiding duplicates. Giant bounds use an overflow list rather than
millions of cells; very broad queries fall back to a finite bounds scan. Existing
`at(x,y)` semantics are preserved.

`tray_boxes._Source.hosts(categories, outline)` keeps native Revit bounding queries
for the first 127 requests per category set, then builds one command-local BoxGrid
of host bounds for large batches, with an additional Z-overlap check. Source/link
coordinates and category sets remain separate. Solid geometry is still read only
for candidates and cached by the existing `_Source.solids`; exact
`Solid.IntersectWithCurve` remains unchanged. Per-route intersection options are
reused, and temporary hits/segments/options are disposed. No persistent cache or
geometry approximation is introduced. VIS placement reads issued tasks once per
batch instead of once per box; progress updates are throttled to about 100 steps.


`LevelNameTemplate.parse(name, with_discipline=False)` preserves the old
three-item result; optional discipline output reuses the same compiled mask.
Opening provenance records the assigned target name and the original source name.

`opening_tasks_revit.change_building` validates the cached project catalog and
original local ownership for all selected boxes before mutation. It updates working
metadata and unissued JSON; issued JSON/history remain immutable until normal
reissue creates a revision. It reuses parts.require_choice, visible_issue, and
sync_selection_filters. The table invokes this only through ExternalEvent from
its building-cell double click or context menu; no extra toolbar button is added.
The source of host-classification parameter errors is now explicit in the message:
`box_host_filter_param`, including inherited shared settings. No parameter name
is hardcoded and valid configured names are not silently removed.


VIS construction classification is optional and independent from issue status.
The existing `_set_host_filter(..., required=True)` retains strict behaviour for
the manual coordination command; VIS calls it with required=False so an unavailable optional
field cannot generate placement warnings. The VIS form no longer inherits this
family-specific field automatically from shared memory. Explicitly configured
valid text fields still receive wall/floor; status uses opening_status_param only.
`LevelNameTemplate.identity(name)` reuses parse and normalizes purely numeric
building/floor tokens without changing the legacy parse result.


`LevelNameTemplate.identity(..., ignore_auxiliary=False)` optionally strips only
recognized trailing auxiliary annotations such as «(вспомогательный)». Opening
identity fallback opts in; the normal parser and successful primary mapping stay
unchanged. Tech-space, basement and other meaningful parenthetical labels are
retained. The fallback prefers a level without this annotation and reports the
normalized floor if it is absent; it never maps floor 1 to basement П1.


Opening table interaction: `SelectionHandler` is a lightweight read-only
ExternalEvent adapter for current-model VIS IDs; it reads the latest pending
selection, ignores another/closed document and skips unchanged selections. The
existing business Handler hides/refreshes windows and loads settings/registry,
so reusing it for every row click would reintroduce UI latency. No generic
selection-event adapter was found in the library.

The building column uses a DataGridTemplateColumn/readonly editable ComboBox
with one-way bindings (including text to preserve uncatalogued historical values).
An ObservableCollection supplies the existing parts catalog; programmatic
rebuilds are guarded against edits. Cell changes reuse
`change_building_from_table(..., value=None)` and `change_building`; explicit
values bypass the second picker. The context menu keeps bulk editing. On API
rejection the table reloads the original model values.


## dialogs.py

В командах расширения создавайте локальный объект `forms = Forms()` из
`lowlife.dialogs`. Он оформляет `alert`, `ProgressBar` и `WarningBar` только
для LowLife. Остальные операции, включая системный выбор файлов, передаются
pyRevit. Для выбора из списка используйте `select_list.SelectFromList`.
`_choices` определяет ответы, `_message` собирает окно через общую рамку.
Подтверждение возвращает True, отмена и закрытие — False, выбор из options
возвращает исходный текст. При exitscript сохраняется поведение pyRevit.
Фоновый экспорт получает тему до запуска STA-потока и создаёт окно без
владельца Revit. Если WPF недоступен, сохраняется штатный диалог.

## ui_theme.py / xaml/ui_theme.xaml

Логотип из `docs/brand/lowlife-logo.png` и перевод `about.TAGLINE` загружаются
один раз при создании шапки. Название команды помещается под ней.
Рабочие окна, формы настроек и закрепляемая панель команд используют
`command_page(skin)` и `xaml/command_pane.xaml`. Палитру при открытии выбирает
`current_theme()` по теме Revit, затем Windows.

Вызывайте `ui_theme.apply(window)` перед первым показом рабочего окна.
Для собственной страницы передайте `heading` до регистрации в Revit.
Если в окне уже есть фирменная шапка, передайте `banner=False`.
`_window_frame` и `_card` создают локальную рамку и область содержимого.
Повторный вызов сохраняет дерево элементов и введённые значения. Открытые
окна, всплывающие подсказки, ресурсы приложения и события темы Revit
не изменяются. Для текстового ввода используйте
`select_list.show_dropdown(None, title=..., prompt=..., default=...)`.

`settings_form` собирает поля TextSettings. В специализированных редакторах
используйте `settings_window(surface, heading, body, buttons, intro=None)`.
В конце `buttons` идут отмена и сохранение, перед ними импорт, экспорт и сброс.
Если завершающих действий три, передайте `action_count=3`. Для таблицы
с собственной прокруткой передайте `scroll=False`. В списках настроек
используйте `SelectFromList.show(..., settings_window=True)`.

`settings_section(parent, caption)` возвращает панель для содержимого раздела.
`settings_field(parent, caption, control, hint)` добавляет подпись, редактор
и пояснение. Короткие формы TextSettings подбирают высоту по содержимому.
Высоту ограничивает рабочая область экрана. В длинных формах высота
сохраняется при фильтрации. От шести полей появляется поиск по разделу, подписи
и пояснению через `text_search.matches`. Фильтрация сохраняет ввод, очистка
поиска восстанавливает раскрытые до поиска разделы.

`button_role(caption)` — общий выбор роли действия на русском/английском.
`apply_tk(surface, theme=None)` применяет те же палитры к отдельному
приложению почты по теме Windows, без обязательного импорта WPF.
Автодополнение использует эту же тему для выпадающего списка.

Подсказки переиспользуют описания полей: `TextField.help_text()` дополняет
их правилами ввода, обязательностью и ограничениями NumberField;
`param_autocomplete.input_hint` использует существующие `rule_for_key`,
SINGLE/LIST/MASK и `_hint`. Имена параметров не смешиваются со значениями,
синтаксис масок и пар сохраняется. Хранение и проверка по-прежнему идут
через TextSettings/JsonStore; обработчики команд не дублируются.

В `tests/test_ui_theme.py` проверяются выбор палитры, общая разметка
и сохранение параметров экспорта. В Revit проверьте обе темы, раскрытие
разделов, сохранение ввода при поиске, выбор типов и отмену.

- `lowlife.access_zones` maintains separate DirectShape access volumes for straight tray and three-sided OSK segments; `access_zones_core.zone_profile` builds an extrusion outline without Revit. The add/modify/delete updater is optional and whole-model auto-creation is opt-in.

## winter_icons.py

`decorator()` возвращает обработчик для `ribbon_language.apply_language` при первом
простое после запуска или перезагрузки pyRevit. До 19 января 2027 включительно
он назначает `winter.png` или `winter.dark.png` через pyRevit `set_icon`.
С 20 января по местной дате остаются штатные иконки, которые pyRevit загружает
из неизменённых `icon*.png`. Для досрочного отключения создайте пустой файл
`%APPDATA%\pyRevit\LowLifeWinter.off` и перезагрузите pyRevit. Для повторного
включения до окончания сезона удалите файл и перезагрузите pyRevit.

Генерация из корня проекта — `python docs/brand/winter.py` (CPython 3 с Pillow).
[Лист сравнения](../docs/brand/winter-preview.png) показывает слева оригиналы,
в центре светлую праздничную тему, справа тёмную.

### ribbon_snow.py

По умолчанию иконки статичны. Включение без перезапуска — «О программе» →
«Анимация снега на праздничных иконках». Выбор хранится в `LowLifeSnow_settings.json`.
Пока выбор не сохранён, учитывается прежний `LowLifeSnow.on`. Для аварийного
отключения создайте `%APPDATA%\pyRevit\LowLifeSnow.off` и перезапустите Revit.

`restart()` снимает прежний слой и обработчики перед запуском. `pause()` убирает
снег перед сменой темы и при изменении размера ленты. Два одинаковых замера
через 400 мс разрешают показ одного прозрачного Adorner над видимыми иконками
LowLife. Снежинки рисует WPF (до 8 кадров/с), размеры и источники картинок
кнопок не меняются. Без слоя Adorner или при отключённых эффектах Windows
остаются статичные PNG. Действуют те же даты и флаг `LowLifeWinter.off`.
[Пример движения](../docs/brand/winter-snow.gif) генерирует тот же скрипт Pillow.

## updates.py

`start(app, manual=False)` из `startup.py` запускает одну проверку на процесс Revit.
Флаги в AppDomain предотвращают повторный запуск после перезагрузки pyRevit.
Кнопка «О программе» вызывает `start(app, manual=True)` и показывает `status()`.
Оба режима устанавливают обновление. Настройки в `LowLifeUpdates_settings.json`
(`enabled`, `notify`, по умолчанию включены), результат в `LowLifeUpdateStatus.json`.

`pnotes.core.run_detached` выполняет `_fetch` через встроенную LibGit2Sharp, без Revit API.
Только HTTPS origin из `about.REPO_URL`, только main, только продвижение вперёд.
`_apply` при Idling открывает исключительную блокировку в .git. `_install` повторно
проверяет обе ревизии, чистоту рабочей копии и пересечения новых файлов с локальными.
Резервная ветка `lowlife-backup/<старый SHA>` остаётся локальной. При исключении
перезагрузки чистая рабочая копия откатывается и pyRevit загружается повторно.
Перед записью `_check_paths` проверяет, свободны ли изменяемые файлы. Если файл
занят, повторите проверку, когда Revit освободит его. Если появились правки или
остались частично записанные файлы, автоматический откат блокируется.

При оставшемся `.git/lowlife-update-pending.json` автоматическая проверка
останавливается. Ручная проверка в «О программе» может завершить прерванный
переход. `_pending_target` сверяет исходную ревизию, резервную ветку, историю
официальной main и содержимое каждого изменённого файла с Git. При сторонних
правках, изменениях в индексе, удалениях или неизвестных файлах установка
остаётся заблокированной. Если main уже продвинулась, сначала завершается
сохранённый переход, затем устанавливается свежая версия с одной перезагрузкой.
Перед восстановлением из резервной ветки сохраните
локальные изменения и отключите автообновление. Ошибки отдельных команд, которые
сам pyRevit перехватил при перезагрузке, механизм не распознаёт.

## Совместимость ElementId и сохранность данных

- `element_ids.id_value(eid)` возвращает число через `Value` (Revit 2024+) или
  `IntegerValue` (старые версии). Для отсутствующего ID возвращает `None`.
- `settings_core.JsonStore` по умолчанию сохраняет JSON через временный файл
  в том же каталоге. Общие настройки записываются так же.
- `file_names.valid_name(name)` проверяет имя файла Windows без пути.
  `export_rename.plan_renames` помечает все совпадающие цели как collision.
  При недопустимом имени или превышении лимита папок выбрасывает ValueError.
- `file_names.open_path(path)` открывает файл или папку в приложении по умолчанию.
  Команда «Экспорт видов и листов» (`view_export.run`) выгружает текущий вид,
  лист или выбранный список в папки ГГММДД → комплект → DWG и PDF.
  В списке листов фильтр «Комплект» использует тот же параметр, что и папки.
  Check All отмечает видимые строки с учётом поиска. «Все листы» показывает
  отметки по всем комплектам.
  `view_export_settings.kit_parameter` берёт имя параметра из настроек экспорта
  или «Проверки документации» (`sheet_kit_param`). При пустом значении файлами
  заполняется папка «Без комплекта». `_create_export_folder` готовит подпапки
  выбранных форматов. Для листов `_reserve_stem` учитывает только имена текущей
  выгрузки, для видов также учитывает существующие файлы. После проверки
  `settings_core._replace_file` заменяет одноимённый PDF или DWG листа.
  `good_export_dwg.dwg_options(db)` создаёт `Good_Export to DWG` один раз на
  пакет без обращения к конфигурациям DWG документа. `_set_table` переносит
  из `good_export_dwg.json` таблицы слоёв, шрифтов, типов линий и штриховок.
  Файлы acdbiso.lin и acdbiso.pat берутся из ACADInterop текущей версии Revit.
  Для каждого вызова DWG функция `_export_view` устанавливает `MergedViews=True`
  в параметрах экспорта, сохраняя остальные свойства конфигурации. Публикуется
  только файл с ожидаемым именем после `view_export_check.check_staged`:
  PDF открывается встроенной PyPDF2 (одна страница, поток содержимого);
  DWG проверяется на AC1027 и при наличии AutoCAD Core Console —
  `dwg_export_check.inspect_dwg` читает таблицы слоёв, блоков и определений
  подложек из временной копии. Сопутствующий одноимённый PCP остаётся
  во временной папке до очистки; прочие лишние результаты блокируют публикацию.
  `good_export_dwg.profile_layer_names` использует общую таблицу профиля;
  неизвестные слои — предупреждение, Xref — ошибка. При отсутствии AutoCAD
  глубокая проверка явно не подтверждена. `CheckedFile.final_path` проверяет
  наличие и неизменность размера/mtime при итоговой сверке пар.
  `view_export._report_exports` показывает результат каждого текущего файла
  и комплектность пар. [Протокол и тесты](../docs/view-export-verification.md).
  При включённом открытии папки после успешного экспорта открывается папка
  комплекта, а для нескольких комплектов — папка дня.
  `view_export_settings.FormatChoice` добавляет выбор PDF, DWG или обоих форматов
  над кнопкой экспорта через `SelectFromList.show(footer_control=...)`.
  При экспорте текущего вида или листа используются форматы по умолчанию.
  `view_export_settings.configure` открывает форму при Shift+клике и первом
  экспорте. `load(db)` читает общие настройки пользователя из `LowLifeViewExport_settings.json`.
  При чтении старых записей `_validated` игнорирует устаревшие имена конфигураций DWG.
  Если папка, форматы и открытие папки совпадают, имена конфигураций PDF объединяются.
  `_setup_name`
  подбирает единственное совпадение в открытой модели для окна и `export_options`.
  При конфликте основных настроек пользователь один раз задаёт общие значения.
  При сохранении форма записывает один набор настроек без ключей моделей.
- `circuit_highlight.highlight_elements_without_circuit` и `clear_highlight`
  сами открывают транзакцию. Снимки изменяемых свойств графики живут в сеансе
  pyRevit. Снимайте подсветку перед закрытием проекта.

## Снимок и сравнение уровней АР на панели «Инструменты»

### Открытая модель

При отсутствии загруженных связей команды сразу работают с открытым файлом.
При наличии связей выберите «Открытая модель». В первой версии сохраните JSON
через «Снимок уровней АР», во второй укажите этот JSON через «Проверить изменения АР».
Новый JSON и HTML сохраняются рядом с выбранным файлом. Виды не создаются.

`ar_levels._run_model` использует общую `_capture` с единичным преобразованием.
Для всех уровней берутся стены, двери и окна с габаритами, включая группу «Без уровня».
Для помещений `ar_plan.room_fields` с `keep_parking_name=True` сохраняет значение ROOM_NAME
даже у машино-мест и неразмещённых помещений. В открытом проекте номер и габариты
помогают найти помещение. Для одного UniqueId на том же уровне сравнивается только имя.
Если в исходном снимке нет категории помещений, она пропускается с предупреждением в HTML.
Для семейств без LocationPoint используется `family_section._instance_point`.
`_source` проверяет UniqueId сведений о проекте и состав закрытых рабочих наборов.
`ar_levels_core.model_comparison` объединяет уровни двух версий только для отчёта.
Это позволяет показать добавленные и удалённые этажи и сохранить фактические уровни в JSON.

### Загруженная связь

1. Shift+клик по любой из двух кнопок открывает общие настройки. Выберите локальную или сетевую
   папку и отметьте категории. При первом запуске настройка откроется автоматически.
2. «Снимок уровней АР» → загруженный экземпляр связи → один или несколько уровней
   связи. Новый ручной снимок задаёт набор уровней для последующих проверок.
3. После обновления связи выберите «Проверить изменения АР» и тот же экземпляр.
   Проверяется текущее состояние загруженной связи. Перезагрузка связи не выполняется.
4. Выберите «Только HTML» для просмотра без обновления базы или сохраните HTML и новый
   снимок с планами изменённых этажей. Отметки сопоставляются
   в координатах проекта с допуском 10 мм. При неоднозначности выберите уровень вручную.
   Красные рамки показывают прежние габариты, зелёные — новые, оранжевые — изменение
   без смены рамки в плане. Откройте нужный план из списка. Откат видов через Ctrl+Z
   не удаляет файлы снимков.

«Проверить изменения АР» берёт последний JSON для пары проект–экземпляр связи.
HTML сохраняется в папке снимков. Выберите этаж и вид изменения. Щелчок по строке
приближает рамку, по рамке — показывает строку. Счётчики вверху относятся ко всем уровням.
`ar_plan.collect` выбирает существующий план связи для каждого затронутого уровня.
Приоритет получают виды с включёнными категориями стен, дверей, окон и помещений, затем
основные виды и масштаб, ближайший к 1:100. Название вида приведено над планом.
В HTML встроены сечения стен на высоте секущей плоскости, линии и сечения дверей и окон,
контуры и подписи помещений, в том числе скрытых фильтрами вида на этом уровне.
Эти категории читаются для подложки независимо от настроек сравнения. Аннотации
листа и вложенные связи не переносятся. Если план недоступен, показана схема из JSON.
Флажки управляют подсветкой и подписями помещений. Подписи появляются при увеличении.
Имя берётся из встроенного «Имя», номер — из параметра номера в настройках
«Экспликации фрагмента». Если параметр не задан, используется встроенный номер.
Если задан, но не заполнен, номер остаётся пустым. Для машино-мест выводится только
номер. При смене источника номера или сравнении со старым JSON различия номеров
не учитываются. Контуры и площади по-прежнему сравниваются.
`ar_levels_html.render` использует общие рамки и описания `ar_levels_core`,
а также `documentation_html.render_template` для безопасной вставки данных в HTML.
Опциональный анализ СС в обоих режимах не записывается в снимок.
`ar_impact.Changes` индексирует прежние и текущие габариты в мм через BoxGrid.
`analyze` проверяет проект и загруженные экземпляры первого уровня, включая
выбранный АР. Для подтверждения нужен объём пересечения больше 1e-9 куб. фута.
`loi_fill.get_element_solids(strict=True)` пробрасывает ошибку трансформации.
`room_hit` проверяет центр габарита и пересечение контура с габаритом.
`classify` применяет настройки рабочих наборов и обозначения систем.
Для СОТ учитывается выбор типов устройств в проекте. Счётчик в HTML показывает
уникальные элементы на отфильтрованном этаже и во всём отчёте. Внешний HTML
копирует ID, выбор элемента связи доступен из команды в Revit.
Смена категорий, состава закрытых рабочих наборов или утрата уровня требует нового
снимка. Для независимых наборов этажей используйте разные папки.

`ar_levels.py` использует отдельный JsonStore (LowLifeARLevels_settings.json). До первого сохранения настроек папка и категории читаются из прежнего файла проверки документации.
Модуль использует loaded_links,
document_levels, get_element_level, location_record, boundary_mm, _transform_bbox,
xyz_mm, clean_view_name и unique_name. Рамки — линии детализации на новых планах.
Сравниваются только элементы с определяемым уровнем и габаритами, по привязке
к уровню, а не по пересечению этажей. Проверяются тип, положение, габариты,
флаги отражения, а для помещений также номер, площадь и контуры. Изменения
внутренней геометрии при тех же характеристиках могут быть пропущены.
`ar_levels_core.py` сопоставляет записи по UniqueId, находит файлы истории
и рассчитывает рамки. Сравнение не записывает изменения в связь.

## Инженерная база

- engineering_core — Catalog, resolve, condition, transfer и check_graph. Общее ядро сервера и двух движков pyRevit.
- engineering_client — Cache.read и sync для последнего корректного выпуска и choose для режимов.
- engineering_revit — scan, migration_preview, Context, documentation_rules, scheme, parameter_settings, tags и legend_defaults. Чтение документа и адаптация к существующим настройкам.
- engineering_ui — команды ленты, параметры подключения и on_open. Сетевые вызовы выполняются в фоне.
- cloud_io.Transport.windows_json — Windows-аутентификация для внутреннего HTTPS или локальная демонстрация.

[Запуск и ограничения](../docs/engineering-base/README.md)

engineering_checks.eligible и current_requirement отбирают утверждённые версии проверок и действующие основания. Для параметров используется documentation_check_core.parameter_rule. Catalog.components раскрывает вложенные составы, Catalog.cable выбирает правило для конкретного подключения. profile_settings читает настройки из закреплённого профиля без перезаписи JSON инструмента. Профили подключений хранятся отдельно по документам.

`engineering_revit.transfer_batch` готовит изменения выбранных узлов. `apply_batch` повторно проверяет их и читает результат внутри транзакции вызывающей команды. При исключении обязателен откат.

## family_catalog.py / family_library.py / family_manager.py

- `family_catalog.build_matches` сопоставляет по пути метки и точному имени. `apply_loads` и `apply_updates` работают с семействами и метками Revit.
- `family_library.snapshot`, `preview`, `compare` читают индекс, встроенное изображение и отличия RFA/TXT.
- `family_manager.run` открывает общее окно, `execute` обрабатывает очередь с отдельной группой транзакций на семейство.

## family_adapt.py / family_adapt_core.py / family_adapt_edit.py

[Инструкция «Адаптация для LL»](../docs/family-adaptation.md). Вход — `family_adapt.run(doc, uidoc)`.
`report` проверяет загруженное семейство, `repair` добавляет недостающие порты на свободные грани.
`missing_ports`, `parameter_state`, `template_candidates` работают без Revit.
`build_line` создаёт и проверяет растяжимую модельную или деталировочную линию в RFT.
`change_system`, `add_parameters`, `share_nested`, `transform_geometry` изменяют документ семейства.
`trial_circuits` проверяет соединители в отдельном временном проекте. `apply_family` обновляет
семейство с проверкой экземпляров и обнаруженных цепей, `save_copy` сохраняет новый RFA.
`electrical_circuits.electrical_connectors` даёт доступ к свободным портам при неоднозначной вставке цепи.
`companion_placement.collect_elements_by_type_ids` принимает view=None для всего проекта.

### Семейство трасс

`family_adapt_edit.route_copy` сохраняет копию `lib/lowlife/assets/LL_Route.rfa` без RFT или загружает её через `load_route`.
`route_source` и `rename_route_types` применяют одни настройки для обоих вариантов.
`route_lines.run_route_line_button` предлагает загрузку при отсутствии требуемого линейного типа.
`family_adapt_core.route_filename` объединяет фильтры панели и СКС. Основные типы заданы
в `route_lines_settings.ROLES`. Пересборка ресурса разработчиком в чистую папку assets
с установленными английскими метрическими шаблонами Revit 2024 выполняется командой
`pyrevit run tools/build_route_family.py --revit=2024`. Генератор создаёт одну вложенную
аннотацию, привязывает видимость её линий и проверяет положение на двух длинах.
В `scs_circuits.calc_lengths` передайте `install_box_key`, чтобы получить пятое значение
с длиной в коробе. Без этого аргумента сохранён прежний формат из четырёх чисел.


### Общая команда подготовки проекта и RFA

Сохранён идентификатор `Tools.panel/FopParameters`. Shift+клик вызывает `fop_parameters_ui.run_project`.
Для RFA `fop_catalog.build_rows(..., category=...)` ограничивает системы и категории до подстановки имён.
`fop_setup.resolve_rows` проверяет определения файла и проекта. Для проекта запись настроек
ограничена `Report.successful_keys`. В режиме семейства `family_adapt_edit.add_catalog_parameters`
передаёт параметры типа и экземпляра в общую транзакцию `add_parameters`. Проверка для Revit 2024
выполняется командой `pyrevit run tools/check_ll_adaptation.py --revit=2024` во временных документах.

### Встроенная библиотека LL

- `starter_catalog.py` описывает модели, комплекты, типы цепей и настройки для пустого проекта. `starter_library.install(doc, groups, setup=True)` загружает недостающие файлы через `family_catalog.apply_loads` и `family_adapt_edit.load_route`. Загрузка с параметрами использует `fop_catalog` и `fop_setup.add_and_bind`.
- `json_entity.py` хранит версионированный JSON в Extensible Storage с разными схемами для УГО и библиотеки. В ProjectInformation записываются роли и UniqueId типов. `settings_core.SavedSettings.get` подставляет значения только для отсутствующих локальных ключей. `scs.system_scope_name` различает типы оборудования в одиночной модели и использует обычные рабочие наборы в совместной.
- `tools/build_starter.py` создаёт недостающие RFA из английских метрических шаблонов Revit 2024. Сохраняйте имеющийся `assets/starter/LL.txt` с постоянными GUID. `pyrevit run tools/check_starter.py --revit=2024` проверяет временный проект. Критерий успеха — строка `Starter checks passed` в журнале. [Руководство](../docs/family-adaptation.md).
- `starter_library.prepare(doc)` запускает установку всех комплектов в одной группе транзакций. `starter_setup.provision` добавляет ресурсы, специфичные для проекта. Использует `room_explication_key.create`, `wire_catalog.apply_entries`, `loi_check._get_or_create_schedule`, `cable_tray.find_cable_tray_types` и `dwg_transfer.create_drafting_view`. Отдельный модуль связывает ресурсы с профилем проекта и отвечает за повторный запуск. `params.set_schematic_address` дополняет `set_param_any` синхронизацией штатной марки встроенного УГО, если марку не правили вручную.
- `tools/check_starter_full.py`, `tools/check_starter_workflows.py` и `tools/check_starter_more.py` проверяют подготовку и рабочие сценарии в изолированных документах Revit 2024. `tools/check_starter_interfaces.py` содержит сценарии для `check_starter_more.py`. Функция `starter_library.parameter_file` выбирает ФОП для команд СКС и СКУД. `starter_catalog.rack_layout` создаёт профиль условного фасада по портам базовых розеток. [Охват](../docs/starter-checks.md).
- `starter_library.create_project(app, folder=None)` создаёт метрический RVT при запуске без открытого документа. `starter_setup.symbol_lists` привязывает реестр 36 встроенных обозначений к девяти группам только при пустом реестре. `ugo_revit.catalog/build/save` и `ugo_core.validate` обслуживают и обычную легенду, и чертёжный вид для группы с признаком `drafting`. Без исходной легенды Revit в новом проекте LL использует `dwg_transfer.create_drafting_view`.

## skud_security — цепи Security и группы УГО

- `skud_security.run` — пять команд СКУД. `plan_connections` проверяет свободные разъёмы, `connect` назначает цепь на конкретный порт через `electrical_circuits.create_circuit(ports=...)`. `assigned` отбирает цепи по ID контроллера и типу системы. `marking` готовит изменения для просмотра. `notes` использует штатный параметр через `circuit_builtins.circuit_notes`.
- `skud_security_settings.configure` — редактирование ролей и проводников в общих настройках СКУД. `security_rules` хранит строки в порядке полей `skud_security_core.Rule`, без ElementId. Поиск по списку с возвратом значения словаря вынесен в `select_list.choose`.
- `skud_security_core` — выбор правила типа и семейства, план цепей, соседние номера, адреса и примечания. `skud_security_layout` — блоки в миллиметрах, связи и объединение рамок. Оба модуля работают без Revit. `controller_note` формирует подпись на русском независимо от языка интерфейса. Для ранее созданной английской рамки шаблон определяется по тексту в сохранённой сигнатуре помещения.
- `skud_security_drawing` — группировка устройств по примечанию и помещению, проверка типов, установка групп и марок на чертёжном виде.
- `skud_security_sync` — снимки групп и марок по виду и контроллеру через `json_entity`. `frame_plan` планирует изменения для отдельных помещений. `refresh_existing` применяется после успешного подключения и маркировки.
- `skud_security_diagnostics.inspect` — проверка настроек, устройств, адресов и схем без транзакций. [Настройка](../docs/skud-security.md).

### Планы заданий и корректировки

- `coordination_plans.refresh` обновляет раздельные пары планов координации и заданий для стен и перекрытий. `box_revisions.task_sets` разделяет состав предыдущей фиксации при переходе с общего плана. Координационные планы ВИС передают исходные элементы в `opening_tasks_visibility.configure`. Для проекций коммуникаций из связей КР и в HTML используйте `box_report.route_outlines`. Для обоих режимов и КР используйте `tray_boxes_core.coordination_sets` и `box_plan_name` с видом конструкции. `opening_tasks_neighbors.joined_walls` проверяет примыкания по граням стены. Функция slab_join_envelope расширяет только проверочный объём по высоте на 0,5 мм с каждой стороны плиты для стен, несущих колонн и каркаса. Она используется при проверке соседей, подборе смещения и построении сечения помехи в HTML. Функция `route_warnings` проверяет каждую ось и свободные концы. `MoveTargets.overlapping_positions` находит наложения итоговых габаритов на одной конструкции. Действия `place`, `kr` и `move` используют общие проверки, `opening_tasks_neighbors.proposed_move` и резервирование целей. Перенос выполняется только по явной команде.
- `box_report_sync.start(uidoc, pages)` подключает последний локальный HTML к открытому документу. `targets` фиксирует доступные переходы по UniqueId, включая экземпляр связи. `command` разрешает только POST от локального файла с ключом отчёта и известным номером перехода. Поток HttpListener работает на 127.0.0.1. `navigate` вызывается через ExternalEvent, использует `opening_tasks_views.highlight`, `linked_elements.select_items` и `zoom_to_fit_points`. Обратный выбор бокса приходит из SelectionChanged. Командам нужен persistent engine.
- `box_report` готовит интерактивный план через `documentation_html.render_template`, `ar_plan._sections` и общую навигацию `plan_navigation.js`. Используйте `outline` для проекции бокса в SVG. Общая функция `context` собирает слои ВИС, КР и ревизии. Для осей `link_datums.collect_grids(..., include_paths=True)` сохраняет точки дуг, а `grid_paths` обрезает их по границе плана. `section_height` выбирает высоту сечения помехи в общем интервале по Z. Если сечение пусто, `overlaps_volume` передаёт объём пересечения в `on_overlap` до освобождения ресурса.
- `box_revisions` сравнивает состав плана с последней фиксацией, включая геометрию сетей. `view_export.export_task_dwgs` собирает проверенный комплект через штатный экспорт видов. Фиксация хранится на плане и независима от реестра выдач.
- `opening_coordination_kr` оформляет сводные планы из `opening_tasks_revit.incoming`. Для сравнения объединённых позиций используйте `opening_tasks_core.received_task`. Состояние приёма остаётся в реестре КР.

- `box_revisions.revision_scope` сопоставляет позиции по всем этажам, включая освобождённый план при переносе. `preview_revision` использует общую проверку `opening_tasks_ui.preview_issue`, затем `issue_package` объединяет выдачу и фиксацию в группе транзакций до завершения экспорта. Отзыв остаётся явным.
- `coordination_plans.plan_legend` создаёт текст и образцы линий в системе координат вида через `ViewFrame`. Условные обозначения входят в перечень обновляемых аннотаций. Для видов контроля без собственного перечня применяется `control_legend`.
