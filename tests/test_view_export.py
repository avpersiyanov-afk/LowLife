# -*- coding: utf-8 -*-
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from lowlife import view_export_settings as settings
from lowlife.view_export import _export_view, _file_stem, run


class _ElementIds(list):
    @classmethod
    def __class_getitem__(cls, element_type):
        return cls

    Add = list.append


@pytest.fixture
def revit_api(monkeypatch):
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
    export = Mock(side_effect=outcomes)
    monkeypatch.setattr("lowlife.view_export._export_view", export)

    run(export_ui.doc)

    assert export.call_count == 2
    export_ui.picker.show.assert_called_once()
    export_ui.forms.pick_folder.assert_not_called()
    export_ui.forms.alert.assert_not_called()
    assert export_ui.output.print_table.called == any(outcomes)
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
    export = Mock()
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
    export = Mock()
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
    export = Mock()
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
    export = Mock()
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
    export = Mock()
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


def test_legacy_configs_match_saved_names_across_models(export_ui):
    ui = export_ui
    old = {"one.rvt": dict(ui.config, setups={"DWG": "Слои"}),
           "two.rvt": dict(ui.config, setups={"DWG": "Layers"})}
    assert settings._STORE.write(old)
    shared = settings.load(ui.db)
    assert settings._STORE.read() == old
    assert settings._STORE.write(shared)
    ui.db.BaseExportOptions = Mock()
    names = ui.db.BaseExportOptions.GetPredefinedSetupNames
    for label in ["Слои", "Layers"]:
        names.return_value = [label, "Other"]
        settings.export_options(ui.doc, ui.db, "DWG", settings.load(ui.db)["setups"]["DWG"])
        ui.db.DWGExportOptions.GetPredefinedOptions.assert_called_with(ui.doc, label)
    for ambiguous in [["Other"], ["Слои", "Layers"]]:
        names.return_value = ambiguous
        with pytest.raises(ValueError):
            settings.export_options(ui.doc, ui.db, "DWG", shared["setups"]["DWG"])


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
def test_current_uses_named_setups_and_matching_free_names_in_kit(export_ui, sheet, stem):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    cls = ui.db.ViewSheet if sheet else ui.db.View
    ui.doc.ActiveView = cls(Id=20, SheetNumber="01", Name="План - этаж 1")
    ui.db.BaseExportOptions = Mock()
    ui.db.BaseExportOptions.GetPredefinedSetupNames.return_value = ["Слои"]
    dwg = ui.db.DWGExportOptions.GetPredefinedOptions.return_value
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
        (Path(folder) / filename).write_bytes(b"new")
        return True

    ui.doc.Export = export
    run(ui.doc)
    assert old.read_bytes() == b"old"
    for fmt in ["DWG", "PDF"]:
        assert (ui.batch / fmt / (stem + " (2)." + fmt.lower())).read_bytes() == b"new"
    ui.clock.now.assert_called_once()
    ui.db.DWGExportOptions.GetPredefinedOptions.assert_called_once_with(ui.doc, "Слои")
    pdf.SetExportInBackground.assert_called_once_with(False)
    pdf.Dispose.assert_called_once()
    dwg.Dispose.assert_called_once()
    ui.picker.show.assert_not_called()
    ui.forms.alert.assert_not_called()
    ui.open_path.assert_not_called()


def test_missing_setup_does_not_silently_change_export(export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    ui.db.BaseExportOptions = Mock()
    ui.db.BaseExportOptions.GetPredefinedSetupNames.return_value = []
    ui.config["setups"]["DWG"] = "Удалена"
    assert settings._STORE.write(ui.config)
    run(ui.doc)
    assert "Удалена" in ui.forms.alert.call_args.args[0]
    ui.db.DWGExportOptions.assert_not_called()
    assert not ui.batch.exists()


def test_invalid_export_root_stops_before_writing_files(monkeypatch, export_ui):
    ui = export_ui
    ui.switch.show.return_value = "Экспорт текущего"
    root = Path(ui.config["folder"])
    root.write_bytes(b"existing file")
    export = Mock()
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
        (Path(folder) / (options.FileName + ".pdf")).write_bytes(b"PDF")
        return True

    _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=42),
                 str(tmp_path), "План", "PDF", options)
    assert [path.name for path in tmp_path.iterdir()] == ["План.pdf"]


@pytest.mark.parametrize("named", [False, True])
def test_dwg_batch_embeds_links_without_changing_saved_setup(export_ui, named):
    ui = export_ui
    ui.switch.show.return_value = "Листы"
    ui.collector.return_value.OfClass.return_value = [
        ui.db.ViewSheet(Id=i, SheetNumber=str(i), Name="План") for i in [1, 2]]
    ui.picker.show.side_effect = lambda rows, **kw: [r.item for r in rows["К1"]]
    root = ui.batch / "DWG"
    root.mkdir(parents=True)
    old = root / "linked.dwg"
    old.write_bytes(b"existing")
    if named:
        ui.db.BaseExportOptions = Mock()
        ui.db.BaseExportOptions.GetPredefinedSetupNames.return_value = ["Слои"]
        ui.config["setups"]["DWG"] = "Слои"
        assert settings._STORE.write(ui.config)
        opts = ui.db.DWGExportOptions.GetPredefinedOptions.return_value
    else:
        opts = ui.db.DWGExportOptions.return_value
    opts.MergedViews = False
    opts.LayerMapping = "custom"

    def export(folder, stem, ids, options):
        assert options is opts and options.MergedViews is True
        assert options.LayerMapping == "custom"
        assert ids == [int(stem.split("_")[0])]
        (Path(folder) / (stem + ".DWG")).write_bytes(b"merged")
        (Path(folder) / (stem + ".pcp")).write_bytes(b"plot settings")
        return True

    ui.doc.Export = export
    run(ui.doc)
    ui.forms.alert.assert_not_called()
    ui.output.print_table.assert_not_called()
    ui.open_path.assert_called_once_with(str(ui.batch))
    assert old.read_bytes() == b"existing"
    assert {p.name for p in root.iterdir()} == {"linked.dwg", "1_План.DWG", "2_План.DWG"}
    assert settings.load(ui.db) == ui.config
    opts.Dispose.assert_called_once()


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
            (Path(folder) / (stem + ".dwg")).write_bytes(b"main")
        return True

    ui.doc.Export = export
    run(ui.doc)
    root = ui.batch / "DWG"
    assert [p.name for p in root.iterdir()] == ["Вид 2.dwg"]
    assert (root / "Вид 2.dwg").read_bytes() == b"main"
    failures = ui.output.print_table.call_args.kwargs["table_data"]
    assert [row[:2] for row in failures] == [["Вид 1", "DWG"]]
    ui.open_path.assert_called_once_with(str(ui.batch))


@pytest.mark.parametrize("problem", [
    "reference_only", "empty", "exception", "extra_dwg", "image", "folder", "rename"])
def test_failed_or_dependent_dwg_is_not_published(tmp_path, revit_api, monkeypatch, problem):
    def export(folder, stem, ids, options):
        work = Path(folder)
        if problem != "reference_only":
            data = b"" if problem == "empty" else b"main"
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
        (Path(folder) / existing.name).write_bytes(b"new")
        return True

    with pytest.raises(OSError):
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
