# Verifying exported views and sheets

**Export views and sheets** checks each result of `Document.Export` in a
private folder before moving it into the dated sheet set folder. Exporting
a sheet again replaces matching files in the selected formats after they
pass verification. This also applies to **Export current** on a sheet.
If verification fails or the file is locked, the previous version stays
in place. The report flags the error and excludes that version from the pair.
If existing sheet files could not be replaced, one warning at the end of
the batch lists the affected paths by set and format. Close those files,
check write permissions and export the affected sheets again.

## Reading the report

- Each call must produce one regular, nonempty file with the planned name
  and extension, ignoring case. A matching PCP file may accompany a DWG.
  Other files and subfolders block publication.
- A PDF must have a PDF header, be readable by the bundled PyPDF2, have
  exactly one page and use no encryption. All page content streams are
  decoded. Missing, empty or comment-only content triggers a warning.
- DWG files must have the AutoCAD 2013 signature AC1027 and data after it.
  When available, AutoCAD Core Console reads a temporary copy in read-only
  mode. External references, dependent layers or blocks, raster image
  definitions and PDF, DWF or DGN underlay definitions block publication.
  The report counts dependent layers and lists up to ten examples, giving
  priority to blocks and dictionaries.
- Unknown layers and a drawing with no selectable entities trigger warnings.
  The check uses projection and cut layer names in the bundled profile,
  including known nonplot variants with the NPLT suffix, 0 and Defpoints.
  Revit can generate additional names through modifiers.
- **Partially checked** means Core Console was unavailable. The DWG passed
  the header check only. Verify layers and external references manually.
  If the console is available but fails, times out or returns an incomplete
  report, the DWG is blocked. A launch failure or timeout stops further
  console launches in this batch. PDF exports continue.
- After publication the extension checks each file's presence, size and
  modification time. **Pair complete** confirms both files for the current
  item, set and suffix. Check both file statuses before delivery. An older
  file cannot fill a gap. If one format fails, the valid file is kept and
  the report marks the pair **Incomplete pair**. Single-format exports have
  no pair requirement.

## AutoCAD Core Console

The extension checks LOWLIFE_ACCORECONSOLE (executable or directory), PATH
and standard AutoCAD folders in Program Files. It runs accoreconsole.exe
with /i, /s and /readonly in a separate temporary directory, exits without
saving and cleans up the copy. The timeout is 60 seconds per drawing.
Do not change LISPSYS or SECURELOAD to run the check.

## Testing

Run the focused tests with CPython 3 from the repository root.

    python -m pytest tests/test_view_export.py tests/test_dwg_export_check.py tests/test_pdf_merge.py tests/test_email_ai_std.py tests/test_email_ai_core.py -q

These tests use generated PDFs and simulated DWG headers and console reports.
For the optional native checks on Windows, use disposable test drawings.
Choose a standalone DWG and one containing an Xref, including an unloaded
or unavailable link. The tests verify that both files stay byte-for-byte intact.

    $env:LOWLIFE_ACCORECONSOLE = 'C:\Program Files\Autodesk\AutoCAD 2024\accoreconsole.exe'
    $env:LOWLIFE_DWG_GOOD_FIXTURE = 'C:\Temp\LL-QA\standalone.dwg'
    $env:LOWLIFE_DWG_XREF_FIXTURE = 'C:\Temp\LL-QA\xref.dwg'
    python -m pytest tests/test_dwg_export_check.py -k native -v

For the end-to-end check use a disposable Revit 2024 model.

1. Prepare sheets in two sets with a mapped layer and a linked model.
   Export both formats to an empty folder.
2. Check for one single-page PDF and one standalone 2013 DWG per sheet.
   Inspect the layers and drawing visually in AutoCAD and compare the report.
3. Change the sheet contents and export again to the same folder. Confirm
   both files have updated under their original names with no `(2)` copies.
   Export only the PDF and confirm the DWG stays unchanged.
4. Test Xref rejection, a missing console, a timeout, a truncated report,
   an unexpected file and a failure of only one format. Check the statuses,
   preservation of older outputs and continued processing of later items.
5. Repeat with both pyRevit engines and both interface languages. Run the
   full suite with python -m pytest tests.

The checks cannot establish visual or geometric equivalence, validate every
PDF drawing command, assign objects to layers, or verify all fonts, line
types, colours and external dependencies. The final size and timestamp
comparison cannot detect every substitution. Console runs are sequential
and increase export time.
