# -*- coding: utf-8 -*-
"""Temporary ribbon decoration. pyRevit supplies fresh originals on every load."""
from datetime import date
import os

from lowlife import settings_core, ui_theme


def in_season(today=None):
    if (today or date.today()) > date(2027, 1, 19):
        return False
    settings = settings_core.settings_folder()
    return not os.path.exists(os.path.join(settings, 'LowLifeWinter.off'))


def decorator(today=None):
    """Keep the original PNG sizes and never animate a ribbon ImageSource."""
    if not in_season(today):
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
            # Keep the host's medium/large layout when the ribbon is compact.
            large = getattr(api, 'LargeImage', None)
            size = 24 if getattr(large, 'Width', None) == 24 else 32
            item.set_icon(path, icon_size=size)
        except Exception:
            for key, value in original:
                setattr(api, key, value)
            return

    return apply
