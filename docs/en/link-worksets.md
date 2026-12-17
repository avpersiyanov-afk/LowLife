# Linked worksets

Open **LowLife → Tools → Linked worksets**. Select a loaded model in the tree
to see its user worksets below. The first model is selected initially. Select
**All links** to see every group. The number in parentheses next to a model
is its instance count. A checked box means the workset is open.

Search covers model and workset names across all loaded links, regardless of
the selected model. It also recognizes text typed with the other keyboard
layout. Clear the query to return to the selected model. **Open all** and
**Close all** affect only visible worksets in their group. Hidden checkboxes
retain their state when you search or switch models.

**Apply** reloads changed links from their original sources for all instances
in the current project. **Reloading clears Revit's Undo history.** Linked files
are never saved. If a reload fails, successful changes remain in effect.
**Cancel** or closing the window discards pending changes.

Manage nested links in their parent model. For links used in multiple open
projects, close the other projects first. Save or discard pending shared
coordinate changes in Revit before reloading a link.
