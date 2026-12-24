# -*- coding: utf-8 -*-
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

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
def export_ui(monkeypatch, revit_api):
    class View(SimpleNamespace):
        IsTemplate = False
        CanBePrinted = True

    class Sheet(View):
        pass

    items = [View(Name="План 10"), Sheet(SheetNumber="10", Name="План"),
             View(Name="План 2"), Sheet(SheetNumber="2", Name="Схема"),
             View(IsTemplate=True), View(CanBePrinted=False), Sheet(CanBePrinted=False)]
    api = sys.modules["pyrevit"]
    api.script = Mock()
    api.DB.View, api.DB.ViewSheet = View, Sheet
    collector = api.DB.FilteredElementCollector = Mock()
    collector.return_value.OfClass.return_value = items
    switch, picker, forms, open_path = Mock(), Mock(), Mock(), Mock()
    picker.show.return_value = None
    monkeypatch.setattr("lowlife.i18n.current", lambda: "ru")
    monkeypatch.setattr("lowlife.view_export.open_path", open_path)
    monkeypatch.setitem(sys.modules, "System.IO", SimpleNamespace(
        Path=SimpleNamespace(GetInvalidFileNameChars=lambda: [])))
    monkeypatch.setitem(sys.modules, "lowlife.dialogs", SimpleNamespace(Forms=lambda: forms))
    monkeypatch.setitem(sys.modules, "lowlife.select_list", SimpleNamespace(
        CommandSwitchWindow=switch, SelectFromList=picker))
    return SimpleNamespace(switch=switch, picker=picker, forms=forms, open_path=open_path,
                           collector=collector)


@pytest.mark.parametrize("mode, expected", [
    ("Виды", ["План 2", "План 10"]),
    ("Листы", ["2 - Схема", "10 - План"]),
    (None, None),
])
def test_export_mode_precedes_and_filters_picker(export_ui, mode, expected):
    export_ui.switch.show.return_value = mode
    picker = export_ui.picker

    run(object())

    assert export_ui.switch.show.call_args.args[0] == ["Виды", "Листы"]
    export_ui.open_path.assert_not_called()
    if mode is None:
        export_ui.collector.assert_not_called()
        picker.show.assert_not_called()
    else:
        picker.show.assert_called_once()
        assert [item.name for item in picker.show.call_args.args[0]] == expected
        assert picker.show.call_args.kwargs["multiselect"]


@pytest.mark.parametrize("outcomes, should_open", [
    ([None, None], True),
    ([None, IOError("DWG")], True),
    ([IOError("DWG"), IOError("DWG")], False),
])
def test_open_folder_once_after_successful_exports(monkeypatch, export_ui, outcomes, should_open):
    export_ui.switch.show.return_value = "Листы"
    export_ui.picker.show.side_effect = lambda items, **kwargs: items
    export_ui.forms.pick_folder.return_value = "Выгрузка"
    monkeypatch.setattr("lowlife.view_export._choose_setup", Mock(return_value=Mock()))
    export = Mock(side_effect=outcomes)
    monkeypatch.setattr("lowlife.view_export._export_view", export)

    run(object())

    assert export.call_count == 2
    if should_open:
        export_ui.open_path.assert_called_once_with("Выгрузка")
    else:
        export_ui.open_path.assert_not_called()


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


def test_dwg_reference_collision_prevents_publication(tmp_path, revit_api):
    existing = tmp_path / "linked.dwg"
    existing.write_bytes(b"existing")
    options = object()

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


def test_revit_failure_does_not_publish_partial_file(tmp_path, revit_api):
    def export(folder, stem, ids, received_options):
        (Path(folder) / (stem + ".dwg")).write_bytes(b"partial")
        return False

    with pytest.raises(OSError):
        _export_view(SimpleNamespace(Export=export), SimpleNamespace(Id=7),
                     str(tmp_path), "План", "DWG", object())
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
