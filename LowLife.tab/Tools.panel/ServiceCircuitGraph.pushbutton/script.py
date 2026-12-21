# -*- coding: utf-8 -*-
__title__ = u"Служебный\nграф цепей"

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr
from lowlife.service_circuit_runtime import build_document_graph, collect_electrical_circuits
from lowlife.service_circuit_settings import SETTINGS

if EXEC_PARAMS.config_mode:
    SETTINGS.get_settings_interactive()
    script.exit()
try:
    points = {}
    circuits = collect_electrical_circuits(revit.doc, points)
    graph = build_document_graph(revit.doc, circuits=circuits, points=points)
    networks = [("physical", graph)] + sorted(graph.networks.items())
    summary = tr(u"Цепей {} · шахт {} · с переходами {}", u"Circuits {} · shafts {} · with links {}").format(
        len(circuits), len(graph.shafts), len(graph.used_shafts))
    output = script.get_output()
    output.print_md(u"### " + summary)
    output.print_md(tr(u"Показан общий граф. Оценочные стыки и подводы отдельных цепей проверяются при расчёте.",
                       u"Shared graph only. Estimated junctions and drops are checked per circuit during calculation."))
    output.print_table(table_data=[[key, len(g.nodes), len(g.edges), len(set(g.components.values())),
                                    sum(e["install"] in ("shaft", "shaft_clearance") for e in g.edges.values())]
                                   for key, g in networks],
                       columns=[tr(u"Сеть", u"Network"), tr(u"Вершины", u"Nodes"), tr(u"Рёбра", u"Edges"),
                                tr(u"Компоненты", u"Components"), tr(u"Участки стояков", u"Riser edges")])
    for key, _, _ in graph.shafts:
        status = tr(u"переход", u"connected") if key in graph.used_shafts else tr(u"нет перехода", u"no link")
        if key in graph.scs_excluded_shafts:
            status += tr(u" · исключена из СКС", u" · excluded from SCS")
        output.print_md(u"- {} — {}".format(key, status))
    forms.alert(summary)
except Exception as error:
    forms.alert(tr(u"Ошибка построения графа\n{}", u"Graph construction failed\n{}").format(error),
                exitscript=True)
