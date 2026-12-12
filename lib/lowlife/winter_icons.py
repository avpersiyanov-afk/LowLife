# -*- coding: utf-8 -*-
"""Temporary ribbon decoration. pyRevit supplies fresh originals on every load."""
from datetime import date
import os

from lowlife import settings_core, ui_theme


def decorator(today=None):
    """Return a per-item callback only during the season, using local time."""
    if (today or date.today()) > date(2027, 1, 19):
        return None
    if os.path.exists(os.path.join(settings_core.settings_folder(), 'LowLifeWinter.off')):
        return None
    dark = ui_theme.current_theme() == 'dark'

    def apply(item, folder):
        suffix = '.dark.png' if dark and os.path.isfile(
            os.path.join(folder, 'icon.dark.png')) else '.png'
        path = os.path.join(folder, 'winter' + suffix)
        if not os.path.isfile(path):
            return
        api = item.get_rvtapi_object()
        # set_icon writes Image before decoding LargeImage. Undo partial writes.
        original = [(key, getattr(api, key)) for key in ('Image', 'LargeImage')
                    if hasattr(api, key)]
        try:
            item.set_icon(path, icon_size=32)
        except Exception:
            for key, value in original:
                setattr(api, key, value)

    return apply
