# -*- coding: utf-8 -*-
"""Общий фильтр открытия и выбор пути для одноформатного экспорта Excel."""
import os

from lowlife.file_names import INVALID_FILENAME_CHARS
from lowlife.i18n import tr
from lowlife.view_export import _file_stem

XLSX_FILTER = u"Excel (*.xlsx)|*.xlsx"


def save_xlsx_path(default_name):
    """Вернуть окончательный путь до чтения существующей книги и записи."""
    from lowlife.dialogs import Forms
    forms = Forms()

    if default_name.lower().endswith(u".xlsx"):
        default_name = default_name[:-5]
    stem = _file_stem(default_name, INVALID_FILENAME_CHARS)
    path = forms.save_file(files_filter=XLSX_FILTER, default_name=stem + u".xlsx")
    if not path or path.lower().endswith(u".xlsx"):
        return path

    # Windows может принять номер раздела в «Ведомость 1.2» за расширение.
    # Диалог проверил перезапись только для исходного пути.
    path = path.rstrip(u". ") + u".xlsx"
    if os.path.exists(path) and not forms.alert(
            tr(u"Файл уже существует. Заменить его?\n{}",
               u"The file already exists. Replace it?\n{}").format(path),
            yes=True, no=True):
        return None
    return path
