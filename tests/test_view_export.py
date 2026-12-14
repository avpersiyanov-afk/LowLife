# -*- coding: utf-8 -*-
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from lowlife.view_export import _export_view, _file_stem


class _ElementIds(list):
    @classmethod
    def __class_getitem__(cls, element_type):
        return cls

    Add = list.append


@pytest.fixture
def revit_api(monkeypatch):
    monkeypatch.setitem(sys.modules, "pyrevit", SimpleNamespace(DB=SimpleNamespace(ElementId=int)))
    monkeypatch.setitem(sys.modules, "System.Collections.Generic", SimpleNamespace(List=_ElementIds))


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
