# Diagnose invisibility

On the LowLife tab, choose **General → Tools → Diagnose invisibility**.
The command investigates missing equipment, trays, fittings and other elements
in a project or a direct link. It leaves the document, view, template,
selection, worksets and link settings unchanged.

## Run a check

Open the plan, reflected ceiling plan, section, elevation, detail or 3D view
you want to check. Select up to 200 instances, using Tab to pick an element
in a link where supported. To check a missing element, copy its ID from
another view first, clear the selection and run the command.

| Input | Search scope |
|---|---|
| `12345` | Host and all loaded direct link instances. Choose a match when more than one exists. |
| `host:12345` | Host document only. |
| `67890:12345` | Element 12345 in link instance 67890. If the element is unavailable, the report explicitly covers only the instance. |

Cancel either prompt to finish without running a check.

## Read the report

The pyRevit output shows the name and ID of the checked view, a summary and
a detailed table. Match rows using both the link instance ID and the element
ID. Each finding identifies its source, such as the host, link instance,
linked document or linked view. A template is attributed to a setting only
when it controls that setting. Temporary view properties take precedence.

* **Confirmed** identifies a hiding setting. Examples include a hidden
  instance or parent category, temporary isolation, an enabled hiding filter
  matching the element, a closed workset, a workset hidden in the view or by
  the global default, and an unloaded link.
* **Possible** covers bounding boxes outside the view range, crop or section
  box, category and family rules above the cut plane, and restrictions found
  on the source view of a link.
* **Unverified** identifies unavailable API data, missing geometry, custom
  link settings and unsupported plan directions.
* **Context** includes the view range, template assignment, link mode and
  view collector membership. A collector match cannot prove that Revit draws
  the element. A missing match alone cannot explain its absence.

The four plan elevations use each level's project elevation plus its offset,
in metres, with a 1 mm tolerance. Unlimited planes remain unbounded.
View depth extends upwards on reflected ceiling plans. A non-cuttable tray
between the cut plane and top plane does not trigger an above-cut warning.

The host always checks the link instance separately. By Host View uses the
transformed bounds and built-in categories. By Linked View checks the source
view in its own document. Workset and filter IDs stay within their document.
Individual linked-element collectors require Revit 2024 or later.

## Limits and testing

Check nested links, custom overrides, plan regions, underlays, section depth,
subcategories, phases, design options, discipline, detail level, occlusion
and Reveal Hidden Elements manually. View-specific elements have limited
coverage. The command performs no automatic fixes.

For development, `tools/diagnose_visibility.py` calls the same command in
pyRevit. Run `python -m pytest tests/test_visibility_diagnostics.py` for the
read-only API doubles. On a test copy, compare instances on either side of
each range boundary, enabled and disabled filters, template control and
temporary properties, workset states, and multiple placements of one link.
Verify that the active view, selection and document remain unchanged.
