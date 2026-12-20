# -*- coding: utf-8 -*-

__title__ = u"Линия\n— обобщённая модель"
__doc__ = u"Преобразует выбранные линии детализации в выбранный тип линейной обобщённой модели на 3000 мм выше отметки вида."
__author__ = "Pipers"

from lowlife.dialogs import Forms
from pyrevit import revit
forms = Forms()
from lowlife import select_list
from lowlife.i18n import tr
from lowlife.generic_model_lines import (
    convert_detail_lines_to_generic_models,
    list_generic_model_type_options,
)

elements = list(revit.get_selection().elements)
if not elements:
    forms.alert(
        tr(u"Выберите линии детализации и повторите запуск.",
           u"Select detail lines and run the button again."),
        title=tr(u"Линия — обобщённая модель", u"Line to generic model"),
        exitscript=True)

type_options = list_generic_model_type_options(revit.doc)
if not type_options:
    forms.alert(
        tr(u"В проекте не найдены загруженные линейные типы обобщённых моделей.",
           u"No loaded line-based Generic Model types were found in the project."),
        title=tr(u"Линия — обобщённая модель", u"Line to generic model"),
        exitscript=True)

selected = select_list.SelectFromList.show(
    type_options,
    title=tr(u"Выберите тип обобщённой модели", u"Select a Generic Model type"),
    button_name=tr(u"Преобразовать", u"Convert"),
    multiselect=False)
if not selected:
    forms.alert(
        tr(u"Преобразование отменено.", u"Conversion cancelled."),
        title=tr(u"Линия — обобщённая модель", u"Line to generic model"),
        exitscript=True)

try:
    with revit.Transaction(tr(u"Линия — обобщённая модель", u"Line to generic model")):
        result = convert_detail_lines_to_generic_models(
            revit.doc, revit.doc.ActiveView, elements, selected.symbol)
except Exception as error:
    forms.alert(
        tr(u"Не удалось преобразовать линии.\n\n{}",
           u"Could not convert the lines.\n\n{}").format(error),
        title=tr(u"Линия — обобщённая модель", u"Line to generic model"),
        exitscript=True)

message = tr(
    u"Преобразовано линий: {}\nПропущено элементов: {}",
    u"Lines converted: {}\nElements skipped: {}").format(
        result["converted"], result["skipped"])
if result["created_details"]:
    message += tr(u"\n\nСозданные элементы:", u"Created elements:")
    for detail in result["created_details"][:50]:
        message += tr(
            u"\nID {} — тип «{}», уровень «{}», рабочая плоскость {:.0f} мм, цель {:.0f} мм, высота: {}",
            u'\nID {} — type "{}", level "{}", work plane {:.0f} mm, target {:.0f} mm, height: {}').format(
                detail["id"], detail["type"], detail["level"],
                float(detail["elevation_mm"]), float(detail["target_elevation_mm"]),
                (detail["height_parameter"] if detail["height_written"]
                 else tr(u"не записана", u"not written")))
if result["skipped_details"]:
    message += tr(u"\n\nОтчёт по пропущенным элементам:",
                  u"\n\nReport for skipped elements:")
    for detail in result["skipped_details"][:50]:
        message += u"\n• {} — {}".format(detail["element"], detail["reason"])
forms.alert(message, title=tr(u"Линия — обобщённая модель", u"Line to generic model"))
