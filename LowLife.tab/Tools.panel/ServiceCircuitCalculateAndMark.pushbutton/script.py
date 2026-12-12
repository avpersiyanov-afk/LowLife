# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
from pyrevit import revit, forms, script
from lowlife.service_circuit_runtime import build_document_graph, collect_element_points
from lowlife.service_circuit_adapters import adapt_revit_circuits, element_point
from Autodesk.Revit.DB import ElementId, FilteredElementCollector, BuiltInCategory
from lowlife.service_circuit_calculator import calculate_circuit_paths

doc = revit.doc
try:
    graph = build_document_graph(doc)
    circuits = adapt_revit_circuits(doc, "SCS")
    points = collect_element_points(doc)
    for circuit in circuits:
        for element_id in [circuit.source_id] + list(circuit.device_ids):
            element = doc.GetElement(ElementId(int(element_id)))
            point = element_point(element) if element is not None else None
            if point is not None:
                points[element_id] = point
    # ElectricalSystem.Elements is authoritative. It also contains generic
    # model devices whose category and location vary between families.
    for electrical in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ElectricalCircuit).WhereElementIsNotElementType():
        for element in electrical.Elements:
            if element.Category is not None and id_value(element.Category.Id) == int(BuiltInCategory.OST_GenericModel):
                continue
            point = element_point(element)
            if point is not None:
                points[id_value(element.Id)] = point
    results = calculate_circuit_paths(graph, circuits, points)
    output = script.get_output()
    output.print_md("### Служебный расчёт цепей")
    output.print_md("Граф: **{}** вершин, **{}** рёбер".format(len(graph.nodes), len(graph.edges)))
    output.print_md("Цепей найдено: **{}**".format(len(results)))
    ok = no_path = missing = 0
    for result in results:
        circuit = result["circuit"]
        if result["status"] == "ok":
            ok += 1
            output.print_md("- Цепь `{}`: **{:.2f} м**".format(circuit.circuit_id, result["length"] * 0.3048))
        elif result["status"] == "no_path":
            no_path += 1
            output.print_md("- Цепь `{}`: **путь не найден**".format(circuit.circuit_id))
        else:
            missing += 1
            output.print_md("- Цепь `{}`: **нет точки подключения**".format(circuit.circuit_id))
    forms.alert("Расчёт выполнен.\nУспешно: {}\nПуть не найден: {}\nНет точки подключения: {}".format(ok, no_path, missing))
except Exception as error:
    forms.alert("Ошибка служебного расчёта:\n{}".format(error), exitscript=True)
