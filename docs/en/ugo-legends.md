# UGO lists

Open **Diagrams → UGO lists** in a project with at least one legend.
Automatic mode makes a blank duplicate. Pick an empty source legend
to retain its linework. It must contain no detail items or text notes.

## Reuse a list

A project with an empty registry starts from
`%APPDATA%\pyRevit\LowLifeUGO_settings.json` when available. Choose a list
or create one. Clear **Selected list only** to show all loaded detail types.
Edit labels and assign comma-separated systems or lists. Membership is
the union of explicit assignments and exact system matches. A type has
one label across all lists.

Existing project IDs take priority. For a new model, the tool checks
family and type names, allowing differences in case, spaces and underscores.
Unique exact matches are automatic. Before the editor opens, review each
suggestion based on similar family names or a shared descriptive type name.
Compare both types, the label, systems, lists and any defaults to be replaced.

- **Confirm** transfers the source data to the suggested type.
- **Replace…** lets you select another unused point type. OK confirms the
  replacement. Cancel returns to the same suggestion.
- **Reject** keeps the source unavailable and leaves the target unchanged.
  Its own systems can still include it in a list.

Closing the review discards all choices. Use the editor to save them.
Select one missing,
ambiguous or non-point-based row and use **Replace unavailable type** to transfer its label
and memberships to an unused point-based detail type.

Choose the text style, scale and dimensions in paper millimetres. **Save lists**
writes to the model. **Create / update legend** also builds the selected
list. Confirm a partial build to skip unavailable rows while keeping them
in the registry. An empty selection cannot overwrite the legend.

Select **Update preset for new projects** before saving to replace the
local preset after the model transaction succeeds. The preset stores names,
labels, memberships and text style name. View ownership, IDs and layout stay
in the model. Existing model registries take precedence.
Engineering defaults fill only types with no saved data or preset match.
If the preset is unreadable, a warning appears and the editor opens with an empty registry.

## Updating

The tool replaces only its own symbols and notes on the registered legend.
Edit labels in the table because manual edits to generated items will be lost.
It rolls back if removing items would delete unrelated dependents. Deleting
a list leaves its legend in place. Manual legends and copies are unmanaged.
