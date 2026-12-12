# -*- coding: utf-8 -*-
"""
Настройки кнопки «СС1-8Mile» (SS1.panel/SS1Easy) + их хранение между
запусками.

Хранятся в JSON-файле %APPDATA%\\pyRevit\\LowLifeSS1Easy_settings.json —
тот же подход, что у остальных кнопок (простой файл вместо
pyrevit.script.get_config(), см. CLAUDE.md).

Имена семейств и параметров — соглашение конкретного проекта/ФОП, поэтому
умолчания у них пустые и задаются только через Shift+клик. Имена
помещений («Прихожая», «Коридор», «Вестибюль»), подпись «Ниша СС» и
высоты — общая лексика, у них разумные умолчания.

Окно Shift+клика (show_settings_window) — выпадающие списки по
загруженным в проект семействам:
  - шахта СС: семейство «Обобщённой модели» → галочка (параметр Да/Нет
    типа или экземпляра: «СС»; у шахт других систем отмечены «СБ»,
    «СПЗ»…);
  - кросс и кабельный подвод: семейство → тип;
  - тип электрической цепи кросс №1 → подвод (ElectricalSystemType,
    по умолчанию Data — «данные»);
и кнопка, открывающая типовое окно остальных полей
(settings_core.TextSettings: помещения, параметры, высоты). Шахта и
типоразмеры хранятся в том же файле под ключами SHAFT_KEYS/SYMBOL_KEYS.
"""

from lowlife.element_ids import id_value
from lowlife import ui_theme
from lowlife import i18n, settings_core
from lowlife.i18n import N_, tr


BUTTON_NAME = N_(u"СС1-8Mile")


class LetterParamsField(settings_core.TextField):
    """Строка «буква = параметр; …» — с проверкой при «Сохранить»."""

    # подсказка имён параметров — после «=» в каждой паре
    param_spec = (u";", u"=")

    def parse(self, text):
        from lowlife import ss1_easy_core as core
        _, errors = core.parse_letter_params(text)
        if errors:
            return None, u"{}: {}".format(self.title(), u"; ".join(errors))
        return (text or u"").strip(), None


# Прежние поля маркировки (фиксированные A — этаж, B — секция, C — квартира).
_OLD_LETTER_KEYS = [("A", "address_floor_param"), ("B", "address_section_param"),
                    ("C", "address_apartment_param")]


def _migrate(saved, values):
    """Старые три поля A/B/C → строка «A=…; B=…; C=…», если новой ещё нет."""
    if saved.get("address_letters"):
        return
    pairs = [u"{}={}".format(letter, saved.get(key).strip())
             for letter, key in _OLD_LETTER_KEYS if (saved.get(key) or u"").strip()]
    if pairs:
        values["address_letters"] = u"; ".join(pairs)

SETTINGS = settings_core.TextSettings(
    file_name="LowLifeSS1Easy_settings.json",
    button_name=BUTTON_NAME,
    heading=u"СС1-8Mile: помещения, параметры, высоты",
    transfer_label=u"СС1-8Mile",
    fields=[
        settings_core.TextField(
            "target_room_name",
            u"① Помещения (в связи АР)",
            u"Помещение квартиры, где ставится кабельный подвод",
            hint=u"Подвод ставится у двери из этого помещения в одно из соседних ниже.",
            default=u"Прихожая", required=True,
        ),
        settings_core.TextField(
            "neighbor_room_names",
            u"",
            u"Соседние помещения (через запятую)",
            default=u"Коридор, Вестибюль", required=True,
            hint=N_(
                u"Названия помещений в связи АР, в которые должна вести дверь из целевого помещения "
                u"квартиры. Перечислите варианты через запятую; по подходящей двери выбирается место "
                u"кабельного подвода.")
        ),
        settings_core.TextField(
            "lot_param_name",
            u"",
            u"Параметр помещения «Имя лота»",
            hint=(
                u"Значение пишется в кабельный подвод. У двухуровневой квартиры "
                u"(одинаковое имя лота на разных уровнях) подвод ставится только "
                u"в нижнюю прихожую."
            ),
            default=u"", required=True,
        ),
        settings_core.TextField(
            "room_section_param",
            u"",
            u"Параметр помещения «Номер секции»",
            hint=(
                u"Цепь к подводу строится от кросса №1 шахты СС той же секции на том "
                u"же уровне (из нескольких — ближайшей). Пусто вместе с параметром "
                u"шахты ниже — от ближайшей шахты уровня."
            ),
            default=u"",
        ),
        settings_core.TextField(
            "shaft_section_param",
            u"",
            u"Параметр шахты «Номер секции» (экземпляра или типа)",
            default=u"",
            hint=N_(
                u"Имя параметра экземпляра шахты или её типа, содержащего номер секции. Значение "
                u"сопоставляется с номером секции помещения для выбора кросса, от которого строится "
                u"цепь.")
        ),
        settings_core.TextField(
            "room_param_name",
            u"② Запись в оборудование",
            u"Параметр экземпляра «Помещение» у кросса и подвода",
            hint=(
                u"Кроссам пишется текст ниже, подводам — имя лота. Пусто — "
                u"ничего не пишется."
            ),
            default=u"",
        ),
        settings_core.TextField(
            "niche_text",
            u"",
            u"Текст для кроссов",
            default=u"Ниша СС",
            hint=N_(
                u"Текст, записываемый кроссам в настроенный параметр «Помещение». Это готовое значение "
                u"подписи, а не имя параметра.")
        ),
        settings_core.NumberField(
            "cross_height_1_mm",
            u"③ Высоты, мм (от уровня)",
            u"Кросс №1",
            default=1000.0, minimum=0,
            hint=N_(
                u"Высота установки кросса №1 над уровнем его этажа, в миллиметрах. Используется при "
                u"размещении кросса в шахте.")
        ),
        settings_core.NumberField(
            "cross_height_2_mm",
            u"",
            u"Кросс №2",
            default=1500.0, minimum=0,
            hint=N_(
                u"Высота установки кросса №2 над уровнем его этажа, в миллиметрах. Задаётся отдельно от "
                u"первого кросса.")
        ),
        settings_core.NumberField(
            "feed_height_mm",
            u"",
            u"Кабельный подвод (значение по умолчанию в окне запуска)",
            default=2700.0, minimum=0,
            hint=N_(
                u"Начальная высота кабельного подвода над уровнем этажа, в миллиметрах. Подставляется в "
                u"окно запуска, где её можно изменить для текущей расстановки.")
        ),
        settings_core.NumberField(
            "feed_wall_inset_mm",
            u"",
            u"Отступ подвода от грани стены внутрь прихожей",
            hint=(
                u"Подвод ставится на грань стены двери со стороны прихожей (грань "
                u"берётся из геометрии стены, а не по половине толщины). 0 — точно "
                u"на грани."
            ),
            default=0.0, minimum=0,
        ),
        settings_core.NumberField(
            "level_tolerance_mm",
            u"",
            u"Допуск по высоте при сопоставлении уровней",
            hint=(
                u"Уровень двери из связи АР совпадает с уровнем модели, если отметки "
                u"отличаются не больше чем на это значение. Тот же допуск — при "
                u"проверке, проходит ли шахта через уровень."
            ),
            default=100.0, minimum=0,
        ),
        settings_core.TextField(
            "device_address_param",
            u"④ Маркировка (адрес устройства) кабельного подвода",
            u"Параметр подвода, куда записать маркировку",
            hint=u"Пусто — маркировка не заполняется.",
            default=u"",
        ),
        settings_core.TextField(
            "address_mask",
            u"",
            u"Маска маркировки",
            hint=(
                u"Буквы из строки ниже заменяются значениями своих параметров, "
                u"остальные символы остаются как есть: «A.B.C» → «3.1.45». Буквы "
                u"можно набирать латиницей или по-русски (А = A, В = B, С = C…)."
            ),
            default=u"A.B.C",
        ),
        LetterParamsField(
            "address_letters",
            u"",
            N_(u"Параметры букв маски"),
            hint=N_(
                u"Пары «буква = параметр» через «;», например: «A=Этаж; B=Секция; "
                u"C=Номер квартиры». Значение берётся сначала у самого подвода "
                u"(после заполнения LOI), а если там пусто — у прихожей в связи АР."
            ),
            default=u"",
        ),
    ],
    intro=(
        u"Значения сохраняются и подставляются при следующих запусках. После "
        u"расстановки кнопка сама заполняет LOI у поставленных кроссов и подводов — "
        u"по настройкам кнопки «Заполнение LOI» (какие параметры копировать из "
        u"«Форм» и в каких моделях их искать)."
    ),
    migrate=_migrate,
    width=760, height=700,
    renames={"room_target_param": "room_param_name", "address_param": "device_address_param"},
)

REQUIRED_KEYS = ["target_room_name", "neighbor_room_names", "lot_param_name"]

# Шахта СС: семейство + параметр (типа или экземпляра) + значение — в окне
# Shift+клика, хранятся в том же файле.
SHAFT_KEYS = [
    ("shaft_family_name", N_(u"Шахта СС — семейство")),
    ("shaft_param", N_(u"Шахта СС — галочка")),
]

# Галочка, которая подставляется в список, если у семейства шахты она есть
# (общее обозначение системы, не имя конкретного проекта).
DEFAULT_SHAFT_FLAG = u"СС"

# Роль → (ключ семейства, ключ типоразмера, подпись)
SYMBOL_KEYS = [
    ("cross", "cross_family", "cross_type", N_(u"Кросс")),
    ("feed", "feed_family", "feed_type", N_(u"Кабельный подвод")),
]

# Тип электрической цепи кросс №1 → подвод (имя ElectricalSystemType Revit;
# в окне — выпадающий список с русскими пояснениями).
CIRCUIT_SYSTEM_TYPE_KEY = "circuit_system_type"
DEFAULT_CIRCUIT_SYSTEM_TYPE = u"Data"

load_saved_values = SETTINGS.load_saved_values
require = SETTINGS.require

# Сколько экземпляров семейства шахты просматривать, собирая параметры и
# их значения для выпадающих списков (параметры типа берутся у всех типов).
_MAX_SAMPLE_INSTANCES = 300


def load_all():
    """Поля TextSettings + шахта СС + выбранные типоразмеры."""
    values = SETTINGS.load_saved_values()
    saved = SETTINGS.store.read()
    for key, _ in SHAFT_KEYS:
        values[key] = saved.get(key) or u""
    for _, family_key, type_key, _ in SYMBOL_KEYS:
        values[family_key] = saved.get(family_key) or u""
        values[type_key] = saved.get(type_key) or u""
    values[CIRCUIT_SYSTEM_TYPE_KEY] = (saved.get(CIRCUIT_SYSTEM_TYPE_KEY)
                                       or DEFAULT_CIRCUIT_SYSTEM_TYPE)
    return values


def missing_main(values):
    """Подписи незаполненных пунктов главного окна (шахта, кросс, подвод)."""
    missing = [tr(label) for key, label in SHAFT_KEYS if not (values.get(key) or u"").strip()]
    missing += [tr(label) + tr(u" — семейство и тип") for _, family_key, type_key, label in SYMBOL_KEYS
                if not values.get(family_key) or not values.get(type_key)]
    return missing


def require_all(values):
    """Всё обязательное заполнено; иначе — сообщение и выход."""
    missing = missing_main(values)
    if missing:
        settings_core._alert(
            tr(u"Не заполнены настройки:\n\n{}\n\n"
            u"Откройте настройки: Shift+клик по кнопке «{}».").format(
                u"\n".join(missing), tr(BUTTON_NAME)),
            exitscript=True
        )
    SETTINGS.require(values, REQUIRED_KEYS)


# ------------------------------------------------------------
# Семейства, типы, параметры проекта
# ------------------------------------------------------------

def _is_generic_model(family):
    from Autodesk.Revit.DB import BuiltInCategory
    try:
        category = family.FamilyCategory
        return category is not None and id_value(category.Id) == int(BuiltInCategory.OST_GenericModel)
    except Exception:
        return False


def list_families(doc):
    """
    [(имя семейства, обобщённая модель?, [имена типов])] всех загружаемых
    модельных семейств — через OfClass(Family) → GetFamilySymbolIds(), чтобы
    попали и ещё не вставленные типы (см. CLAUDE.md).
    """
    from Autodesk.Revit.DB import FilteredElementCollector, Family, CategoryType
    from lowlife.scs import safe_element_name

    result = []
    for family in FilteredElementCollector(doc).OfClass(Family):
        try:
            category = family.FamilyCategory
            if category is not None and category.CategoryType != CategoryType.Model:
                continue
        except Exception:
            pass
        family_name = safe_element_name(family)
        if not family_name:
            continue
        names = []
        for symbol_id in family.GetFamilySymbolIds():
            symbol = doc.GetElement(symbol_id)
            type_name = safe_element_name(symbol) if symbol is not None else None
            if type_name:
                names.append(type_name)
        if names:
            result.append((family_name, _is_generic_model(family),
                           sorted(set(names), key=lambda n: n.lower())))
    return sorted(result, key=lambda item: item[0].lower())


_YES_NO_TEXTS = (u"да", u"нет", u"yes", u"no")


def is_yes_no_param(param):
    """
    Параметр типа Да/Нет (галочка): по типу данных (Revit 2022+ —
    SpecTypeId.Boolean.YesNo, раньше — ParameterType.YesNo), а если тип
    определить не удалось — по тексту значения «Да»/«Нет».
    """
    definition = param.Definition
    try:
        from Autodesk.Revit.DB import SpecTypeId
        if definition.GetDataType() == SpecTypeId.Boolean.YesNo:
            return True
    except Exception:
        pass
    try:  # Revit до 2022
        from Autodesk.Revit.DB import ParameterType
        if definition.ParameterType == ParameterType.YesNo:
            return True
    except Exception:
        pass
    try:
        return (param.AsValueString() or u"").strip().lower() in _YES_NO_TEXTS
    except Exception:
        return False


def list_yes_no_params(doc, family_name):
    """
    Имена параметров-галочек (Да/Нет) у типов семейства family_name и его
    экземпляров (первые _MAX_SAMPLE_INSTANCES) — для списка «Галочка
    шахты СС» (у шахт это параметры типа «СС», «СБ», «СПЗ»…).
    """
    from Autodesk.Revit.DB import FilteredElementCollector, Family, FamilyInstance, StorageType
    from lowlife.scs import safe_element_name

    names = set()

    def collect(element):
        for param in element.Parameters:
            try:
                if param.StorageType != StorageType.Integer or not is_yes_no_param(param):
                    continue
                name = param.Definition.Name
            except Exception:
                continue
            if name:
                names.add(name)

    family = None
    for candidate in FilteredElementCollector(doc).OfClass(Family):
        if safe_element_name(candidate) == family_name:
            family = candidate
            break
    if family is None:
        return []

    for symbol_id in family.GetFamilySymbolIds():
        symbol = doc.GetElement(symbol_id)
        if symbol is not None:
            collect(symbol)

    symbol_ids = set(id_value(i) for i in family.GetFamilySymbolIds())
    seen = 0
    for instance in FilteredElementCollector(doc).OfClass(FamilyInstance):
        try:
            if id_value(instance.GetTypeId()) not in symbol_ids:
                continue
        except Exception:
            continue
        collect(instance)
        seen += 1
        if seen >= _MAX_SAMPLE_INSTANCES:
            break

    return sorted(names, key=lambda n: n.lower())


# ------------------------------------------------------------
# Окно Shift+клика
# ------------------------------------------------------------

def show_settings_window(doc):
    """
    Шахта СС (семейство → параметр → значение), кросс и подвод (семейство →
    тип), кнопка «Помещения, параметры и высоты…». Сохраняет по
    «Сохранить»; True — сохранено, False — отмена.
    """
    import clr
    clr.AddReference('PresentationFramework')
    clr.AddReference('PresentationCore')

    from System.Windows import (
        Window, WindowStartupLocation, Thickness, FontWeights, HorizontalAlignment,
        TextWrapping, SizeToContent
    )
    from System.Windows.Controls import (
        StackPanel, TextBlock, TextBox, Button, ComboBox, Orientation, ScrollViewer,
        ScrollBarVisibility, DockPanel, Dock
    )
    from System.Windows.Media import Brushes

    from pyrevit import forms

    from lowlife import ss1_easy_core as core

    values = load_all()
    families = list_families(doc)
    family_types = dict((name, types) for name, _, types in families)
    all_names = [name for name, _, _ in families]
    generic_names = [name for name, is_generic, _ in families if is_generic]
    param_cache = {}

    def family_flags(name):
        if name not in param_cache:
            param_cache[name] = list_yes_no_params(doc, name) if name else []
        return param_cache[name]

    win = Window()
    win.Title = tr(u"Настройки: {}").format(tr(BUTTON_NAME))
    win.Width = 620
    win.SizeToContent = SizeToContent.Height
    win.MaxHeight = 860
    win.WindowStartupLocation = WindowStartupLocation.CenterScreen

    root = StackPanel()
    root.Margin = Thickness(16)
    scroll = ScrollViewer()
    scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    scroll.Content = root
    win.Content = scroll

    def add_text(text, bold=False, size=None, gray=False, top=0, bottom=0):
        block = TextBlock()
        block.Text = text
        block.TextWrapping = TextWrapping.Wrap
        block.Margin = Thickness(0, top, 0, bottom)
        if bold:
            block.FontWeight = FontWeights.Bold
        if size:
            block.FontSize = size
        if gray:
            block.FontSize = 11
            block.Foreground = Brushes.Gray
        root.Children.Add(block)
        return block

    def add_combo(label, editable=False):
        add_text(label, top=4)
        combo = ComboBox()
        combo.IsEditable = editable
        combo.IsTextSearchEnabled = True
        root.Children.Add(combo)
        return combo

    def add_search_combo(label, names):
        """
        Список семейств с полем поиска слева: ввод фильтрует список по части
        имени (core.filter_names); если найдено одно — оно и выбирается.
        """
        add_text(label + tr(u" — слева поиск по части имени"), top=4)
        row = DockPanel()
        search = TextBox()
        search.Width = 170
        search.Padding = Thickness(2)
        search.Margin = Thickness(0, 0, 6, 0)
        search.ToolTip = tr(u"Поиск: введите часть имени семейства (можно несколько слов)")
        DockPanel.SetDock(search, Dock.Left)
        row.Children.Add(search)
        combo = ComboBox()
        combo.IsTextSearchEnabled = True
        row.Children.Add(combo)
        root.Children.Add(row)
        found = add_text(u"", gray=True)

        def on_search(sender, args):
            current = combo.SelectedItem
            matches = core.filter_names(names, search.Text)
            combo.Items.Clear()
            for name in matches:
                combo.Items.Add(name)
            if current in matches:
                combo.SelectedItem = current
            elif len(matches) == 1:
                combo.SelectedIndex = 0
            if (search.Text or u"").strip():
                found.Text = tr(u"Найдено: {} из {}").format(len(matches), len(names))
            else:
                found.Text = u""

        search.TextChanged += on_search
        return combo

    def fill(combo, items, selected):
        combo.Items.Clear()
        for item in items:
            combo.Items.Add(item)
        if selected and selected in items:
            combo.SelectedItem = selected
        elif selected and combo.IsEditable:
            combo.Text = selected
        elif len(items) == 1:
            combo.SelectedIndex = 0

    add_text(tr(u"СС1-8Mile: что и куда ставить"), bold=True, size=16, bottom=4)
    add_text(tr(u"Списки — семейства, загруженные в проект. При запуске все экземпляры "
             u"выбранных типов кросса и подвода на отмеченных уровнях удаляются и "
             u"ставятся заново."), gray=True, bottom=4)

    # --- шахта СС ---------------------------------------------------------
    add_text(tr(u"Шахта СС *"), bold=True, top=12)
    add_text(tr(u"Шахта СС — экземпляр этого семейства (Обобщённая модель), у типа "
             u"которого отмечена выбранная галочка (параметр Да/Нет, например «СС»; "
             u"у шахт других систем отмечены «СБ», «СПЗ»…)."), gray=True)
    shaft_family = add_search_combo(tr(u"Семейство шахты"), generic_names)
    shaft_param = add_combo(tr(u"Галочка шахты СС"))

    def fill_shaft_params(family_name, selected_param):
        fill(shaft_param, family_flags(family_name), selected_param or DEFAULT_SHAFT_FLAG)

    fill(shaft_family, generic_names, values.get("shaft_family_name"))
    fill_shaft_params(shaft_family.SelectedItem, values.get("shaft_param"))

    def on_shaft_family(sender, args):
        fill_shaft_params(shaft_family.SelectedItem, None)

    shaft_family.SelectionChanged += on_shaft_family

    # --- кросс, подвод ------------------------------------------------------
    symbol_combos = {}
    for role, family_key, type_key, label in SYMBOL_KEYS:
        add_text(tr(label) + u" *", bold=True, top=12)
        family_combo = add_search_combo(tr(u"Семейство"), all_names)
        type_combo = add_combo(tr(u"Тип"))
        fill(family_combo, all_names, values.get(family_key))
        fill(type_combo, family_types.get(family_combo.SelectedItem, []), values.get(type_key))
        saved_family = values.get(family_key)
        if saved_family and saved_family not in family_types:
            missing = add_text(tr(u"Сохранённое семейство «{}» не загружено в проект.").format(
                saved_family), gray=True)
            missing.Foreground = Brushes.IndianRed

        def on_family(sender, args, type_combo=type_combo):
            fill(type_combo, family_types.get(sender.SelectedItem, []), None)

        family_combo.SelectionChanged += on_family
        symbol_combos[role] = (family_combo, type_combo)

    # --- тип цепи -------------------------------------------------------------
    from lowlife.generic_circuits_settings import SYSTEM_TYPE_RU, _available_system_type_names

    add_text(tr(u"Тип электрической цепи"), bold=True, top=12)
    add_text(tr(u"Какой цепью соединять кросс №1 шахты с каждым подводом."), gray=True)
    system_names = _available_system_type_names()
    saved_system = values.get(CIRCUIT_SYSTEM_TYPE_KEY) or DEFAULT_CIRCUIT_SYSTEM_TYPE
    if saved_system not in system_names:
        system_names.append(saved_system)
    system_combo = ComboBox()
    for name in system_names:
        ru = None if i18n.is_en() else SYSTEM_TYPE_RU.get(name)
        system_combo.Items.Add(u"{} ({})".format(name, ru) if ru else name)
    system_combo.SelectedIndex = system_names.index(saved_system)
    root.Children.Add(system_combo)

    # --- остальное ----------------------------------------------------------
    other_btn = Button()
    other_btn.Content = tr(u"Помещения, параметры и высоты…")
    other_btn.Padding = Thickness(10, 4, 10, 4)
    other_btn.Margin = Thickness(0, 16, 0, 0)
    other_btn.HorizontalAlignment = HorizontalAlignment.Left
    root.Children.Add(other_btn)
    add_text(tr(u"Имена прихожей и соседних помещений, параметр имени лота, параметр "
             u"«Помещение» оборудования, высоты кроссов и подвода."), gray=True, top=2)

    def on_other(sender, args):
        # Окно без Topmost — дочернее окно не застрянет позади (см. CLAUDE.md).
        SETTINGS.get_settings_interactive()

    other_btn.Click += on_other

    buttons = StackPanel()
    buttons.Orientation = Orientation.Horizontal
    buttons.HorizontalAlignment = HorizontalAlignment.Right
    buttons.Margin = Thickness(0, 16, 0, 0)
    root.Children.Add(buttons)

    cancel_btn = Button()
    cancel_btn.Content = tr(u"Отмена")
    cancel_btn.Padding = Thickness(10, 4, 10, 4)
    cancel_btn.Margin = Thickness(0, 0, 8, 0)
    buttons.Children.Add(cancel_btn)

    ok_btn = Button()
    ok_btn.Content = tr(u"Сохранить")
    ok_btn.Padding = Thickness(10, 4, 10, 4)
    ok_btn.FontWeight = FontWeights.Bold
    buttons.Children.Add(ok_btn)

    result = {"saved": False}

    def on_ok(sender, args):
        update = {
            "shaft_family_name": shaft_family.SelectedItem or u"",
            "shaft_param": shaft_param.SelectedItem or u"",
            CIRCUIT_SYSTEM_TYPE_KEY: (system_names[system_combo.SelectedIndex]
                                      if system_combo.SelectedIndex >= 0
                                      else DEFAULT_CIRCUIT_SYSTEM_TYPE),
        }
        for role, family_key, type_key, label in SYMBOL_KEYS:
            family_combo, type_combo = symbol_combos[role]
            update[family_key] = family_combo.SelectedItem or u""
            update[type_key] = type_combo.SelectedItem or u""
        problems = missing_main(update)
        if problems:
            forms.alert(tr(u"Заполните:\n\n") + u"\n".join(problems))
            return
        SETTINGS.store.update(update)
        result["saved"] = True
        win.Close()

    def on_cancel(sender, args):
        win.Close()

    ok_btn.Click += on_ok
    cancel_btn.Click += on_cancel

    ui_theme.apply(win).ShowDialog()
    return result["saved"]
