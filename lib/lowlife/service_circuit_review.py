# -*- coding: utf-8 -*-
from lowlife.i18n import tr
from lowlife.scs_circuits import FT_TO_M
from lowlife.service_circuit_adapters import FIRE_SYSTEMS, infer_system
from lowlife.service_circuit_graph import _distance


def is_detour(metres, axes):
    return metres > 2 * axes and metres - axes >= 5


def return_runs(row):
    """Report consecutive legs retracing the same cuts. Count both traversals."""
    c = row["circuit"]
    if not c.main_loop or row["status"] != "ok" or c.via:
        return []
    found = []
    for i, (a, b) in enumerate(zip(row["paths"], row["paths"][1:])):
        pair = row["ordered_pairs"][i]
        if pair[1] != row["ordered_pairs"][i + 1][0]:
            continue
        length = 0.0
        for j in range(min(len(a.edge_ids), len(b.edge_ids))):
            if (a.edge_ids[-j-1] != b.edge_ids[j] or a.node_ids[-j-1] != b.node_ids[j]
                    or a.node_ids[-j-2] != b.node_ids[j+1]):
                break
            length += a.parts[-j-1][0] * FT_TO_M
        if length >= 5:
            found.append((pair[1], length))
    return sorted(found, key=lambda x: -x[1])


def inspect_path(row, points):
    """Compare complete legs before stock, even where a branch shares its feed."""
    if row["circuit"].via or row["status"] != "ok":
        return []
    found = []
    for index, ((start, end), path) in enumerate(zip(row["ordered_pairs"], row["paths"])):
        a, b = points[start], points[end]
        axes = _distance(a, b) * FT_TO_M
        metres = (path.length + _distance(a, path.node_ids[0]) +
                  _distance(b, path.node_ids[-1])) * FT_TO_M
        if is_detour(metres, axes):
            found.append(dict(index=index, start=start, end=end, metres=metres, axes=axes))
    return sorted(found, key=lambda x: x["axes"] - x["metres"])


def project_checks(doc, graph, circuits, points, options):
    from Autodesk.Revit.DB import FilteredWorksetCollector, WorksetKind
    from lowlife.service_circuit_marks import write_parameters
    from lowlife.service_circuit_settings import PARAMS
    issues = {}
    if not circuits:
        issues[tr(u"Нет цепей. Проверьте документ и открытые рабочие наборы.",
                  u"No circuits. Check the document and open worksets.")] = []
    if doc.IsWorkshared:
        for ws in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset):
            if not ws.IsOpen and infer_system("", ws.Name):
                issues[tr(u"Закрыт рабочий набор {}", u"Closed workset {}").format(ws.Name)] = []
    for (kind, name), ids in graph.skipped_lines.items():
        title = (tr(u"Проверить семейство линейной модели", u"Check linear model family")
                 if kind == "family" else tr(u"Не распознан тип линии", u"Unrecognized line type"))
        issues[title + u" · " + name] = ids
    active = [c for c in circuits if not c.reserve]
    for c in active:
        if c.network and c.network not in graph.networks:
            issues.setdefault(tr(u"Нет линий сети {}", u"Missing network {}").format(c.network), []).append(c.circuit_id)
        if not c.source_id or not c.device_ids:
            issues.setdefault(tr(u"Нет источника или нагрузки", u"Missing source or load"), []).append(c.circuit_id)
        for i in [c.source_id] + c.device_ids:
            if i and points.get(i) is None:
                issues.setdefault(tr(u"Нет координат устройства", u"Missing device coordinates"), []).append(i)
        if c.order_error:
            issues.setdefault(tr(u"Проверить порядок устройств", u"Check device order"), []).append(c.circuit_id)
        for ids, name in ((c.missing_addresses, tr(u"Нет адреса устройства", u"Missing device address")),
                          (c.ambiguous_addresses, tr(u"Неоднозначный адрес", u"Ambiguous address"))):
            if ids and not c.auxiliary:
                issues.setdefault(name, []).extend(ids)
        if c.via == "?":
            issues.setdefault(tr(u"Проверить поле точек СКС", u"Check SCS waypoint field"), []).append(c.circuit_id)
        if any(i not in graph.route_lines for i in c.route_ids):
            issues.setdefault(tr(u"Не найдены назначенные линии", u"Missing assigned lines"), []).append(c.circuit_id)
        levels = set(v for v in c.level_ids.values() if v is not None)
        if len(levels) > 1:
            group = u"СПЗ" if c.system_kind in FIRE_SYSTEMS else u"СБ"
            if not any(graph.shaft_groups.get(i) == group for i in graph.used_shafts):
                issues.setdefault(tr(u"Между уровнями нет стояка {} · проверить местный переход",
                                     u"No {} riser between levels · check local transition").format(group),
                                  []).append(c.circuit_id)
    if not any((options.get(k) or "").strip() for k in PARAMS.values()):
        issues[tr(u"Поля записи не заданы · доступны отчёт и марки",
                  u"No output fields configured · report and notes available")] = []
    else:
        try:
            bad = write_parameters(doc, (dict(circuit=c) for c in active), options, check_only=True)
            for name, ids in bad.items():
                issues[tr(u"Проверить наличие, тип и доступность поля {}",
                          u"Check existence, type and writability of {}").format(name)] = ids
        except ValueError as exc:
            issues[exc.args[0]] = []
    return [(label, sorted(set(ids))) for label, ids in sorted(issues.items())]


def print_checks(output, checks):
    output.print_md(tr(u"### Проверка проекта", u"### Project checks"))
    if not checks:
        output.print_md(tr(u"Замечаний нет", u"No issues found"))
        return
    output.print_table(table_data=[[message, len(ids) or u"—", _links(output, ids[:6])]
                                   for message, ids in checks],
                       columns=[tr(u"Проверить", u"Check"), tr(u"Всего", u"Count"),
                                tr(u"Примеры ID", u"Sample IDs")])


def _links(output, ids):
    from Autodesk.Revit.DB import ElementId
    return u", ".join(output.linkify(ElementId(int(i))) for i in ids if str(i).isdigit()) or u"—"


def print_problems(output, results):
    gaps, detours = [], []
    for row in results:
        c = row["circuit"]
        if row["status"] not in ("off_route", "no_path", "leads_only") and not row.get("detours"):
            continue
        system = c.system_kind + (tr(u" · выход", u" · output") if c.auxiliary else u"")
        prefix = [system, c.number, _links(output, [c.circuit_id])]
        if row["status"] in ("off_route", "no_path", "leads_only"):
            sides = [_links(output, ids) for ids in row.get("gap_ids", [])]
            sides.extend(_links(output, [i]) for i, _, _ in row.get("nearest", []))
            gaps.append(prefix + [_links(output, row["failed"] or [c.source_id] + c.device_ids),
                                  u" → ".join(sides) or u"—"])
        for leg in row.get("detours", []):
            diff = leg["metres"] - leg["axes"]
            detours.append((diff, prefix + [_links(output, [leg["start"]]), _links(output, [leg["end"]]),
                                            u"{:.2f}".format(leg["metres"]), u"{:.2f}".format(leg["axes"]),
                                            u"{:.2f}".format(diff)]))
    common = [tr(u"Система", u"System"), tr(u"Номер", u"Number"), tr(u"Цепь", u"Circuit")]
    if gaps:
        output.print_md(tr(u"### Разрывы, подводы без трассы и устройства вне графа",
                           u"### Gaps, leads without routes and off-network devices"))
        output.print_table(table_data=gaps, columns=common + [tr(u"Устройства", u"Devices"),
                                                             tr(u"Ближайшие линии", u"Nearest lines")])
    if detours:
        output.print_md(tr(u"### Обходы без запаса · больше двух длин по осям и минимум 5 м сверх",
                           u"### Detours before allowance · more than twice the axis length and ≥5 m extra"))
        output.print_table(table_data=[r for _, r in sorted(detours, key=lambda x: -x[0])],
                           columns=common + [tr(u"От", u"From"), tr(u"До", u"To"), tr(u"Граф, м", u"Graph, m"),
                                             tr(u"По осям, м", u"Axes, m"), tr(u"Разница, м", u"Difference, m")])


def preview_segments(row, points, index=None):
    """Project the actual graph on XY. Never draw a connection through a gap."""
    groups = {}
    seen = set()

    def segment(kind, a, b):
        a, b = a[:2], b[:2]
        token = kind, min(a, b), max(a, b)
        if a != b and token not in seen:
            groups.setdefault(kind, []).append((a, b))
            seen.add(token)

    def edge(a, b, kind):
        segment(kind, a, b)
        if abs(b[2] - a[2]) > 0.001:
            sign = 1 if b[2] > a[2] else -1
            x, y = b[:2]
            for dx in (-0.35, 0.35):
                segment("up" if sign > 0 else "down", (x+dx, y), (x, y+0.5*sign))

    if row["status"] != "ok":
        for x, y, _ in list(row.get("gap", [])) + row.get("projections", []):
            for dy in (-0.45, 0.45):
                segment("gap", (x-0.45, y-dy), (x+0.45, y+dy))
        return groups
    paths = row["paths"]
    for i, (start, end) in enumerate(row["ordered_pairs"]):
        if index is not None and i != index:
            continue
        legs = paths if row["circuit"].via else [paths[i]]
        for path in legs:
            for a, b in zip(path.node_ids, path.node_ids[1:]):
                edge(a, b, "route")
        for a, b in ((points[start], legs[0].node_ids[0]), (legs[-1].node_ids[-1], points[end])):
            corner = (b[0], a[1], a[2])
            edge(a, corner, "lead")
            edge(corner, b, "lead")
    return groups


def draw_preview(doc, view, groups):
    """Draw in the caller's temporary transaction. Fail on incomplete geometry."""
    from Autodesk.Revit import DB
    from lowlife.route_preview import create_route_line_segments
    colors = {"route": (0, 115, 245), "lead": (255, 135, 0), "up": (0, 170, 55),
              "down": (165, 45, 205), "gap": (245, 20, 20)}
    z = view.GenLevel.ProjectElevation
    extent = []
    for kind in ("route", "lead", "up", "down", "gap"):
        segments = groups.get(kind)
        if not segments:
            continue
        style = DB.OverrideGraphicSettings()
        style.SetProjectionLineColor(DB.Color(*colors[kind]))
        style.SetProjectionLineWeight(6)
        lines = [(DB.XYZ(x, y, z), DB.XYZ(u, v, z)) for (x, y), (u, v) in segments]
        lines = [(a, b) for a, b in lines if a.DistanceTo(b) > doc.Application.ShortCurveTolerance]
        created = create_route_line_segments(doc, view, lines, clear_previous=False)
        if len(created) != len(lines):
            raise ValueError(tr(u"Не удалось построить все линии на этом плане.",
                                u"Could not draw all lines on this plan."))
        for eid in created:
            view.SetElementOverrides(eid, style)
        extent.extend(p for pair in lines for p in pair)
    if not extent:
        raise ValueError(tr(u"Нет видимых отрезков.", u"No visible segments."))
    return extent


def show_preview(uidoc, forms, results, points, mode):
    from Autodesk.Revit import DB
    from lowlife.select_list import SelectFromList
    from lowlife.route_preview import zoom_to_fit_points
    doc = uidoc.Document
    labels = {}
    for row in results:
        c = row["circuit"]
        label = u"{} · {} · ID {}".format(c.system_kind, c.number, c.circuit_id)
        if mode == "detour":
            for leg in row.get("detours", []):
                key = label + tr(u" · #{} · {} → {} · {:.2f} м", u" · #{} · {} → {} · {:.2f} m").format(
                    leg["index"]+1, leg["start"], leg["end"], leg["metres"])
                labels[key] = row, leg["index"]
        elif mode == "gap" and row["status"] in ("off_route", "no_path", "leads_only") and row.get("gap"):
            labels[label + u" · " + u", ".join(str(i) for i in row["failed"])] = row, None
        elif mode == "route" and row["status"] == "ok":
            labels[label] = row, None
    if not labels:
        forms.alert(tr(u"Нет подходящих цепей.", u"No matching circuits."))
        return
    show = tr(u"Показать", u"Show")
    choice = SelectFromList.show(sorted(labels), title=tr(u"Цепь на плане", u"Circuit on plan"),
                                 button_name=show, multiselect=False)
    if not choice:
        return
    row, index = labels[choice]
    view = doc.ActiveView
    if not isinstance(view, DB.ViewPlan) or not view.GenLevel:
        plans = {v.Name: v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                 if not v.IsTemplate and v.GenLevel and v.CanBePrinted}
        if not plans:
            forms.alert(tr(u"Нет доступных планов.", u"No plans available."))
            return
        selected = SelectFromList.show(sorted(plans), title=tr(u"Выберите план", u"Pick a plan"),
                                       button_name=show, multiselect=False)
        if not selected:
            return
        view = plans[selected]
        uidoc.ActiveView = view
    groups = preview_segments(row, points, index)
    title = tr(u"Просмотр графа", u"Graph preview")
    group = DB.TransactionGroup(doc, title)
    group.Start()
    try:
        tx = DB.Transaction(doc, title)
        tx.Start()
        try:
            extent = draw_preview(doc, view, groups)
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise RuntimeError(tr(u"Revit отменил показ.", u"Revit cancelled the preview."))
        finally:
            if tx.GetStatus() == DB.TransactionStatus.Started:
                tx.RollBack()
        zoom_to_fit_points(uidoc, view, extent)
        uidoc.RefreshActiveView()
        legend = (tr(u"Красные кресты отмечают места для проверки.", u"Red crosses indicate locations to check.")
                  if mode == "gap" else
                  tr(u"Проекция всех уровней. Синий — граф, оранжевый — подводы, зелёный — подъём, фиолетовый — спуск.",
                     u"All levels projected. Blue — graph, orange — leads, green — ascent, purple — descent."))
        forms.alert(choice + u"\n" + legend + u"\n" + tr(u"Закройте окно, чтобы убрать линии.",
                                                          u"Close this window to remove the lines."))
    finally:
        group.RollBack()
        uidoc.RefreshActiveView()
