[Русский](../families-panel.md) | **English**

# Family manager

Open Family manager on the Families panel. Select the catalog folder on first use. Shift+click opens settings for the folder, notifications when opening a project, automatic stamping on native loads and an optional text parameter for the date.

## Load families

1. Browse Catalog by folder or search by name, path or previously read type names. Search supports alternate keyboard layouts. Tiles shows nine embedded previews per page. A file may have a blank preview.
2. Select a row and click the star to save a favorite. Double-click or click Choose types to read the type list. All types load by default. Changing the subset selects the family.
3. A multiplier indicates duplicate file names. Select new skips these groups. Choose one source per name.
4. Check the selection, including hidden rows. Expand the confirmation for the full list. Clear all includes hidden selections.

## Check and update

In project groups families by category. Updates hides current families and those missing from the catalog. Both tabs share a selection. Use File to choose a different source. Similar names only influence suggestion order.

Only outdated families with a verified source are preselected. No stamp means a unique name match without a known version. Review source covers ambiguous matches, legacy relative stamps, missing paths, manual choices and older files. Choose a file manually if the source is missing. Current means that the date matches the last full load. Use Compare to check local differences.

Compare shows placed instance counts, type lists and differences in common type parameters excluding element references. External TXT catalogs use display strings, so units or rounding may differ. Project-only types are not a deletion list.

Parameter overwrite and renaming start off. Stop cancels the queue after the current family. Each family has its own undo step. A type failure rolls back the batch for that family. Loading a subset clears the full-version stamp. A full load stores the source path and latest RFA or TXT modification time. See pyRevit output for details.

The file list is cached for ten minutes. Refresh list rescans and resets selections. Source dates are checked again before loading.
