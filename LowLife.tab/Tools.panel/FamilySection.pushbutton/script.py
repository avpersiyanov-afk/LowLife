# -*- coding: utf-8 -*-

__title__ = u"Разрез по\nсемейству"
__author__ = "Pipers"

import traceback
from lowlife.i18n import tr

from lowlife.dialogs import Forms
from pyrevit import revit, EXEC_PARAMS
forms = Forms()

from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
from Autodesk.Revit.Exceptions import OperationCanceledException

doc = revit.doc
uidoc = revit.uidoc

TITLE = tr(u"Разрез по семейству")


class _SectionableFilter(ISelectionFilter):
    """Семейства и системные элементы (лотки, короба, трубы, стены...)."""

    def AllowElement(self, elem):
        from lowlife import family_section
        return family_section.is_sectionable(elem)

    def AllowReference(self, reference, position):
        return False


def _collect_instances():
    from lowlife import family_section

    selected = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    instances = [el for el in selected if family_section.is_sectionable(el)]
    if instances:
        return instances

    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element, _SectionableFilter(),
            tr(u"Выберите элементы для разреза и нажмите «Готово»")
        )
    except OperationCanceledException:
        return []
    return [doc.GetElement(r.ElementId) for r in refs]


def main():
    from lowlife import family_section, family_section_settings as fss, level_name_template

    try:
        config_mode = bool(EXEC_PARAMS.config_mode)
    except Exception:
        config_mode = False

    if config_mode or not fss.is_configured():
        edited = fss.get_settings_interactive(doc)
        if config_mode:
            forms.alert(
                tr(u"Отменено, настройки не изменены.") if edited is None
                else tr(u"Настройки сохранены."), title=TITLE
            )
            return
        if edited is None:
            return

    settings = fss.get_settings_silent()

    warnings = []

    instances = _collect_instances()
    if not instances:
        return

    options = fss.ask_run_options(doc, len(instances))
    if options is None:
        return

    section_type = family_section.find_by_name(
        family_section.list_section_types(doc), options[fss.TYPE_KEY])
    if section_type is None:
        if options[fss.TYPE_KEY]:
            warnings.append(tr(u"Типоразмер разреза «{}» не найден — взят тип по умолчанию.").format(
                options[fss.TYPE_KEY]))
        section_type = family_section.default_section_type(doc)
    if section_type is None:
        forms.alert(tr(u"В проекте нет ни одного типоразмера разреза."), title=TITLE, exitscript=True)

    template = None
    if options[fss.TEMPLATE_KEY]:
        template = family_section.find_by_name(
            family_section.list_section_templates(doc), options[fss.TEMPLATE_KEY])
        if template is None:
            warnings.append(tr(u"Шаблон вида «{}» не найден — разрез создан без шаблона.").format(
                options[fss.TEMPLATE_KEY]))

    if options[fss.COMBINE_KEY] and len(instances) > 1:
        groups = [instances]
    else:
        groups = [[el] for el in instances]

    taken_names = family_section.existing_view_names(doc)
    level_template = level_name_template.LevelNameTemplate(settings[fss.LEVEL_TEMPLATE_KEY])
    if level_template.error:
        warnings.append(tr(u"Шаблон имени уровня «{}»: {} — корпуса не учитываются.").format(
            level_template.template, level_template.error))
    results = []

    with revit.Transaction(TITLE):
        for group in groups:
            results.append(family_section.create_family_section(
                doc, group, section_type, template, settings[fss.NAME_MASK_KEY],
                settings[fss.SIDE_KEY], settings[fss.FRONT_KEY], settings[fss.BACK_KEY],
                taken_names, flip=settings[fss.FLIP_KEY],
                hide_other_buildings=settings[fss.HIDE_OTHER_BUILDINGS_KEY],
                bottom_mm=options[fss.BOTTOM_KEY],
                level_template=level_template
            ))

    created = [r for r in results if r.view is not None]
    failed = [r for r in results if r.view is None]

    if created and settings[fss.OPEN_VIEW_KEY]:
        try:
            uidoc.ActiveView = created[-1].view
        except Exception:
            pass

    for r in results:
        for w in r.warnings:
            warnings.append(u"{}: {}".format(r.ids_label(), w))

    if failed or warnings or len(created) > 1:
        lines = [tr(u"Создано разрезов: {}").format(len(created))]
        lines.extend(u"  • {}".format(r.name) for r in created)
        if failed:
            lines.append(u"")
            lines.append(tr(u"Не удалось построить:"))
            lines.extend(u"  • {}: {}".format(r.ids_label(), r.error) for r in failed)
        if warnings:
            lines.append(u"")
            lines.append(tr(u"Предупреждения:"))
            lines.extend(u"  • {}".format(w) for w in warnings)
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
