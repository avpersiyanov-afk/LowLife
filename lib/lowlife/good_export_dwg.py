# -*- coding: utf-8 -*-
"""Build the bundled DWG profile once per batch, independently of the document."""
import os

from lowlife.i18n import tr
from lowlife.settings_core import _read_file


DWG_SETUP_NAME = u"Good_Export to DWG"
_TABLES = os.path.join(os.path.dirname(__file__), "good_export_dwg.json")


def _set_table(options, kind, rows, db):
    """Rebuild the four Revit key/info tables from their portable data rows."""
    table = getattr(options, "GetExport" + kind + "Table")()
    key_type = getattr(db, "Export" + kind + "Key")
    info_type = getattr(db, "Export" + kind + "Info")
    try:
        table.Clear()
        for row in rows:
            if kind == "Layer":
                category, sub, special, group, layer, color, cut, cut_color, color_name = row
                key = key_type(category, sub, getattr(db.SpecialType, special))
                info = info_type()
                info.CategoryType = getattr(db.LayerCategoryType, group)
                info.LayerName = layer
                info.ColorNumber = color
                info.CutLayerName = cut
                info.CutColorNumber = cut_color
                info.ColorName = color_name
            elif kind == "Pattern":
                target, original, destination = row
                key = key_type(getattr(db.FillPatternTarget, target), original)
                info = info_type(destination)
            else:
                original, destination = row
                key = key_type(original)
                info = info_type(destination)
            try:
                table.Add(key, info)
            finally:
                key.Dispose()
                info.Dispose()
        getattr(options, "SetExport" + kind + "Table")(table)
    finally:
        table.Dispose()


def profile_layer_names():
    """Layer and cut-layer names from the same profile used by the exporter."""
    rows = _read_file(_TABLES, strict=True).get("layers")
    if not rows:
        raise ValueError("Good_Export layer table is missing")
    return set(name.lower() for row in rows for name in (row[4], row[6]) if name)


def dwg_options(db):
    """Return disposable options. Resolve ISO resources beside the running Revit API."""
    import clr
    interop = os.path.join(os.path.dirname(clr.GetClrType(db.DWGExportOptions).Assembly.Location),
                           "ACADInterop")
    data = _read_file(_TABLES, strict=True)
    if not all(data.get(key) for key in ("layers", "fonts", "linetypes", "patterns")):
        raise ValueError(tr(u"Не хватает таблиц встроенной конфигурации «{}». Обновите LowLife.",
                            u"Tables are missing from the built-in “{}” setup. Update LowLife.")
                         .format(DWG_SETUP_NAME))
    options = db.DWGExportOptions()
    try:
        options.MergedViews = True
        options.FileVersion = db.ACADVersion.R2013
        options.TargetUnit = db.ExportUnit.Millimeter
        options.SharedCoords = False
        options.ExportingAreas = False
        options.ACAPreference = db.ACAObjectPreference.Object
        options.ExportOfSolids = db.SolidGeometry.Polymesh
        options.TextTreatment = db.TextTreatment.Approximate
        options.LineScaling = db.LineScaling.PaperSpace
        options.PreserveCoincidentLines = False
        options.HideUnreferenceViewTags = True
        options.HideReferencePlane = True
        options.HideScopeBox = True
        options.Colors = db.ExportColorMode.TrueColorPerView
        options.UseHatchBackgroundColor = False
        options.HatchBackgroundColor = db.Color(255, 255, 255)
        options.LinetypesFileName = os.path.join(interop, "acdbiso.lin")
        options.HatchPatternsFileName = os.path.join(interop, "acdbiso.pat")
        options.LayerMapping = "AIA"
        options.PropOverrides = db.PropOverrideMode.ByEntity
        options.MarkNonplotLayers = True
        options.NonplotSuffix = "NPLT"
        for kind in ("Layer", "Font", "Linetype", "Pattern"):
            _set_table(options, kind, data[kind.lower() + "s"], db)
        return options
    except Exception:
        options.Dispose()
        raise
