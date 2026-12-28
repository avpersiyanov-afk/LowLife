[Русский](../circuits-panels.md) | **English**

# Electrical circuits — general buttons

Buttons of the CircuitsSKUD, CircuitsGeneric and CircuitsDelete panels. SCS circuits, fire alarm/fire automation loop circuits and isolator circuits are described on their systems' pages: [SCS](scs-panel.md#scs-circuits-circuitsscspanel--buildcircuitsscs), [fire alarm/voice alarm/fire automation](fire-alarm-panels.md).

All these buttons are gathered on the ribbon under the «Electrical circuits» theme (the «Theme» list on the LowLife panel). Changes are undone with **Ctrl+Z**.

## Circuit manager

Choose **LowLife → Electrical circuits → Circuits (general) → Circuit manager**.
Keep working in Revit while the window is open. Pick a panel on the left,
then select circuits in the center with Ctrl or Shift. The right pane lists
their devices once each. Drag the dividers to resize the panes.

| Task | Steps |
|---|---|
| Find a circuit | Select one device, panel or circuit in Revit. The manager clears the filters and shows all related circuits. A single match opens its device list on the right. If there are no matches, the current selection stays in place. Automatic updates pause during panel editing. |
| Find circuits for several elements | Select the elements in Revit and click **From Revit selection**. Use **Reset** to return to all circuits. |
| Search | Press **Ctrl+F**. Enter parts of the number, ID, panel, load, cable, family, type, mark, level or workset in any order. |
| Check the project | Filter by system type and look for missing panels, load names or devices. |
| Locate members | Double-click a device or a circuit's Panel cell to show devices in Revit. **Select circuits** selects the systems themselves. |
| Create circuits | Select only devices in Revit. Click **Create one circuit** or **One circuit per device**. Choose a shared free connector type if prompted. Pick a panel in the model or from the list. Process different systems in separate batches. |
| Edit membership | Select one circuit. Select devices in Revit to add them, or select rows on the right to remove them from the circuit. Devices stay in the model. At least one must remain connected. |
| Move circuits | Select circuits, click **Change panel** and pick the new panel in the model or by name. |
| Batch edit | Enter a load name or a pattern such as `Group {2}`. Use `{1}` for the previous name and `{2}` for the circuit number. Choose a cable from the key schedule or edit a writable instance parameter common to all selected circuits. Use project units. |

Click **Cable** and start typing to see matching cables below the search box.
Choose a row and click **OK**.

Review the preview before applying. A failed operation rolls back the batch.
Undo a successful batch with Ctrl+Z in Revit. Press **F5** after external edits
or undo. To work with another project, open the manager in that project.

### Panel schedule

Double-click a circuit number or load name, or select a panel and click **Edit panel**.
The same grid shows all circuits on that panel, even those hidden by manager filters.
Keep working in Revit while editing. Devices remain visible on the right.

1. Enter a positive integer in **Target slot** or click **Move up** or **Move down**.
   To swap slots 2 and 3, enter 3 for the circuit in slot 2 and leave the other
   targets blank. Shift-select a range and click **Move up** or **Move down**
   to move the circuits together. **Reset slots** keeps parameter edits.
2. Search **Circuit parameters** on the left with **Ctrl+F**. Drag a field into the
   grid or click **+ Column**. Columns appear only in the editor. To edit a range
   in **Load name** or an added column, click the first cell and Shift-click the last.
   Press **F2**, type a value and press **Enter** to apply it to all selected rows.
   Enter **Target slot** separately for each circuit.
   Right-click an added column header and choose **Remove column** to return the
   parameter to the list. The manager asks before discarding unsaved edits.
3. Use **Panel parameters** on the left to edit fields of the panel itself.
   Use project units. Filtering keeps edits to hidden rows.
4. Click **Review changes**. The editor runs a trial transaction and rolls it back.
   Check the resulting numbers below the grid, including displaced circuits, then apply or
   return to editing. Ctrl+Z in Revit undoes the batch.

**Save configuration** saves the columns, their order and widths under a name.
Next time you open the panel, click **Choose configuration** and select that name.
Configurations are local to your user account on this computer and exclude
parameter values and circuit positions. The manager lists unavailable parameters
and keeps edits in columns shared by both configurations.

**Discard edits** restores the previous list without writing. If the panel membership,
circuit numbers, load names or edited fields changed in Revit, reopen the panel before applying.

Revit determines the number and prefix from the slot and panel settings. If a
schedule is missing, the manager uses a temporary schedule during the move.
Locked slots, grouped slots, spares and spaces are protected. Revit validates each move.

## ACS circuits

Builds ACS circuits by hand: a separate circuit from the controller to each device («home run», no intermediate nodes).

1. Press the button.
2. Select the controller and the devices **together**, with a window and/or clicks, in any order; confirm with Enter or «Finish». The controller is the element of the «Electrical Equipment» category — there must be exactly one in the selection. Link elements can't be selected.
3. Choose the circuit type — Security is first in the list by default.

At the end — how many devices were selected, how many circuits were created and how many errors there were; error details are in the pyRevit output window. A common error is a device that already belongs to another circuit: delete such circuits first (the [«Delete circuits in view»](#delete-circuits-in-view) button).

## Circuit (general)

Builds «panel → devices» circuits for any system — everything that depends on the discipline is set in the settings.

1. Set the button up once (**Shift+click**, see below).
2. Press the button and select the panel and devices together — with a window and/or clicks, in any order. The panel is the element of the «Electrical Equipment» category, exactly one. Annotations, links, grids, levels, text, detail lines and generic models don't get into the selection even if the window catches them.

What the button writes:

- **circuit type** — from the settings; if empty there — from the device connector (Data as the fallback);
- **cable** — a cable catalog row into the circuit's built-in «Wire» parameter, if one is chosen in the settings (optional; about the catalog — [cable-catalog.md](cable-catalog.md));
- **«Load Name»** — assembled from the connected device's parameters by a list with a separator (for example «Розетка.Каб-1»). For each parameter the instance value is taken first; if it's empty — the type value.

Settings (**Shift+click**):

| Field | What it sets |
|---|---|
| Electrical circuit type | Data, Security, Communication, etc. — picked from a list or typed |
| Cable catalog row marker | optional: a parameter by which the button tells catalog rows from other elements |
| Cable for circuits | optional: the catalog row set on all circuits |
| Device parameters for the load name | a comma-separated list of parameter names, in order |
| Load name separator | the text between the values, a dot by default |
| How to build circuits | **a separate circuit per device** (each with its own load name) or **all devices in one circuit** (the load name isn't filled in) |

## Delete circuits in view

Deletes every electrical circuit that has at least one element — a device or a panel — visible in the active view.

Needed to remove stray or test circuits: Revit won't add an element that already belongs to another circuit, so the circuit-building buttons (loops, SCS, ACS) give an error on such elements.

1. Open a view where the elements you need are visible.
2. Press the button — the output window lists the circuits (by «Circuit Number», if set).
3. Confirm the deletion.

## Highlight unconnected

Highlights in red, in the active view, every element with electrical connectors (devices, panels, isolators, etc.) that has no circuit yet — handy so as not to miss a device.

- The highlight doesn't get in the way: circuits can be created right away with any LowLife button or Revit's own command. As soon as an element gets a circuit, its highlight goes away by itself.
- Running it again in the same view recalculates the highlight (for example, after devices were added to the view).
- **Shift+click** — clear the highlight the button placed in the active view without waiting for circuits.
