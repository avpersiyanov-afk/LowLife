# -*- coding: utf-8 -*-
"""Select targets and present a read-only visibility report in pyRevit."""
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.report_cells import table_cell


def main():
    from pyrevit import revit, script
    from lowlife import linked_elements, select_list, visibility_diagnostics as diag
    from lowlife.dialogs import Forms
    forms = Forms()
    title = tr(u"Диагностика невидимости", u"Diagnose invisibility")
    doc, uidoc = revit.doc, revit.uidoc
    if doc is None or uidoc is None:
        forms.alert(tr(u"Откройте модель.", u"Open a model."), title=title)
        return
    try:
        items = linked_elements.selected_items(uidoc)
        note = None
        if not items:
            text = select_list.show_dropdown(None, default="", title=title,
                prompt=tr(u"ID элемента, host:ID или ID экземпляра связи:ID элемента связи",
                          u"Element ID, host:ID, or link instance ID:linked element ID"))
            if not text or not text.strip():
                return
            items, note = diag.resolve_query(doc, text)
            if not items:
                forms.alert(note or tr(u"Элемент не найден. Проверьте ID и загрузку связей.",
                                       u"Element not found. Check ID and link loading."), title=title)
                return
            if len(items) > 1:
                options = {}
                for it in items:
                    label = it.label()
                    if it.is_linked:
                        label += tr(u" · ID экземпляра связи {}", u" · Link instance ID {}").format(id_value(it.link.Id))
                    options[label] = it
                choice = select_list.choose(options, title)
                if choice is None:
                    return
                items = [choice]
        view = doc.ActiveView
        results = diag.diagnose(doc, view, items)
        if not results:
            forms.alert(tr(u"Нет экземпляров для проверки.", u"No instances to check."), title=title)
            return
        output = script.get_output()
        if note:
            output.print_md(note)
        show_report(output, results, view, title)
    except Exception as exc:
        forms.alert(tr(u"Диагностика не выполнена: {}", u"Diagnosis failed: {}").format(exc), title=title)


def show_report(output, results, view, title):
    output.print_md(tr(u"**Вид** {} (ID {})", u"**View** {} (ID {})").format(
        table_cell(safe_name(view)), id_value(view.Id)))
    statuses = {
        "confirmed": tr(u"Подтверждена настройка скрытия", u"Confirmed hiding setting"),
        "possible": tr(u"Вероятная причина", u"Possible cause"),
        "unverified": tr(u"Часть проверок недоступна", u"Some checks unavailable"),
        "candidate": tr(u"Элемент есть в выборке Revit. Причина не установлена.", u"View collector match. Cause unknown."),
        "unexplained": tr(u"Причина отсутствия не установлена", u"Cause of absence unexplained"),
    }
    levels = {
        "confirmed": tr(u"Подтверждено", u"Confirmed"),
        "possible": tr(u"Возможно", u"Possible"),
        "unverified": tr(u"Не проверено", u"Unverified"),
        "info": tr(u"Сведения", u"Context"),
    }
    scopes = {
        "host": tr(u"Хост", u"Host"),
        "link_instance": tr(u"Экземпляр связи", u"Link instance"),
        "linked_view": tr(u"Вид связи", u"Linked view"),
        "linked_document": tr(u"Документ связи", u"Linked document"),
    }
    output.print_table(table_data=[[table_cell(r["label"]), r["element_id"], r["link_id"] or u"—",
                                    statuses[r["status"]]] for r in results],
        title=title, columns=[tr(u"Элемент", u"Element"), "ID",
                             tr(u"ID экземпляра связи", u"Link instance ID"), tr(u"Итог", u"Result")])
    rows = []
    priority = ("confirmed", "possible", "unverified", "info")
    for r in results:
        for f in sorted(r["findings"], key=lambda row: priority.index(row["level"])):
            rows.append([r["element_id"], r["link_id"] or u"—", scopes[f["scope"]], levels[f["level"]],
                         table_cell(f["message"]), table_cell(f["template"]), table_cell(f["action"])])
    output.print_table(table_data=rows, title=tr(u"Причины и сведения", u"Causes and context"),
        columns=["ID", tr(u"Связь", u"Link"), tr(u"Источник", u"Scope"), tr(u"Статус", u"Status"),
                 tr(u"Проверка", u"Check"), tr(u"Шаблон управляет", u"Controlled by template"),
                 tr(u"Рекомендация", u"Recommendation")])
    output.print_md(tr(u"Только чтение. Отсутствие причины не доказывает видимость.",
                       u"Read-only. Absence of a cause does not prove visibility."))
