# -*- coding: utf-8 -*-
"""Shared Revit model paths for project notes and opening tasks."""


def central_model_path(doc):
    """Return the native ModelPath so callers can distinguish Revit Server."""
    try:
        if doc.IsWorkshared:
            return doc.GetWorksharingCentralModelPath()
    except Exception:
        pass
    return None


def model_path(doc, central=None):
    """Prefer the central path, then the saved path or document title."""
    if central is None:
        central = central_model_path(doc)
    if central is not None:
        try:
            from Autodesk.Revit.DB import ModelPathUtils
            return ModelPathUtils.ConvertModelPathToUserVisiblePath(central)
        except Exception:
            pass
    return doc.PathName or doc.Title
