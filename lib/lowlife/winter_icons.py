# -*- coding: utf-8 -*-
"""Temporary ribbon decoration. pyRevit supplies fresh originals on every load."""
from datetime import date
import os

from lowlife import settings_core, ui_theme


def decorator(today=None):
    """Return a per-item callback only during the season, using local time."""
    if (today or date.today()) > date(2027, 1, 19):
        return None
    settings = settings_core.settings_folder()
    if os.path.exists(os.path.join(settings, 'LowLifeWinter.off')):
        return None
    compose = None
    try:
        # A shared animated DrawingGroup still invalidates every ribbon image.
        # Keep static PNGs unless this user explicitly opts into animation.
        if (os.path.isfile(os.path.join(settings, 'LowLifeSnow.on'))
                and not os.path.exists(os.path.join(settings, 'LowLifeSnow.off'))):
            from lowlife import ribbon_snow
            compose = ribbon_snow.compositor()
    except Exception:
        pass  # WPF animation is optional.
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
        if compose:
            for key, _ in original:
                try:
                    bitmap = getattr(api, key)
                    if bitmap is not None:
                        setattr(api, key, compose(bitmap))
                except Exception:
                    # Some hosts only accept bitmap sources. Keep set_icon's PNG.
                    continue

    return apply
