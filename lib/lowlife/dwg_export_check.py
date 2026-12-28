# -*- coding: utf-8 -*-
"""Read-only DWG inspection through AutoCAD Core Console (no Revit API).

The drawing and script live in a private temporary directory. Only a complete
machine-readable report is accepted; localized console output is not evidence.
"""
try:
    unicode
except NameError:
    unicode = str

import glob
import os
import shutil
import tempfile

from lowlife.email_ai_proc import find_executable
from lowlife.i18n import tr


# AutoLISP obtains the report path from the copied drawing, not user input.
# Query symbol tables incl. unloaded/unused xref definitions and dictionaries
# for external raster images and underlays. Never SAVE, AUDIT with repair, BIND,
# change system variables, or change the original drawing.
# Keep the query readable here but write one complete Lisp expression to SCR.
# An exception before END cannot be mistaken for a successful inspection.
_QUERY = r"""
(progn
  (setq ll-unicode (and (>= (atoi (getvar "ACADVER")) 24)
                        (> (getvar "LISPSYS") 0)))
  (setq ll-file
        (if ll-unicode
            (open (strcat (getvar "DWGPREFIX") "report.txt") "w" "utf8")
            (open (strcat (getvar "DWGPREFIX") "report.txt") "w")))
  (if ll-file
      (progn
        (write-line (if ll-unicode "LLDWG1-UTF8" "LLDWG1-MBCS") ll-file)
        (setq ll-row (tblnext "LAYER" T))
        (while ll-row
          (setq ll-name (cdr (assoc 2 ll-row)))
          (write-line (strcat "L" (chr 9) ll-name) ll-file)
          (if (/= 0 (logand 16 (cdr (assoc 70 ll-row))))
              (write-line (strcat "X" (chr 9) "LAYER" (chr 9) ll-name) ll-file))
          (setq ll-row (tblnext "LAYER")))
        (setq ll-row (tblnext "BLOCK" T))
        (while ll-row
          (if (/= 0 (logand 28 (cdr (assoc 70 ll-row))))
              (write-line
                (strcat "X" (chr 9) "BLOCK" (chr 9) (cdr (assoc 2 ll-row))) ll-file))
          (setq ll-row (tblnext "BLOCK")))
        (foreach ll-key '("ACAD_IMAGE_DICT" "ACAD_PDFDEFINITIONS"
                          "ACAD_DWFDEFINITIONS" "ACAD_DGNDEFINITIONS")
          (setq ll-dict (dictsearch (namedobjdict) ll-key))
          (if (and ll-dict (dictnext (cdr (assoc -1 ll-dict)) T))
              (write-line (strcat "X" (chr 9) "DICTIONARY" (chr 9) ll-key) ll-file)))
        (setq ll-ss (ssget "_X"))
        (write-line (strcat "E" (chr 9) (itoa (if ll-ss (sslength ll-ss) 0))) ll-file)
        (setq ll-ss nil)
        (write-line "END" ll-file)
        (close ll-file)))
  (princ))
"""
_SCRIPT = " ".join(line.strip() for line in _QUERY.splitlines() if line.strip()) + "\r\n_.QUIT\r\n\r\n"


class ConsoleLaunchError(IOError):
    """The runner could not start or complete within its time budget."""


def find_core_console():
    """Explicit local path, PATH, then standard AutoCAD installation folders."""
    if os.name != "nt":
        return None
    candidates = []
    for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(key)
        if root:
            candidates.extend(glob.glob(os.path.join(
                root, "Autodesk", "AutoCAD *", "accoreconsole.exe")))
    # Newest standard install is preferred; paths may contain spaces/Cyrillic.
    configured = os.environ.get("LOWLIFE_ACCORECONSOLE")
    for location in ([configured, None] if configured else [None]):
        path = find_executable(location, ("accoreconsole.exe",),
                               sorted(set(candidates), reverse=True))
        if path and os.path.basename(path).lower() == "accoreconsole.exe":
            return os.path.abspath(path)
    return None


def parse_report(data):
    """Strict protocol: incomplete, unknown or ambiguous records fail closed."""
    header = data.split(b"\n", 1)[0].rstrip(b"\r")
    if header.startswith(b"\xef\xbb\xbf"):
        header = header[3:]
    if header == b"LLDWG1-UTF8":
        encoding = "utf-8-sig"
    elif header == b"LLDWG1-MBCS":
        encoding = "mbcs" if os.name == "nt" else "ascii"
    else:
        raise ValueError("Invalid DWG report header")
    lines = data.decode(encoding).splitlines()
    if len(lines) < 4 or lines[-1] != "END":
        raise ValueError("Incomplete DWG report")
    layers, references = [], []
    # The query emits exactly one count, after every table and dictionary.
    count = lines[-2].split(u"\t")
    if len(count) != 2 or count[0] != "E" or not count[1].isdigit():
        raise ValueError("Invalid DWG report entity count")
    for line in lines[1:-2]:
        fields = line.split(u"\t")
        if len(fields) == 2 and fields[0] == "L" and fields[1]:
            layers.append(fields[1])
        elif (len(fields) == 3 and fields[0] == "X"
              and fields[1] in ("LAYER", "BLOCK", "DICTIONARY") and fields[2]):
            references.append(u"{}: {}".format(fields[1], fields[2]))
        else:
            raise ValueError("Invalid DWG report record")
    if u"0" not in layers:
        raise ValueError("DWG report lacks layer 0")
    if len(set(name.lower() for name in layers)) != len(layers):
        raise ValueError("Duplicate layer record")
    return layers, references, int(count[1])


def inspect_dwg(path, executable, runner=None):
    """Return layers, external definitions and selected entity count.

    A present but unusable console is an error, not proof of a standalone DWG.
    Use the project's bounded, engine-specific process runner.
    """
    if runner is None:
        from lowlife.email_ai_net import run_process
        runner = run_process
    work = tempfile.mkdtemp(prefix="lowlife-dwg-check-")
    try:
        drawing = os.path.join(work, "drawing.dwg")
        scr = os.path.join(work, "check.scr")
        shutil.copyfile(path, drawing)
        with open(scr, "wb") as stream:
            stream.write(_SCRIPT.encode("ascii"))
        try:
            code, _, _ = runner(executable, ["/i", drawing, "/s", scr, "/readonly"],
                                u"", "AutoCAD Core Console", timeout_seconds=60,
                                working_directory=work)
        except Exception as exc:
            raise ConsoleLaunchError(unicode(exc))
        if code != 0:
            raise IOError(tr(u"AutoCAD Core Console завершился с кодом {}.",
                             u"AutoCAD Core Console exited with code {}.").format(code))
        with open(os.path.join(work, "report.txt"), "rb") as stream:
            return parse_report(stream.read())
    finally:
        shutil.rmtree(work, ignore_errors=True)
