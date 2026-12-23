[Русский](../tray-opening-boxes.md) | **English**

# Create intersection boxes

Use this Tools command to place temporary boxes in the active model for manual handover of coordination views. Review and share the views yourself. This command does not cut openings, issue tasks or change issue statuses. Use [VIS](opening-tasks.md) for exchanges with KR and AR.

## Setup

Open **Shift + click** settings. Load a level-based or work-plane-based family. The default search looks for «бокс» in the family name and «временный» in the type name. Set the insertion point to center or bottom center. Check width, depth and height parameter names. The tool writes instance dimensions or creates and reuses sized types.

Specify a text instance parameter for the host filter. Walls receive «стена» and floors and roofs receive «перекрытие». Check the report for write failures. In a workshared model the default workset search uses «боксы». Clear the field to use the active workset.

Search this model, all instances of one loaded link or this model and all loaded links. Choose walls, floors and roofs, or both groups.

## Placement

1. Review the EIR clearance and ZNP increase on the example diagram. Actual sizes come from the selected routes.
2. Choose the entire project, one or more scope boxes or manual selection. Scope boxes filter by the final opening center. Manual mode accepts preselected elements and their local tags.
3. Select straight cable trays, ducts, pipes and conduits in the active model. Duct and pipe insulation is included. Curved and flexible runs and fittings are excluded.
4. Choose a family type and workset if several match. New boxes receive the Revit username, date and time in Comments. Review the pyRevit report with links to routes and boxes before sharing your view.

## Geometry

The route axis must intersect the host solid. Edge contact alone is insufficient. Wall openings use width and height, floor and roof openings use width and depth. The remaining dimension covers the host plus an optional thickness allowance.

EIR defaults to 50 mm per side. ZNP adds a total of 50, 100, 150 or 200 mm to both opening dimensions, or can be disabled. Automatic increases are based on the larger side after EIR.

| Larger side | ZNP increase |
|---|---|
| Up to 300 mm | 50 mm |
| Over 300 through 600 mm | 100 mm |
| Over 600 through 1200 mm | 150 mm |
| Over 1200 mm | 200 mm |

A 300 × 100 mm tray crossing a 200 mm wall at right angles needs 400 × 200 mm after a 50 mm clearance and 500 × 300 mm with automatic ZNP. Depth remains 200 mm with no extra thickness.

For slanted walls, extreme oblique crossings and inclined routes through sloped slabs or roofs, the tool intersects the rectangular route envelope with the host solid. The box stays upright and covers the entry and exit, including slope variation across the enlarged opening. Round and oval sections may receive extra clearance on complex crossings.

Both commands group pipes whose EIR footprints overlap in one host on one level. ZNP is applied once per group. Select all member pipes to update their shared box.

## Positions and plans

Plans also show all loaded links with a separate AR, KR, АР or КР token in
the model title. Visible categories include walls, floors, architectural and
structural columns, beams, foundations and roofs. These additional links do
not expand the placement or clash detection scope.

- Set the discipline in settings or leave it blank to use the VIS discipline. Set the exact position text parameter name or leave it blank to find a unique writable instance text field whose name ends in the words «Позиция» and «Текст». A failed position write rolls back that box.
- Numbering is independent for each discipline, floor and host kind. The first wall boxes on floor 2 are **СС-2.С.1** and **СС-2.С.2**. The first floor box is **СС-2.П.1**. Roofs share the floor sequence. Existing positions stay stable within their sequence. New numbers follow the highest occupied number.
- Open the floor plans from the report. Both commands refresh their own plans on affected levels, including previously placed boxes and corresponding structures. VIS plans are separate by recipient. Placement creates floor plans only.
- Red indicates overlap with another wall, slab or roof in the checked models. Touching alone does not count. Blue means clear, orange indicates an incomplete check. See the report for the model and neighboring element IDs.
- The tool uses a loaded tag if it displays the expected position. Otherwise it places a text note with a leader, refreshed on the next placement. If a plan fails, the report lists a warning. Boxes are retained and that plan's changes roll back.

## Running again

The tool updates its own box for the same route, host and link instance, preserving identity. It checks the position, orientation, level and dimensions. Levels come from the host or, for walls, a support below the crossing in the same source. Failed changes roll back per crossing.

Unlinked legacy boxes, copies and VIS boxes at the crossing are reported and left untouched. If routes are replaced or removed or a crossing disappears, review obsolete boxes manually. The tool does not delete them.
