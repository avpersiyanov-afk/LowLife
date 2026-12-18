# -*- coding: utf-8 -*-
"""Modal project mapping editor. No Revit transaction is needed."""

import os
from pyrevit import forms
from Autodesk.Revit.DB import FamilyInstance, FilteredElementCollector
from System.Windows.Controls import DataGridEditingUnit

from lowlife import documentation_mapping as mapping, ui_theme, xaml_i18n
from lowlife.i18n import tr
from lowlife.select_list import SelectFromList

_XAML = os.path.join(os.path.dirname(__file__), "xaml", "documentation_mapping.xaml")
_COLUMNS = ("enabled",) + mapping.FIELDS + ("hits", "blank", "source")


class MappingWindow(forms.WPFWindow):
    def __init__(self, doc, profile):
        forms.WPFWindow.__init__(self, xaml_i18n.load(_XAML), literal_string=True)
        self.document = doc
        self.profile = profile
        self.store = mapping.store_for(doc.Title)
        self.projectPath.Text = self.store.path()
        self.original = mapping.load_rows(doc.Title)
        self.types = None
        self._bind(self.original)
        self.generateRows.Click += self._generate
        self.chooseType.Click += self._pick
        self.saveRules.Click += self._save
        self.addRow.Click += self._edit
        self.copyRow.Click += self._edit
        self.deleteRow.Click += self._edit

    def _bind(self, rows, selected=None):
        self.sources = list(rows)
        values = []
        for i, row in enumerate(rows):
            values.append((bool(row.get("enabled")),) + mapping.signature(row) +
                          (row.get("hits", 0), row.get("blank", 0), i))
        ui_theme.set_rows(self.pairsGrid, _COLUMNS, values, numeric=("hits", "blank", "source"),
                          boolean=("enabled",))
        if selected is not None and rows:
            self.pairsGrid.SelectedIndex = min(selected, len(rows)-1)
            self.pairsGrid.ScrollIntoView(self.pairsGrid.SelectedItem)
        self.feedback.Text = tr(u"Строк в справочнике · {}", u"Mapping rows · {}").format(len(rows))

    def _rows(self):
        for unit in (DataGridEditingUnit.Cell, DataGridEditingUnit.Row):
            if not self.pairsGrid.CommitEdit(unit, True):
                raise ValueError(tr(u"Завершите редактирование ячейки.", u"Finish editing the cell."))
        rows = []
        for item in self.pairsGrid.ItemsSource:
            row = dict(self.sources[int(item["source"])])
            initial = mapping.signature(row)
            row.update((field, u"{}".format(item[field]).strip()) for field in mapping.FIELDS)
            if initial != mapping.signature(row):
                row.update(hits=0, blank=0)
            row["enabled"] = bool(item["enabled"])
            rows.append(row)
        return rows

    def _generate(self, sender, args):
        try:
            rows = self._rows()
            settings = self.profile.get_settings_silent()
            missing = self.profile.missing(settings, ("sheet_kit_param", "audit_device_match_param", "designation_param"))
            if missing:
                self.feedback.Text = tr(u"Заполните настройки · {}", u"Missing settings · {}").format(u", ".join(missing))
                return
            proposals = mapping.generate(self.document, settings)
            if not proposals:
                self.feedback.Text = tr(u"Проверьте фильтр листов и семейство узла. Узлы не найдены.",
                                        u"No nodes found. Check the sheet filter and node family.")
                return
            self._bind(mapping.merge(rows, proposals))
            self.feedback.Text = tr(u"Добавлено строк · {}. Ручные правки сохранены в таблице.",
                                    u"Rows added · {}. Edits retained in the table.").format(len(self.sources)-len(rows))
        except Exception as exc:
            self.feedback.Text = u"{}".format(exc)

    def _edit(self, sender, args):
        rows = self._rows()
        i = self.pairsGrid.SelectedIndex
        if sender == self.addRow:
            rows.append({})
            i = len(rows)-1
        elif i < 0:
            return
        elif sender == self.deleteRow:
            rows.pop(i)
        else:
            rows.insert(i+1, dict(zip(mapping.FIELDS, mapping.signature(rows[i]))))
            i += 1
        self._bind(rows, i)

    def _pick(self, sender, args):
        rows = self._rows()
        i = self.pairsGrid.SelectedIndex
        if i < 0:
            self.feedback.Text = tr(u"Выберите строку сопоставления.", u"Select a mapping row.")
            return
        if self.types is None:
            self.types = {}
            seen = set()
            for el in FilteredElementCollector(self.document).OfClass(FamilyInstance).WhereElementIsNotElementType():
                if el.ViewSpecific or el.GetTypeId() in seen:
                    continue
                seen.add(el.GetTypeId())
                pair = mapping.describe(el)
                self.types[u" · ".join(pair)] = pair
        selection = SelectFromList.show(sorted(self.types), multiselect=False, width=920,
                                        title=tr(u"Семейство и тип модели", u"Model family and type"))
        if selection:
            rows[i]["model_family"], rows[i]["model_type"] = self.types[selection]
            rows[i].update(hits=0, blank=0)
            self._bind(rows, i)

    def _save(self, sender, args):
        try:
            rows = self._rows()
            mapping.approved(rows)
            if self.original != mapping.load_rows(self.document.Title):
                raise ValueError(tr(u"Справочник изменён в другом окне. Откройте его заново.",
                                    u"Mappings changed in another window. Reopen the editor."))
            if self.store.write({"rows": rows}):
                self.Close()
        except Exception as exc:
            self.feedback.Text = u"{}".format(exc)


def show(doc, profile):
    try:
        ui_theme.apply(MappingWindow(doc, profile)).ShowDialog()
    except Exception as exc:
        forms.alert(u"{}".format(exc), title=tr(u"Сопоставления", u"Family mappings"))
