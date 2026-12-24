# -*- coding: utf-8 -*-
import os

INVALID_FILENAME_CHARS = u'\\/:*?"<>|'


def open_path(path):
    """Открыть файл или папку программой по умолчанию."""
    if os.name == "nt":
        os.startfile(path)  # noqa — есть только на Windows
    else:
        import subprocess
        subprocess.Popen([u"xdg-open", path])


def valid_name(name):
    if not name or name.endswith((u".", u" ")):
        return False
    if any(ch in INVALID_FILENAME_CHARS or ord(ch) < 32 for ch in name):
        return False
    base = name.split(u".", 1)[0].rstrip().upper()
    return (base not in ("CON", "PRN", "AUX", "NUL")
            and not (len(base) == 4 and base[:3] in ("COM", "LPT")
                     and base[-1] in "123456789"))
