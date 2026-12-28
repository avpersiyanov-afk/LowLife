# -*- coding: utf-8 -*-
"""Read workset visibility using the same interpretation in all view tools."""


def workset_visibility(doc, view, workset):
    """Return explicit mode and effective graphic visibility (not load status)."""
    from Autodesk.Revit.DB import WorksetVisibility, WorksetDefaultVisibilitySettings
    mode = view.GetWorksetVisibility(workset.Id)
    if mode == WorksetVisibility.UseGlobalSetting:
        defaults = WorksetDefaultVisibilitySettings.GetWorksetDefaultVisibilitySettings(doc)
        visible = defaults.IsWorksetVisible(workset.Id)
    else:
        visible = mode == WorksetVisibility.Visible
    return mode, bool(visible)
