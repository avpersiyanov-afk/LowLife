# -*- coding: utf-8 -*-

__title__ = u"Секущий\nдиапазон"
__author__ = "Pipers"

import traceback
from lowlife.i18n import tr

from lowlife.dialogs import Forms
from pyrevit import revit, EXEC_PARAMS
forms = Forms()

doc = revit.doc
uidoc = revit.uidoc

TITLE = tr(u"Секущий диапазон")


def _target_views():
    from lowlife import view_range

    selected = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    views = [v for v in selected if view_range.is_plan(v)]
    if views:
        return views

    active = doc.ActiveView
    if view_range.is_plan(active):
        return [active]
    forms.alert(tr(u"Откройте план этажа (или выделите планы в Диспетчере проекта) — "
                u"секущий диапазон выравнивается только у планов."), title=TITLE)
    return []


def main():
    from lowlife import view_range, view_range_settings as vrs, level_name_template
    from lowlife.geometry import level_name

    try:
        config_mode = bool(EXEC_PARAMS.config_mode)
    except Exception:
        config_mode = False

    if config_mode:
        edited = vrs.get_settings_interactive()
        forms.alert(
            tr(u"Отменено, настройки не изменены.") if edited is None
            else tr(u"Настройки сохранены."),
            title=TITLE
        )
        return

    views = _target_views()
    if not views:
        return

    level_template = level_name_template.LevelNameTemplate(
        vrs.get_settings_silent()[vrs.LEVEL_TEMPLATE_KEY])

    choice = None
    if len(views) == 1 and views[0].GenLevel is not None:
        view = views[0]
        if view_range._range_controlled_by_template(doc, view) is None:
            from lowlife.view_range_ui import choose_range
            choice = choose_range(doc, view, level_template)
            if choice is None:
                return

    with revit.Transaction(TITLE):
        results = [view_range.align_view_range(doc, v, level_template, choice) for v in views]

    done = [r for r in results if r.error is None]
    failed = [r for r in results if r.error is not None]
    notes = sorted(set(r.note for r in done if r.note))

    lines = [tr(u"Выровнено видов: {}").format(len(done))]
    for r in done:
        top = level_name(r.top_level) if r.top_level is not None else tr(u"неограниченно")
        lines.append(tr(u"  • {} — секущая {:.0f} мм, верх: {}").format(
            r.view_name(), float(r.cut_mm), top))
    if failed:
        lines.append(u"")
        lines.append(tr(u"Пропущено:"))
        lines.extend(u"  • {}: {}".format(r.view_name(), r.error) for r in failed)
    if notes:
        lines.append(u"")
        lines.append(tr(u"Примечания:"))
        lines.extend(u"  • {}".format(n) for n in notes)
    forms.alert(u"\n".join(lines), title=TITLE)


try:
    main()
except SystemExit:
    pass
except Exception:
    forms.alert(
        tr(u"Сбой в «{}»:\n\n{}").format(TITLE, traceback.format_exc()),
        title=TITLE
    )
