# -*- coding: utf-8 -*-
from lowlife.settings_core import TextSettings, TextField, NumberField, ChoiceField
from lowlife.i18n import N_

TITLE = N_(u"Служебный расчёт цепей")
ROUTE = N_(u"Трассы")
WRITE = N_(u"Запись в параметры цепи")
OUTPUTS = [
    ("total", N_(u"Полная длина")),
    ("tray", N_(u"В лотке")),
    ("pipe", N_(u"В трубе")),
    ("pipe_open", N_(u"В трубе открыто")),
    ("box", N_(u"В коробе")),
    ("unknown", N_(u"Не определено")),
    ("route", N_(u"Маршрут по ID")),
    ("number", N_(u"Номер цепи"))]

PARAMS = {"total": "wire_length_param", "tray": "tray_length_param", "pipe": "pipe_length_param",
          "pipe_open": "pipe_open_length_param", "box": "box_length_param", "unknown": "unknown_length_param",
          "route": "service_route_ids_param", "number": "circuit_number_param"}
FIELDS = [
    ChoiceField("units", WRITE, N_(u"Единицы для чисел и валюты"),
                [("m", N_(u"Метры")), ("mm", N_(u"Миллиметры"))]),
    ChoiceField("system", TITLE, N_(u"Система"),
                [("auto", N_(u"Автоматически")), ("SCS", N_(u"СКС")),
                 ("SKUD", N_(u"СКУД")), ("SPS", N_(u"СПС")),
                 ("SOUE", N_(u"СОУЭ"))],
                hint=N_(u"Принудительный режим применяется ко всем выбранным цепям.")),
    TextField("device_address_param", TITLE, N_(u"Адрес устройства"),
              hint=N_(u"Для шлейфов — панель.шлейф.номер")),
    ChoiceField("ring", TITLE, N_(u"Возврат шлейфа СПС к панели"),
                [("no", N_(u"Нет")), ("yes", N_(u"Да"))]),
    ChoiceField("scs_stock", ROUTE, N_(u"Запас СКС"),
                [("common", N_(u"Общий процент")), ("yes", N_(u"Коэффициенты СКС")),
                 ("no", N_(u"Без запаса"))]),
    TextField("scs_waypoints_param", ROUTE, N_(u"Параметр цепи для обязательных точек СКС"),
              hint=N_(u"Текст с ID линий через запятую. ID@0 и ID@1 задают концы линии.")),
    NumberField("horizontal", ROUTE, N_(u"Подвод в плане, м"), default=1.5, minimum=0),
    NumberField("vertical", ROUTE, N_(u"Подвод по высоте, м"), default=3, minimum=0),
    ChoiceField("shared_drop", ROUTE, N_(u"Оценивать общий подвод по коннекторам"),
                [("yes", N_(u"Да")), ("no", N_(u"Нет"))]),
    NumberField("spa_tap", ROUTE, N_(u"Общий подвод магистрали СПА в плане, м (0 — отключить)"),
                default=0.5, minimum=0),
    TextField("shaft_family", ROUTE, N_(u"Часть имени семейства шахты"), default=u"шахт"),
    TextField("shaft_types", ROUTE, N_(u"Части имён типов шахт через запятую"),
              default=u"СС,СБ,СПЗ"),
    NumberField("stock_percent", ROUTE, N_(u"Общий запас, %"), default=15, minimum=0),
    ChoiceField("branch_mode", ROUTE, N_(u"Несколько нагрузок вне СКС и шлейфов"),
                [("branch", N_(u"Общие участки один раз")), ("separate", N_(u"Отдельный кабель к каждому прибору"))]),
    NumberField("shaft_clearance", ROUTE, N_(u"Допуск по высоте у торцов шахты, м"), default=0.5, minimum=0),
    NumberField("assigned_transition", ROUTE, N_(u"Совмещение концов одной цепи между уровнями, м (0 — отключить)"),
                default=0.15, minimum=0),
    NumberField("junction", ROUTE, N_(u"Допуск оценочного стыка трасс, м (0 — отключить)"),
                default=0.15, minimum=0),
    NumberField("shaft_margin", ROUTE, N_(u"Допуск до шахты, м"), default=0.15, minimum=0)]
FIELDS.extend(TextField(PARAMS[key], WRITE, label) for key, label in OUTPUTS)
SETTINGS = TextSettings("LowLifeServiceCircuits_settings.json", TITLE, TITLE, TITLE, FIELDS,
                        height=870, reset_button=True)
