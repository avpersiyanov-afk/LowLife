# -*- coding: utf-8 -*-
"""Ribbon buttons grouped by discipline theme, for the theme ComboBox switcher.

Each entry maps a theme label (shown in the ComboBox) to (panel_folder_name,
button_folder_name) pairs — the bundle directory names as they appear on
disk under LowLife.tab (without the .panel/.pushbutton suffix), which is
what pyRevit uses as the internal component name (see
GenericUIComponent.name in pyrevit/extensions/genericcomps.py). Button
__title__ text is not used for lookup because it is not guaranteed unique
across panels (e.g. every discipline has its own SetupParameters button).

Circuit-building buttons for each discipline live on their own dedicated
panel (CircuitsSCS.panel "Цепи СКС", CircuitsSKUD.panel "Цепи СКУД",
CircuitsSPS.panel "Цепи СПС", CircuitsSPA.panel "Цепи СПА"), separate from
that discipline's main panel (SCS.panel, SKUD.panel, SPS.panel). Each of
these buttons (and SOUE.panel/BuildLoopCircuits, which has no Circuits*
panel of its own) is listed under BOTH its own discipline's theme AND the
cross-discipline "Circuits" theme ("Электрические цепи" in the ComboBox) —
so picking a discipline theme shows that discipline's circuit button among
its other tools, while picking "Электрические цепи" shows all of them
together regardless of discipline.

DeleteViewCircuits lives on its own CircuitsDelete.panel ("Удаление") and
is cross-discipline (deletes any circuit type), so it is only listed under
"Circuits", not under a specific discipline theme — as are CircuitsGeneric
("Цепи (общее)") and the wire catalog that circuits' «Проводник» comes from
(ToolsCables.panel, "Кабели").

SetupParameters buttons across all disciplines are grouped under their own
"Settings" theme rather than staying always-visible; Tools.panel/FopParameters
(creates the parameters in the shared-parameter file and binds them) is
listed there too, as well as under "General".

The discipline-agnostic tools are split across several small panels for
readability instead of one jumbled Tools.panel: Tools.panel ("Инструменты"),
FilterSelection.panel ("Фильтр выбора"), Schematic.panel ("Схемы" — the
room-based schematic draft), ToolsRooms.panel ("Помещения"),
ToolsSchedules.panel ("Спецификации"), ToolsFamilies.panel ("Семейства"),
LOI.panel ("Заполнение LOI"), Music.panel and Mail.panel ("Почта"). Every
button on them is listed under the single "General"
theme ("Общее" in the ComboBox), so picking "Общее" shows the whole set
together.

"Service" theme ("Служебное" in the ComboBox) holds rarely-needed helpers
that live on their own ToolsExport.panel ("Выгрузка") — RenameExportFiles,
RenameByList and CaptureExportCommand — kept off the "General" list so
they don't clutter the everyday toolset (the rename runs itself on export
anyway).

Tray*.panel ("Лестничный лоток"/"Неперфорированный лоток"/"Перфорированный
лоток"/"Проволочный лоток"/"Лотки на кровле") are grouped under their own
theme, "КНК" — named after the workset every one of their buttons switches
to (see lowlife.cable_tray.DEFAULT_WORKSET_FILTER), not after a discipline,
since tray creation isn't tied to one specific discipline's devices. The
tray helpers on Tools.panel (TagTrays, LinkTraysToExcel, TrayOpeningBoxes)
and ToolsTraySection.panel ("Сечение лотка") are listed under both "КНК" and
"General".

Notes.panel ("Заметки") is deliberately outside THEMES: it stays visible
under every theme except «Моя панель» (see _other_panels), like the
always-visible _Themes.panel.

Every panel folder must also be listed in LowLife.tab/bundle.yaml `layout:`
— pyRevit doesn't build a panel missing from it at all (SPA, LOI,
FilterSelection, Schematic and ToolsTraySection once were, and never showed
up). tests/test_panel_themes.py checks both lists.

Every button in every panel referenced below MUST have an entry in some
theme's list. apply_theme() defaults any button it finds in a touched panel
but can't find in `visibility` to hidden — so a forgotten registration
makes the button disappear (safe, obvious) rather than making the whole
panel permanently visible regardless of the selected theme (the bug this
replaced: ExportAddressesToExcel and DeleteViewCircuits were missing from
THEMES, which pinned SCS.panel and Tools.panel visible under every theme).
"""

from lowlife.ribbon_focus import TAB_NAME, _cancel_pending, subscribe_restore

# «Моя панель»: на вкладке остаются только свои панели пользователя («Мои панели», lowlife.favorites)
# и панель LowLife с этим списком; прячутся и панели вне THEMES (см. _other_panels).
MINE = u"Mine"

THEMES = {
    MINE: [],
    u"SCS": [
        (u"SCS", u"PlaceRouteNodes"),
        (u"SCS", u"RenumberAddresses"),
        (u"SCS", u"SyncCircuitsAndLengths"),
        (u"SCS", u"ShowCircuitRoute"),
        (u"SCS", u"BuildScsSchematic"),
        (u"SCS", u"RackLayout"),
        (u"CircuitsSCS", u"BuildCircuitsSCS"),
    ],
    u"ACS": [
        (u"SKUD", u"PlaceSkudRouteNodes"),
        (u"SKUD", u"RenumberSkudAddresses"),
        (u"SKUD", u"BuildSecurityCircuits"),
        (u"SKUD", u"MarkSecurityDevices"),
        (u"SKUD", u"CircuitNoteToGeneric"),
        (u"SKUD", u"BuildSecuritySchematic"),
        (u"SKUD", u"InspectSecurity"),
        (u"SKUD", u"AssignCircuitsAndCables"),
        (u"SKUD", u"CalcSkudLengths"),
        (u"SKUD", u"ShowCircuitRoute"),
        (u"SKUD", u"AssignSkudRooms"),
        (u"SKUD", u"BuildSkudSchematic"),
        (u"SKUD", u"InspectSchematicDevices"),
        (u"SKUD", u"PlaceDoorAccessPoints"),
        (u"CircuitsSKUD", u"BuildCircuitsSKUD"),
    ],
    u"SOT": [
        (u"SOT", u"BuildSotSchematic"),
        (u"SOT", u"CameraFov"),
        (u"SOT", u"AimCameras"),
        (u"SOT", u"CameraParamsCheck"),
        (u"SOT", u"CameraPreviewView"),
    ],
    u"FAS": [
        (u"SOUE", u"BuildLoopCircuits"),
        (u"SOUE", u"CalcLoopLengths"),
        (u"SOUE", u"PlaceTypicalFloor"),
    ],
    u"FAD": [
        (u"CircuitsSPS", u"BuildLoopCircuitsSPS"),
        (u"SPS", u"CalcLoopLengths"),
        (u"SPS", u"ShowCircuitRoute"),
        (u"SPS", u"InspectConnectors"),
        (u"SPS", u"BuildSpsSchematic"),
        (u"SPS", u"DetectorsToSlab"),
        (u"SPS", u"DetectorAccess"),
        (u"CircuitsSPS", u"BuildIsolatorCircuitsSPS"),
    ],
    u"SPA": [
        (u"CircuitsSPA", u"BuildLoopCircuitsSPA"),
        (u"CircuitsSPA", u"CalcLoopLengthsSPA"),
        (u"SPA", u"PlaceCompanionDevices"),
    ],
    u"SS1": [
        (u"SS1", u"SS1Easy"),
    ],
    u"КНК": [
        (u"FireBoxes", u"DrawFireBox"),
        (u"FireBoxes", u"AddFireBox"),
        (u"FireBoxes", u"AddInternalTrays"),
        (u"FireBoxes", u"MarkInsideFireBox"),
        (u"FireBoxes", u"ListFireBoxTrays"),
        (u"FireBoxes", u"AccessZones"),
        (u"FireBoxes", u"AssignTrayWorkset"),
        (u"TrayLadder", u"TraySPZo"),
        (u"TrayLadder", u"TraySPZp"),
        (u"TrayLadder", u"TraySB"),
        (u"TrayLadder", u"TraySS"),
        (u"TrayUnperforated", u"TraySPZo"),
        (u"TrayUnperforated", u"TraySPZp"),
        (u"TrayUnperforated", u"TraySB"),
        (u"TrayUnperforated", u"TraySS"),
        (u"TrayPerforated", u"TraySPZo"),
        (u"TrayPerforated", u"TraySPZp"),
        (u"TrayPerforated", u"TraySB"),
        (u"TrayPerforated", u"TraySS"),
        (u"TrayWire", u"TraySPZo"),
        (u"TrayWire", u"TraySPZp"),
        (u"TrayWire", u"TraySB"),
        (u"TrayWire", u"TraySS"),
        (u"TrayRoof", u"TraySPZo"),
        (u"TrayRoof", u"TraySPZp"),
        (u"TrayRoof", u"TraySB"),
        (u"TrayRoof", u"TraySS"),
        (u"ToolsTraySection", u"TraySection"),
        (u"ToolsTraySection", u"TrayConnection"),
        (u"Tools", u"TagTrays"),
        (u"Tools", u"LinkTraysToExcel"),
        (u"Tools", u"TrayOpeningBoxes"),
        (u"Tools", u"TrayBypass"),
    ],
    u"Кабельные линии": [
        (u"RouteLinesCall", u"LineInTray"),
        (u"RouteLinesCall", u"LineInPipe"),
        (u"RouteLinesCall", u"LineInBox"),
        (u"RouteLinesCall", u"LineInPipeOpen"),
        (u"RouteLinesCall", u"RouteLineSettings"),
        (u"RouteLinesData", u"LineInTray"),
        (u"RouteLinesData", u"LineInPipe"),
        (u"RouteLinesData", u"LineInBox"),
        (u"RouteLinesData", u"LineInPipeOpen"),
        (u"RouteLinesData", u"RouteLineSettings"),
        (u"RouteLinesSecurity", u"LineInTray"),
        (u"RouteLinesSecurity", u"LineInPipe"),
        (u"RouteLinesSecurity", u"LineInBox"),
        (u"RouteLinesSecurity", u"LineInPipeOpen"),
        (u"RouteLinesSecurity", u"RouteLineSettings"),
        (u"RouteLinesFire", u"LineInTray"),
        (u"RouteLinesFire", u"LineInPipe"),
        (u"RouteLinesFire", u"LineInBox"),
        (u"RouteLinesFire", u"LineInPipeOpen"),
        (u"RouteLinesFire", u"RouteLineSettings"),
        (u"RouteLinesControl", u"LineInTray"),
        (u"RouteLinesControl", u"LineInPipe"),
        (u"RouteLinesControl", u"LineInBox"),
        (u"RouteLinesControl", u"LineInPipeOpen"),
        (u"RouteLinesControl", u"RouteLineSettings"),
    ],
    u"Circuits": [
        (u"CircuitsSCS", u"BuildCircuitsSCS"),
        (u"CircuitsSKUD", u"BuildCircuitsSKUD"),
        (u"SKUD", u"BuildSecurityCircuits"),
        (u"CircuitsSPS", u"BuildLoopCircuitsSPS"),
        (u"CircuitsSPS", u"BuildIsolatorCircuitsSPS"),
        (u"CircuitsSPA", u"BuildLoopCircuitsSPA"),
        (u"SOUE", u"BuildLoopCircuits"),
        (u"CircuitsGeneric", u"CircuitManager"),
        (u"CircuitsGeneric", u"BuildGenericCircuits"),
        (u"CircuitsGeneric", u"WriteLoadName"),
        (u"CircuitsGeneric", u"WritePanelName"),
        (u"CircuitsDelete", u"DeleteViewCircuits"),
        (u"CircuitsDelete", u"HighlightNoCircuit"),
        (u"ToolsCables", u"WireCatalog"),
        (u"ToolsCables", u"WireCatalogEdit"),
        (u"ToolsCables", u"WireCatalogExport"),
        (u"ToolsCables", u"WireCatalogImport"),
        (u"ToolsCables", u"RouteQuantities"),
        (u"ToolsCables", u"CircuitLoad"),
    ],
    u"Settings": [
        (u"SCS", u"SetupParameters"),
        (u"SKUD", u"SetupParameters"),
        (u"Tools", u"FopParameters"),
    ],
    u"General": [
        (u"ToolsExport", u"ExportViews"),
        (u"ToolsExport", u"MergePDF"),
        (u"OpeningTasks", u"VISInterface"),
        (u"OpeningTasks", u"KRInterface"),
        (u"OpeningTasks", u"ARInterface"),
        (u"FireBoxes", u"DrawFireBox"),
        (u"FireBoxes", u"AddFireBox"),
        (u"FireBoxes", u"AddInternalTrays"),
        (u"FireBoxes", u"MarkInsideFireBox"),
        (u"FireBoxes", u"ListFireBoxTrays"),
        (u"FireBoxes", u"AccessZones"),
        (u"Tools", u"DimensionGrids"),
        (u"Tools", u"GenericModelLength"),
        (u"Tools", u"GenericModelToDetailLine"),
        (u"Tools", u"GenericModelToLine"),
        (u"Tools", u"ZoomToElement"),
        (u"Tools", u"VisibilityDiagnostics"),
        (u"Tools", u"VISBox3D"),
        (u"Tools", u"CopyElementId"),
        (u"Tools", u"FamilySection"),
        (u"Tools", u"AbsoluteElevation"),
        (u"Tools", u"BottomElevations"),
        (u"Tools", u"AlignViewRange"),
        (u"Tools", u"LevelViews"),
        (u"Tools", u"LinkViews"),
        (u"Tools", u"LinkWorksets"),
        (u"Tools", u"HideLinkedElements"),
        (u"Tools", u"Rotate3DView"),
        (u"Tools", u"Greeting"),
        (u"Tools", u"SpellCheck"),
        (u"Tools", u"ARLevelSnapshot"),
        (u"Tools", u"ARLevelCompare"),
        (u"Tools", u"DocumentationCheck"),
        (u"Tools", u"Engineering"),
        (u"Tools", u"ScanEngineering"),
        (u"Tools", u"SyncEngineering"),
        (u"Tools", u"CheckEngineering"),
        (u"Tools", u"ChangeClouds"),
        (u"Tools", u"DwgToDrafting"),
        (u"Tools", u"FopParameters"),
        (u"Tools", u"ParkingMarks"),
        (u"Tools", u"TagTrays"),
        (u"Tools", u"TagEquipment"),
        (u"Tools", u"ARTaskAnnotations"),
        (u"Tools", u"CropView"),
        (u"Tools", u"LineBypass"),
        (u"Tools", u"LinkTraysToExcel"),
        (u"Tools", u"TrayOpeningBoxes"),
        (u"Tools", u"TrayBypass"),
        (u"Tools", u"CompareLinkDatums"),
        (u"Tools", u"DatumFilter"),
        (u"Tools", u"ModelFilter"),
        (u"ToolsTraySection", u"TraySection"),
        (u"ToolsTraySection", u"TrayConnection"),
        (u"FilterSelection", u"CategoryFilterSelect"),
        (u"Schematic", u"BuildRoomSchematic"),
        (u"Schematic", u"UgoLegends"),
        (u"Schematic", u"TagDetails"),
        (u"ToolsRooms", u"RoomInfo"),
        (u"ToolsRooms", u"RoomTags"),
        (u"ToolsRooms", u"FindRoom"),
        (u"ToolsRooms", u"RoomLots"),
        (u"ToolsRooms", u"FragmentExplication"),
        (u"ToolsRooms", u"UpdateExplication"),
        (u"ToolsSchedules", u"SplitScheduleOnSheet"),
        (u"ToolsSchedules", u"ScheduleToExcel"),
        (u"ToolsSchedules", u"ScheduleFromExcel"),
        (u"ToolsSchedules", u"ModelToJson"),
        (u"ToolsSchedules", u"JsonToModel"),
        (u"ToolsFamilies", u"LoadFamiliesFromCatalog"),
        (u"LOI", u"FillLOI"),
        (u"LOI", u"CheckLOI"),
        (u"LOI", u"FillFloor"),
        (u"LOI", u"UpdateLevelName"),
        (u"Music", u"PlayPause"),
        (u"Music", u"Previous"),
        (u"Music", u"Next"),
        (u"Music", u"VolumeDown"),
        (u"Music", u"VolumeUp"),
        (u"Mail", u"EmailTasks"),
    ],
    u"Service": [
        (u"ToolsExport", u"RenameExportFiles"),
        (u"ToolsExport", u"RenameByList"),
        (u"ToolsExport", u"CaptureExportCommand"),
        (u"Tools", u"ServiceCircuitGraph"),
        (u"Tools", u"ServiceCircuitCalculateAndMark"),
    ],
}

THEME_NAMES = [MINE, u"SCS", u"ACS", u"SOT", u"FAS", u"FAD", u"SPA", u"SS1", u"КНК", u"Кабельные линии", u"Circuits", u"Settings", u"General", u"Service"]


def _ribbon_name(panel_folder):
    """Panel name used by pyRevit versions that create panels with their title."""
    import os
    from lowlife import ribbon_catalog
    return ribbon_catalog.item_title(os.path.join(
        ribbon_catalog.extension_root(), ribbon_catalog.TAB_FOLDER, panel_folder + u".panel"))


def _find_panel(panels, folder, title=None):
    # pyRevit 7.1 creates panels under the folder name and sets Title separately.
    panel = panels.get(folder)
    if panel is not None:
        return panel
    return panels.get(title if title is not None else _ribbon_name(folder))


# Панель LowLife видна при любой теме, даже «Моя панель»; каждый стек содержит не более трёх кнопок.
THEME_PANEL_FOLDER = u"_Themes"
ALWAYS_VISIBLE = (THEME_PANEL_FOLDER,)


def _always_visible_panels(root=None):
    """[(папка, подпись)] панелей ALWAYS_VISIBLE, которые есть на диске."""
    import os
    from lowlife import ribbon_catalog
    tab = os.path.join(root or ribbon_catalog.extension_root(), ribbon_catalog.TAB_FOLDER)
    result = []
    for stem in ALWAYS_VISIBLE:
        folder = os.path.join(tab, stem + u".panel")
        if os.path.isdir(folder):
            result.append((stem, ribbon_catalog.item_title(folder)))
    return result


def _other_panels(root=None):
    """[(папка, подпись)] панелей вкладки, которых нет в THEMES, кроме ALWAYS_VISIBLE и своих панелей
    пользователя: обычно видны всегда, при «Моя панель» — прячутся."""
    import os
    from lowlife import favorites_core, ribbon_catalog
    tab = os.path.join(root or ribbon_catalog.extension_root(), ribbon_catalog.TAB_FOLDER)
    themed = set(panel for refs in THEMES.values() for panel, _ in refs)
    return _panel_titles(tab, ribbon_catalog,
                         lambda stem: stem not in themed and stem not in ALWAYS_VISIBLE
                         and not favorites_core.is_slot(stem))


def _favorite_panels(root=None):
    """[(folder, title)] пользовательские панели MyPanel<N>."""
    import os
    from lowlife import favorites_core, ribbon_catalog
    tab = os.path.join(root or ribbon_catalog.extension_root(), ribbon_catalog.TAB_FOLDER)
    return _panel_titles(tab, ribbon_catalog, favorites_core.is_slot)


def _panel_titles(tab, ribbon_catalog, include):
    """Return ``(folder, title)`` for panel folders accepted by ``include``."""
    import os
    result = []
    for name in sorted(os.listdir(tab)):
        stem, ext = os.path.splitext(name)
        if ext == u".panel" and include(stem):
            result.append((stem, ribbon_catalog.item_title(os.path.join(tab, name))))
    return result


WINDOW_KEY = 'LowLife.CommandPane.v1'


def active_window():
    """The provider is shared across engines, the preference across sessions."""
    try:
        from System import AppDomain
    except ImportError:
        return None
    pane = AppDomain.CurrentDomain.GetData(WINDOW_KEY)
    return pane if pane is not None and pane.active else None


def guard_window_reload():
    """Keep the live LowLife strips collapsed while pyRevit reactivates them."""
    if active_window() is None:
        return None
    from lowlife import ribbon_focus
    watched = []

    def hide(panel, args):
        if panel.IsVisible:
            panel.IsVisible = False

    def watch(panel):
        source = panel.Source
        if source is None or source.Title == THEME_PANEL_TITLE:
            return
        if (source.Id or u'').split(u'%')[-1] in ALWAYS_VISIBLE:
            return
        panel.IsVisibleChanged += hide
        watched.append(panel)
        hide(panel, None)

    def added(sender, args):
        for panel in args.NewItems or ():
            try:
                watch(panel)
            except Exception:
                pass  # An incomplete strip must not interrupt the pyRevit loader.

    def release():
        try:
            panels.CollectionChanged -= added
        except Exception:
            pass
        for panel in watched:
            try:
                panel.IsVisibleChanged -= hide
            except Exception:
                pass
        del watched[:]

    panels = None
    try:
        _, tab = ribbon_focus.lowlife_tab()
        if tab is None:
            return None
        panels = tab.Panels
        for panel in panels:
            watch(panel)
        panels.CollectionChanged += added
        return release
    except Exception:
        release()
        return None


def apply_theme(selected_theme):
    """Show only the buttons belonging to selected_theme; hide the rest.

    A button can be listed under more than one theme (e.g. every
    CircuitsSCS/SKUD/SPS/SPA button is listed both under its own
    discipline's theme and under the cross-discipline "Circuits" theme).
    Visibility is computed as a union across all entries a button appears
    in — set True if ANY of its entries matches selected_theme — rather
    than overwritten per entry, because plain dict iteration order isn't
    guaranteed and a naive "last entry processed wins" would make such a
    button's final state depend on that order.

    Every actual child of a touched panel is visited (not just the ones
    listed in THEMES) and defaults to hidden if it has no entry in
    `visibility`. A button accidentally left out of THEMES therefore just
    disappears from the ribbon instead of staying permanently visible,
    which would otherwise pin its whole panel visible under every theme
    (any(child.visible for child in panel) is True forever once one
    untracked child never gets its .visible turned off).

    Panels that end up with no visible button (e.g. SKUD.panel when the
    General theme is selected) are hidden too, so no empty panel frame
    is left on the ribbon.
    """
    from pyrevit.coreutils.ribbon import get_current_ui
    from lowlife import ribbon_language

    tab = next((tab for tab in get_current_ui().get_pyrevit_tabs() if tab.name == TAB_NAME), None)
    if tab is None:
        return
    if not getattr(tab, "visible", True):
        tab.visible = True
    panels = {panel.name: panel for panel in tab}

    visibility = {}
    for theme_name, button_refs in THEMES.items():
        for ref in button_refs:
            visibility[ref] = visibility.get(ref, False) or (theme_name == selected_theme)

    # Compute the final layout before touching the live ribbon. Temporarily
    # showing both themes can make Revit repeatedly collapse/expand panels.
    panel_changes = []
    button_changes = []
    for panel_name in sorted(set(name for name, _ in visibility)):
        panel = _find_panel(panels, panel_name)
        if panel is None:
            continue
        panel_visible = False
        for child in panel:
            current = getattr(child, "visible", None)
            if current is None:
                continue
            target = visibility.get((panel_name, child.name), False)
            if current != target:
                button_changes.append((child, target))
            panel_visible = panel_visible or target
        panel_changes.append((panel, panel_visible))

    mine = selected_theme == MINE
    controls = None
    for group, target in ((_favorite_panels(), mine),
                          (_always_visible_panels(), True),
                          (_other_panels(), not mine)):
        for folder, title in group:
            panel = _find_panel(panels, folder, title)
            if panel is not None:
                if folder == THEME_PANEL_FOLDER:
                    controls = panel
                panel_changes.append((panel, target))

    window = active_window()
    if window is not None:
        if controls is None:
            raise RuntimeError("LowLife: _Themes")
        panel_changes = [(panel, panel is controls) for panel in tab]
        button_changes = []
        window.select_theme(selected_theme)

    from lowlife import ribbon_snow
    ribbon_snow.pause()
    # Revit can hide stacked button text even while the panel stays visible.
    # Protect the controls before adding the incoming theme to the ribbon.
    if controls is not None:
        strip = ribbon_language.adwindows_panel(controls)
        style = getattr(strip, "ResizeStyle", None)
        if style is not None:
            flags = type(style)
            protected = style | flags.NeverHideText | flags.NeverCollapsePanel
            if protected != style:
                strip.ResizeStyle = protected

    # Hide outgoing panels first. Prepare incoming buttons while their panels
    # are still hidden. The AdWindows strip can remain visible independently.
    for showing in (False, True):
        if showing:
            for child, target in sorted(button_changes, key=lambda pair: pair[1]):
                child.visible = target
        for panel, target in panel_changes:
            if target != showing:
                continue
            if panel.visible != target:
                panel.visible = target
            strip = ribbon_language.adwindows_panel(panel)
            if strip is not None and strip.IsVisible != target:
                strip.IsVisible = target


# ------------------------------------------------------------
# ВЫБРАННАЯ ТЕМА МЕЖДУ ЗАПУСКАМИ
# ------------------------------------------------------------
#
# pyRevit при загрузке (запуск Revit, перезагрузка, обновление расширения)
# заново строит ленту: все кнопки видимы, а событие выбора темы в
# комбобоксе не приходит — фильтр включался только после ручной смены
# темы. Поэтому выбранная тема запоминается (save_selected — из
# обработчика комбобокса), а startup.py расширения (pyRevit выполняет его
# при каждой загрузке, но до построения ленты) ставит её обратно при
# первом простое Revit (restore_on_idle): в комбобоксе и на ленте.

THEME_PANEL_TITLE = u"LowLife"  # _Themes.panel — title из bundle.yaml

_STORE = None


def _store():
    global _STORE
    if _STORE is None:
        from lowlife import settings_core
        _STORE = settings_core.JsonStore("LowLifeTheme_settings.json", u"темы ленты",
                                         share=False)
    return _STORE


def save_selected(theme_name):
    """Запомнить выбранную тему (id участника комбобокса)."""
    if theme_name in THEMES:
        _store().update({"theme": theme_name})


def load_selected():
    """Запомненная тема или None."""
    name = _store().read().get("theme")
    return name if name in THEMES else None


def window_enabled():
    return _store().read().get("window") is True


def command_groups(entries, custom, theme=None, query=u""):
    """Keep original entries for PostCommand, even in a user's custom group."""
    from collections import OrderedDict
    from lowlife import ribbon_catalog, favorites_core
    groups = []
    if theme == MINE or (theme is None and not query.strip()):
        for slot, title, buttons in favorites_core.plan(custom, entries)[0]:
            matches = ribbon_catalog.search([entry for _, entry in buttons], query)
            if matches:
                groups.append((slot, title, matches))
    themed = set(panel for refs in THEMES.values() for panel, button in refs)
    selected = set(THEMES.get(theme, ()))
    by_panel = OrderedDict()
    for entry in ribbon_catalog.search(entries, query):
        panel = entry["panel"]
        if theme is not None and panel != THEME_PANEL_FOLDER:
            if theme == MINE or (panel in themed and (panel, entry["path"][0]) not in selected):
                continue
        by_panel.setdefault(panel, []).append(entry)
    for panel, buttons in by_panel.items():
        groups.append((panel, ribbon_catalog.localized(buttons[0], "panel_title"), buttons))
    return groups


_RESTORE_KEY = "LowLife.CommandPane.restore.v1"
_LOCAL_RESTORE = {}


def _restore_storage():
    """Share only the pending restore across pyRevit startup and button engines."""
    try:
        from System import AppDomain
    except ImportError:
        return _LOCAL_RESTORE.get, _LOCAL_RESTORE.__setitem__
    domain = AppDomain.CurrentDomain
    return domain.GetData, domain.SetData


def save_window(enabled):
    saved = _store().update({"window": bool(enabled)})
    if saved and not enabled:
        get_data, _ = _restore_storage()
        cancel = get_data(_RESTORE_KEY)
        if cancel is not None:
            cancel(True)  # Keep the first idle for ribbon restoration.
    return saved


def _theme_combobox(uiapp):
    """Revit-комбобокс «Тема» на панели LowLife или None."""
    from Autodesk.Revit.UI import ComboBox
    for panel in uiapp.GetRibbonPanels(TAB_NAME):
        if (panel.Name not in (THEME_PANEL_FOLDER, THEME_PANEL_TITLE)
                and panel.Title != THEME_PANEL_TITLE):
            continue
        for item in panel.GetItems():
            if isinstance(item, ComboBox):
                return item
    return None


def style_theme_dropdown(sender):
    """Style only the open LowLife theme list, leaving the closed caption alone."""
    from System.Windows.Controls import ComboBox
    from lowlife import ribbon_focus, ui_theme

    suffix = u"%{}%{}%{}".format(TAB_NAME, THEME_PANEL_FOLDER, sender.Name)
    for box in ribbon_focus.visible_elements():
        if not isinstance(box, ComboBox):
            continue
        if (getattr(box.DataContext, "Id", None) or u"").endswith(suffix):
            _style_theme_items(box, ui_theme.current_theme())
            return


def _style_theme_items(box, theme):
    """Keep Revit's own colours on selected and highlighted rows."""
    import clr
    from System.Windows import MultiTrigger, Condition, Setter, Style
    from System.Windows.Controls import ComboBoxItem, Control
    from System.Windows.Media import Brushes

    # DropDownOpened runs after Revit has generated the containers. Derive
    # from their actual styles so we never replace Autodesk's style selector.
    key = "LowLife.ThemeSelector.Dark"
    styles = {}
    for index in range(box.Items.Count):
        item = box.ItemContainerGenerator.ContainerFromIndex(index)
        if not isinstance(item, ComboBoxItem):
            continue
        base = item.Style
        if base is not None and base.Resources.Contains(key):
            if theme != "dark":
                item.Style = base.BasedOn
            continue
        if theme != "dark":
            continue
        if base not in styles:
            style = Style(clr.GetClrType(ComboBoxItem), base)
            style.Resources[key] = True
            normal = MultiTrigger()
            normal.Conditions.Add(Condition(ComboBoxItem.IsSelectedProperty, False))
            normal.Conditions.Add(Condition(ComboBoxItem.IsHighlightedProperty, False))
            normal.Setters.Add(Setter(Control.ForegroundProperty, Brushes.White))
            style.Triggers.Add(normal)
            styles[base] = style
        item.Style = styles[base]


def _combobox_theme(cmb):
    """Тема, которую показывает комбобокс сейчас, или None."""
    try:
        cur = cmb.Current
        if cur is not None and cur.Name in THEMES:
            return cur.Name
    except Exception:
        pass
    return None


def restore_theme(uiapp, theme_name=None):
    """
    Включить тему theme_name (по умолчанию — запомненную, иначе ту, что
    показывает комбобокс): выбрать её в комбобоксе и применить к ленте.
    Возвращает применённую тему или None.
    """
    cmb = None
    try:
        cmb = _theme_combobox(uiapp)
    except Exception:
        cmb = None
    name = theme_name or (_combobox_theme(cmb) if cmb is not None else None)
    if not name:
        return None
    if cmb is not None and _combobox_theme(cmb) != name:
        try:
            for member in cmb.GetItems():
                if member.Name == name:
                    cmb.Current = member  # обработчик комбобокса тоже применит тему
                    break
        except Exception:
            pass
    apply_theme(name)
    return name


def restore_on_idle(app):
    """
    Из startup.py: при первом простое Revit (лента к этому времени
    достроена) включить запомненную тему. Тема читается сразу — до того,
    как комбобокс при построении ленты успеет что-то сохранить. app —
    UIApplication или UIControlledApplication (у обоих есть Idling).
    На стартовом экране окно может быть только зарегистрировано. До его
    создания оставляем доступной ленту с выбранной темой. Успешный
    переход на ленту отменяет ожидание, а Reload заменяет подписку.
    """
    get_data, set_data = _restore_storage()
    previous = get_data(_RESTORE_KEY)
    if previous is not None:
        previous()

    saved = load_selected()
    state = {"uiapp": app, "cancelled": False, "busy": False,
             "waiting": False, "retries": 2, "release": guard_window_reload()}

    def cancel(waiting_only=False):
        if state["cancelled"] or (waiting_only and not state["waiting"]):
            return
        _cancel_pending(state)
        if get_data(_RESTORE_KEY) is cancel:
            set_data(_RESTORE_KEY, None)
        release = state.pop("release", None)
        if release:
            release()

    def on_idle(sender, args):
        if state["cancelled"] or state["busy"]:
            return
        state["busy"] = True
        keep_waiting = False
        try:
            release = state.pop("release", None)
            if release:
                release()
            if state["waiting"]:
                # save_window(False) cancels across engines without polling JSON.
                if active_window() is not None:
                    return
                from lowlife import command_pane
                if command_pane.waiting_for_host(sender):
                    keep_waiting = True
                    return
                # Recheck persisted preferences even if another process wrote them.
                if not window_enabled():
                    return
                enabled, theme = True, load_selected()
            else:
                enabled, theme = window_enabled(), saved
                if not enabled and active_window() is None:
                    restore_theme(sender, theme)
                    return
                from lowlife import command_pane
                if enabled and command_pane.waiting_for_host(sender):
                    state["waiting"] = True
                    # The provider survives Reload even if its native host is gone.
                    window = active_window()
                    if window is not None:
                        window.active = False
                    restore_theme(sender, theme)
                    keep_waiting = True
                    return
            if not state["cancelled"]:
                restored = command_pane.switch(sender, enabled, remember=False, theme=theme)
                if enabled and restored is False and state["retries"]:
                    # The native host can exist one idle before Show takes effect.
                    state["retries"] -= 1
                    state["waiting"] = keep_waiting = True
        except Exception:
            pass
        finally:
            if not keep_waiting:
                cancel()
            state["busy"] = False

    state["idle"] = on_idle
    try:
        set_data(_RESTORE_KEY, cancel)
        subscribe_restore(app, on_idle, state, cancel)
    except Exception:
        cancel()
        raise

