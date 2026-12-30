# -*- coding: utf-8 -*-
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from lowlife import view_export_settings as settings
from lowlife.view_export import _export_view, _file_stem, run
from lowlife.view_export_check import CheckedFile
from lowlife._vendor.PyPDF2 import PdfFileWriter
from lowlife._vendor.PyPDF2.generic import ArrayObject, DecodedStreamObject, NameObject


# Only the version signature is synthetic; it is NOT a native DWG fixture.
_DWG = b"AC1027" + b"\x00" * 64


def _write_pdf(path, pages=1, content=True):
    writer = PdfFileWriter()
    for _ in range(pages):
        page = writer.addBlankPage(100, 100)
        if content:
            stream = DecodedStreamObject()
            stream.setData(b"0 0 m 10 10 l S\n" if content is True else content)
            page[NameObject("/Contents")] = writer._addObject(stream)
    with path.open("wb") as stream:
        writer.write(stream)


def _fake_checked_export(doc, view, folder, stem, fmt, options, inspector=None, overwrite=False):
    """Orchestration tests mock export but still make an owned final artifact."""
    path = Path(folder) / (stem + "." + fmt.lower())
    path.write_bytes(b"mock")
    stat = path.stat()
    return CheckedFile(path.name, (stat.st_size, stat.st_mtime), "mock check")


class _ElementIds(list):
    @classmethod
    def __class_getitem__(cls, element_type):
        return cls

    Add = list.append


@pytest.fixture
def revit_api(monkeypatch):
    monkeypatch.setattr("lowlife.dwg_export_check.find_core_console", lambda: None)
    monkeypatch.setitem(sys.modules, "pyrevit", SimpleNamespace(DB=SimpleNamespace(ElementId=int)))
    monkeypatch.setitem(sys.modules, "System.Collections.Generic", SimpleNamespace(List=_ElementIds))


@pytest.fixture
def export_ui(monkeypatch, revit_api, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))

    class View(SimpleNamespace):
        IsTemplate = False
        CanBePrinted = True
        kit = "К1"

    class Sheet(View):
        pass

    items = [View(Name="План 10"), Sheet(SheetNumber="10", Name="План"),
             View(Name="План 2"), Sheet(SheetNumber="2", Name="Схема"),
             View(IsTemplate=True), View(CanBePrinted=False), Sheet(CanBePrinted=False)]
    api = sys.modules["pyrevit"]
    api.script = Mock()
    api.DB.View, api.DB.ViewSheet = View, Sheet
    api.DB.DWGExportOptions = Mock()
    monkeypatch.setattr(settings, "dwg_options", lambda db: db.DWGExportOptions())
    doc = SimpleNamespace(Title="Модель", PathName="", ActiveView=items[0])
    monkeypatch.setattr(settings._STORE, "path", lambda: str(tmp_path / "settings.json"))
    folder = tmp_path / "Выгрузка"
    clock = Mock()
    clock.now.return_value = datetime(2026, 1, 5, 9, 7, 3)
    monkeypatch.setattr("lowlife.view_export.datetime", clock)
    config = dict(folder=str(folder), formats=["DWG"], setups={}, open_folder=True,
                  sheet_kit_param="Комплект")
    assert settings._STORE.write(config)
    collector = api.DB.FilteredElementCollector = Mock()
    collector.return_value.OfClass.return_value = items
    switch, picker, forms, open_path = Mock(), Mock(), Mock(), Mock()
    forms.TemplateListItem.side_effect = lambda option, **kw: SimpleNamespace(
        name=option.name, item=option, state=False)
    picker.show.return_value = None
    monkeypatch.setattr("lowlife.i18n.current", lambda: "ru")
    monkeypatch.setattr("lowlife.view_export.open_path", open_path)
    monkeypatch.setitem(sys.modules, "lowlife.params", SimpleNamespace(
        get_string_param=lambda el, name: el.kit if name == "Комплект" else None))
    monkeypatch.setitem(sys.modules, "System.IO", SimpleNamespace(
        Path=SimpleNamespace(GetInvalidFileNameChars=lambda: '/\\:*?"<>|')))
    monkeypatch.setitem(sys.modules, "lowlife.dialogs", SimpleNamespace(Forms=lambda: forms))
    monkeypatch.setitem(sys.modules, "lowlife.select_list", SimpleNamespace(
        CommandSwitchWindow=switch, SelectFromList=picker))
    return SimpleNamespace(switch=switch, picker=picker, forms=forms, open_path=open_path,
                           collector=collector, db=api.DB, doc=doc, config=config,
                           batch=folder / "260105" / "К1", clock=clock,
                           output=api.script.get_output.return_value)


@pytest.mark.parametrize("mode, expected", [
    ("Виды", ["План 2", "План 10"]),
    ("Листы", ["2 - Схема", "10 - План"]),
    (None, None),
])
def test_export_mode_precedes_and_filters_picker(export_ui, mode, expected):
    export_ui.switch.show.return_value = mode
    picker = export_ui.picker

    run(export_ui.doc)

    assert export_ui.switch.show.call_args.args[0] == ["Виды", "Листы", "Экспорт текущего"]
    assert export_ui.switch.show.call_args.kwargs["show_filter"] is False
    export_ui.open_path.assert_not_called()
    if mode is None:
        export_ui.collector.assert_not_called()
        picker.show.assert_not_called()
    else:
        picker.show.assert_called_once()
        items = picker.show.call_args.args[0]
        if mode == "Листы":
            assert list(items) == ["Все листы", "К1"]
            assert picker.show.call_args.kwargs["group_selector_title"] == "Комплект"
            items = items["Все листы"]
        else:
            assert "group_selector_title" not in picker.show.call_args.kwargs
        assert [item.name for item in items] == expected
        assert picker.show.call_args.kwargs["multiselect"]
        assert "show_filter" not in picker.show.call_args.kwargs


@pytest.mark.parametrize("outcomes, should_open", [
    ([None, None], True),
    ([None, IOError("DWG")], True),
    ([IOError("DWG"), IOError("DWG")], False),
])
def test_open_folder_once_after_successful_exports(monkeypatch, export_ui, outcomes, should_open):
    export_ui.switch.show.return_value = "Листы"
    export_ui.picker.show.side_effect = lambda groups, **kwargs: [
        row.item for row in groups["Все листы"]]
    remaining = iter(outcomes)

    def simulate(*args, **kwargs):
        error = next(remaining)
        if error is not None:
            raise error
        return _fake_checked_export(*args, **kwargs)

    export = Mock(side_effect=simulate)
    monkeypatch.setattr("lowlife.view_export._export_view", export)

    run(export_ui.doc)

    assert export.call_count == 2
    export_ui.picker.show.assert_called_once()
    export_ui.forms.pick_folder.assert_not_called()
    export_ui.forms.alert.assert_not_called()
    rows = export_ui.output.print_table.call_args.kwargs["table_data"]
    assert sum(row[3] == "Ошибка" for row in rows) == sum(x is not None for x in outcomes)
    assert all(call.args[2] == str(export_ui.batch / "DWG") for call in export.call_args_list)
    if should_open:
        export_ui.open_path.assert_called_once_with(str(export_ui.batch))
    else:
        export_ui.open_path.assert_not_called()


@pytest.mark.parametrize("mode", ["Виды", "Листы"])
@pytest.mark.parametrize("caption,expected", [
    ("PDF", ["PDF"]), ("DWG", ["DWG"]), ("Оба", ["DWG", "PDF"]),
])
def test_format_in_list_overrides_default_only_for_this_run(
        monkeypatch, export_ui, mode, caption, expected):
    ui = export_ui
    ui.db.PDFExportOptions = Mock()
    ui.switch.show.return_value = mode
    monkeypatch.setitem(sys.modules, "System.Windows", Mock())
    controls = Mock()
    controls.RadioButton.side_effect = SimpleNamespace
    monkeypatch.setitem(sys.modules, "System.Windows.Controls", controls)

    def pick(items, **kwargs):
        assert kwargs["footer_control"] is controls.WrapPanel.return_value
        buttons = [call.args[0] for call in kwargs["footer_control"].Children.Add.call_args_list[1:]]
        assert [b.Content for b in buttons] == ["PDF", "DWG", "Оба"]
        assert [b.Content for b in buttons if b.IsChecked] == ["DWG"]
        for button in buttons:
            button.IsChecked = button.Content == caption
        return [items["К1"][0].item] if mode == "Листы" else items[:1]

    ui.picker.show.side_effect = pick
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    ui.picker.show.assert_called_once()
    assert [call.args[4] for call in export.call_args_list] == expected
    stem = "2_Схема" if mode == "Листы" else "План 2"
    assert all(call.args[3] == stem for call in export.call_args_list)
    assert sorted(p.name for p in ui.batch.iterdir()) == sorted(expected)
    assert settings.load(ui.db) == ui.config
    ui.forms.alert.assert_not_called()


def test_first_list_export_passes_format_to_setup_only_once(monkeypatch, export_ui):
    ui = export_ui
    assert settings._STORE.write({})
    monkeypatch.setattr(settings, "kit_parameter", lambda config: "Комплект")
    ui.switch.show.return_value = "Листы"
    ui.picker.show.side_effect = lambda groups, **kwargs: [groups["К1"][0].item]
    editor = Mock()
    editor.return_value.ShowDialog.return_value = False
    monkeypatch.setattr(settings, "_settings_window", editor)
    run(ui.doc)
    assert ui.picker.show.call_args.kwargs["footer_control"] is None
    assert editor.call_args.kwargs["selected_formats"] == ["DWG"]
    assert not ui.batch.exists()


def test_sheet_filter_hidden_without_configured_parameter(export_ui):
    ui = export_ui
    assert settings._STORE.write(dict(ui.config, sheet_kit_param=""))
    ui.switch.show.return_value = "Листы"
    run(ui.doc)
    assert "group_selector_title" not in ui.picker.show.call_args.kwargs
    assert isinstance(ui.picker.show.call_args.args[0], list)


def test_sheet_filter_checks_only_the_chosen_kit_and_shares_selection(monkeypatch, export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Листы"
    sheet = ui.db.ViewSheet
    ui.collector.return_value.OfClass.return_value = [
        sheet(SheetNumber="10", Name="Схема", kit="К2"),
        sheet(SheetNumber="2", Name="План", kit=" К2 "),
        sheet(SheetNumber="3", Name="Разрез", kit="К10"),
        sheet(SheetNumber="4", Name="Обложка", kit=None),
        sheet(SheetNumber="5", Name="Скрытый", kit="К3", CanBePrinted=False)]

    def pick(groups, **kwargs):
        assert kwargs["sort_groups"] == "unsorted"
        assert list(groups) == ["Все листы", "К2", "К10", "Без комплекта"]
        assert [r.name for r in groups["Без комплекта"]] == ["4 - Обложка"]
        for row in groups["К2"]:
            row.state = True
        return [row.item for row in groups["Все листы"] if row.state]

    ui.picker.show.side_effect = pick
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    assert [call.args[3] for call in export.call_args_list] == ["2_План", "10_Схема"]
    assert [p.name for p in ui.batch.parent.iterdir()] == ["К2"]


def test_shift_only_opens_settings(monkeypatch, export_ui):
    edit = Mock()
    monkeypatch.setattr(settings, "configure", edit)
    run(export_ui.doc, config_mode=True)
    edit.assert_called_once()
    export_ui.switch.show.assert_not_called()
    export_ui.picker.show.assert_not_called()
    assert not export_ui.batch.exists()


def test_cancel_first_run_does_not_save_settings(monkeypatch, export_ui):
    ui = export_ui
    assert settings._STORE.write({})
    ui.switch.show.return_value = "Экспорт текущего"
    edit = Mock(return_value=None)
    monkeypatch.setattr(settings, "configure", edit)
    run(ui.doc)
    assert edit.call_args.kwargs["first_run"]
    assert not settings._STORE.read()
    ui.picker.show.assert_not_called()
    assert not ui.batch.exists()


@pytest.mark.parametrize("second_run, folder_name", [
    (datetime(2026, 1, 5, 9, 7, 59), "260105"),
    (datetime(2026, 1, 5, 18, 8, 0), "260105"),
    (datetime(2026, 1, 6, 0, 0, 0), "260106"),
])
def test_first_run_saves_once_for_all_models_and_groups_by_day(
        monkeypatch, export_ui, second_run, folder_name):
    ui = export_ui
    assert settings._STORE.write({})
    ui.switch.show.return_value = "Экспорт текущего"
    win = Mock()
    win.ShowDialog.side_effect = lambda: settings._STORE.write(ui.config)
    editor = Mock(return_value=win)
    monkeypatch.setattr(settings, "_settings_window", editor)
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    ui.clock.now.return_value = second_run
    run(SimpleNamespace(Title="Другая модель", PathName="second.rvt", ActiveView=ui.doc.ActiveView))
    editor.assert_called_once()
    assert editor.call_args.args[-2:] == (True, {})
    assert export.call_count == 2
    batches = [ui.batch, ui.batch.parent.parent / folder_name / "К1"]
    assert [call.args[2] for call in export.call_args_list] == [str(p / "DWG") for p in batches]
    assert [call.args[0] for call in ui.open_path.call_args_list] == [str(p) for p in batches]
    for batch in batches:
        assert (batch / "DWG").is_dir()
        assert not (batch / "PDF").exists()
    ui.forms.alert.assert_not_called()
    assert settings._STORE.read() == ui.config


@pytest.mark.parametrize("mode", ["Листы", "Виды"])
def test_split_by_kit_and_keep_names_independent(monkeypatch, export_ui, mode):
    ui = export_ui
    ui.switch.show.return_value = mode
    cls = ui.db.ViewSheet if mode == "Листы" else ui.db.View
    ui.collector.return_value.OfClass.return_value = [
        cls(SheetNumber="1", Name="План", kit=kit)
        for kit in [" К1 ", "К2/А", "", None, "К1"]]
    ui.picker.show.side_effect = lambda items, **kwargs: (
        [row.item for row in items["Все листы"]] if mode == "Листы" else items)
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    day = ui.batch.parent
    stem = "1_План" if mode == "Листы" else "План"
    assert [(Path(c.args[2]).relative_to(day).parts, c.args[3]) for c in export.call_args_list] == [
        (("К1", "DWG"), stem), (("К2_А", "DWG"), stem),
        (("Без комплекта", "DWG"), stem), (("Без комплекта", "DWG"), stem + " (2)"),
        (("К1", "DWG"), stem + " (2)")]
    ui.open_path.assert_called_once_with(str(day))


def test_legacy_single_model_settings_apply_to_another_model(monkeypatch, export_ui):
    ui = export_ui
    assert settings._STORE.write({"old.rvt": ui.config})
    ui.switch.show.return_value = "Экспорт текущего"
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    export.assert_called_once()
    ui.open_path.assert_called_once_with(str(ui.batch))


def test_legacy_export_uses_documentation_kit_until_explicitly_configured(monkeypatch, export_ui):
    ui = export_ui
    old = dict(ui.config)
    old.pop("sheet_kit_param")
    assert settings._STORE.write({"old.rvt": old})
    store = Mock()
    store.read.return_value = {"sheet_kit_param": "Комплект"}
    monkeypatch.setitem(sys.modules, "lowlife.documentation_check_settings",
                        SimpleNamespace(SETTINGS=SimpleNamespace(store=store)))
    assert settings.kit_parameter(settings.load(ui.db)) == "Комплект"
    assert settings.kit_parameter(dict(old, sheet_kit_param="Раздел")) == "Раздел"
    assert settings.kit_parameter(dict(old, sheet_kit_param="")) == ""


def test_legacy_configs_ignore_dwg_conflicts_and_match_pdf_across_models(export_ui):
    ui = export_ui
    ui.db.PDFExportOptions = Mock()
    ui.db.ExportPDFSettings = object
    old = {"one.rvt": dict(ui.config, setups={"DWG": "Слои", "PDF": "Печать"}),
           "two.rvt": dict(ui.config, setups={"DWG": "", "PDF": "Print"})}
    assert settings._STORE.write(old)
    shared = settings.load(ui.db)
    assert set(shared["setups"]) == {"PDF"}
    assert settings._STORE.read() == old
    assert settings._STORE.write(shared)
    names = settings.load(ui.db)["setups"]["PDF"]
    for label in ["Печать", "Print"]:
        ui.collector.return_value.OfClass.return_value = [
            SimpleNamespace(Name=label, GetOptions=lambda: label)]
        assert settings.export_options(ui.doc, ui.db, "PDF", names) == label
    for ambiguous in [["Other"], ["Печать", "Print"]]:
        ui.collector.return_value.OfClass.return_value = [SimpleNamespace(Name=n) for n in ambiguous]
        with pytest.raises(ValueError):
            settings.export_options(ui.doc, ui.db, "PDF", names)


@pytest.mark.parametrize("first_run", [True, False])
def test_settings_window_only_offers_pdf_setup(monkeypatch, export_ui, first_run):
    ui = export_ui
    ui.db.PDFExportOptions = Mock()
    ui.db.ExportPDFSettings = object
    ui.collector.return_value.OfClass.return_value = [SimpleNamespace(Name="Печать")]
    ui.config["setups"] = {"DWG": "Удалена", "PDF": "Печать"}
    controls = MagicMock()
    monkeypatch.setitem(sys.modules, "System.Windows", MagicMock())
    monkeypatch.setitem(sys.modules, "System.Windows.Controls", controls)
    monkeypatch.setattr("lowlife.param_autocomplete", Mock(), raising=False)
    theme = Mock()
    monkeypatch.setattr("lowlife.ui_theme", theme, raising=False)
    settings._settings_window(ui.doc, ui.db, ui.forms, "Export", first_run, ui.config,
                              selected_formats=["DWG"] if first_run else None)
    controls.ComboBox.assert_called_once_with()
    assert controls.ComboBox.return_value.SelectedIndex == 1
    assert "Good_Export to DWG" in theme.settings_window.call_args.args[-1]


def test_builtin_dwg_profile_reconstructs_all_tables_without_model(monkeypatch, tmp_path):
    class Record:
        def __init__(self, *values):
            self.values = values

        def Dispose(self):
            pass

    db = Mock()
    assembly = SimpleNamespace(Location=str(tmp_path / "RevitAPI.dll"))
    monkeypatch.setitem(sys.modules, "clr", SimpleNamespace(
        GetClrType=lambda cls: SimpleNamespace(Assembly=assembly)))
    for kind in ("Layer", "Font", "Linetype", "Pattern"):
        setattr(db, "Export" + kind + "Key", Record)
        setattr(db, "Export" + kind + "Info", Record)

    opts = settings.export_options(None, db, "DWG", "Missing")
    db.DWGExportOptions.GetPredefinedOptions.assert_not_called()
    assert opts.MergedViews is True
    assert opts.FileVersion is db.ACADVersion.R2013
    assert opts.TargetUnit is db.ExportUnit.Millimeter
    assert opts.Colors is db.ExportColorMode.TrueColorPerView
    assert opts.TextTreatment is db.TextTreatment.Approximate
    assert opts.LineScaling is db.LineScaling.PaperSpace
    assert opts.LayerMapping == "AIA"
    assert opts.MarkNonplotLayers is True and opts.NonplotSuffix == "NPLT"
    assert Path(opts.LinetypesFileName) == tmp_path / "ACADInterop" / "acdbiso.lin"
    assert Path(opts.HatchPatternsFileName) == tmp_path / "ACADInterop" / "acdbiso.pat"
    for kind, count in [("Layer", 1748), ("Font", 437), ("Linetype", 204), ("Pattern", 120)]:
        table = getattr(opts, "GetExport" + kind + "Table").return_value
        assert table.Add.call_count == count
        getattr(opts, "SetExport" + kind + "Table").assert_called_once_with(table)
        table.Dispose.assert_called_once_with()
    layers = {key.values: info for key, info in
              (call.args for call in opts.GetExportLayerTable.return_value.Add.call_args_list)}
    wall = layers["Walls", "", db.SpecialType.FoundationWall]
    assert (wall.LayerName, wall.ColorNumber, wall.CutLayerName, wall.CutColorNumber) == (
        "S-FNDN", 32, "S-FNDN", 32)
    assert layers["Стены", "", db.SpecialType.Default].LayerName == "Стены"


def test_missing_dwg_resource_never_falls_back_to_revit_defaults(monkeypatch, tmp_path):
    monkeypatch.setattr("lowlife.good_export_dwg._TABLES", str(tmp_path / "missing.json"))
    monkeypatch.setitem(sys.modules, "clr", SimpleNamespace(GetClrType=lambda cls: SimpleNamespace(
        Assembly=SimpleNamespace(Location="RevitAPI.dll"))))
    db = Mock()
    with pytest.raises(ValueError, match="Good_Export to DWG"):
        settings.export_options(None, db, "DWG", None)
    db.DWGExportOptions.assert_not_called()


def test_conflicting_legacy_folders_require_one_shared_choice(export_ui):
    ui = export_ui
    old = {"one.rvt": ui.config, "two.rvt": dict(ui.config, folder=str(ui.batch))}
    assert settings._STORE.write(old)
    assert settings.load(ui.db) is None
    assert settings._STORE.read() == old


@pytest.mark.parametrize("view", [None, SimpleNamespace(IsTemplate=True),
                                  SimpleNamespace(IsTemplate=False, CanBePrinted=False)])
def test_no_export_for_unprintable_current(export_ui, view):
    ui = export_ui
    ui.doc.ActiveView = view
    ui.switch.show.return_value = "Экспорт текущего"
    run(ui.doc)
    ui.forms.alert.assert_called_once()
    ui.picker.show.assert_not_called()
    assert not ui.batch.exists()


@pytest.mark.parametrize("sheet,stem", [(True, "01_План - этаж 1"), (False, "План - этаж 1")])
def test_current_uses_matching_names_and_replaces_only_sheets(export_ui, sheet, stem):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    cls = ui.db.ViewSheet if sheet else ui.db.View
    ui.doc.ActiveView = cls(Id=20, SheetNumber="01", Name="План - этаж 1")
    ui.db.BaseExportOptions = Mock()
    ui.db.BaseExportOptions.GetPredefinedSetupNames.return_value = ["Слои"]
    dwg = ui.db.DWGExportOptions.return_value
    ui.db.PDFExportOptions = Mock()
    ui.db.ExportPDFSettings = object
    pdf = Mock()
    ui.collector.return_value.OfClass.return_value = [
        SimpleNamespace(Name="Печать", GetOptions=lambda: pdf)]
    ui.config.update(formats=["DWG", "PDF"], setups={"DWG": "Слои", "PDF": "Печать"},
                     open_folder=False)
    assert settings._STORE.write(ui.config)
    old = ui.batch / "PDF" / (stem + ".pdf")
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")

    def export(folder, *args):
        if len(args) == 3:
            name, ids, opts = args
            assert opts is dwg
            filename = name + ".dwg"
        else:
            ids, opts = args
            assert opts is pdf and opts.Combine is True
            filename = opts.FileName + ".pdf"
        assert ids == [20]
        path = Path(folder) / filename
        if filename.endswith(".dwg"):
            path.write_bytes(_DWG)
        else:
            _write_pdf(path)
        return True

    ui.doc.Export = export
    run(ui.doc)
    if sheet:
        assert not list(ui.batch.rglob("* (2).*"))
    else:
        assert old.read_bytes() == b"old"
        stem += " (2)"
    assert (ui.batch / "DWG" / (stem + ".dwg")).read_bytes() == _DWG
    assert (ui.batch / "PDF" / (stem + ".pdf")).read_bytes().startswith(b"%PDF-")
    rows = ui.output.print_table.call_args.kwargs["table_data"]
    assert [row[3] for row in rows] == ["Не полностью проверен", "Проверен", "Пара комплектна"]
    ui.clock.now.assert_called_once()
    ui.db.BaseExportOptions.GetPredefinedSetupNames.assert_not_called()
    ui.db.DWGExportOptions.GetPredefinedOptions.assert_not_called()
    pdf.SetExportInBackground.assert_called_once_with(False)
    pdf.Dispose.assert_called_once()
    dwg.Dispose.assert_called_once()
    ui.picker.show.assert_not_called()
    ui.forms.alert.assert_not_called()
    ui.open_path.assert_not_called()


def test_missing_pdf_setup_does_not_silently_change_export(export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    ui.db.PDFExportOptions = Mock()
    ui.db.ExportPDFSettings = object
    ui.collector.return_value.OfClass.return_value = []
    ui.config.update(formats=["PDF"], setups={"PDF": "Удалена"})
    assert settings._STORE.write(ui.config)
    run(ui.doc)
    assert "Удалена" in ui.forms.alert.call_args.args[0]
    ui.db.PDFExportOptions.assert_not_called()
    assert not ui.batch.exists()


def test_invalid_export_root_stops_before_writing_files(monkeypatch, export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    root = Path(ui.config["folder"])
    root.write_bytes(b"existing file")
    export = Mock(side_effect=_fake_checked_export)
    monkeypatch.setattr("lowlife.view_export._export_view", export)
    run(ui.doc)
    export.assert_not_called()
    ui.open_path.assert_not_called()
    ui.forms.alert.assert_called_once()
    ui.db.DWGExportOptions.return_value.Dispose.assert_called_once()
    assert root.read_bytes() == b"existing file"


def test_exports_pdf_using_view_name_and_selected_options(tmp_path, revit_api):
    options = SimpleNamespace(Combine=True, FileName=None)

    def export(folder, ids, received_options):
        assert ids == [42]
        assert received_options is options
        assert options.FileName == "План"
        _write_pdf(Path(folder) / (options.FileName + ".pdf"))
        return True

    _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=42),
                 str(tmp_path), "План", "PDF", options)
    assert [path.name for path in tmp_path.iterdir()] == ["План.pdf"]


@pytest.mark.parametrize("saved", [None, "Удалена", ["Слои", "Layers"], []])
def test_dwg_batch_ignores_old_setup_and_embeds_links(export_ui, saved):
    ui = export_ui
    ui.switch.show.return_value = "Листы"
    ui.collector.return_value.OfClass.return_value = [
        ui.db.ViewSheet(Id=i, SheetNumber=str(i), Name="План") for i in [1, 2]]
    ui.picker.show.side_effect = lambda rows, **kw: [r.item for r in rows["К1"]]
    root = ui.batch / "DWG"
    root.mkdir(parents=True)
    old = root / "linked.dwg"
    old.write_bytes(b"existing")
    if saved is not None:
        ui.config["setups"]["DWG"] = saved
        assert settings._STORE.write(ui.config)
    opts = ui.db.DWGExportOptions.return_value
    opts.MergedViews = False
    opts.LayerMapping = "custom"

    def export(folder, stem, ids, options):
        assert options is opts and options.MergedViews is True
        assert options.LayerMapping == "custom"
        assert ids == [int(stem.split("_")[0])]
        (Path(folder) / (stem + ".DWG")).write_bytes(_DWG)
        (Path(folder) / (stem + ".pcp")).write_bytes(b"plot settings")
        return True

    ui.doc.Export = export
    run(ui.doc)
    ui.forms.alert.assert_not_called()
    rows = ui.output.print_table.call_args.kwargs["table_data"]
    assert len(rows) == 2 and all(r[3] == "Не полностью проверен" for r in rows)
    ui.open_path.assert_called_once_with(str(ui.batch))
    assert old.read_bytes() == b"existing"
    assert {p.name for p in root.iterdir()} == {"linked.dwg", "1_План.DWG", "2_План.DWG"}
    assert settings._STORE.read() == ui.config
    assert settings.load(ui.db)["setups"] == {}
    ui.db.DWGExportOptions.assert_called_once_with()
    ui.db.DWGExportOptions.GetPredefinedOptions.assert_not_called()
    opts.Dispose.assert_called_once()


def test_repeat_sheet_export_keeps_old_copy_and_reports_locked_target(monkeypatch, export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Листы"
    ui.collector.return_value.OfClass.return_value = [
        ui.db.ViewSheet(Id=1, SheetNumber="01", Name="План")]
    ui.picker.show.side_effect = lambda rows, **kw: [r.item for r in rows["К1"]]
    root = ui.batch / "DWG"
    original = root / "01_План.dwg"
    copy = root / "01_План (2).dwg"

    def export(folder, stem, ids, opts):
        (Path(folder) / (stem + ".dwg")).write_bytes(_DWG + revision)
        return True

    ui.doc.Export = export
    revision = b"first"
    run(ui.doc)
    assert original.read_bytes() == _DWG + revision
    copy.write_bytes(b"archived")
    revision = b"second"
    run(ui.doc)
    assert original.read_bytes() == _DWG + revision
    ui.forms.alert.assert_not_called()

    monkeypatch.setattr("lowlife.view_export._replace_file", Mock(side_effect=OSError("locked")))
    revision = b"third"
    run(ui.doc)
    assert original.read_bytes() == _DWG + b"second"
    assert copy.read_bytes() == b"archived"
    assert set(root.iterdir()) == {original, copy}
    assert ui.output.print_table.call_args.kwargs["table_data"][0][3:] == ["Ошибка", "locked"]
    ui.forms.alert.assert_called_once()
    alert = ui.forms.alert.call_args
    assert "не перезаписаны" in alert.args[0]
    assert alert.kwargs["sub_msg"] == str(original.relative_to(ui.batch.parent))
    assert "заблокированы" in alert.kwargs["footer"]
    assert "повторите экспорт" in alert.kwargs["footer"]


@pytest.mark.parametrize("blocked", [["PDF"], ["DWG", "PDF"]])
def test_current_sheet_warns_once_only_for_blocked_formats(monkeypatch, export_ui, blocked):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    ui.doc.ActiveView = ui.db.ViewSheet(Id=1, SheetNumber="01", Name="План")
    ui.db.PDFExportOptions = Mock()
    ui.config.update(formats=["DWG", "PDF"], open_folder=False)
    assert settings._STORE.write(ui.config)
    paths = [ui.batch / fmt / ("01_План." + fmt.lower()) for fmt in ui.config["formats"]]
    locked = [path for path in paths if path.parent.name in blocked]
    for path in locked:
        path.parent.mkdir(parents=True)
        path.write_bytes(b"old")

    def export(folder, *args):
        if len(args) == 3:
            (Path(folder) / paths[0].name).write_bytes(_DWG)
        else:
            _write_pdf(Path(folder) / paths[1].name)
        return True

    ui.doc.Export = export
    monkeypatch.setattr("lowlife.view_export._replace_file",
                        Mock(side_effect=[IOError(32, "busy"), PermissionError(13, "access")]))
    run(ui.doc)
    ui.forms.alert.assert_called_once()
    assert ui.forms.alert.call_args.kwargs["sub_msg"].splitlines() == [
        str(path.relative_to(ui.batch.parent)) for path in locked]
    assert all(path.read_bytes() == b"old" for path in locked)
    if "DWG" not in blocked:
        assert paths[0].read_bytes() == _DWG
    ui.open_path.assert_not_called()


def test_failed_host_does_not_block_next_view_or_publish_its_reference(export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Виды"
    ui.collector.return_value.OfClass.return_value = [
        ui.db.View(Id=i, Name="Вид {}".format(i)) for i in [1, 2]]
    ui.picker.show.side_effect = lambda rows, **kw: rows

    def export(folder, stem, ids, options):
        if ids == [1]:
            (Path(folder) / "link.dwg").write_bytes(b"ref")
        else:
            (Path(folder) / (stem + ".dwg")).write_bytes(_DWG)
        return True

    ui.doc.Export = export
    run(ui.doc)
    root = ui.batch / "DWG"
    assert [p.name for p in root.iterdir()] == ["Вид 2.dwg"]
    assert (root / "Вид 2.dwg").read_bytes() == _DWG
    rows = ui.output.print_table.call_args.kwargs["table_data"]
    assert [row[:2] for row in rows if row[3] == "Ошибка"] == [["Вид 1", "DWG"]]
    ui.open_path.assert_called_once_with(str(ui.batch))


@pytest.mark.parametrize("problem", [
    "reference_only", "empty", "exception", "extra_dwg", "image", "folder", "rename"])
def test_failed_or_dependent_dwg_is_not_published(tmp_path, revit_api, monkeypatch, problem):
    def export(folder, stem, ids, options):
        work = Path(folder)
        if problem != "reference_only":
            data = b"" if problem == "empty" else _DWG
            (work / (stem + ".dwg")).write_bytes(data)
        if problem in ("reference_only", "extra_dwg"):
            (work / "linked.dwg").write_bytes(b"ref")
        if problem == "image":
            (work / "logo.png").write_bytes(b"image")
        if problem == "folder":
            (work / "images").mkdir()
        if problem == "exception":
            raise IOError("export")
        return True

    if problem == "rename":
        rename = Mock(side_effect=OSError("locked"))
        monkeypatch.setattr("lowlife.view_export.os.rename", rename)
    with pytest.raises(OSError):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(tmp_path), "Разрез", "DWG", SimpleNamespace())
    assert list(tmp_path.iterdir()) == []
    if problem == "rename":
        rename.assert_called_once()
        assert Path(rename.call_args.args[1]) == tmp_path / "Разрез.dwg"


def test_dwg_reference_collision_prevents_publication(tmp_path, revit_api):
    existing = tmp_path / "linked.dwg"
    existing.write_bytes(b"existing")
    options = SimpleNamespace(MergedViews=False)

    def export(folder, stem, ids, received_options):
        assert ids == [7]
        assert received_options is options
        (Path(folder) / (stem + ".dwg")).write_bytes(b"main")
        (Path(folder) / "linked.dwg").write_bytes(b"reference")
        return True

    with pytest.raises(OSError, match="linked.dwg"):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(tmp_path), "Разрез", "DWG", options)

    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"existing"


@pytest.mark.parametrize("fmt", ["DWG", "PDF"])
def test_single_file_collision_keeps_existing_main(tmp_path, revit_api, fmt):
    existing = tmp_path / ("План." + fmt.lower())
    existing.write_bytes(b"existing")

    def export(folder, *args):
        path = Path(folder) / existing.name
        if fmt == "DWG":
            path.write_bytes(_DWG)
        else:
            _write_pdf(path)
        return True

    with pytest.raises(OSError, match="Имя уже занято"):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(tmp_path), "План", fmt, SimpleNamespace())
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"existing"


def test_revit_failure_does_not_publish_partial_file(tmp_path, revit_api):
    def export(folder, stem, ids, received_options):
        (Path(folder) / (stem + ".dwg")).write_bytes(b"partial")
        return False

    with pytest.raises(OSError):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(tmp_path), "План", "DWG", SimpleNamespace())
    assert list(tmp_path.iterdir()) == []


def test_unusable_output_folder_never_calls_revit_export(tmp_path, revit_api):
    unavailable = tmp_path / "not-a-directory"
    unavailable.write_bytes(b"existing")

    def export(*args):
        pytest.fail("No export should start without a staging directory")

    with pytest.raises(OSError):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(unavailable), "План", "PDF", object())
    assert unavailable.read_bytes() == b"existing"


def test_view_name_is_safe_for_windows_file_output():
    assert _file_stem("План: этаж 1. ", {":"}) == "План_ этаж 1"
    assert _file_stem("NUL.1", set()) == "_NUL.1"


def _run_both(monkeypatch, ui, sheets, export):
    monkeypatch.setitem(sys.modules, "System.Windows", Mock())
    controls = Mock()
    controls.RadioButton.side_effect = SimpleNamespace
    monkeypatch.setitem(sys.modules, "System.Windows.Controls", controls)
    ui.switch.show.return_value = "Листы"
    ui.db.PDFExportOptions = Mock()
    ui.config.update(formats=["DWG", "PDF"], setups={}, open_folder=True)
    assert settings._STORE.write(ui.config)
    ui.collector.return_value.OfClass.return_value = sheets
    ui.picker.show.side_effect = lambda groups, **kw: [r.item for r in groups["Все листы"]]
    ui.doc.Export = export
    run(ui.doc)
    ui.forms.alert.assert_not_called()
    return ui.output.print_table.call_args.kwargs["table_data"]


def test_postcheck_full_run_with_core_and_cyrillic_names(monkeypatch, export_ui):
    """Full button flow: options -> files -> real PDF parser -> native adapter
    protocol substitute -> final file/pair reporting, without a Revit process.
    """
    from lowlife import dwg_export_check, email_ai_net
    ui = export_ui
    sheet = ui.db.ViewSheet
    sheets = [sheet(Id=1, SheetNumber="01", Name="План/1", kit="К1"),
              sheet(Id=2, SheetNumber="01", Name="План/1", kit="К2")]
    old = ui.batch / "DWG" / "01_План_1.DWG"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    calls = []

    def core(executable, args, stdin, name, timeout_seconds, working_directory):
        root = Path(working_directory)
        assert args == ["/i", str(root / "drawing.dwg"), "/s", str(root / "check.scr"), "/readonly"]
        assert executable == "accoreconsole.exe" and not stdin and timeout_seconds == 60
        assert (root / "drawing.dwg").read_bytes() == _DWG
        calls.append(root)
        (root / "report.txt").write_bytes(
            "LLDWG1-UTF8\nL\t0\nL\tS-FNDN\nL\tСтены\nE\t3\nEND\n".encode("utf-8"))
        return 0, "native substitute", ""

    monkeypatch.setattr(dwg_export_check, "find_core_console", lambda: "accoreconsole.exe")
    monkeypatch.setattr(email_ai_net, "run_process", core)

    def export(folder, *args):
        if len(args) == 3:
            stem, ids, opts = args
            assert opts.MergedViews
            (Path(folder) / (stem + ".DWG")).write_bytes(_DWG)
            (Path(folder) / (stem + ".pcp")).write_bytes(b"plot")
        else:
            ids, opts = args
            assert opts.Combine
            _write_pdf(Path(folder) / (opts.FileName + ".pdf"))
        return True

    rows = _run_both(monkeypatch, ui, sheets, export)
    assert old.read_bytes() == _DWG
    assert not list(ui.batch.rglob("* (2).*"))
    assert len(set(calls)) == 2 and not any(root.exists() for root in calls)
    assert [row[3] for row in rows] == ["Проверен", "Проверен", "Пара комплектна"] * 2
    stem = "01_План_1"
    for kit in ("К1", "К2"):
        root = ui.batch.parent / kit
        assert (root / "DWG" / (stem + ".DWG")).read_bytes() == _DWG
        assert (root / "PDF" / (stem + ".pdf")).read_bytes().startswith(b"%PDF-")
        assert not list(root.rglob("*.pcp"))
        assert not list(root.rglob(".ll-*"))
    ui.open_path.assert_called_once_with(str(ui.batch.parent))


@pytest.mark.parametrize("problem", ["wrong_pdf_name", "zero_pdf", "multiple_pages",
                                    "bad_pdf", "extra_pdf", "xref", "layer_warning",
                                    "no_console", "core_error"])
def test_postcheck_current_batch_pairs_and_errors(monkeypatch, export_ui, problem):
    from lowlife import dwg_export_check
    ui = export_ui
    sheets = [ui.db.ViewSheet(Id=1, SheetNumber="01", Name="План"),
              ui.db.ViewSheet(Id=2, SheetNumber="02", Name="План")]
    old = ui.batch / "PDF" / "01_План.pdf"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old PDF must not satisfy new pair")
    monkeypatch.setattr(dwg_export_check, "find_core_console",
                        lambda: None if problem == "no_console" else "accoreconsole.exe")

    def core(path, executable):
        if Path(path).name.startswith("01_"):
            if problem == "xref":
                return ["0", "S-FNDN"], ["BLOCK: linked"], 1
            if problem == "layer_warning":
                return ["0", "S-FNDN-NPLT", "Новый слой"], [], 1
            if problem == "core_error":
                raise IOError("Incomplete DWG report")
        return ["0", "S-FNDN"], [], 1

    monkeypatch.setattr(dwg_export_check, "inspect_dwg", core)

    def export(folder, *args):
        if len(args) == 3:
            stem, ids, _ = args
            (Path(folder) / (stem + ".dwg")).write_bytes(_DWG)
        else:
            ids, opts = args
            path = Path(folder) / (opts.FileName + ".pdf")
            if ids == [1]:
                if problem == "wrong_pdf_name":
                    _write_pdf(path.with_name("wrong.pdf"))
                    return True
                if problem == "zero_pdf":
                    path.write_bytes(b"")
                    return True
                if problem == "multiple_pages":
                    _write_pdf(path, pages=2)
                    return True
                if problem == "bad_pdf":
                    path.write_bytes(b"%PDF-1.4\ncorrupt")
                    return True
                if problem == "extra_pdf":
                    _write_pdf(path.with_name("extra.pdf"))
            _write_pdf(path)
        return True

    rows = _run_both(monkeypatch, ui, sheets, export)
    pdf_bad = problem in ("wrong_pdf_name", "zero_pdf", "multiple_pages", "bad_pdf", "extra_pdf")
    dwg_bad = problem in ("xref", "core_error")
    if pdf_bad:
        assert old.read_bytes() == b"old PDF must not satisfy new pair"
    else:
        assert old.read_bytes().startswith(b"%PDF-")
    assert (ui.batch / "DWG" / "01_План.dwg").exists() is not dwg_bad
    assert not list(ui.batch.rglob("* (2).*"))
    assert rows[2][3] == ("Неполная пара" if pdf_bad or dwg_bad else "Пара комплектна")
    assert rows[5][3] == "Пара комплектна"
    assert rows[1][3] == ("Ошибка" if pdf_bad else "Проверен")
    expected = ("Ошибка" if dwg_bad else "Предупреждение" if problem == "layer_warning"
                else "Не полностью проверен" if problem == "no_console" else "Проверен")
    assert rows[0][3] == expected
    if problem == "layer_warning":
        assert "Новый слой" in rows[0][4] and "S-FNDN-NPLT" not in rows[0][4]
    assert (ui.batch / "DWG" / "02_План.dwg").exists()
    assert (ui.batch / "PDF" / "02_План.pdf").exists()
    assert not list(ui.batch.rglob(".ll-*"))
    assert not list(ui.batch.rglob("wrong.pdf"))
    assert not list(ui.batch.rglob("extra.pdf"))


def test_pair_final_check_detects_file_missing_after_publication(monkeypatch, export_ui):
    ui = export_ui
    sheet = ui.db.ViewSheet(Id=1, SheetNumber="1", Name="План")

    def export(folder, *args):
        if len(args) == 3:
            stem, _, _ = args
            (Path(folder) / (stem + ".dwg")).write_bytes(_DWG)
        else:
            _, opts = args
            # Simulate another process removing the already published DWG.
            (ui.batch / "DWG" / "1_План.dwg").unlink()
            _write_pdf(Path(folder) / (opts.FileName + ".pdf"))
        return True

    rows = _run_both(monkeypatch, ui, [sheet], export)
    assert [row[3] for row in rows] == ["Ошибка", "Проверен", "Неполная пара"]
    assert "отсутствует" in rows[0][4]


def test_empty_page_is_warning_not_a_certified_visual_check(tmp_path, revit_api):
    def export(folder, ids, opts):
        _write_pdf(Path(folder) / (opts.FileName + ".pdf"), content=False)
        return True

    checked = _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=42),
                           str(tmp_path), "План", "PDF", SimpleNamespace())
    assert checked.warnings and not checked.unchecked
    assert checked.final_path(str(tmp_path)).endswith("План.pdf")


@pytest.mark.parametrize("data, empty", [
    (b" \n% comment without a newline", True),
    (b"0 0 m 10 10 l S\n% trailing comment", False),
    (b"   \r\n\t", True),
])
def test_pdf_content_handles_comments_at_end_of_stream(tmp_path, data, empty):
    from lowlife.view_export_check import check_staged
    _write_pdf(tmp_path / "test.pdf", content=data)
    assert bool(check_staged(str(tmp_path), "test", "PDF").warnings) is empty


@pytest.mark.parametrize("problem", [None, "encrypted", "broken_second_stream"])
def test_pdf_checks_all_streams_and_rejects_encryption(tmp_path, problem):
    from lowlife.view_export_check import check_staged
    writer = PdfFileWriter()
    page = writer.addBlankPage(200, 200)
    parts = ArrayObject()
    for data in (b"0 0 m 10 10 l S\n", b"% comment"):
        part = DecodedStreamObject()
        part.setData(data)
        parts.append(writer._addObject(part.flateEncode()))
    if problem == "broken_second_stream":
        parts[1] = NameObject("/NotAStream")
    page[NameObject("/Contents")] = parts
    if problem == "encrypted":
        writer.encrypt("test")
    with (tmp_path / "test.pdf").open("wb") as stream:
        writer.write(stream)
    if problem:
        with pytest.raises(IOError, match="PDF"):
            check_staged(str(tmp_path), "test", "PDF")
    else:
        assert not check_staged(str(tmp_path), "test", "PDF").warnings


@pytest.mark.parametrize("data", [b"invalid", b"AC1027", b"AC1032" + b"\x00" * 64])
def test_invalid_or_wrong_version_dwg_blocked_without_console(tmp_path, revit_api, data):
    def export(folder, stem, ids, opts):
        (Path(folder) / (stem + ".dwg")).write_bytes(data)
        return True

    with pytest.raises(OSError, match="AC1027"):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=42),
                     str(tmp_path), "План", "DWG", SimpleNamespace())
    assert not list(tmp_path.iterdir())


def test_task_dwgs_staged_as_complete_set(export_ui, tmp_path, monkeypatch):
    from lowlife import view_export
    seen=[]
    def write(doc,plan,folder,stem,fmt,opts,inspector):
        assert fmt=='DWG'
        seen.append(stem)
        (Path(folder)/(stem+'.dwg')).write_bytes(b'test')
        if len(seen)==2:
            raise IOError('cancel')
    monkeypatch.setattr(view_export,'_export_view',write)
    plans=[SimpleNamespace(Name='A/B'),SimpleNamespace(Name='A:B')]
    folder=tmp_path/'issue'
    with pytest.raises(IOError):
        view_export.export_task_dwgs(export_ui.doc,plans,str(folder))
    assert seen==['A_B','A_B (2)'] and not folder.exists()
    view_export.export_task_dwgs(export_ui.doc,plans,str(folder))
    assert sorted(p.name for p in folder.iterdir())==['A_B (2).dwg','A_B.dwg']
