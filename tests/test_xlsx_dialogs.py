# -*- coding: utf-8 -*-
import sys
from types import SimpleNamespace
from unittest.mock import Mock


def test_xlsx_dialogs(monkeypatch, tmp_path):
    forms = Mock()
    monkeypatch.setitem(sys.modules, 'pyrevit', SimpleNamespace(forms=forms))
    from lowlife.xlsx_dialogs import save_xlsx_path, XLSX_FILTER

    assert XLSX_FILTER == 'Excel (*.xlsx)|*.xlsx'
    base = str(tmp_path / 'Раздел 1.2')
    forms.save_file.return_value = base
    assert save_xlsx_path('Этаж: 1.2') == base + '.xlsx'
    forms.save_file.assert_called_once_with(
        files_filter=XLSX_FILTER, default_name='Этаж_ 1.2.xlsx')
    forms.alert.assert_not_called()

    (tmp_path / 'Раздел 1.2.xlsx').touch()
    forms.alert.return_value = False
    assert save_xlsx_path('Раздел 1.2') is None
    assert base + '.xlsx' in forms.alert.call_args[0][0]
    forms.alert.return_value = True
    assert save_xlsx_path('Раздел 1.2') == base + '.xlsx'

    forms.save_file.return_value = base + '.XLSX'
    assert save_xlsx_path('Файл.xlsx') == base + '.XLSX'
    assert forms.save_file.call_args[1]['default_name'] == 'Файл.xlsx'
    forms.save_file.return_value = None
    assert save_xlsx_path('Отмена') is None
