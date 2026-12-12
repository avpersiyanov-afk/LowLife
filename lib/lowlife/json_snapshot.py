# -*- coding: utf-8 -*-
"""
Снимок модели в JSON и обратная загрузка правок из него в модель
(кнопки ToolsSchedules.panel/ModelToJson и JsonToModel).

Зачем: снимок можно отдать Claude (или любому другому инструменту) —
проанализировать модель, найти ошибки, предложить правки, — а изменённый
файл загрузить обратно. Модель при этом меняется только кнопкой загрузки,
после предпросмотра «было → станет», одной транзакцией (Ctrl+Z отменяет).

Формат (version 1) — см. README_LINES ниже, они же пишутся в сам файл,
чтобы тот, кто его правит, знал правила без этой документации:
  - "params"      — записываемые параметры экземпляра — загрузка переносит
                    их обратно в модель;
  - "location"    — координаты и поворот (json_snapshot_geometry) — загрузка
                    перемещает/поворачивает элемент, у марок — голову марки;
  - "readonly"    — только чтение (вычисляемые, ссылки на элементы) — для
                    анализа, на загрузке игнорируется;
  - "type_params" — параметры типа, тоже только для анализа (изменение
                    параметра типа меняет все экземпляры — через этот
                    сценарий намеренно не делается);
  - "circuit"     — у электрических цепей: панель и элементы цепи (UniqueId);
  - "tag"         — у марок: вид и маркируемые элементы (UniqueId);
  - "room"/"space"— помещение/пространство, где стоит элемент, и раздел
                    "rooms" с контурами/площадями (json_snapshot_rooms) —
                    только для анализа;
  - "new"         — (раздел верхнего уровня) элементы, которые загрузка
                    СОЗДАЁТ (json_snapshot_create); "catalog" — загруженные
                    типоразмеры, из которых их выбирать;
  - "uid"/"id"    — ключ связи с элементом (сначала UniqueId, запасной — Id);
  - "h"           — отпечатки значений "params" на момент выгрузки, по
                    параметру. На загрузке по ним видно, что именно правили
                    в файле (значение ≠ отпечатку), а что меняли в модели
                    после выгрузки (модель ≠ отпечатку). Нетронутые в файле
                    значения не пишутся вовсе — иначе они откатили бы
                    чужие изменения модели; правка поверх изменения модели
                    — конфликт (по умолчанию не отмечен), чтобы не затереть
                    чужую работу молча. Отпечаток положения — под ключом
                    json_snapshot_geometry.LOCATION_KEY.

Значения — текст «как видно в Revit» (params.param_to_text / set_param_text,
та же пара, что у обмена спецификаций с Excel): числа — в единицах проекта,
«Да/Нет» — да/нет.
"""

from lowlife.element_ids import id_value
try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str

try:
    basestring  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    basestring = str

try:
    long  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    long = int


import datetime
from lowlife.i18n import tr
import io
import json
from collections import OrderedDict

from Autodesk.Revit.DB import (
    BuiltInCategory, CategoryType, FilteredElementCollector, IndependentTag,
    StorageType,
)
from Autodesk.Revit.DB.Electrical import ElectricalSystem

from lowlife.geometry import get_element_level
from lowlife.params import param_to_text, set_param_text
from lowlife.json_snapshot_common import (
    Change, Partial, category_name as _category_name, find_element as _find_element,
    fingerprint as _fingerprint, safe_name as _safe_name, short as _short,
)
from lowlife import json_snapshot_geometry as geometry
from lowlife import json_snapshot_rooms as rooms
from lowlife import json_snapshot_create as create

FORMAT = u"lowlife-snapshot"
VERSION = 1

SCOPE_VIEW = "view"
SCOPE_SELECTION = "selection"
SCOPE_ALL = "all"

# StorageType.None — «None» в Python 2 ключевое слово, через точку не достать
_STORAGE_NONE = getattr(StorageType, "None")

README_LINES = [
    u"Снимок модели Revit, выгружен кнопкой LowLife «Модель → JSON».",
    u"Обратно в модель загружаются \"params\" и \"location\" элементов "
    u"(кнопка «JSON → модель», с предпросмотром перед записью).",
    u"Можно менять значения в \"params\" и добавлять туда ключи — имена "
    u"существующих параметров экземпляра этого элемента.",
    u"Значения — текст, как в Revit: числа в единицах проекта (\"1500\"), "
    u"«Да/Нет» — \"Да\"/\"Нет\". Пустая строка очищает текстовый параметр.",
    u"Удаление ключа из \"params\" ничего не меняет в модели.",
    u"\"location\": координаты в мм в системе координат проекта. Изменённый "
    u"\"point_mm\" перемещает элемент, \"rotation_deg\" поворачивает его "
    u"вокруг вертикали (градусы, абсолютное значение), \"start_mm\"/"
    u"\"end_mm\" задают концы линейного элемента (кроме дуг, \"shape\": "
    u"\"arc\"), \"tag_head_mm\" переносит голову марки.",
    u"\"readonly\", \"type_params\", \"circuit\", \"tag\", \"level\", "
    u"\"room\", \"space\", раздел \"rooms\" и прочие поля — только для "
    u"анализа, их правки игнорируются.",
    u"\"rooms\": помещения и пространства (текущая модель и связи) — номер, "
    u"имя, уровень, площадь (м²), объём (м³), высота, контуры \"boundary_mm\" "
    u"(список контуров из точек [x, y] в мм, первый — внешний) в той же системе "
    u"координат, что \"location\". \"room\"/\"space\" у элемента — ссылка "
    u"на запись в \"rooms\" по \"uid\".",
    u"Не менять \"uid\", \"id\" и \"h\" — по ним загрузка находит элемент и "
    u"отличает правки в файле от изменений модели после выгрузки.",
    u"Записи, добавленные в \"elements\", игнорируются; удалённые из файла "
    u"элементы из модели не удаляются.",
    u"Создать новые элементы — добавить объекты в раздел \"new\": "
    u"{\"family\", \"type\" (из \"catalog\"), \"point_mm\": [x, y, z], "
    u"необязательно \"level\" (имя уровня, иначе ближайший снизу), "
    u"\"rotation_deg\", \"params\": {…}}. Для семейств на основе грани/"
    u"рабочей плоскости вместо family/type — \"copy_of\": uid существующего "
    u"экземпляра (например \"example_uid\" из каталога), можно вместе с "
    u"\"type\" для замены типоразмера; для семейств на основе стены — "
    u"\"host\": uid стены текущей модели. Если в 10 мм от точки уже стоит "
    u"такой же типоразмер — запись пропускается (повторная загрузка не "
    u"плодит дубли).",
]


def _bic_ids(*names):
    ids = set()
    for name in names:
        try:
            ids.add(int(getattr(BuiltInCategory, name)))
        except Exception:
            pass
    return ids


# Служебное, что попадает в коллектор, но данными модели не является.
# В отличие от selection.is_pickable_model_element, обобщённые модели и
# помещения НЕ отсекаются — маркеры трассы СКС/СКУД и помещения как раз
# нужны в снимке.
_JUNK_CATEGORY_IDS = _bic_ids(
    "OST_Grids", "OST_Levels", "OST_Lines", "OST_CLines", "OST_SketchLines",
    "OST_RvtLinks", "OST_SectionBox", "OST_Cameras", "OST_Viewers",
    "OST_ScopeBoxes", "OST_Views", "OST_Sheets", "OST_Viewports",
    "OST_ProjectInformation", "OST_Materials", "OST_IOSModelGroups",
    "OST_WeakDims", "OST_Constraints",
)
_CIRCUIT_CATEGORY_IDS = _bic_ids("OST_ElectricalCircuit")
_SPATIAL_CATEGORY_IDS = _bic_ids("OST_Rooms", "OST_MEPSpaces", "OST_Areas")


def _category_id(el):
    try:
        return id_value(el.Category.Id)
    except Exception:
        return None


def _is_exportable(el, allow_annotation=False):
    try:
        if el.Document.IsLinked:
            return False
    except Exception:
        pass
    try:
        cat = el.Category
    except Exception:
        cat = None
    if cat is None:
        return False
    try:
        cid = id_value(cat.Id)
    except Exception:
        return False
    if cid in _JUNK_CATEGORY_IDS:
        return False
    if cid in _CIRCUIT_CATEGORY_IDS or allow_annotation:
        return True
    try:
        return cat.CategoryType == CategoryType.Model
    except Exception:
        return False


def _is_writable(p):
    try:
        if p.IsReadOnly:
            return False
        st = p.StorageType
        return st != StorageType.ElementId and st != _STORAGE_NONE
    except Exception:
        return False


def _instance_params(el):
    u"""[(имя, Parameter)] без дублей имён (первый встреченный — тот же, что
    найдёт загрузка), в порядке имён."""
    seen = {}
    try:
        for p in el.Parameters:
            try:
                seen.setdefault(p.Definition.Name, p)
            except Exception:
                pass
    except Exception:
        pass
    return sorted(seen.items(), key=lambda kv: kv[0].lower())


# --- отбор элементов -------------------------------------------------------

def collect_elements(doc, uidoc, options):
    u"""
    Элементы для снимка по настройкам: область (активный вид / выделение /
    весь документ) и фильтр категорий по имени (пусто — все). Возвращает
    (список элементов, текст ошибки или None).
    """
    scope = options.get("scope") or SCOPE_VIEW
    cat_names = set(options.get("categories") or [])

    if scope == SCOPE_SELECTION:
        ids = list(uidoc.Selection.GetElementIds())
        if not ids:
            return [], (tr(u"В настройках выбрана выгрузка выделенных элементов, "
                        u"а в Revit ничего не выделено."))
        raw = [doc.GetElement(i) for i in ids]
        allow_annotation = True
    elif scope == SCOPE_ALL:
        raw = (FilteredElementCollector(doc)
               .WhereElementIsNotElementType().ToElements())
        allow_annotation = False
    else:
        view = doc.ActiveView
        try:
            raw = (FilteredElementCollector(doc, view.Id)
                   .WhereElementIsNotElementType().ToElements())
        except Exception:
            return [], (tr(u"Не удалось собрать элементы активного вида «{}». "
                        u"Откройте план/3D-вид или выберите в настройках "
                        u"другую область.").format(_safe_name(view)))
        allow_annotation = False

    out = []
    for el in raw:
        if el is None or not _is_exportable(el, allow_annotation):
            continue
        if cat_names and _category_name(el) not in cat_names:
            continue
        out.append(el)
    return out, None


def _circuit_members(system):
    members = []
    try:
        for m in system.Elements:
            members.append(m)
    except Exception:
        pass
    return members


def add_circuits(doc, elements):
    u"""
    Дополнить список электрическими цепями, в которые входят выгружаемые
    элементы (как устройство или как панель). Цепей на виде не видно,
    поэтому коллектор по виду их не находит — добираем отдельно.
    """
    ids = set(id_value(el.Id) for el in elements)
    extra = []
    for system in FilteredElementCollector(doc).OfClass(ElectricalSystem):
        if id_value(system.Id) in ids:
            continue
        related = False
        try:
            base = system.BaseEquipment
            related = base is not None and id_value(base.Id) in ids
        except Exception:
            pass
        if not related:
            related = any(id_value(m.Id) in ids for m in _circuit_members(system))
        if related:
            extra.append(system)
            ids.add(id_value(system.Id))
    return list(elements) + extra


def collect_all(doc, uidoc, options):
    u"""
    Всё, что попадёт в "elements": элементы по области/категориям плюс, по
    настройкам, их электрические цепи и марки. (список, ошибка или None).
    """
    elements, error = collect_elements(doc, uidoc, options)
    if error:
        return [], error
    if options.get("include_circuits"):
        elements = add_circuits(doc, elements)
    if options.get("include_tags"):
        view = doc.ActiveView if (options.get("scope") or SCOPE_VIEW) == SCOPE_VIEW else None
        elements = list(elements) + geometry.collect_tags(doc, elements, view)
    return elements, None


# --- выгрузка --------------------------------------------------------------

def _circuit_info(system):
    try:
        base = system.BaseEquipment
    except Exception:
        base = None
    return OrderedDict([
        ("panel", base.UniqueId if base is not None else None),
        ("elements", [m.UniqueId for m in _circuit_members(system)]),
    ])


def element_record(doc, el, options, room_index=None, used_rooms=None):
    u"""Запись одного элемента снимка (OrderedDict — читаемый порядок ключей).
    room_index — rooms.RoomIndex, если выгружаются помещения; UniqueId
    найденных помещений добавляются в used_rooms."""
    param_filter = options.get("param_names") or None
    names = set(param_filter) if param_filter else None
    include_empty = bool(options.get("include_empty"))

    type_el = None
    try:
        type_el = doc.GetElement(el.GetTypeId())
    except Exception:
        pass

    rec = OrderedDict()
    rec["id"] = id_value(el.Id)
    rec["uid"] = el.UniqueId
    rec["category"] = _category_name(el)
    if type_el is not None:
        rec["family"] = getattr(type_el, "FamilyName", None) or u""
        rec["type"] = _safe_name(type_el)
    else:
        rec["name"] = _safe_name(el)
    try:
        level = get_element_level(doc, el)
    except Exception:
        level = None
    if level is not None:
        rec["level"] = _safe_name(level)

    is_tag = isinstance(el, IndependentTag)
    loc = None
    if options.get("include_location") or is_tag:
        loc = geometry.location_record(el)
        if loc is not None:
            rec["location"] = loc

    params = OrderedDict()
    readonly = OrderedDict()
    for name, p in _instance_params(el):
        if names is not None and name not in names:
            continue
        text = param_to_text(p)
        if not text and not include_empty:
            continue
        if _is_writable(p):
            params[name] = text
        elif options.get("include_readonly"):
            readonly[name] = text
    rec["params"] = params
    if readonly:
        rec["readonly"] = readonly

    if options.get("include_type_params") and type_el is not None:
        tparams = OrderedDict()
        for name, p in _instance_params(type_el):
            if names is not None and name not in names:
                continue
            text = param_to_text(p)
            if text or include_empty:
                tparams[name] = text
        if tparams:
            rec["type_params"] = tparams

    if isinstance(el, ElectricalSystem):
        rec["circuit"] = _circuit_info(el)
    if is_tag:
        rec["tag"] = geometry.tag_info(doc, el)
    elif room_index is not None and not isinstance(el, ElectricalSystem) \
            and _category_id(el) not in _SPATIAL_CATEGORY_IDS:
        point = rooms.element_point(el)
        for kind in (u"room", u"space"):
            entry = room_index.find(point, kind)
            if entry is not None:
                rec[kind] = rooms.link_info(entry)
                if used_rooms is not None:
                    used_rooms.add(entry.el.UniqueId)

    hashes = OrderedDict((name, _fingerprint(text)) for name, text in params.items())
    if loc is not None:
        hashes[geometry.LOCATION_KEY] = _fingerprint(geometry.location_text(loc))
    rec["h"] = hashes
    return rec


def build_snapshot(doc, elements, options):
    u"""Весь снимок: шапка (документ, настройки выгрузки, правила) + элементы."""
    view_name = None
    if (options.get("scope") or SCOPE_VIEW) == SCOPE_VIEW:
        view_name = _safe_name(doc.ActiveView)
    settings_info = OrderedDict([
        ("scope", options.get("scope") or SCOPE_VIEW),
        ("view", view_name),
        ("categories", list(options.get("categories") or [])),
        ("param_filter", list(options.get("param_names") or []) or None),
        ("include_readonly", bool(options.get("include_readonly"))),
        ("include_type_params", bool(options.get("include_type_params"))),
        ("include_empty", bool(options.get("include_empty"))),
        ("include_circuits", bool(options.get("include_circuits"))),
        ("include_location", bool(options.get("include_location"))),
        ("include_tags", bool(options.get("include_tags"))),
        ("include_rooms", bool(options.get("include_rooms"))),
        ("include_catalog", bool(options.get("include_catalog"))),
        ("room_params", list(options.get("room_param_names") or [])),
    ])

    room_index = rooms.RoomIndex(doc) if options.get("include_rooms") else None
    used_rooms = set()
    records = [element_record(doc, el, options, room_index, used_rooms)
               for el in elements]

    snapshot = OrderedDict([
        ("format", FORMAT),
        ("version", VERSION),
        ("readme", README_LINES),
        ("document", OrderedDict([
            ("title", doc.Title),
            ("path", doc.PathName or u""),
        ])),
        ("exported_at", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("settings", settings_info),
        ("elements", records),
    ])
    if room_index is not None:
        snapshot["rooms"] = rooms.rooms_section(
            room_index, used_rooms, _level_elevations(doc, elements, options),
            options.get("room_param_names") or [])
    if options.get("include_catalog"):
        cats = options.get("categories") or sorted(set(
            _category_name(el) for el in elements
            if not isinstance(el, (ElectricalSystem, IndependentTag))))
        snapshot["catalog"] = create.catalog_section(doc, cats)
    snapshot["new"] = []
    return snapshot


def _level_elevations(doc, elements, options):
    u"""Отметки (футы, координаты проекта) уровней выгружаемых элементов и
    уровня активного плана — по ним отбираются помещения для "rooms".
    Для выгрузки всего документа — пусто (= все помещения)."""
    if (options.get("scope") or SCOPE_VIEW) == SCOPE_ALL:
        return []
    levels = {}
    for el in elements:
        try:
            level = get_element_level(doc, el)
        except Exception:
            level = None
        if level is not None:
            levels[id_value(level.Id)] = level
    if (options.get("scope") or SCOPE_VIEW) == SCOPE_VIEW:
        try:
            gen = doc.ActiveView.GenLevel
            if gen is not None:
                levels[id_value(gen.Id)] = gen
        except Exception:
            pass
    out = []
    for level in levels.values():
        z = getattr(level, "ProjectElevation", None)
        out.append(z if z is not None else level.Elevation)
    return out


def write_snapshot(path, snapshot):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(unicode(json.dumps(snapshot, ensure_ascii=False, indent=2)))


# --- подсказки для окна настроек ------------------------------------------

def list_model_category_names(doc):
    u"""Имена категорий, у которых в документе есть выгружаемые элементы."""
    names = set()
    for el in FilteredElementCollector(doc).WhereElementIsNotElementType():
        if _is_exportable(el):
            nm = _category_name(el)
            if nm:
                names.add(nm)
    return sorted(names, key=lambda s: s.lower())


def list_param_names(doc, category_names, per_category=200):
    u"""
    Имена параметров экземпляра у элементов выбранных категорий (пусто —
    всех). По каждой категории смотрим не больше per_category элементов:
    набор параметров у элементов одной категории почти всегда одинаков,
    а полный обход большой модели ради подсказки — лишнее ожидание.
    Возвращает [(имя, записываемый ли хоть у кого-то)].
    """
    cat_names = set(category_names or [])
    seen_per_cat = {}
    names = {}
    for el in FilteredElementCollector(doc).WhereElementIsNotElementType():
        if not _is_exportable(el):
            continue
        cat = _category_name(el)
        if cat_names and cat not in cat_names:
            continue
        n = seen_per_cat.get(cat, 0)
        if n >= per_category:
            continue
        seen_per_cat[cat] = n + 1
        for name, p in _instance_params(el):
            names[name] = names.get(name, False) or _is_writable(p)
    return sorted(names.items(), key=lambda kv: kv[0].lower())


# --- загрузка --------------------------------------------------------------

def read_snapshot(path):
    u"""Прочитать файл снимка. Возвращает (data, текст ошибки или None)."""
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            data = json.loads(f.read())
    except Exception as exc:
        return None, tr(u"Не удалось прочитать JSON:\n{}").format(exc)
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return None, (tr(u"Файл не похож на снимок LowLife (нет \"format\": "
                      u"\"{}\").").format(FORMAT))
    if not isinstance(data.get("elements"), list):
        return None, tr(u"В файле нет списка \"elements\".")
    try:
        version = int(data.get("version") or 0)
    except Exception:
        version = 0
    if version > VERSION:
        return None, (tr(u"Снимок сделан более новой версией LowLife (формат {}), "
                      u"обновите расширение.").format(version))
    return data, None


def _value_text(value):
    u"""Значение из JSON -> текст для записи; None, если значение не годится."""
    if value is None:
        return u""
    if isinstance(value, bool):
        return u"Да" if value else u"Нет"
    if isinstance(value, (int, long, float)):
        return unicode(value)
    if isinstance(value, basestring):
        return unicode(value)
    return None


def _write_param(p, text):
    return None if set_param_text(p, text) else tr(u"Revit не принял значение")


def _plan_params(el, params, hashes, res):
    u"""Правки параметров одного элемента (список Change), счётчики — в res."""
    eid = id_value(el.Id)
    pmap = dict(_instance_params(el))
    out = []
    for name, raw in params.items():
        p = pmap.get(name)
        if p is None:
            res["no_param"].append((eid, name))
            continue
        if not _is_writable(p):
            res["read_only"].append((eid, name))
            continue
        new = _value_text(raw)
        if new is None:
            res["bad_value"].append((eid, name, tr(u"не текст/число")))
            continue
        old = param_to_text(p)
        if old.strip() == new.strip():
            res["unchanged"] += 1
            continue
        orig = hashes.get(name)
        if orig is not None and _fingerprint(new) == orig:
            # в файле не правили, а модель с выгрузки изменилась —
            # не откатываем чужое изменение
            res["not_edited"] += 1
            continue
        # параметра не было в выгрузке (пустой или не в фильтре) —
        # считался пустым; модель ≠ исходному -> правка поверх чужой
        conflict = _fingerprint(old) != (orig if orig is not None
                                         else _fingerprint(u""))
        if not new.strip() and p.StorageType != StorageType.String:
            res["bad_value"].append(
                (eid, name, tr(u"пустое значение у числового параметра")))
            continue
        label = u"{} · ID {} · «{}»: «{}» → «{}»".format(
            _category_name(el), eid, name, _short(old), _short(new))
        out.append(Change(
            label, lambda p=p, new=new: _write_param(p, new), conflict))
    return out


def plan_changes(doc, data):
    u"""
    Сравнить снимок с текущей моделью. Ничего не пишет. Возвращает dict:
      changes        — [Change] (сначала конфликтные);
      unchanged      — сколько значений совпало с моделью;
      not_edited     — сколько значений в файле не правили, а в модели они
                       с выгрузки изменились (не пишутся);
      no_element     — [id/uid] элементов, которых нет в модели;
      no_param       — [(id, имя)] параметров, которых нет у элемента;
      read_only      — [(id, имя)] параметров только для чтения;
      bad_value      — [(id, имя, причина)] значений, которые не записать
                       (у записей "new" id = "new[i]");
      exists         — ["new[i]"] записей "new", на месте которых уже стоит
                       такой же типоразмер (не создаются).
    """
    res = {"changes": [], "unchanged": 0, "not_edited": 0, "no_element": [],
           "no_param": [], "read_only": [], "bad_value": [], "exists": []}
    conflicts = []
    plain = []

    for rec in data.get("elements") or []:
        if not isinstance(rec, dict):
            continue
        params = rec.get("params")
        if not isinstance(params, dict):
            params = {}
        has_location = isinstance(rec.get("location"), dict)
        if not params and not has_location:
            continue

        el = _find_element(doc, rec)
        if el is None:
            res["no_element"].append(rec.get("id") or rec.get("uid"))
            continue

        hashes = rec.get("h")
        if not isinstance(hashes, dict):
            hashes = {}

        for ch in _plan_params(el, params, hashes, res):
            (conflicts if ch.conflict else plain).append(ch)
        if has_location:
            ch = geometry.plan_location(doc, el, rec, hashes, res)
            if ch is not None:
                (conflicts if ch.conflict else plain).append(ch)

    plain.extend(create.plan_new(doc, data.get("new"), res))

    res["changes"] = conflicts + plain
    return res


def apply_changes(changes):
    u"""Записать правки. Вызывать внутри транзакции. (сколько записано,
    [ошибки и замечания]) — правка с замечанием (Partial) считается записанной."""
    done = 0
    errors = []
    for ch in changes:
        try:
            err = ch.apply()
        except Exception as exc:
            err = unicode(exc) or exc.__class__.__name__
        if err:
            errors.append(u"{}: {}".format(ch.label, err))
        if not err or isinstance(err, Partial):
            done += 1
    return done, errors
