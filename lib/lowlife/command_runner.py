# -*- coding: utf-8 -*-
"""Execute a hidden ribbon button from a valid Revit ExternalEvent context."""
import os


def execute_button(uiapp, button):
    # PostCommand can accept a hidden item and then silently drop it on idle.
    # Resolve the current assembly on every invocation, including after reload.
    from pyrevit import revit, DB, UI
    from pyrevit.coreutils import assmutils
    from pyrevit.loader import sessionmgr

    if not button.Enabled:
        return False
    assemblies = assmutils.find_loaded_asm(os.path.basename(button.AssemblyName))
    for assembly in assemblies:
        command = assembly.GetType(button.ClassName)
        if command is None or not command.IsSubclassOf(sessionmgr.runtime.CMD_EXECUTOR_TYPE):
            continue
        if button.AvailabilityClassName:
            availability = assembly.GetType(button.AvailabilityClassName)
            if availability is None:
                return False
            categories = (revit.get_selection_category_set() if uiapp.ActiveUIDocument
                          else DB.CategorySet())
            if not availability().IsCommandAvailable(uiapp, categories):
                return False
        elif uiapp.ActiveUIDocument is None:
            return False
        result = sessionmgr.execute_command_cls(command)
        if isinstance(result, tuple):
            result = result[0]
        return result != UI.Result.Failed
    return False
