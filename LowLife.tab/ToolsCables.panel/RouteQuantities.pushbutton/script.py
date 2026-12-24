# -*- coding: utf-8 -*-
"""Read circuit route descriptions and show two independent quantity reports."""
__title__ = u"Подсчёт\nпрокладки"
__doc__ = u"Подсчёт длин труб и лотков по комплекту, с запасом и без. Shift+клик — имена параметров. Модель не меняет."

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()
from Autodesk.Revit.DB import FilteredElementCollector
from Autodesk.Revit.DB.Electrical import ElectricalSystem
from lowlife import route_quantities, route_quantities_settings, select_list
from lowlife.route_quantities_report import print_report
from lowlife.i18n import tr


settings_ui = route_quantities_settings.SETTINGS
if EXEC_PARAMS.config_mode:
    settings_ui.get_settings_interactive()
    script.exit()

settings = settings_ui.get_settings_silent()
from lowlife import starter_library
defaults = starter_library.project_defaults(revit.doc, "LowLifeRouteQuantities_settings.json")
required = route_quantities_settings.KEYS
if defaults and settings.get("route_method_reserve_param") == defaults["route_method_reserve_param"]:
    required = ["route_method_reserve_param"]
if settings_ui.missing(settings, required):
    settings = settings_ui.get_settings_interactive()
    if settings is None:
        script.exit()
settings_ui.require(settings, required)
systems = list(FilteredElementCollector(revit.doc).OfClass(ElectricalSystem)
               .WhereElementIsNotElementType())
package = tr(u"Все цепи", u"All circuits")
if settings["package_param"]:
    packages = route_quantities.packages(systems, settings["package_param"])
    if not packages:
        forms.alert(tr(u"Не найдены значения параметра {}.", u"No values found for parameter {}.")
                    .format(settings["package_param"]), exitscript=True)
    package = select_list.SelectFromList.show(
        packages, title=tr(u"Выберите комплект для подсчёта", u"Select a package to calculate"),
        button_name=tr(u"Выполнить подсчёт", u"Calculate"), multiselect=False)
    if not package:
        script.exit()
processed, sections = route_quantities.summarize(systems, settings, package)
print_report(script.get_output(), package, len(systems), processed,
             [settings[key] for key in route_quantities_settings.KEYS[1:]], sections)
