# -*- coding: utf-8 -*-
INVALID_FILENAME_CHARS = u'\\/:*?"<>|'


def valid_name(name):
    if not name or name.endswith((u".", u" ")):
        return False
    if any(ch in INVALID_FILENAME_CHARS or ord(ch) < 32 for ch in name):
        return False
    base = name.split(u".", 1)[0].rstrip().upper()
    return (base not in ("CON", "PRN", "AUX", "NUL")
            and not (len(base) == 4 and base[:3] in ("COM", "LPT")
                     and base[-1] in "123456789"))
