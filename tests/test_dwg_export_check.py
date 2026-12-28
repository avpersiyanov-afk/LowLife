# -*- coding: utf-8 -*-
import os
import sys
from pathlib import Path

import pytest

from lowlife import dwg_export_check, view_export_check
from lowlife.dwg_export_check import inspect_dwg, parse_report


def _report(*lines):
    return ("\n".join(["LLDWG1-UTF8"] + list(lines) + ["END"]) + "\n").encode("utf-8")


def test_report_utf8_layer_and_xref_inventory():
    data = _report("L\t0", "L\tСтены", "X\tBLOCK\tВложенная связь",
                   "X\tDICTIONARY\tACAD_IMAGE_DICT", "E\t12")
    assert parse_report(data) == (
        ["0", "Стены"], ["BLOCK: Вложенная связь", "DICTIONARY: ACAD_IMAGE_DICT"], 12)
    assert parse_report(b"\xef\xbb\xbf" + data)[0] == ["0", "Стены"]


@pytest.mark.parametrize("data", [
    b"", b"LLDWG1-UTF8\nL\t0\nE\t1\n",
    _report("L\t0", "E\t1", "E\t2"),
    _report("E\t1", "L\t0"),
    _report("L\t0", "E\t1", "X\tBLOCK\tlate"),
    _report("L\tOther", "E\t1"),
    _report("L\t0", "E\t-1"),
    _report("L\t0", "L\t0", "E\t1"),
    _report("L\t0", "L\tWall", "L\tWALL", "E\t1"),
    _report("L\t0", "X\tOTHER\tx", "E\t1"),
    _report("L\t0", "E\t1", "unexpected"),
    b"LLDWG1-UTF8\nL\t0\nL\t\xff\nE\t1\nEND\n",
])
def test_report_rejects_bad_or_incomplete_protocol(data):
    with pytest.raises((ValueError, UnicodeError)):
        parse_report(data)


def test_console_on_isolated_copy_and_cleanup(tmp_path):
    path = tmp_path / "Исходный чертёж.dwg"
    original = b"AC1027" + b"\x00" * 64
    path.write_bytes(original)
    workdirs = []

    def run(exe, args, stdin, name, timeout_seconds, working_directory):
        root = Path(working_directory)
        workdirs.append(root)
        assert args == ["/i", str(root / "drawing.dwg"), "/s", str(root / "check.scr"), "/readonly"]
        assert exe == "C:/Program Files/AutoCAD/accoreconsole.exe" and not stdin
        assert timeout_seconds == 60
        assert (root / "drawing.dwg").read_bytes() == original
        script = (root / "check.scr").read_text("ascii")
        assert 'tblnext "LAYER"' in script and 'tblnext "BLOCK"' in script
        assert "ACAD_PDFDEFINITIONS" in script and "ACAD_IMAGE_DICT" in script
        assert "_.QUIT" in script and "QSAVE" not in script
        # Simulate a misbehaving tool writing to the copy only.
        (root / "drawing.dwg").write_bytes(b"changed")
        (root / "report.txt").write_bytes(_report("L\t0", "L\tСтены", "E\t1"))
        return 0, "localized log", ""

    assert inspect_dwg(str(path), "C:/Program Files/AutoCAD/accoreconsole.exe", run) == (
        ["0", "Стены"], [], 1)
    assert path.read_bytes() == original
    assert not workdirs[0].exists()


@pytest.mark.parametrize("problem", ["timeout", "exit", "missing_report", "truncated_report"])
def test_console_failure_never_accepts_and_cleans_copy(tmp_path, problem):
    path = tmp_path / "in.dwg"
    path.write_bytes(b"original")
    directories = []

    def run(exe, args, stdin, name, timeout_seconds, working_directory):
        directories.append(Path(working_directory))
        if problem == "timeout":
            raise IOError("timeout")
        if problem == "truncated_report":
            (Path(working_directory) / "report.txt").write_bytes(b"LLDWG1-UTF8\nL\t0\n")
        return (3 if problem == "exit" else 0), "", ""

    with pytest.raises((IOError, ValueError)):
        inspect_dwg(str(path), "console", run)
    assert path.read_bytes() == b"original"
    assert not directories[0].exists()


def test_launch_failure_circuit_breaker(monkeypatch, tmp_path):
    from unittest.mock import Mock
    path = tmp_path / "in.dwg"
    path.write_bytes(b"AC1027" + b"\x00" * 64)
    monkeypatch.setattr(dwg_export_check, "find_core_console", lambda: "console")
    inspect = Mock(side_effect=dwg_export_check.ConsoleLaunchError("timeout"))
    monkeypatch.setattr(dwg_export_check, "inspect_dwg", inspect)
    inspector = view_export_check.DwgInspector()
    for _ in range(2):
        with pytest.raises(IOError, match="AutoCAD"):
            inspector.check(str(path))
    inspect.assert_called_once()


def test_xref_diagnostic_includes_block_before_dependent_layers(monkeypatch, tmp_path):
    source = tmp_path / "host.dwg"
    source.write_bytes(b"AC1027" + b"\x00" * 64)
    refs = ["LAYER: Host|Layer{}".format(n) for n in range(300)] + ["BLOCK: Host"]
    monkeypatch.setattr(dwg_export_check, "find_core_console", lambda: "console")
    monkeypatch.setattr(dwg_export_check, "inspect_dwg", lambda *args: (["0"], refs, 1))
    with pytest.raises(IOError, match="BLOCK: Host") as error:
        view_export_check.DwgInspector().check(str(source))
    assert "301" in str(error.value) and len(str(error.value)) < 500


def test_configured_missing_console_does_not_hide_installed_console(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("AutoCAD discovery is Windows-only")
    program = tmp_path / "accoreconsole.exe"
    program.touch()
    monkeypatch.setenv("LOWLIFE_ACCORECONSOLE", str(tmp_path / "missing.exe"))
    monkeypatch.setenv("PATH", str(tmp_path))
    assert dwg_export_check.find_core_console() == str(program)


def test_shared_stdlib_runner_uses_private_working_directory(tmp_path):
    from lowlife.email_ai_std import run_process
    code, stdout, stderr = run_process(
        sys.executable, ["-c", "import os; print(os.getcwd())"], "", "test",
        timeout_seconds=15, working_directory=str(tmp_path))
    assert code == 0 and not stderr
    assert Path(stdout.strip()).resolve() == tmp_path.resolve()


@pytest.mark.parametrize("variable, has_xref", [
    ("LOWLIFE_DWG_GOOD_FIXTURE", False), ("LOWLIFE_DWG_XREF_FIXTURE", True)])
def test_native_core_console_fixture(variable, has_xref):
    """Opt-in Windows E2E; select known, disposable exported test drawings."""
    fixture = os.environ.get(variable)
    executable = dwg_export_check.find_core_console()
    if not fixture or not executable:
        pytest.skip("Set {} and install Core Console".format(variable))
    path = Path(fixture)
    before = path.read_bytes()
    layers, references, entities = inspect_dwg(str(path), executable)
    assert layers and "0" in layers and entities >= 0
    assert bool(references) is has_xref
    assert path.read_bytes() == before
