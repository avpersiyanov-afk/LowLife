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

## Shared boxes for neighboring routes

Select all relevant straight trays, ducts, pipes and conduits together. Mixed groups are supported. Their footprints including insulation and EIR must overlap on the same host, level and link instance. Chains of overlaps count. A shared edge alone does not. Slab checks account for rotated sections.

ZNP applies once to the group envelope. Select the whole group to update it. Multiple existing boxes in a group are left unchanged and reported for review.

## Boxes above openings

Both commands check doors and rectangular Revit openings on the same level in the same wall. Windows are excluded. The horizontal gap along the wall between the finished box and the opening must be **1,000 mm or less**. Overlapping spans have zero gap.

The check never shifts the box sideways or upward. Its location follows the routes. The full box including EIR and ZNP must fit between the jambs with its bottom at or above the opening head.

A misaligned box stays on the route and turns red on the plan. The report links to the box and lists **Not aligned above the opening** with the opening ID. Repeat placement after correcting the route to refresh the highlight.

## Move guidance

Both commands tag the actual box and add a separate note for conflicts. A green arrow and outline indicate the proposed position on plan. Right and up on plan follow the view axes. Raise and lower refer to elevation. A vertical-only move uses a note alone. The report lists each position, reason and proposed displacement in millimetres.

The command checks the proposed envelope against the original host and neighboring structures in the selected models. Rerunning refreshes the managed annotations. If no target is found, the note requests manual or structural review. Guidance does not change routing, dimensions, grouping or task publication.

**Occupied locations.** Both commands check the full proposed box, including EIR and ZNP, in the active model and every loaded link instance, even when only one structural link was selected. Checks cover pipes, ducts, trays, conduits, flexible segments, fittings, accessories, insulation, MEP fabrication parts, mechanical and electrical equipment. Only the original box routes and their layers in the active model are excluded.

Occupied or unverifiable candidates are skipped. If no suitable target is found, the arrow is omitted. When MEP blocks a candidate and the search fails, the note and report identify one blocking model and element ID. Check the route on either side of the opening separately.

**Competing proposals.** On each plan the command considers boxes in ascending Revit ID order. It reserves each accepted target and compares subsequent proposals against its full rotated volume, even across different hosts. Outlines may coincide on plan at different elevations. On the same KR host, proposed openings must maintain 200 mm separation in walls or 100 mm in slabs.

If a location is taken, the command tries another. If no alternative is found, the note and report identify the box that reserved the location. Refreshing a plan replaces its proposals. Both commands honor saved targets from other coordination plans in the same model. Rerun placement once on each relevant level for plans created before this check was added.

### Actions after placement

Wall and slab openings have separate coordination plans and HTML pages per floor. Roofs share the slab plan. Only populated types get new plans. The previous mixed view is reused on refresh. Use {Конструкция} in both name masks or the tool appends «Стены» or «Перекрытия». Each coordination view displays the actual source routes in purple, including every member of a shared box. If Revit hides a route, such as a member of an alternative design option, a teal projection shows its footprint until the next refresh. The matching clean DWG task view excludes routes and recommendations.

Placement skips free route ends buried in the host. A connected fitting does not count as a free end. Each original route axis is checked against the placed box. After EIR grouping and ZNP sizing, intersecting final volumes on the same host and level are merged until no overlap remains. The tool encloses the enlarged boxes without adding ZNP again. Touching faces and projection-only overlaps stay separate. Rotations on curved walls are included. For distinct level mappings at one structural elevation, the support under the merged center determines the plan. The wall check includes return walls trimmed at the face of a straight vertical host. The interactive HTML report supports level selection, search by position or ID, click to focus and wheel zoom.

Reopen the command and select an action. To move boxes, preselect original boxes or choose levels with no preselection.

- Moving clashing boxes requires an overlap with a neighboring wall or slab and a verified free location. Wall and slab boxes are eligible. Misaligned boxes above openings stay in place. Moved boxes appear orange with the reason and displacement. A review marker is appended to the available note or instance comments field. Verify the routes, which remain in place.
- Checking KR rules updates guidance without moving boxes. Repeat after any moves as needed.
- Freeze and export DWG and issue task revision use clean task plans. Revisions export affected levels only. Legends explain positions on task plans and colors on coordination plans. See the [correction workflow](opening-tasks.md). Manual placement does not issue VIS tasks.

### Additional checks in structural links

Walls and slabs in links with a separate **KR** or **КР** model title token use the supplied structural openings presentation dated 9 Dec 2025, slides 4–17, regardless of material.

- Above doors and rectangular openings, leave 200 mm above the head and prefer either jamb. For a straight wall without openings, prefer the midpoint between transverse supports or the wall midpoint. Checks include 400 mm from wall ends, 500 mm from transverse supports and either zero or at least 200 mm below a horizontal slab.
- Boxes on the same host and plan need 200 mm separation in walls and 100 mm in slabs, preferably 200 mm in slabs. Close wall openings prompt a review of possible same-discipline grouping. Sides over 500 mm and sizes not divisible by 10 mm trigger review.
- Slab checks use support and beam projections, the one-third wall length limit and the end and corner tables on slide 15. For unlisted dimensions and columns, a conservative band of six slab thicknesses prompts review. Skew projections can overestimate the restricted area.
- The local search uses 1 m for ordinary clashes. For structural slabs it expands to six slab thicknesses plus box width and depth if larger. Structural walls also use bay and opening landmarks. Designers must check routing, upper-storey bearing, capitals, slab folds, support strips and punching shear. Proposed locations require structural review.

## Positions and plans

Plans also show all loaded links with a separate AR, KR, АР or КР token in
the model title. Visible categories include walls, floors, architectural and
structural columns, beams, foundations and roofs. These additional links do
not expand the placement or clash detection scope.

- Set the discipline in settings or leave it blank to use the VIS discipline. Set the exact position text parameter name or leave it blank to find a unique writable instance text field whose name ends in the words «Позиция» and «Текст». A failed position write rolls back that box.
- Numbering is independent for each discipline, floor and host kind. The first wall boxes on floor 2 are **СС-2.С.1** and **СС-2.С.2**. The first floor box is **СС-2.П.1**. Roofs share the floor sequence. Existing positions stay stable within their sequence. New numbers follow the highest occupied number.
- Open the floor plans from the report. Both commands refresh their own plans on affected levels, including previously placed boxes and corresponding structures. VIS plans are separate by recipient. Placement creates floor plans only.
- Red indicates an overlap, misalignment or clearance conflict. Touching alone does not count. Blue means clear, orange indicates an incomplete check or an item to review. See the report for the model and neighboring element IDs.
- Under **Shift + click → Coordination plans → Box tag type**, leave **Automatic by position** to match the exact position or select a loaded family and type. An explicit tag displays its own fields, such as type name or comments. The box position parameter is preserved.
- The list uses the saved box category and includes multi-category tags. After changing the box family, save the settings and reopen them. VIS has its own tag choice.
- Repeat placement on the desired levels to apply changes. If a selected type is missing or displays no value, the report warns you and the plan shows a text leader with the position. Automatic matching also uses a text leader when no suitable tag is found. If a plan fails, the report lists a warning. Boxes are retained and that plan's changes roll back.

## Running again

Coordination plans use wireframe with heavier colored box outlines. The scale is 1∶50 or larger for position labels and 1∶25 or larger when review notes are present. Labels avoid boxes and proposed green footprints. Boxes with identical projections retain separate labels.

The tool updates its own box for the same route, host and link instance, preserving identity. It checks the position, orientation, level and dimensions. Levels come from the host or, for walls, a support below the crossing in the same source. Failed changes roll back per crossing.

Unlinked legacy boxes, copies and VIS boxes at the crossing are reported and left untouched. If routes are replaced or removed or a crossing disappears, review obsolete boxes manually. The tool does not delete them.
