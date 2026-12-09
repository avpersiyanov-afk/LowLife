# Access zones

Open **LowLife → Fire enclosures → Access zones** (Cable trays or General theme).
The command creates separate Generic Model DirectShapes. Use the instance
Comments value `LowLife.AccessZone` to apply transparency in coordination views
or hide the zones on documentation sheets. Trays and enclosures are not changed.

- **Selected segments** creates or updates zones for the selected elements.
  Their zones follow subsequent edits and are removed when the source is
  deleted. For replacement elements with new IDs, select them again or use
  whole-model mode.
- **Whole model: enable automatic updates** builds zones for the open model,
  saves the rule in the model and covers new segments after splitting or
  replacement. Repeat the command to repair zones after editing without LowLife.
- **Whole model: disable automatic updates** stops automatic creation for new
  segments. Existing zones still follow edits to their sources.

The tray volume covers the full width and length and extends 150 mm vertically
above the top. Vertical risers and fittings are not supported. A three-sided OSK
zone is a full copy of the modeled outer envelope dimensions against the chosen
service face: width outward at either side, height above or below. Whole-model
mode supplies a default face; Selected mode lets you override
the face for a group. A face replaced by an adjoining structure is skipped.
Left/right are viewed along the run, with endpoints ordered by X, Y, then Z.
Closed enclosures and Firebox are out of scope. Links are not modified.
Ordinary trays housed inside OSK are not automatically excluded.

Verify in a copy of the Revit 2024 model: build zones for straight and sloped
trays and a 600 × 300 mm OSK, then resize, move, split, delete and replace a
segment. Verify undo/redo, repeat without duplicates, and check a workshared
zone owned by a colleague. Resync the zone after it becomes editable.
