[Русский](../opening-tasks.md) | **English**

# Opening tasks: VIS → KR / AR

The General theme provides VIS, KR and AR windows. Link VIS to both hosts and
link VIS back into each receiving model. Use the same project code in all models.
By default this is Project Number. Select a different Project Information parameter
in Settings or, when both are empty, use Settings → Project code to set a local
fallback per model and Windows profile.

VIS lists current boxes by default. Click VIS again to refresh the same window.
Check **Show deleted boxes** to review earlier issues or withdraw a task whose
box is gone. Reset filters hides these rows again. The issue history is retained.

VIS currently issues tasks to KR. KR and AR can **Agree**
to the current revision before cutting. **Accept** creates or updates the native opening.
Agreement is optional. Return a task for correction with a group remark, even for one row.
**Add comment** preserves the current decision. Select a row to read messages, authors,
revisions and UTC timestamps. VIS can reply the same way. After every change, save or
synchronize the author's model, reload that link in the other model and click **Refresh exchange**.
VIS verifies and confirms the result. A new revision needs a fresh review.
Process withdrawals even if no opening was cut.

**Lead engineer summary** reads releases and decisions from the active model and loaded
links. It imposes no approval gate. Open it in a model containing all relevant links.
Unloaded VIS links omit their tasks. Missing recipient models count as unavailable.
Select a discipline, recipient and building group, then a task to inspect its history.
Search includes comments and authors. Confirmed openings are a subset of accepted openings.
Reopen the summary after reloading links. Update the optional Google journal deployment
to display new decisions and comments.

Update all participants together. Revit Server models use the central GUID.
File-based worksharing uses the central model path. Standalone RVT files use the
saved file path. All participants should use the same network path.
For a legacy model ID, check the host link and reissue from VIS to retain task identity
and release history. Legacy active releases are hidden from recipients until reissued.
Missing optional issue fields produce a warning. The release remains in JSON and the registry.

## Separate AR exchange

The VIS action is “Issue VIS-KR tasks”; the KR action is “Accept KR tasks”.
VIS currently issues tasks to KR only. Existing AR tasks remain in the model. The AR receiver interface remains available.

## Setup

Shift-click each command. Set the same project code, and a writable text instance
parameter for box JSON (required for VIS, optional for KR). VIS also sets its discipline, box family, size parameters,
host filter parameter, EIR clearance and optional ZNP increase. Names are project
settings. Both entry points use the same VIS settings.
VIS must link KR; KR must link VIS. Tasks target the actual model and host identity.
Do not duplicate a model with its identifiers for another project.

## VIS

Select neighboring straight pipes, cable trays, ducts and conduits together. Overlapping footprints after insulation and EIR are grouped transitively within one host, link instance and level. Mixed groups and rotated slab footprints are supported. Apply ZNP once to the combined envelope. In auto mode,
a 363 × 156 mm EIR envelope becomes a 463 × 256 mm opening. Overlapping final volumes on the same host and level are then merged repeatedly without reapplying ZNP. Projection-only overlaps stay separate. Different plan mappings at one structural elevation are resolved again at the merged center. Rotated boxes on a curved wall can merge, but the native opening on a curved wall still requires manual review.

The report lists all source IDs. The 3D preview shows all member routes.
Select the whole group to update it and retain the original task GUID.
A partial selection or multiple existing tasks in one group require review.
The command leaves these tasks intact. Withdraw issued tasks separately.

In VIS settings, use **Level mapping for this model** for explicit exceptions.
Enter full names as `linked level => VIS level`. Separate pairs with a semicolon.
Each linked name must map to exactly one existing level. This model-specific
mapping takes precedence over the mask. Other levels keep the usual matching rules.

- Place/update boxes on selected straight trays, ducts, pipes and conduits.
  Round/oval profiles use a rectangular envelope. Duct/pipe insulation is included.
  Straight routes may cross vertical walls or horizontal floors at an incline.
  The envelope includes the section orientation and drift through the host thickness.
  Fittings and flexible/curved runs are unsupported. Slanted walls are rejected before issuance.
- Select the KR link instance, box type and workset. EIR clearance is per side.
  ZNP adds to both opening dimensions; automatic values use the larger dimension
  including clearance: ≤300 mm → 50; ≤600 → 100; ≤1200 → 150; >1200 → 200 mm.
- Updating own drafts preserves their GUID by source/host/link identity.
- Select boxes and explicitly issue them. Preview revisions, movement/size changes,
  host-local centers and dimensions. Identical releases are idempotent.
- Working edits never change an issued snapshot. Save/sync and reload links to deliver it.
- Explicitly withdraw tasks, including tasks whose box was physically deleted.
  Missing selections or unloaded links never automatically withdraw tasks.
- Reload KR and confirm its results. Only current accepted revisions whose actual
  opening matches the stored KR decision can be confirmed.

## KR

The inbox reads only official immutable release snapshots for the current project
and KR model. States include new, changed, accepted, rejected, withdrawn,
missing_opening and opening_modified. Select a task to show its host.

Accept separately creates native rectangular Revit wall/floor openings. Merge and
accept creates a bounding rectangle only for the same host and orientation, with
size preview and explicit confirmation. Existing openings are replaced atomically
only on confirmation. Reaccepting an unchanged group does not duplicate it.
Updating a merged opening requires all its tasks and the merge action; splitting
an existing group is not automated.

Comments/rejections are revision-specific. Implemented openings cannot be silently
rejected. Withdrawal removal requires confirmation and all tasks of a merged opening
to be selected and withdrawn. Native opening JSON is stored in Extensible Storage
and the registry, and also in the configured parameter if bound to its category.

No extra clearance is added by KR. Straight walls and rectangular wall/floor openings
are supported. Beams, columns, family cutting, arbitrary profiles and AR finish
cutting are outside these two commands.

## Data and validation

Box JSON stores task GUID, owner, source, target, revision, UTC issue time, author
and geometry in target-model local millimeters. DataStorage retains issue snapshots,
withdrawals, KR decisions and VIS confirmations, including deleted boxes.
Link transforms are applied at issue time, not again in KR. Tilted/inverted links
are rejected. Worksharing requires ownership of the registry element. Use normal
model backups; JSON is not protected against deliberate manual edits.

Protocol tests run without Revit; connector adapter tests use a substitute API.
Native openings, UI and worksharing still require a Revit 2024 pilot on model copies.

Actions are available inside role interfaces: VIS boxes, Issue to KR, Withdraw tasks, Confirm KR, KR inbox, Accept separately, Merge openings, KR comments, Process withdrawal.

The VIS, KR and AR windows are modeless. Search, status filters and multi-selection operate on a cached list. ExternalEvent actions verify the active document and re-read incoming revisions. Settings are available inside each window and through Shift+click.

## KR slab plans and wall sections

The KR interface provides Slab plans for every level, with view ranges covering
slabs containing accepted openings. Wall sections creates one full-wall section
for each straight wall of the selected tasks, or all walls with accepted project
openings when no rows are selected. These are native Revit sections, not Elevation
views. Existing managed views are updated by UniqueId. If a wall rotates or moves
behind the old section plane, delete the outdated section and run again. Accepted
openings receive blue overrides; manually modified openings receive orange overrides,
to the extent supported by native Opening graphics. Revit runtime validation is required.

## Table and filters

Role windows now use a sortable table with task number, status, discipline, source model, host level, host kind, issue, revision, date and sizes. Status/discipline/level/host/issue filters combine with search and the attention-only checkbox. Reset restores the full list. Select visible selects only currently filtered rows. Filtering never changes releases or withdraws hidden tasks. Double-click opens VIS box preview or the KR host. The detail card compares issued/previously accepted and current dimensions, VIS displacement and KR comments. Newly issued tasks have stable model-local numbers; legacy releases retain their short-GUID alias until a changed reissue.

## Selection, merge preview and annotations

Placement now uses an ISelectionFilter for supported straight trays, ducts, pipes and conduits with permitted slope and profile. Actual host intersections are computed after selection; eligibility does not guarantee a crossing. Merge shows blue source rectangles and an orange combined envelope, in wall X/Z or floor X/Y projection, before any model change.

Translation-only updates attempt to retain the existing Opening and its IDs in a subtransaction, checking the resulting geometry and annotations. Replacement checks tagged elements, dimension references, dependencies and a rolled-back trial deletion. Replacement affecting annotations is blocked for manual review. Automatic rebuilding of dimension references after contour changes is not provided. Protocol scenarios and substitute-API annotation checks do not replace a real Revit pilot.

## Preview fallback and valid names

VIS 3D preview no longer requires a prepared KR structural view. It uses that view when present, otherwise ByHostView with category restrictions, transparency and section box. In fallback mode, linked elements in the permitted box/source categories may also appear; a prepared structural view remains optional for strict linked category control. Generated view/schedule/filter names are sanitized, including the prohibited pipe character, before collision checks.

## Role manifest

`opening_tasks_manifest.py` defines ribbon entry points and each role's allowed actions. VIS: place, issue, withdraw, confirm result, box 3D, views/register. KR: show host, accept, merge, comment, process withdrawal, structural view, slab plans, wall sections. Refresh/settings are common. Dispatch and execution both reject cross-role actions. Unknown roles do not fall back to KR. VIS labels now read Issue tasks and Confirm result. Close old windows and restart Revit after updating persistent interfaces.

## Exchange between separate models

VIS saves/synchronizes after issue. KR/AR reloads the VIS link, reviews tasks
and saves its own model. VIS then reloads the recipient link in Revit and
clicks “Refresh exchange”. The button reads loaded links; it does not reload
files from disk. The VIS table shows recipient response, reply revision,
comment and next action. Filter responses or select “Need attention” to find
outdated replies, comments, missing/modified openings and pending withdrawals.
An unavailable model is not treated as a deleted opening. Responses apply to
released revisions. Re-run placement after changing routes, review draft changes
and reissue. Confirm matching results after review. No separate database or
JSON file transfer is required.

## Google journal

Release, reissue, withdrawal, KR/AR decisions and VIS confirmation automatically
enqueue a snapshot after the Revit transaction commits. Each project code gets
a separate object tab with current status and full event history. Cancelled
operations and unchanged registries do not enqueue anything. The durable local
queue silently retries every minute while Revit is running, including with
closed task windows. It resumes automatically at startup/reload or document open.
Delivery failures show no notifications or status messages.
A failed earlier revision blocks later revisions of that model; other models
can still publish. Tokens never enter the queue.

Every user can open Sheet connection and enter the URL and department token once
in their Windows profile for all their models. No credentials are saved in RVT. Each token is scoped
to a role for a group, works across projects and models and is protected with Windows DPAPI. “Open spreadsheet”
is available to engineers. Google link sharing can grant Viewer access; a tab
link grants access to the entire spreadsheet, not just one project. Separate
Google files are needed when project visibility must be isolated.

See [deployment guide and Apps Script](../opening-journal/README.md).
The Google deployment still requires setup by its owner. Saving/synchronizing
RVT files and reloading links remain required even after automatic publication.

The “ГИП” tab summarizes each project, issuing discipline and KR/AR recipient:
release/review/comment dates, decision authors, current counts and completion.
Completion requires accepted current revisions, verified openings and processed
withdrawals. A new revision reopens review; a fully withdrawn group is not
reported as accepted. Publication dates show how current each side's data is.

Project codes come from Project Information through the tool's own
“Project code parameter” setting. Blank means the standard Project Number.
Notes settings, credentials and cache are not used.
When a new object's parts are first requested, Google creates НЧ/ПЧ directory
rows with the project code from the model. Only building/section numbers
need to be filled in.

The Google “Части объектов” catalog lists project, НЧ/ПЧ, building/section
number and enabled flag. Revit asynchronously loads only that project's choices
and remembers the selection per model and role. A populated catalog requires a selection.
An empty catalog allows RVT-only exchange without a building number.
Assignments change on reissue. Separate parts cannot be merged. Tables and the GIP
summary expose the part so НЧ/ПЧ and buildings/sections can be controlled separately.

## Box level from the intersected host

Floor openings use the pierced slab's level. Wall openings cast a vertical
downward ray against actual floor solids in the same selected KR or AR link;
other links and VIS geometry are excluded. A ray through a hole continues to
the next physical hit. The transformed KR/AR host-level elevation maps to the nearest current-model
level by height, including AR levels with different names and elevations.
The reference is the host elevation, not the opening height. Foundations are included
in the selected source. Unassigned supports use the actual surface-hit elevation.
Equal-distance candidates within 1 mm prefer a unique matching name; unresolved ties fail.
Missing/ambiguous
levels or hits and tilted links are reported as skipped boxes.

Repeated placement checks existing instance levels and changes them while
preserving location and ID. An unsupported family change is rolled back.
Resolution provenance is stored in box/task JSON and shown in the table;
a corrected issued level creates a new revision on reissue. The same rules
apply to the standalone tray box tool.


Group credentials replace per-model token issuance. Configure each Windows profile
once per role across all projects; model IDs continue to isolate publication streams and task
ownership in the journal. Project/model-bound legacy credentials remain supported with their original restrictions.
Release/review/withdrawal events store Revit and Windows usernames at action time;
queued retries retain the original identity. Publications show group and sender
separately. The department is obtained automatically from the token.


The Google token menu asks for a department once: ОВиК, ВК, ЭОМ, СС, АК, КР or АР.
The installer asks only for the Apps Script URL and department token.
Department and internal VIS/KR/AR mode are discovered automatically.
Initial Google setup creates all shared journal tabs with headers before any release;
project tabs appear after the first project publication. Repeat setup or rebuild
to repair missing views without removing publications or the parts catalog.
The saved engineering discipline fills new task records; older release records
remain unchanged until explicitly reissued. PowerShell uses UTF-8 with BOM.


Task window commands use compact workflow tabs. VIS has KR tasks, AR tasks
and Review; KR has Review and Views; AR has Review. All roles have Exchange
(refresh and spreadsheet) and Settings (parameters, building catalog and connection).
Buttons have smaller padding and font size while retaining captions and tooltips.
Select visible sits next to table filters; command tabs retain row selection and filters.


Release tracking requires only the task JSON and release status parameters.
Separate issue number, revision and issue date parameters are optional; leave
those settings blank if native Revit schedule columns are unnecessary. Revision
history remains in JSON, the interface and Google journal. Views and status filters
continue to work. Existing configured parameters continue to be populated; clearing
a setting does not delete old parameters or model values.


Inclined VIS passages project the actual connector section frame along the route
onto both host faces and include drift through host thickness. Round sections use
elliptical projection bounds; rectangular sections include roll. Oval profiles use
a conservative rectangular envelope. Insulation precedes EIR and ZNP clearances.
Boxes and native openings remain rectangular. Slanted wall cutting remains unsupported. Repeat placement and use Issue task revision to review changes.


## Opening alignment check

VIS checks doors and rectangular Revit openings within a 1,000 mm horizontal edge gap on the same wall. The full box including EIR and ZNP must fit above the opening within its width. This check never moves the box. Misaligned boxes appear red on the plan. The report shows **Not aligned above the opening** and the opening ID. The note and green outline indicate the proposed move. Run additional clearance checks on KR walls and slabs separately. The report repeats the guidance. VIS checks for other proposed boxes on this plan and other refreshed plans in the model. See [shared placement rules](tray-opening-boxes.md).

## Two-stage VIS–KR issue

Use **Place boxes** from Tools or from VIS. Both create the same drafts. Choose a building and search the entire model, either stage, selected levels, selected routes or one or more scope boxes. **By levels** uses the mapped VIS level of each individual penetration, including multiple crossings along the same riser. Stage selection uses the final merged opening. Scope boxes limit crossings by centre, including rotation and height. Choose the KR link and review the results. Refresh the VIS list, select the building and drafts, click **Issue VIS-KR tasks** and choose the stage. Each new task starts at revision 1. The initial issue command skips previously issued tasks.

- **Issue below 0** includes wall boxes centred below VIS project zero, slabs on KR levels below zero and all first-floor slabs.
- **Issue above 0** includes wall boxes centred at or above project zero and the remaining slabs.
- **Both stages** includes all selected tasks.

Use the VIS project base point for zero. A centre 2.575 m above a floor at −2.350 m belongs to stage two (+0.225 m). Slab levels use the KR elevation transformed into VIS coordinates. The level mask identifies the first floor. Matching a different AR plan elevation keeps the box in place.

Choose the same stage when freezing DWGs and issuing a revision. The dialog counts plans for these actions. A mixed plan counts towards both stages. The export temporarily hides boxes and marks from the other stage and retains its previous snapshot. For a task that crosses zero, choose **Both stages** to review both positions.

## Reissuing a correction and reviewing it in KR

1. Place boxes and review the coordination plans and interactive HTML. VIS and KR have separate wall and slab coordination plans per level. The {Конструкция} token controls where the type appears in the name. Wall and slab DWG task plans also use separate views and a configurable task mask. Clean views exclude routes. VIS coordination plans show source routes in purple. Routes hidden by Revit, including alternative design options, appear as teal projections refreshed with the view. KR displays their projected outlines from the loaded links. Refresh after reloading links. Moving clashing boxes and checking KR rules are independent actions. Check routing after any move. Repeating placement recalculates boxes from their routes.
2. Issue the reviewed tasks and synchronize VIS. Use **Freeze and export DWG** for a reference copy. Exporting a DWG leaves the issue history unchanged.
3. After routing changes, repeat placement and review. Use **Issue task revision** for the selected building and stage. The report compares openings with the last confirmed KR issue, even without a DWG. Confirm to issue changes and export affected task plans. Changed openings advance one revision. New ones start at 1. Cancelling or failing export keeps the previous revision numbers.
4. Preserve box and task identity. Explicitly withdraw obsolete tasks if replacing a host or route creates a new box. Review the counts and plans, confirm and pick a folder. VIS issues changes to KR and exports only affected clean task plans with a legend. Failed export rolls back both publication and baseline changes. A route change away from the crossing need not change the issued opening. Synchronize the model.
5. In KR, reload existing VIS links. Coordinate all VIS disciplines to refresh level plans for issued tasks addressed to this project and KR model. The legend shows new outlines in green, changed in orange, previous in purple, withdrawn in red and accepted in blue. Each component of a merged opening is compared separately. Before acceptance the comparison uses VIS issue history.
6. Compare the issued outlines with linked boxes. An exclamation mark warns of a missing or changed box. Resolve discrepancies with VIS. Accept tasks and process withdrawals separately. Refreshing coordination plans does not cut openings. DWG import is unnecessary.

## Coordination plans on placement

The VIS **Mark** column matches the plan. Search by full or partial mark, Revit box ID, GUID or issued task number.
Close the placement results dialog in Revit. In the latest local HTML report, double-click a box or its row to open the corresponding coordination plan. With **Sync with Revit** enabled, one click is enough. Selecting a single local VIS box in Revit also reveals its row, clearing filters when needed. Underlined route IDs and obstruction names select the corresponding elements even when automatic sync is off. Keep the original document active on the same computer. After closing it or generating a newer report, the original file remains available offline.

In the HTML report, toggle structural sections, grids and obstructions independently. Select a box to focus on its obstructions in orange. Search by an obstructing element ID to find affected boxes.

In VIS, **Highlight in view** opens the existing coordination plan for the selected boxes,
selects them and zooms in. Select table rows or clear the row selection and pick the box
in Revit. Multiple boxes must share a plan. Renaming a plan preserves its association.
KR and AR continue to highlight the local opening in a control view.

VIS–KR placement includes the main model and the primary option of each set for all
selection modes. Recalculate mixed drafts using all remaining primary routes. Review
and remove obsolete drafts based entirely on secondary options before issuing.

Coordination plans use wireframe with heavier colored box outlines. The scale is 1∶50 or larger for positions and 1∶25 or larger with review notes. Labels avoid other labels, box projections and proposed green footprints. Coincident projections have individual leaders. Check their elevations in section.

Each VIS plan shows all loaded architectural and structural link instances
together. Separate AR, KR, АР and КР tokens in model titles identify these
links. The plan includes walls, floors, architectural and structural columns,
beams, foundations and roofs. The task host link remains visible even with
a custom name. No links are loaded automatically. The recipient still determines
which tasks appear. Context links do not change clash checks or issue routing.

VIS shares placement and route grouping with [Place boxes](tray-opening-boxes.md). VIS retains drafts for subsequent issue. A coordination position is separate from task number and status. Repeating placement does not publish a revision.

VIS refreshes a floor plan for each affected level and recipient, showing structures and labeled boxes. In **Settings → Coordination plans → Box tag type**, select a loaded tag or keep **Automatic by position**. Custom tags may display extra fields. If the tag is unavailable or lacks the complete box mark, VIS adds a position text leader and a warning. VIS saves the choice independently and applies it on the next placement. Red indicates overlap with a neighboring wall, slab or roof in the checked links. Blue means clear and orange means an incomplete check. The report lists plan links and neighboring element IDs. Status-based 3D views remain a separate command.

## Group remarks

KR/AR select tasks across disciplines and enter one comment via
Group remark. One receiver-scoped sequence number and permanent group GUID bind
the member task revisions. Existing merged openings require all members to be
selected; assigning a remark preserves their opening identity. VIS refresh shows
the group column/filter and Show remark group. Tool-owned control views receive
clustered labels/leaders and orange overrides via the existing tag_layout helpers.
Reissue changes the label to Corrected, awaiting review; acceptance of the current
revision clears the member label. The group closes after all members are accepted
or withdrawals processed in the loaded models. Missing links preserve prior labels.
Annotation in managed 3D views locks their orientation; user views/notes are untouched.
The full group is retained in decision JSON and the number prefixes journal comments;
no Apps Script update is required.


Vertical routes through pitched roofs/sloped slabs: VIS floor-host selection now
includes Roofs. After EIR/ZNP enlargement, a vertical extrusion of the final opening
footprint clips the real host solids; its full Z extent sets box height and center.
This includes internal valleys/ridges rather than sampling only axis/corner rays.
Flat-slab shape checks are cached and retain the fast path. KR/AR use Floor/RoofBase
native openings with bPerpendicularFace=False for a vertical cut. Roof base levels
use the shared geometry.get_element_level reader; KR plans include roof openings.
Roof classification is stored as host_category=roof while the compatible internal
passage kind remains floor. VIS still excludes inclined routes through inclined hosts from issuance.
Please re-place after changing clearances. No new family parameters are required.


## Consolidated register and placement scope

Views/register creates one native Revit schedule for all local task boxes, one
row per box: family/type, mark and level when available, width/depth/height,
status, optional issue fields and count with a grand total. JSON is not a column.
Multiple categories use a multicategory schedule and require common schedulable
parameter definitions. Existing single-category registers are reused; unrelated
legacy schedules are retained to avoid breaking sheets.

Before placement, the existing tray-box dimension diagram explains EIR and ZNP.
It uses an explicitly labelled 400 × 200 mm example; actual boxes follow route
geometry. After Continue, choose the entire project, levels, existing scope boxes, or
manual selection. Scope-box placement checks the opening center against selected
bounds so a long route cannot place openings outside the chosen scope. Cancelling
the diagram or scope selector makes no model changes.


In the VIS table, use the inline Building number dropdown for one box, or
right-click selected rows and choose Change building number for multiple boxes. Issued JSON/history stay unchanged until reissue creates a revision;
working changes are marked Changed since issue. KR/AR tables remain read-only.


The existing level-mapping method remains primary. Only after it fails does an
identity-only fallback select the same building/floor from the existing mask,
prefer a primary AR level, and ignore elevations. Numeric zero padding is ignored
by that fallback. Successful primary mappings are preserved.

VIS wall/floor classification is optional and separate from issue status. It is
not inherited automatically from shared defaults; unavailable fields are skipped
without placement warnings. Valid explicitly configured classification fields
still receive wall/floor values. Both entry points share this check.


The identity fallback ignores a recognized trailing auxiliary annotation, e.g.
«Этаж 1 (вспомогательный)» matches «Этаж 1» in the same building. Normal parsing
and successful primary mapping are unchanged. Technical-space/basement labels
remain meaningful; floor 1 is never silently converted to basement П1.


A single VIS row click selects its box in Revit without switching views or zooming.
Ctrl/Shift selection is mirrored as a group. Selection is coalesced through a
lightweight ExternalEvent without reading the register or refreshing the table.
The inline building dropdown uses one-way display bindings and saves through
the existing validated API; failed edits restore the model value.
