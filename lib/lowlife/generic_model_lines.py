# -*- coding: utf-8 -*-
"""Преобразование линейных обобщённых моделей в линии аннотаций."""

try:
    unicode
except NameError:
    unicode = str

from Autodesk.Revit import DB

from lowlife.geometry import get_curve_data
from lowlife.i18n import tr
from lowlife.json_snapshot_common import safe_name, category_name
from lowlife.scs_settings import TypeOption, list_generic_model_symbols

MM_IN_FOOT = 304.8
GENERIC_MODEL_ELEVATION_MM = 3000.0
GENERIC_MODEL_ELEVATION_FT = GENERIC_MODEL_ELEVATION_MM / MM_IN_FOOT


class LineStyleOption(object):
    """Searchable SelectFromList option for a Revit line style."""

    def __init__(self, style, name=None):
        self.style = style
        self.name = unicode(name if name is not None else safe_name(style) or u"")

    def __str__(self):
        return self.name


def list_line_style_options(doc, keep_source_label=None):
    """Return searchable projection line-style options from the current document."""
    options = []
    if keep_source_label:
        options.append(LineStyleOption(None, keep_source_label))
    try:
        lines = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
        for subcategory in lines.SubCategories:
            style = subcategory.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
            if style is not None:
                options.append(LineStyleOption(style))
    except Exception:
        return options
    return sorted(options, key=lambda option: option.name.lower())


def _is_curve_based_symbol(symbol):
    """Whether a Generic Model family type can be placed by a curve."""
    try:
        placement = symbol.Family.FamilyPlacementType
        value = unicode(placement)
        lowered = value.lower()
        return (u"curvebased" in lowered or u"curvedriven" in lowered or
                u"linebased" in lowered or u"curve-based" in lowered or
                u"curve-driven" in lowered)
    except Exception:
        return False


def list_generic_model_type_options(doc):
    """Return searchable options for loaded line-based Generic Model types."""
    options = []
    for symbol in list_generic_model_symbols(doc):
        if _is_curve_based_symbol(symbol):
            options.append(TypeOption(symbol))
    return sorted(options, key=lambda option: option.name.lower())


def _is_generic_model(element):
    try:
        return (element.Category is not None and
                element.Category.Id.IntegerValue ==
                int(DB.BuiltInCategory.OST_GenericModel))
    except Exception:
        return False


def _element_label(element):
    try:
        element_id = element.Id.IntegerValue
    except Exception:
        element_id = u"?"
    try:
        category = unicode(category_name(element) or tr(u"без категории", u"no category"))
    except Exception:
        category = tr(u"категория неизвестна", u"unknown category")
    name = unicode(safe_name(element) or u"")
    try:
        type_element = element.Document.GetElement(element.GetTypeId())
        type_name = unicode(safe_name(type_element) or u"") if type_element else u""
    except Exception:
        type_name = u""
    parts = [u"ID {}".format(element_id), category]
    if name:
        parts.append(name)
    if type_name and type_name != name:
        parts.append(tr(u"тип: {}", u"type: {}").format(type_name))
    return u" | ".join(parts)


def _skip(result, element, reason):
    result["skipped"] += 1
    result["skipped_details"].append({
        "element": _element_label(element),
        "reason": reason,
    })


def _set_elevation_parameter(element, elevation_ft):
    """Set a writable numeric elevation/offset parameter when the family exposes one."""
    tokens = (u"отмет", u"высот", u"elev", u"height", u"offset")
    try:
        parameters = list(element.Parameters)
    except Exception:
        parameters = []
    for parameter in parameters:
        try:
            name = unicode(parameter.Definition.Name or u"")
            lowered = name.lower()
            if (parameter.IsReadOnly or parameter.StorageType != DB.StorageType.Double or
                    not any(token in lowered for token in tokens)):
                continue
            if parameter.Set(float(elevation_ft)):
                return name
        except Exception:
            continue
    return None


def _line_curve(element, view):
    """Return the placement curve, while rejecting the bounding-box fallback."""
    try:
        if not isinstance(element.Location, DB.LocationCurve):
            return None
    except Exception:
        return None
    curve, _p1, _p2 = get_curve_data(element, view)
    return curve


def convert_to_detail_lines(doc, view, elements, target_style=None):
    """Создаёт DetailCurve для линейных Generic Model и удаляет исходные."""
    result = {"converted": 0, "skipped": 0, "skipped_details": [], "errors": []}
    to_delete = []
    for element in elements:
        if not _is_generic_model(element):
            _skip(result, element, tr(
                u"категория элемента не «Обобщённые модели»",
                u"the element category is not Generic Models"))
            continue
        curve = _line_curve(element, view)
        if curve is None:
            _skip(result, element, tr(
                u"у элемента нет кривой размещения (это не линейное семейство)",
                u"the element has no placement curve (it is not line-based)"))
            continue
        try:
            detail = doc.Create.NewDetailCurve(view, curve)
            try:
                style = target_style if target_style is not None else element.LineStyle
                if style is not None:
                    detail.LineStyle = style
            except Exception:
                pass
            to_delete.append(element.Id)
            result["converted"] += 1
        except Exception as error:
            reason = tr(
                u"Revit не создал линию аннотаций: {}",
                u"Revit could not create the detail line: {}").format(unicode(error))
            _skip(result, element, reason)
            result["errors"].append(reason)
    if to_delete:
        # IronPython binds Document.Delete(ElementId) here and does not
        # convert a native Python list to the ICollection<ElementId> overload.
        for element_id in to_delete:
            doc.Delete(element_id)
    return result


def convert_detail_lines_to_generic_models(doc, view, elements, symbol):
    """Create line-based Generic Model instances 3000 mm above the view level."""
    result = {
        "converted": 0,
        "skipped": 0,
        "skipped_details": [],
        "created_details": [],
        "errors": [],
    }
    source_ids = []
    view_level = getattr(view, "GenLevel", None)
    if view_level is None:
        reason = tr(
            u"у вида нет уровня, относительно которого можно задать отметку +3000 мм",
            u"the view has no level for the +3000 mm elevation")
        for element in elements:
            _skip(result, element, reason)
        return result
    else:
        target_elevation_ft = view_level.Elevation + GENERIC_MODEL_ELEVATION_FT
    type_elevation_parameter = _set_elevation_parameter(symbol, GENERIC_MODEL_ELEVATION_FT)
    for element in elements:
        try:
            is_detail_line = isinstance(element, DB.DetailCurve)
        except Exception:
            is_detail_line = False
        if not is_detail_line:
            _skip(result, element, tr(
                u"элемент не является линией детализации",
                u"the element is not a detail line"))
            continue
        try:
            curve = element.GeometryCurve
        except Exception:
            curve = None
        if curve is None:
            _skip(result, element, tr(
                u"у линии нет геометрической кривой",
                u"the detail line has no geometry curve"))
            continue
        try:
            start_z = curve.GetEndPoint(0).Z
            curve = curve.CreateTransformed(DB.Transform.CreateTranslation(
                DB.XYZ(0, 0, view_level.Elevation - start_z)))
            if not getattr(symbol, "IsActive", True):
                symbol.Activate()
                doc.Regenerate()
            level = view_level
            if level is None:
                raise RuntimeError(tr(
                    u"не найден уровень для размещения",
                    u"no level was found for placement"))
            created = doc.Create.NewFamilyInstance(
                level.GetPlaneReference(), curve, symbol)
            if created is None:
                raise RuntimeError(tr(
                    u"Revit не вернул созданный элемент",
                    u"Revit returned no created element"))
            source_ids.append(element.Id)
            result["converted"] += 1
            instance_elevation_parameter = _set_elevation_parameter(
                created, GENERIC_MODEL_ELEVATION_FT)
            location = created.Location
            created_curve = location.Curve if isinstance(location, DB.LocationCurve) else None
            created_z_mm = (created_curve.GetEndPoint(0).Z * MM_IN_FOOT
                            if created_curve is not None else target_elevation_ft * MM_IN_FOOT)
            result["created_details"].append({
                "id": created.Id.IntegerValue,
                "type": unicode(safe_name(symbol) or u""),
                "level": unicode(safe_name(level) or u""),
                "elevation_mm": created_z_mm,
                "height_parameter": instance_elevation_parameter or type_elevation_parameter or u"",
                "height_written": bool(instance_elevation_parameter or type_elevation_parameter),
                "target_elevation_mm": target_elevation_ft * MM_IN_FOOT,
            })
        except Exception as error:
            reason = tr(
                u"Revit не создал обобщённую модель: {}",
                u"Revit could not create the Generic Model: {}").format(unicode(error))
            _skip(result, element, reason)
            result["errors"].append(reason)
    for element_id in source_ids:
        doc.Delete(element_id)
    return result
