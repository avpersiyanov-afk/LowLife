# -*- coding: utf-8 -*-
"""
Общие константы и логика для инструментов СКС
(структурированная кабельная система / телекоммуникационные трассы).
"""

# Значения по умолчанию НЕ заданы намеренно: имена семейств/параметров —
# соглашение конкретного проекта/компании, и не должны лежать открытым
# текстом в репозитории. Пользователь вводит их в окне настроек
# (scs_settings.py) при первом запуске — там же они и сохраняются
# (в JSON-файле %APPDATA%\pyRevit\LowLifeSCS_settings.json на его машине).
# См. docs/scs-panel.md за инструкцией, что именно нужно указать и какие
# параметры должны быть в семействах.
from lowlife.element_ids import id_value
FAMILY_FILTER = u""

CABLE_PARAM_NAME = u""
ROUTE_PARAM_NAME = u""
ROUTE_PARAM_VALUE = u""
ROUTE_PARAM_VALUE_RISER = u""
# Форсированный тип прокладки кабеля для панелей/стояков (не для
# устройств — устройства больше не отдельная точка вставки, см.
# PlaceRouteNodes/script.py).
DEVICE_CABLE_TYPE_VALUE = u""

OFFSET_PARAM_NAMES = []

# Ключевые слова для распознавания панелей/стояков — это просто общая
# лексика (не привязана к чьим-то внутренним именам параметров), поэтому
# для них оставлены разумные значения по умолчанию.
PANEL_KEYWORDS = [u"панель", u"кросс", u"шкаф"]
PANEL_EXCLUDE_KEYWORDS = []

RISER_KEYWORDS = [u"стояк"]
RISER_EXCLUDE_KEYWORDS = []

# Ключевые слова для распознавания типовой аннотации стояка (стрелка
# подъёма/опуска) — отдельные от RISER_KEYWORDS, т.к. имя типа
# аннотации обычно не содержит слова "стояк" (см. PlaceRouteNodes).
RISER_ANNOTATION_KEYWORDS = []

# Порядок разрешения категории точки, если она попала сразу в несколько
# (например рядом и панель, и стояк) — первая подошедшая побеждает.
CATEGORY_PRIORITY = ("riser", "panel", "route")


def safe_element_name(el):
    """
    Имя элемента через Element.Name.GetValue(el) — прямой доступ el.Name
    в IronPython у некоторых типов Revit-элементов (в т.ч. FamilySymbol)
    падает с ошибкой неоднозначного связывания свойства и уходит в
    except, поэтому используем статическое свойство через рефлексию.
    Возвращает None, если имя получить не удалось никаким способом.
    """
    from Autodesk.Revit.DB import Element

    try:
        return Element.Name.GetValue(el)
    except:
        try:
            return el.Name
        except:
            return None


def detect_cable_type(el):
    """Тип прокладки кабеля по имени типоразмера/семейства сегмента трассы."""
    # The bundled symbol defines the method even with custom type names.
    try:
        flags = [el.Symbol.LookupParameter(n) for n in (u"LL Circle", u"LL Channel", u"LL Cover")]
        if all(flags):
            value = tuple(p.AsInteger() for p in flags)
            exposed = el.Symbol.LookupParameter(u"LL Exposed")
            if value == (1, 0, 0) and exposed and exposed.AsInteger():
                return u"Труба открыто"
            method = {(1, 0, 0): u"Труба", (0, 1, 0): u"Лоток", (0, 1, 1): u"Короб"}.get(value)
            if method:
                return method
    except Exception:
        pass
    names = []
    try:
        names.append((safe_element_name(el.Symbol) or "").lower())
    except:
        pass
    try:
        names.append((safe_element_name(el) or "").lower())
    except:
        pass
    try:
        names.append((safe_element_name(el.Symbol.Family) or "").lower())
    except:
        pass

    for s in names:
        if (u"трубе" in s or u"труба" in s) and u"открыто" in s:
            return u"Труба открыто"
        if u"в коробе" in s or u"короб" in s.split():
            return u"Короб"
        if u"лотке" in s or u"лоток" in s:
            return u"Лоток"
        if u"трубе" in s or u"труба" in s:
            return u"Труба"
    return None


def _element_text(el):
    values = []
    try:
        values.append((safe_element_name(el) or "").lower())
    except:
        pass
    try:
        values.append((safe_element_name(el.Symbol) or "").lower())
    except:
        pass
    try:
        values.append((safe_element_name(el.Symbol.Family) or "").lower())
    except:
        pass
    return " | ".join(values)


def classify_element(el, categories):
    """
    Определяет категорию элемента по ключевым словам в его имени/семействе.

    categories — список (name, keywords, exclude_keywords), проверяется
    по порядку; возвращает name первой подошедшей категории или None,
    если не одна не подошла (или подошли только слова-исключения).

    Ключевые слова приводятся к нижнему регистру здесь же (а не только
    "text", который уже lower()) — они часто приходят из пользовательских
    настроек (например «Ключевое слово изолятора») и могут быть введены с
    большой буквы; без этого сравнение "Слово" in "текст в нижнем
    регистре" никогда не совпадает, и классификация молча не срабатывает
    ни для одного элемента.
    """
    text = _element_text(el)

    for name, keywords, exclude_keywords in categories:
        if any(word.lower() in text for word in exclude_keywords if word):
            continue
        if any(word.lower() in text for word in keywords if word):
            return name

    return None


def keyword_match_rank(el, keywords, exclude_keywords=None):
    """
    Индекс (с 0) первого подошедшего слова из keywords в тексте имени/
    семейства/типа элемента — чем меньше индекс, тем выше приоритет.
    None, если не подошло ни одно слово (или подошло только слово-
    исключение).

    Нужно, когда среди elements, подходящих под classify_element по ЛЮБОМУ
    из нескольких ключевых слов, требуется выбрать только тех, кто подошёл
    под САМОЕ ПРИОРИТЕТНОЕ слово в списке — например PANEL_KEYWORDS может
    содержать несколько слов ("шкаф СКС", "щит") для разных типов
    оборудования, которые на плане иногда рядом; RenumberAddresses
    использует это, чтобы на этаже с несколькими такими "панелями" в
    корни адресации попадал только тип, перечисленный в настройках первым
    (см. ROOT_SEARCH_MARGIN / select_root_sources).
    """
    text = _element_text(el)

    if exclude_keywords and any(word.lower() in text for word in exclude_keywords if word):
        return None

    for i, word in enumerate(keywords):
        if word and word.lower() in text:
            return i

    return None


def resolve_category(categories, priority=CATEGORY_PRIORITY):
    """Из списка категорий, собранных для объединённого узла, выбирает одну по приоритету."""
    present = set(c for c in categories if c)
    for name in priority:
        if name in present:
            return name
    return priority[-1]


def is_excluded_device(el, excluded_keywords):
    """Резервный (исключаемый из расчёта) порт — по ключевым словам в имени семейства."""
    try:
        fam_name = safe_element_name(el.Symbol.Family)
    except:
        return False
    return any(w.lower() in (fam_name or u"").lower() for w in excluded_keywords if w)


def get_workset_name(el):
    """Имя рабочего набора элемента (штатный BuiltInParameter.ELEM_PARTITION_PARAM)."""
    from Autodesk.Revit.DB import BuiltInParameter

    try:
        p = el.get_Parameter(BuiltInParameter.ELEM_PARTITION_PARAM)
        if p and p.HasValue:
            v = p.AsValueString()
            if v:
                return v
    except:
        pass
    return None


def system_scope_name(el):
    """Match starter types in standalone projects, retaining real workset filters elsewhere."""
    if not el.Document.IsWorkshared and hasattr(el, 'Symbol') and el.Symbol:
        from lowlife.starter_catalog import MODEL_GROUP, GROUP_LABEL, BY_CODE, type_name
        group = MODEL_GROUP.get(safe_element_name(el.Symbol.Family))
        if group:
            from lowlife.starter_library import profile
            saved = profile(el.Document)
            if el.Symbol.UniqueId in saved.get('symbols', {}).values():
                if group == 'COMMON':
                    for system in ('SCS','SKUD'):
                        if safe_element_name(el.Symbol) in (
                                type_name(BY_CODE[k],system) for k in ('route','panelnode','riser')):
                            return GROUP_LABEL[system]
                else:
                    return GROUP_LABEL[group]
    return get_workset_name(el)


def panel_matches(panel, workset_filter_key, norm_fn):
    """Целевая панель — по ключевому слову в имени её рабочего набора."""
    ws = norm_fn(system_scope_name(panel))
    if not ws:
        return False
    return workset_filter_key.lower() in ws.lower()


def collect_target_panel_devices(doc, workset_filter_key, excluded_device_keywords, norm_fn):
    """
    (panel_devices, trunk_links):
    - panel_devices — [(panel_element, [device_element, ...]), ...] — те же
      целевые панели и то же правило "устройство цепи" (первое
      неисключённое, кроме самой панели), что и в
      SyncCircuitsAndLengths.pushbutton — вынесено сюда, чтобы структурная
      схема (BuildScsSchematic) не дублировала этот поиск заново.
      SyncCircuitsAndLengths намеренно не переведён на эту функцию —
      рабочий код, трогать без необходимости не стоит. Панели без ни
      одного подходящего устройства в этот список не попадают.
    - trunk_links — [(panel_a, panel_b), ...] — цепи, у которых "устройство"
      цепи само оказалось целевой панелью (например магистраль/оптическая
      линия между двумя шкафами) — такие цепи в panel_devices НЕ попадают
      (шкаф на схеме — не рядовое устройство своего соседа), каждая пара
      панелей встречается не больше одного раза (по возрастанию Id, не
      важно, с чьей стороны цепь была найдена).
    """
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory

    all_panels = FilteredElementCollector(doc) \
        .OfCategory(BuiltInCategory.OST_ElectricalEquipment) \
        .WhereElementIsNotElementType() \
        .ToElements()

    target_panels = [p for p in all_panels if panel_matches(p, workset_filter_key, norm_fn)]
    target_panel_ids = set(id_value(p.Id) for p in target_panels)

    all_circuits = FilteredElementCollector(doc) \
        .OfCategory(BuiltInCategory.OST_ElectricalCircuit) \
        .WhereElementIsNotElementType() \
        .ToElements()

    from lowlife.circuit_builtins import circuit_panel_name

    circuits_by_panel_name = {}
    for c in all_circuits:
        panel_name = norm_fn(circuit_panel_name(c))
        if panel_name:
            circuits_by_panel_name.setdefault(panel_name, []).append(c)

    result = []
    trunk_links = []
    seen_trunk_pairs = set()

    for panel in target_panels:
        panel_name = norm_fn(panel.Name)
        devices = []

        for c in circuits_by_panel_name.get(panel_name, []):
            try:
                raw_devs = [x for x in c.Elements if x.Id != panel.Id]
            except:
                continue

            trunk_devs = [d for d in raw_devs if id_value(d.Id) in target_panel_ids]
            normal_devs = [
                d for d in raw_devs
                if id_value(d.Id) not in target_panel_ids and not is_excluded_device(d, excluded_device_keywords)
            ]

            for other_panel in trunk_devs:
                pair_key = tuple(sorted((id_value(panel.Id), id_value(other_panel.Id))))
                if pair_key not in seen_trunk_pairs:
                    seen_trunk_pairs.add(pair_key)
                    trunk_links.append((panel, other_panel))

            if normal_devs:
                devices.append(normal_devs[0])

        if devices:
            result.append((panel, devices))

    return result, trunk_links


def clear_stray_address_params(doc, param_names, allowed_type_ids,
                                workset_filter_key=None):
    """
    Находит элементы категорий, где могут стоять маркеры/устройства СКС
    (Обобщённые модели, коммуникационные/электротехнические устройства,
    электрооборудование), у которых заполнен хотя бы один из param_names,
    но чей тип НЕ входит в allowed_type_ids (т.е. это не настоящий
    route/riser маркер) — и очищает эти параметры.

    Нужно, чтобы старые/случайные значения адреса на устройствах не
    попадали в граф маршрута через ADDR_PREV (устройство могло получить
    такое значение до разделения на отдельные семейства панель/устройство/
    маршрут, или было введено вручную).

    workset_filter_key — ограничить очистку одним
    рабочим набором. Нужно, когда несколько дисциплин делят одни и те же
    имена параметров адреса (например СКС и СКУД на общем параметре сегмента):
    без этого очистка одной дисциплины стёрла бы адреса другой. Если не
    заданы, поведение прежнее — по всему документу.

    Возвращает список задетых элементов. Вызывать внутри revit.Transaction.
    """
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory
    from lowlife.params import get_string_param, set_string_param

    categories = [
        BuiltInCategory.OST_GenericModel,
        BuiltInCategory.OST_CommunicationDevices,
        BuiltInCategory.OST_ElectricalFixtures,
        BuiltInCategory.OST_DataDevices,
        BuiltInCategory.OST_ElectricalEquipment
    ]

    cleared = []

    for cat in categories:
        collector = FilteredElementCollector(doc) \
            .OfCategory(cat) \
            .WhereElementIsNotElementType()

        for el in collector:
            try:
                if el.GetTypeId() in allowed_type_ids:
                    continue
            except:
                continue

            if workset_filter_key:
                ws = system_scope_name(el)
                if not ws or workset_filter_key.lower() not in ws.lower():
                    continue

            has_stray_value = any(get_string_param(el, name) for name in param_names)

            if has_stray_value:
                for name in param_names:
                    set_string_param(el, name, u"")
                cleared.append(el)

    return cleared


def _point_sort_key(pt):
    return (pt.X, pt.Y, pt.Z)


def _pick_cluster_point(members, existing_points, tol, points_close_fn):
    """
    Точка кластера должна быть детерминированной (не зависеть от порядка
    обхода узлов, который между запусками может отличаться) — иначе
    повторный запуск PlaceRouteNodes мог случайно сместить "эталонную"
    точку кластера на пару мм и пересечь границу допуска дедупа, создав
    копию элемента рядом со старым вместо его обновления.

    Приоритет:
    1. Точка уже существующего на виде маркера (existing_points), если
       хотя бы один из членов кластера физически рядом с ним — иначе при
       появлении нового близкого узла графа (например, от только что
       добавленного сегмента трассы) кластер мог "утянуть" итоговую точку
       на новый узел вместо уже занятой существующим маркером точки,
       из-за чего дедуп её не находил и создавал дубль рядом.
    2. Точка помеченного узла (панель/стояк), если такой есть в кластере
       — совпадает с реальным положением элемента, а не узла графа линии.
    3. Иначе — точка с наименьшими координатами (X, затем Y, затем Z),
       одна и та же при любом порядке обхода.
    """
    if existing_points:
        for m in members:
            for ex_point in existing_points:
                if points_close_fn(m["point"], ex_point, tol):
                    return ex_point

    marked = [m for m in members if m.get("device") is not None]
    pool = marked if marked else members
    return min((m["point"] for m in pool), key=_point_sort_key)


def merge_nodes(nodes, tol, points_close_fn, existing_points=None):
    """
    Объединяет узлы трассы в кластеры по ТРАНЗИТИВНОЙ близости: два узла
    попадают в один кластер, если между ними есть цепочка узлов, где
    каждая соседняя пара — на расстоянии <= tol (не только когда каждый
    узел близок непосредственно к первому узлу своего кластера).

    Раньше новый узел сравнивался только с ПЕРВЫМ узлом, вошедшим в
    кластер (его точка "застывала" как точка сравнения и не обновлялась
    по мере добавления следующих членов) — если три и более узла стоят
    почти вплотную цепочкой (A-B ближе tol, B-C ближе tol), но голова и
    хвост цепочки (A-C) дальше tol друг от друга, C не присоединялся к
    кластеру A-B и создавал рядом СВОЙ отдельный кластер/маркер, хотя
    физически это один узел стыка/пересечения трасс (просто с небольшим
    разбросом координат из-за неточного черчения/привязки). Проявлялось
    нестабильно ("иногда") — порядок узлов при переборе graph.items()
    (обычный dict) в IronPython не гарантирован, поэтому одна и та же
    геометрия то сливалась в один маркер, то давала два в зависимости от
    случайного порядка перебора.

    Вместо "первый узел кластера — эталон для сравнения" здесь строится
    граф близости между ВСЕМИ парами узлов (union-find) — результат
    зависит только от геометрии, не от порядка узлов во входном списке.

    existing_points — координаты уже вставленных на виде маркеров
    (panel/route/riser); если задано, приоритет при выборе итоговой точки
    кластера (см. _pick_cluster_point).
    """
    count = len(nodes)
    parent = list(range(count))

    def find(i):
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj

    for i in range(count):
        for j in range(i + 1, count):
            if points_close_fn(nodes[i]["point"], nodes[j]["point"], tol):
                union(i, j)

    members_by_root = {}
    for i in range(count):
        members_by_root.setdefault(find(i), []).append(nodes[i])

    result = []

    for members in members_by_root.values():
        point = _pick_cluster_point(members, existing_points, tol, points_close_fn)

        node_key = None
        device = None
        segment_ids = []

        for n in members:
            if node_key is None and n.get("node_key") is not None:
                node_key = n.get("node_key")
            if device is None and n.get("device") is not None:
                device = n.get("device")
            for sid in n.get("segment_ids", []):
                if sid not in segment_ids:
                    segment_ids.append(sid)

        result.append({
            "point": point,
            "node_key": node_key,
            "source_types": [n.get("source_type") for n in members],
            "categories": [n.get("category") for n in members],
            "segment_ids": segment_ids,
            "device": device,
            # Точки всех членов кластера ДО выбора итоговой точки — не
            # используется существующими вызывающими скриптами напрямую,
            # нужно для диагностики (см. PlaceRouteNodes): по разбросу
            # этих точек видно, кластер ли это "одна точка, слегка
            # неточно начерченная" (разброс единицы-десятки мм) или
            # "длинная цепочка близко идущих, но разных узлов" (разброс
            # может быть метры — см. комментарий в теле функции выше).
            "member_points": [n["point"] for n in members]
        })

    return result
