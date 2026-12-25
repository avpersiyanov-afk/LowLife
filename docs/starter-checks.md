# Проверка библиотеки LL в Revit 2024.1

Проверка 24 декабря 2026 года в отдельных метрических проектах с чистыми пользовательскими настройками. Модель архитектора для тестов содержит два помещения и дверь. Реальный проект пользователя в проверке не участвовал.

| Уровень | Кнопок | Что проверили |
|---|---:|---|
| Команда | 166 | Проверен сценарий команды в Revit с подстановкой выбора, координат, активного плана и ответов на диалоги. В последнем столбце указано, что именно проверялось. |
| Локально | 21 | Проверены обработчики и данные до границы с интерфейсом Revit, внешней программой или сервисом. В последнем столбце указаны ограничения. |

Все 187 кнопок прошли проверку компиляции и прямых импортов IronPython. Для последних 32 команд дополнительно проверены регистрация на ленте установленной LL и доступность запуска через Revit API. В отдельных процессах Revit выполнены сценарии через скрипты кнопок. Ручных кликов по ленте не было. Выбор, ввод, приближение, системный буфер обмена, отправка и сетевые обращения в этих сценариях заменены локальными тестовыми действиями.

## Воспроизведение

1. Запустите `pyrevit run tools/check_starter_full.py --revit=2024`. Проверяются девять списков УГО, ресурсы, повторный запуск, марки, размещение, цепи и граф трасс. На первой установке ожидаются 86 семейств оборудования, УГО и марок, пять семейств трасс и 32 привязки. При повторном запуске LL использует все ранее загруженные семейства.
2. Запустите `pyrevit run tools/check_starter_workflows.py --revit=2024`. Для тестовой связи нужен английский `DefaultMetric.rte`. Для самой подготовки LL он не нужен. В тесте начального экрана вместо папки «Документы» используется временная папка, а активацию окна заменяет открытие через Revit API.
3. Запустите `pyrevit run tools/check_starter.py --revit=2024` для выборочной загрузки и проверки отката при ошибке.
4. Запустите `pyrevit run tools/check_starter_more.py --revit=2024`. Используются чистый метрический проект, временная связь, временная папка и тестовые письма. Ожидается `('TOTAL', 109, [])` и `Additional checks passed`. Рабочий проект не открывается.
5. Запустите `pyrevit run tools/check_ll_remaining.py --revit=2024`. Для этого прогона нужны стандартные английские метрические шаблоны проекта и элемента узла. Скрипт создаёт временную рабочую модель, связь с рабочими наборами, семейство для проверки облаков изменений и PDF. Ожидается `('TOTAL', 32, [])`. Линия в трубе создаётся дополнительно для подготовки данных.
6. Проверьте последние сообщения журнала `Full setup passed` и `Linked checks passed`, а для выборочной загрузки `Starter checks passed`. Нулевой код возврата pyRevit сам по себе не подтверждает успех.

В тестовой архитектурной связи у прихожей отсутствует значение `LL_Лот`. СС1 и СОУЭ разместили оборудование с предупреждением и оставили значение лота пустым. Для реального объекта проверьте имя и заполнение параметра в архитектурной модели.

На тестовой позиции одной камере не хватает угла для покрытия 90% помещения. Расчёт выдал предупреждение о наклоне выше заданного предела. Кнопки расчёта длин проверены на тестовых маршрутах. Эти проверки не подтверждают точность инженерных расчётов для произвольного объекта.

## Что исправлено при дополнительной проверке

- Линии предпросмотра проецируются на плоскость вида. Отрезки короче допуска Revit пропускаются.
- В подготовленном проекте команды СКС и СКУД используют встроенный ФОП при отсутствии подключённого файла. Добавлены начальные настройки масок, проверки LOI, лотов и подсчёта прокладки.
- Добавлены марка помещений, тип огнезащитного короба, флаг «Элемент в ОКК» и поле конструкции проходки. Проверили состав из 91 семейства и 32 привязок при первом и повторном запуске.
- Поиск помещений учитывает отметку этажа в координатах основной модели. Для выгрузки лотков предусмотрен запасной способ при ошибке перечисления элементов связи.
- Лотки без фитингов соединяются напрямую. В проверке пересечений разрешено касание концов в пределах проекции соединённых сечений. В одиночном проекте обход не назначает рабочий набор.
- Встроенный профиль компоновки шкафа создаёт условный фасад по числу портов. Приоритет остаётся за пользовательским профилем. Обозначения условных позиций не входят в спецификацию.
- Категория форм для LOI определяется через Revit. Для маркировки УГО используется активный вид документа интерфейса.
- «Скрыть в связи» читает имя напрямую, если в Revit недоступен метод `Name.GetValue`. Если Revit не отдаёт видимые элементы, можно явно выбрать их на виде. Фильтр и подтверждение списка действуют и при ручном выборе. Отмена завершает команду без скрытия.

## Реализация

Повторно использованы `family_catalog.apply_loads`, `family_adapt_edit.load_route`, `fop_setup.add_and_bind`, `wire_catalog.apply_entries`, `room_explication_key.create`, `loi_check._get_or_create_schedule`, `ugo_revit.build` и `dwg_transfer.create_drafting_view`. Отдельные `starter_library.create_project` и `prepare` нужны для создания файла с начального экрана и для подготовки уже открытого документа в одной группе транзакций. `starter_setup` связывает типы, справочник, виды, списки УГО и спецификации с профилем конкретного проекта. Проверка новых функций не выявила дублирования реализации.

Для новых сценариев использованы `fop_setup.connected_file`, `fop_setup.open_file`, `room_tags.get_room_tag_types`, `dwg_transfer.placement_same_view`, `scs_rack_core.layout`, `fire_boxes.join`, `fire_boxes.nearest_connector`, `opening_tasks_neighbors.envelope_solid` и существующий тестовый класс `Session`. Функция `starter_library.parameter_file` выбирает ФОП по наличию профиля LL, `starter_catalog.rack_layout` связывает типы розеток LL с расчётом портов. Этих двух правил в общих функциях не было. `Runner` дополняет `Session` проверкой результатов команд и изоляцией ввода и вывода. `check_starter_interfaces.py` содержит сценарии с тестовыми файлами, окнами и перехватом внешних действий. Общий тестовый помощник `floor` создаёт перекрытия в основной и связанной моделях.

Модульные тесты `python -m pytest tests` с установленным в изолированную папку `openpyxl` прошли полностью, 2128 тестов.

Для последних 32 сценариев расширены `check_starter_more.check`, `architecture` и `offline`. В `tools/check_ll_remaining.py` добавлены действия и проверки для окон WPF, элементов временной связи, заметок, PDF и тестовых ответов. Прежний `Runner.run` выполняет команды, но сам не проверяет содержимое окон или результат конкретной операции. В «Скрыть в связи» используются `link_views.safe_name` и `linked_elements.selected_items`. В `_model_element` вынесено общее условие для обоих вариантов выбора. Функция `selection.is_pickable_model_element` исключает все элементы связей и здесь неприменима.

## Ограничения

- В исходном проекте нет пользовательских настроек, общих рабочих наборов и заменённых вручную семейств. Для теста назначения лотков включена совместная работа в одноразовой модели. Синхронизация с центральным файлом и миграция корпоративного шаблона не проверялись.
- В ходе теста проверены отдельные сценарии команд. Для расстановки СС1, СОУЭ и СКУД сначала вызваны функции размещения, затем команды повторно на заполненном плане. Для теста нажатия «Списки УГО» выбрана первая группа СКС, а для обозначений без исходной легенды использован чертёжный вид.
- В варианте запуска без открытого проекта проверены создание файла с уникальным именем и открытие модели с сохранённым профилем. Регистрация команды проверена после установки обновления. Переключение активного окна при запуске с начального экрана вручную не проверялось.

## Результаты по кнопкам

| Панель | Кнопка | Уровень | Результат |
|---|---|---|---|
| _Themes | [О программе](../LowLife.tab/_Themes.panel/Actions.stack/About.pushbutton/script.py) | Локально | Версия и содержимое окна, без запроса обновления |
| _Themes | [Поиск](../LowLife.tab/_Themes.panel/Actions.stack/Search.pushbutton/script.py) | Локально | Поиск LL по каталогу и доступность запуска найденной команды |
| _Themes | [Создать мою панель](../LowLife.tab/_Themes.panel/Actions.stack/MyPanels.pushbutton/script.py) | Локально | Добавление кнопки на временную панель в редакторе, без сохранения ленты |
| _Themes | [Обратная связь](../LowLife.tab/_Themes.panel/Help.stack/Feedback.pushbutton/script.py) | Локально | Блокировка отправки до согласия и выбор панели, без отправки |
| _Themes | [Язык / Language](../LowLife.tab/_Themes.panel/Help.stack/Language.pushbutton/script.py) | Локально | Выбор второго языка до передачи в переводчик ленты, без изменения настроек |
| SCS | [Структурная схема](../LowLife.tab/SCS.panel/BuildScsSchematic.pushbutton/script.py) | Команда | Создан чертёжный вид |
| SCS | [Узлы трассы](../LowLife.tab/SCS.panel/PlaceRouteNodes.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SCS | [Компоновка шкафа](../LowLife.tab/SCS.panel/RackLayout.pushbutton/script.py) | Команда | Чертёжный вид для выбранной розетки по встроенному профилю, контуры условные |
| SCS | [Адреса узлов](../LowLife.tab/SCS.panel/RenumberAddresses.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SCS | [Привязка параметров](../LowLife.tab/SCS.panel/SetupParameters.pushbutton/script.py) | Команда | Привязка параметров из встроенного ФОП при отключённом внешнем файле и восстановление настройки |
| SCS | [Маршрут цепи](../LowLife.tab/SCS.panel/ShowCircuitRoute.pushbutton/script.py) | Команда | Отрезки предпросмотра на плане между устройствами на разных высотах |
| SCS | [Расчёт длины цепи](../LowLife.tab/SCS.panel/SyncCircuitsAndLengths.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SKUD | [Цепи и кабели](../LowLife.tab/SKUD.panel/AssignCircuitsAndCables.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SKUD | [Помещение точек прохода](../LowLife.tab/SKUD.panel/AssignSkudRooms.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SKUD | [Структурная схема](../LowLife.tab/SKUD.panel/BuildSkudSchematic.pushbutton/script.py) | Команда | Создан чертёжный вид |
| SKUD | [Длины и маркировка](../LowLife.tab/SKUD.panel/CalcSkudLengths.pushbutton/script.py) | Команда | Адреса СКС сохранились |
| SKUD | [Диагностика Устройства схемы](../LowLife.tab/SKUD.panel/InspectSchematicDevices.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SKUD | [Точки доступа на двери](../LowLife.tab/SKUD.panel/PlaceDoorAccessPoints.pushbutton/script.py) | Команда | Повторная обработка точки прохода |
| SKUD | [Узлы трассы СКУД](../LowLife.tab/SKUD.panel/PlaceSkudRouteNodes.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SKUD | [Адреса узлов СКУД](../LowLife.tab/SKUD.panel/RenumberSkudAddresses.pushbutton/script.py) | Команда | Адреса СКС сохранились |
| SKUD | [Привязка параметров](../LowLife.tab/SKUD.panel/SetupParameters.pushbutton/script.py) | Команда | Привязка параметров из встроенного ФОП при отключённом внешнем файле и восстановление настройки |
| SKUD | [Маршрут цепи](../LowLife.tab/SKUD.panel/ShowCircuitRoute.pushbutton/script.py) | Команда | Отрезки предпросмотра на плане между устройствами на разных высотах |
| SOT | [Навести на помещение](../LowLife.tab/SOT.panel/AimCameras.pushbutton/script.py) | Команда | Есть предупреждение о покрытии и наклоне |
| SOT | [Структурная схема](../LowLife.tab/SOT.panel/BuildSotSchematic.pushbutton/script.py) | Команда | Создан чертёжный вид |
| SOT | [Зоны обзора](../LowLife.tab/SOT.panel/CameraFov.pushbutton/script.py) | Команда | Зона по границам помещения |
| SOT | [Проверка параметров](../LowLife.tab/SOT.panel/CameraParamsCheck.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SOT | [Вид как с камеры](../LowLife.tab/SOT.panel/CameraPreviewView.pushbutton/script.py) | Команда | Сформирован вид камеры |
| SOUE | [Цепи шлейфов](../LowLife.tab/SOUE.panel/BuildLoopCircuits.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| SOUE | [Длины шлейфов](../LowLife.tab/SOUE.panel/CalcLoopLengths.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| SOUE | [СОУЭ - расстановка типовой этаж](../LowLife.tab/SOUE.panel/PlaceTypicalFloor.pushbutton/script.py) | Команда | Повторный запуск по помещениям |
| SPS | [Структурная схема СПС](../LowLife.tab/SPS.panel/BuildSpsSchematic.pushbutton/script.py) | Команда | Создан чертёжный вид |
| SPS | [Длины шлейфов](../LowLife.tab/SPS.panel/CalcLoopLengths.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| SPS | [Доступ к извещателям](../LowLife.tab/SPS.panel/DetectorAccess.pushbutton/script.py) | Команда | Расчёт доступности выбранного дымового извещателя |
| SPS | [Извещатели на перекрытие](../LowLife.tab/SPS.panel/DetectorsToSlab.pushbutton/script.py) | Команда | Перенос извещателя к низу перекрытия |
| SPS | [Диагностика коннекторов](../LowLife.tab/SPS.panel/InspectConnectors.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SPS | [Маршрут цепи](../LowLife.tab/SPS.panel/ShowCircuitRoute.pushbutton/script.py) | Команда | Отрезки предпросмотра на плане между устройствами на разных высотах |
| SPA | [Расстановка РМ, АМ, МДУ](../LowLife.tab/SPA.panel/PlaceCompanionDevices.pushbutton/script.py) | Команда | Команда завершилась на тестовых данных |
| SS1 | [СС1-8Mile](../LowLife.tab/SS1.panel/SS1Easy.pushbutton/script.py) | Команда | Проверены кроссы, подвод, цепь и запись адреса СС1 |
| Schematic | [Рыба структурной схемы](../LowLife.tab/Schematic.panel/BuildRoomSchematic.pushbutton/script.py) | Команда | Создан чертёжный вид |
| Schematic | [Списки УГО](../LowLife.tab/Schematic.panel/UgoLegends.pushbutton/script.py) | Команда | Обновление вида СКС, размещение марки на УГО |
| Schematic | [Марки элементов узлов](../LowLife.tab/Schematic.panel/TagDetails.pushbutton/script.py) | Команда | Марка на УГО розетки в чертёжном виде |
| CircuitsSCS | [Цепи СКС](../LowLife.tab/CircuitsSCS.panel/BuildCircuitsSCS.pushbutton/script.py) | Команда | Два разъёма и две цепи |
| CircuitsSKUD | [Цепи СКУД](../LowLife.tab/CircuitsSKUD.panel/BuildCircuitsSKUD.pushbutton/script.py) | Команда | Созданы две цепи |
| CircuitsSPS | [Цепи изолятор-устройства СПС](../LowLife.tab/CircuitsSPS.panel/BuildIsolatorCircuitsSPS.pushbutton/script.py) | Команда | Ручная и автоматическая ветви |
| CircuitsSPS | [Цепи шлейфов СПС](../LowLife.tab/CircuitsSPS.panel/BuildLoopCircuitsSPS.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| CircuitsSPA | [Цепи шлейфов СПА](../LowLife.tab/CircuitsSPA.panel/BuildLoopCircuitsSPA.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| CircuitsSPA | [Длины шлейфов СПА](../LowLife.tab/CircuitsSPA.panel/CalcLoopLengthsSPA.pushbutton/script.py) | Команда | Проверены цепь, длина и маршрут |
| CircuitsGeneric | [Менеджер цепей](../LowLife.tab/CircuitsGeneric.panel/CircuitManager.pushbutton/script.py) | Команда | Выбор цепи, проверка панели и состава по UniqueId розетки LL |
| CircuitsGeneric | [Цепь (общее)](../LowLife.tab/CircuitsGeneric.panel/BuildGenericCircuits.pushbutton/script.py) | Команда | Создана цепь Data |
| CircuitsGeneric | [Имя нагрузки](../LowLife.tab/CircuitsGeneric.panel/WriteLoadName.pushbutton/script.py) | Команда | Записано имя нагрузки для одной цепи |
| CircuitsGeneric | [Имя панели](../LowLife.tab/CircuitsGeneric.panel/WritePanelName.pushbutton/script.py) | Команда | Записано имя панели для одной цепи |
| CircuitsDelete | [Удалить цепи на виде](../LowLife.tab/CircuitsDelete.panel/DeleteViewCircuits.pushbutton/script.py) | Команда | Удаление цепей с плана в тестовой копии |
| CircuitsDelete | [Подсветить без цепи](../LowLife.tab/CircuitsDelete.panel/HighlightNoCircuit.pushbutton/script.py) | Команда | Подсветка устройств без цепи, автоочистка по событию Revit отключена в тесте |
| TrayLadder | [Лоток СБ](../LowLife.tab/TrayLadder.panel/TraySB.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayLadder | [Лоток СПЗо](../LowLife.tab/TrayLadder.panel/TraySPZo.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayLadder | [Лоток СПЗп](../LowLife.tab/TrayLadder.panel/TraySPZp.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayLadder | [Лоток СС](../LowLife.tab/TrayLadder.panel/TraySS.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayUnperforated | [Лоток СБ](../LowLife.tab/TrayUnperforated.panel/TraySB.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayUnperforated | [Лоток СПЗо](../LowLife.tab/TrayUnperforated.panel/TraySPZo.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayUnperforated | [Лоток СПЗп](../LowLife.tab/TrayUnperforated.panel/TraySPZp.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayUnperforated | [Лоток СС](../LowLife.tab/TrayUnperforated.panel/TraySS.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayPerforated | [Лоток СБ](../LowLife.tab/TrayPerforated.panel/TraySB.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayPerforated | [Лоток СПЗо](../LowLife.tab/TrayPerforated.panel/TraySPZo.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayPerforated | [Лоток СПЗп](../LowLife.tab/TrayPerforated.panel/TraySPZp.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayPerforated | [Лоток СС](../LowLife.tab/TrayPerforated.panel/TraySS.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayWire | [Лоток СБ](../LowLife.tab/TrayWire.panel/TraySB.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayWire | [Лоток СПЗо](../LowLife.tab/TrayWire.panel/TraySPZo.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayWire | [Лоток СПЗп](../LowLife.tab/TrayWire.panel/TraySPZp.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayWire | [Лоток СС](../LowLife.tab/TrayWire.panel/TraySS.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayRoof | [Лоток СБ](../LowLife.tab/TrayRoof.panel/TraySB.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayRoof | [Лоток СПЗо](../LowLife.tab/TrayRoof.panel/TraySPZo.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayRoof | [Лоток СПЗп](../LowLife.tab/TrayRoof.panel/TraySPZp.pushbutton/script.py) | Команда | Размещён выбранный тип |
| TrayRoof | [Лоток СС](../LowLife.tab/TrayRoof.panel/TraySS.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesCall | [Линия в коробе](../LowLife.tab/RouteLinesCall.panel/LineInBox.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesCall | [Линия в трубе](../LowLife.tab/RouteLinesCall.panel/LineInPipe.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesCall | [Линия в трубе открыто](../LowLife.tab/RouteLinesCall.panel/LineInPipeOpen.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesCall | [Линия в лотке](../LowLife.tab/RouteLinesCall.panel/LineInTray.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesCall | [Настройки](../LowLife.tab/RouteLinesCall.panel/RouteLineSettings.pushbutton/script.py) | Команда | Получение четырёх типов трасс для панели и сохранение в тестовых настройках |
| RouteLinesData | [Линия в коробе](../LowLife.tab/RouteLinesData.panel/LineInBox.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesData | [Линия в трубе](../LowLife.tab/RouteLinesData.panel/LineInPipe.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesData | [Линия в трубе открыто](../LowLife.tab/RouteLinesData.panel/LineInPipeOpen.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesData | [Линия в лотке](../LowLife.tab/RouteLinesData.panel/LineInTray.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesData | [Настройки](../LowLife.tab/RouteLinesData.panel/RouteLineSettings.pushbutton/script.py) | Команда | Получение четырёх типов трасс для панели и сохранение в тестовых настройках |
| RouteLinesSecurity | [Линия в коробе](../LowLife.tab/RouteLinesSecurity.panel/LineInBox.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesSecurity | [Линия в трубе](../LowLife.tab/RouteLinesSecurity.panel/LineInPipe.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesSecurity | [Линия в трубе открыто](../LowLife.tab/RouteLinesSecurity.panel/LineInPipeOpen.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesSecurity | [Линия в лотке](../LowLife.tab/RouteLinesSecurity.panel/LineInTray.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesSecurity | [Настройки](../LowLife.tab/RouteLinesSecurity.panel/RouteLineSettings.pushbutton/script.py) | Команда | Получение четырёх типов трасс для панели и сохранение в тестовых настройках |
| RouteLinesFire | [Линия в коробе](../LowLife.tab/RouteLinesFire.panel/LineInBox.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesFire | [Линия в трубе](../LowLife.tab/RouteLinesFire.panel/LineInPipe.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesFire | [Линия в трубе открыто](../LowLife.tab/RouteLinesFire.panel/LineInPipeOpen.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesFire | [Линия в лотке](../LowLife.tab/RouteLinesFire.panel/LineInTray.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesFire | [Настройки](../LowLife.tab/RouteLinesFire.panel/RouteLineSettings.pushbutton/script.py) | Команда | Получение четырёх типов трасс для панели и сохранение в тестовых настройках |
| RouteLinesControl | [Линия в коробе](../LowLife.tab/RouteLinesControl.panel/LineInBox.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesControl | [Линия в трубе](../LowLife.tab/RouteLinesControl.panel/LineInPipe.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesControl | [Линия в трубе открыто](../LowLife.tab/RouteLinesControl.panel/LineInPipeOpen.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesControl | [Линия в лотке](../LowLife.tab/RouteLinesControl.panel/LineInTray.pushbutton/script.py) | Команда | Размещён выбранный тип |
| RouteLinesControl | [Настройки](../LowLife.tab/RouteLinesControl.panel/RouteLineSettings.pushbutton/script.py) | Команда | Получение четырёх типов трасс для панели и сохранение в тестовых настройках |
| FireBoxes | [Смоделировать короб](../LowLife.tab/FireBoxes.panel/DrawFireBox.pushbutton/script.py) | Локально | Создание сегмента и проверка сечения через обработчик размещения, без интерактивного рисования |
| FireBoxes | [Короб на лотки](../LowLife.tab/FireBoxes.panel/AddFireBox.pushbutton/script.py) | Команда | Создание огнезащитного короба на лотке с проверкой флага |
| FireBoxes | [Лотки в короб](../LowLife.tab/FireBoxes.panel/AddInternalTrays.pushbutton/script.py) | Команда | Размещение и маркировка лотка в пустом коробе |
| FireBoxes | [Отметить в ОКК](../LowLife.tab/FireBoxes.panel/MarkInsideFireBox.pushbutton/script.py) | Команда | Восстановление сброшенного флага лотка по геометрии |
| FireBoxes | [ID лотков в ОКК](../LowLife.tab/FireBoxes.panel/ListFireBoxTrays.pushbutton/script.py) | Команда | Поиск лотка внутри короба с проверкой ID в списке |
| FireBoxes | [Зоны доступа](../LowLife.tab/FireBoxes.panel/AccessZones.pushbutton/script.py) | Команда | Создание зоны выбранного лотка без регистрации автоматического обновления |
| FireBoxes | [Назначить всем лоткам РН](../LowLife.tab/FireBoxes.panel/AssignTrayWorkset.pushbutton/script.py) | Команда | Назначение рабочего набора всем лоткам после включения совместной работы в тестовой копии |
| ToolsTraySection | [Соединить под углом](../LowLife.tab/ToolsTraySection.panel/TrayConnection.pushbutton/script.py) | Команда | Соединение двух лотков без фитингов под 45° и проверка контактов |
| ToolsTraySection | [Сечение лотка](../LowLife.tab/ToolsTraySection.panel/TraySection.pushbutton/script.py) | Команда | Отрисовка сечения и таблицы по четырём кабелям из XLSX |
| OpeningTasks | [ВИС](../LowLife.tab/OpeningTasks.panel/VISInterface.pushbutton/script.py) | Локально | Окно ВИС, список действий, поиск и сброс фильтров без обмена |
| OpeningTasks | [КР](../LowLife.tab/OpeningTasks.panel/KRInterface.pushbutton/script.py) | Локально | Окно КР, список действий, поиск и сброс фильтров без обмена |
| OpeningTasks | [АР](../LowLife.tab/OpeningTasks.panel/ARInterface.pushbutton/script.py) | Локально | Окно АР, список действий, поиск и сброс фильтров без обмена |
| Tools | [Секущий диапазон](../LowLife.tab/Tools.panel/AlignViewRange.pushbutton/script.py) | Команда | Секущий диапазон тестового плана |
| Tools | [Проверить изменения АР](../LowLife.tab/Tools.panel/ARLevelCompare.pushbutton/script.py) | Команда | Чтение снимка и создание отчёта HTML |
| Tools | [Снимок уровней АР](../LowLife.tab/Tools.panel/ARLevelSnapshot.pushbutton/script.py) | Команда | Сохранение JSON по стенам и дверям связи |
| Tools | [Маркировка задания для АР](../LowLife.tab/Tools.panel/ARTaskAnnotations.pushbutton/script.py) | Команда | Текстовая аннотация розетки на плане |
| Tools | [Внесение изменений](../LowLife.tab/Tools.panel/ChangeClouds.pushbutton/script.py) | Команда | Размещение временного семейства детализации на плане, проверка кода, содержания и порядкового номера |
| Tools | [Проверка сопоставлений](../LowLife.tab/Tools.panel/CheckEngineering.pushbutton/script.py) | Команда | Сравнение типов с пустым локальным каталогом, без сервера |
| Tools | [Оси и уровни КФП](../LowLife.tab/Tools.panel/CompareLinkDatums.pushbutton/script.py) | Команда | Сравнение уровней, копирование не выполнялось |
| Tools | [ID элемента](../LowLife.tab/Tools.panel/CopyElementId.pushbutton/script.py) | Команда | ID розетки передан в тестовый буфер обмена |
| Tools | [Обрезать вид](../LowLife.tab/Tools.panel/CropView.pushbutton/script.py) | Команда | Применение подрезки к плану |
| Tools | [Фильтр осей и уровней](../LowLife.tab/Tools.panel/DatumFilter.pushbutton/script.py) | Команда | Поиск, скрытие и возврат тестовой оси на плане |
| Tools | [Размеры осей](../LowLife.tab/Tools.panel/DimensionGrids.pushbutton/script.py) | Команда | Размерная цепочка по трём новым осям |
| Tools | [Проверка документации](../LowLife.tab/Tools.panel/DocumentationCheck.pushbutton/script.py) | Команда | Режим проверки готовности модели, без внешнего реестра |
| Tools | [DWG → чертёжный](../LowLife.tab/Tools.panel/DwgToDrafting.pushbutton/script.py) | Команда | Перенос линии из тестового DXF через импорт Revit, без конвертера DWG |
| Tools | [Инженерная база](../LowLife.tab/Tools.panel/Engineering.pushbutton/script.py) | Локально | Проверка адреса, передаваемого браузеру, без открытия сайта |
| Tools | [Разрез по семейству](../LowLife.tab/Tools.panel/FamilySection.pushbutton/script.py) | Команда | Создание разреза для шкафа СКС |
| Tools | [Адаптация для LL](../LowLife.tab/Tools.panel/FopParameters.pushbutton/script.py) | Команда | Создание, сохранение и повторное открытие RVT |
| Tools | [Длина линий](../LowLife.tab/Tools.panel/GenericModelLength.pushbutton/script.py) | Команда | Проверка ненулевой длины линии в трубе |
| Tools | [Обобщённая модель — линия](../LowLife.tab/Tools.panel/GenericModelToDetailLine.pushbutton/script.py) | Команда | Преобразование семейства линии в линию детализации |
| Tools | [Линия — обобщённая модель](../LowLife.tab/Tools.panel/GenericModelToLine.pushbutton/script.py) | Команда | Преобразование линии детализации |
| Tools | [Приветствие](../LowLife.tab/Tools.panel/Greeting.pushbutton/script.py) | Локально | Создание и разметка окна приветствия, без вывода поверх Revit |
| Tools | [Скрыть в связи](../LowLife.tab/Tools.panel/HideLinkedElements.pushbutton/script.py) | Локально | При отказе API показан запрос выбора. Проверены фильтр, ссылки на дверь и постановка команды в тестовую очередь, без скрытия через интерфейс Revit |
| Tools | [Виды по уровням](../LowLife.tab/Tools.panel/LevelViews.pushbutton/script.py) | Команда | Создание плана по уровню и шаблону |
| Tools | [Обход линий](../LowLife.tab/Tools.panel/LineBypass.pushbutton/script.py) | Команда | Построение обхода при пересечении двух линий детализации |
| Tools | [Лотки связи в Эксель](../LowLife.tab/Tools.panel/LinkTraysToExcel.pushbutton/script.py) | Команда | XLSX с лотком из модели связи |
| Tools | [Выбрать виды для связанных моделей](../LowLife.tab/Tools.panel/LinkViews.pushbutton/script.py) | Команда | Назначение вида связи и чтение LinkedViewId из настроек плана |
| Tools | [Рабочие наборы связей](../LowLife.tab/Tools.panel/LinkWorksets.pushbutton/script.py) | Команда | Закрытие рабочего набора и проверка состояния после перезагрузки временной связи |
| Tools | [Фильтр наборов и связей](../LowLife.tab/Tools.panel/ModelFilter.pushbutton/script.py) | Команда | Поиск, скрытие и возврат связи на плане |
| Tools | [Отметки парковки](../LowLife.tab/Tools.panel/ParkingMarks.pushbutton/script.py) | Команда | Сбор данных и отчёт на плане без парковочных мест |
| Tools | [Повернуть 3D вид](../LowLife.tab/Tools.panel/Rotate3DView.pushbutton/script.py) | Команда | Поворот аксонометрии по лотку |
| Tools | [Сканирование модели](../LowLife.tab/Tools.panel/ScanEngineering.pushbutton/script.py) | Команда | Инвентаризация типов в модели с локальным тестовым каталогом |
| Tools | [Рассчитать и маркировать цепи](../LowLife.tab/Tools.panel/ServiceCircuitCalculateAndMark.pushbutton/script.py) | Команда | Получение результатов для выбранной панели |
| Tools | [Служебный граф цепей](../LowLife.tab/Tools.panel/ServiceCircuitGraph.pushbutton/script.py) | Команда | Сформирован граф маршрутов |
| Tools | [Проверка орфографии](../LowLife.tab/Tools.panel/SpellCheck.pushbutton/script.py) | Команда | Исправление текста в модели по тестовому ответу без обращения к ИИ |
| Tools | [Синхронизация базы](../LowLife.tab/Tools.panel/SyncEngineering.pushbutton/script.py) | Локально | Применение тестового ответа синхронизации, контроль хеша и чтение из кэша без сети |
| Tools | [Марки оборудования](../LowLife.tab/Tools.panel/TagEquipment.pushbutton/script.py) | Команда | Создана марка шкафа |
| Tools | [Марки лотков](../LowLife.tab/Tools.panel/TagTrays.pushbutton/script.py) | Команда | Создана марка лотка |
| Tools | [Обход лотка](../LowLife.tab/Tools.panel/TrayBypass.pushbutton/script.py) | Команда | Автоматический обход лотка из связи в одиночном проекте |
| Tools | [Создать боксы на пересечениях](../LowLife.tab/Tools.panel/TrayOpeningBoxes.pushbutton/script.py) | Команда | Бокс в стене связи, проверка заполнения фильтра конструкции |
| Tools | [Бокс ВИС в 3D](../LowLife.tab/Tools.panel/VISBox3D.pushbutton/script.py) | Команда | Создание 3D-вида с границами для тестового задания ВИС |
| Tools | [Зум к элементу](../LowLife.tab/Tools.panel/ZoomToElement.pushbutton/script.py) | Команда | Расчёт рамки для розетки и передача её тестовому окну вида |
| FilterSelection | [Фильтр выбора](../LowLife.tab/FilterSelection.panel/CategoryFilterSelect.pushbutton/script.py) | Команда | Выбор по категории новой розетки |
| ToolsRooms | [Запись номера помещения](../LowLife.tab/ToolsRooms.panel/RoomInfo.pushbutton/script.py) | Команда | Запись помещения связи в параметр розетки |
| ToolsRooms | [Марки помещений](../LowLife.tab/ToolsRooms.panel/RoomTags.pushbutton/script.py) | Команда | Две марки в помещениях связи |
| ToolsRooms | [Найти помещение](../LowLife.tab/ToolsRooms.panel/FindRoom.pushbutton/script.py) | Команда | Поиск в связи, получение габарита для приближения |
| ToolsRooms | [Двухуровневые лоты](../LowLife.tab/ToolsRooms.panel/RoomLots.pushbutton/script.py) | Команда | Группировка по тестовому номеру помещения, двухуровневых лотов нет |
| ToolsRooms | [Экспликация фрагмента](../LowLife.tab/ToolsRooms.panel/FragmentExplication.pushbutton/script.py) | Команда | Создание спецификации двух помещений на обрезанном плане |
| ToolsRooms | [Обновить экспликацию](../LowLife.tab/ToolsRooms.panel/UpdateExplication.pushbutton/script.py) | Команда | Обновление созданной экспликации без ошибок |
| LOI | [Проверка LOI](../LowLife.tab/LOI.panel/CheckLOI.pushbutton/script.py) | Команда | Формирование отчёта по параметрам оборудования |
| LOI | [Заполнение этажа](../LowLife.tab/LOI.panel/FillFloor.pushbutton/script.py) | Команда | Проверена запись этажа |
| LOI | [Заполнение LOI](../LowLife.tab/LOI.panel/FillLOI.pushbutton/script.py) | Команда | Перенос комментария из объёмной формы на розетку |
| LOI | [Обновить имя уровня](../LowLife.tab/LOI.panel/UpdateLevelName.pushbutton/script.py) | Команда | Команда пропускает точку доступа с уже назначенным опорным уровнем |
| ToolsSchedules | [Разбить спецификацию](../LowLife.tab/ToolsSchedules.panel/SplitScheduleOnSheet.pushbutton/script.py) | Команда | Разбиение спецификации на тестовом листе |
| ToolsSchedules | [Экспорт в Эксель](../LowLife.tab/ToolsSchedules.panel/ScheduleToExcel.pushbutton/script.py) | Команда | Выгрузка спецификации устройств данных в XLSX |
| ToolsSchedules | [Импорт из Эксель](../LowLife.tab/ToolsSchedules.panel/ScheduleFromExcel.pushbutton/script.py) | Команда | Обратное чтение выгруженной спецификации |
| ToolsSchedules | [Модель → JSON](../LowLife.tab/ToolsSchedules.panel/ModelToJson.pushbutton/script.py) | Команда | Экспорт выбранной розетки с проверкой UniqueId |
| ToolsSchedules | [JSON → модель](../LowLife.tab/ToolsSchedules.panel/JsonToModel.pushbutton/script.py) | Команда | Импорт нового адреса из JSON с проверкой записи в модель |
| ToolsCables | [Справочник кабелей](../LowLife.tab/ToolsCables.panel/WireCatalog.pushbutton/script.py) | Команда | Чтение девяти записей справочника |
| ToolsCables | [Правка справочника](../LowLife.tab/ToolsCables.panel/WireCatalogEdit.pushbutton/script.py) | Команда | Добавление десятой тестовой строки |
| ToolsCables | [Выгрузить справочник](../LowLife.tab/ToolsCables.panel/WireCatalogExport.pushbutton/script.py) | Команда | Выгрузка справочника в XLSX |
| ToolsCables | [Загрузить справочник](../LowLife.tab/ToolsCables.panel/WireCatalogImport.pushbutton/script.py) | Команда | Чтение девяти строк обратно из XLSX |
| ToolsCables | [Подсчёт прокладки](../LowLife.tab/ToolsCables.panel/RouteQuantities.pushbutton/script.py) | Команда | Подсчёт четырёх видов прокладки в формате LL |
| ToolsCables | [Нагрузка цепей](../LowLife.tab/ToolsCables.panel/CircuitLoad.pushbutton/script.py) | Команда | Выбор цепи, таблица нагрузки и идентификатор устройства LL |
| ToolsFamilies | [Менеджер семейств](../LowLife.tab/ToolsFamilies.panel/LoadFamiliesFromCatalog.pushbutton/script.py) | Команда | Повторная загрузка удалённой двойной розетки из каталога LL |
| ToolsExport | [Экспорт видов и листов](../LowLife.tab/ToolsExport.panel/ExportViews.pushbutton/script.py) | Команда | Экспорт плана в PDF и проверка заголовка файла |
| ToolsExport | [Объединить PDF](../LowLife.tab/ToolsExport.panel/MergePDF.pushbutton/script.py) | Команда | Слияние двух тестовых PDF и проверка числа страниц |
| ToolsExport | [Переименование выгрузки](../LowLife.tab/ToolsExport.panel/RenameExportFiles.pushbutton/script.py) | Команда | Переименование результата экспорта во временной папке |
| ToolsExport | [Переименование по списку](../LowLife.tab/ToolsExport.panel/RenameByList.pushbutton/script.py) | Команда | Переименование копий PDF в двух тестовых папках |
| ToolsExport | [Поймать id команды](../LowLife.tab/ToolsExport.panel/CaptureExportCommand.pushbutton/script.py) | Локально | Подписка на событие, запись тестового идентификатора команды в журнал и отписка |
| Music | [Предыдущий трек](../LowLife.tab/Music.panel/Previous.pushbutton/script.py) | Локально | Коды нажатия и отпускания 0xB1 до вызова Windows, без отправки клавиш |
| Music | [Пуск / пауза](../LowLife.tab/Music.panel/PlayPause.pushbutton/script.py) | Локально | Коды нажатия и отпускания 0xB3 до вызова Windows, без отправки клавиш |
| Music | [Следующий трек](../LowLife.tab/Music.panel/Next.pushbutton/script.py) | Локально | Коды нажатия и отпускания 0xB0 до вызова Windows, без отправки клавиш |
| Music | [Тише](../LowLife.tab/Music.panel/VolumeDown.pushbutton/script.py) | Локально | Коды нажатия и отпускания 0xAE до вызова Windows, без отправки клавиш |
| Music | [Громче](../LowLife.tab/Music.panel/VolumeUp.pushbutton/script.py) | Локально | Коды нажатия и отпускания 0xAF до вызова Windows, без отправки клавиш |
| Mail | [Задачи из почты](../LowLife.tab/Mail.panel/EmailTasks.pushbutton/script.py) | Локально | Создание строки задачи по тестовым письмам и ответу, без Outlook, ИИ и запуска Excel |
| Notes | [Заметка](../LowLife.tab/Notes.panel/NewNote.pushbutton/script.py) | Команда | Сохранение заметки во временной очереди без отправки в таблицу |
| Notes | [Сводка](../LowLife.tab/Notes.panel/Summary.pushbutton/script.py) | Команда | Чтение сохранённой заметки из локальной очереди в окне сводки |
| Notes | [Настройка](../LowLife.tab/Notes.panel/Setup.pushbutton/script.py) | Локально | Чтение сведений о проекте, список параметров и предварительный просмотр ключа |
