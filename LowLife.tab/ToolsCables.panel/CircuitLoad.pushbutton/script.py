# -*- coding: utf-8 -*-
from pyrevit import revit, forms, EXEC_PARAMS, script
from Autodesk.Revit.DB import FilteredElementCollector
from Autodesk.Revit.DB.Electrical import ElectricalSystem
from lowlife import circuit_load
from lowlife import circuit_load_settings, xaml_i18n
from lowlife.i18n import tr

__title__ = u"Нагрузка\nцепей"
__doc__ = u"Интерактивный просмотр цепей и подключённого оборудования."
settings_ui = circuit_load_settings.SETTINGS
if EXEC_PARAMS.config_mode:
    settings_ui.get_settings_interactive()
    script.exit()
settings = settings_ui.get_settings_silent()


class CircuitWindow(forms.WPFWindow):
    def __init__(self):
        xaml = u'''<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Title="Нагрузка электрических цепей" Width="1300" Height="760" WindowStartupLocation="CenterScreen">
<Grid Margin="12">
<Grid.RowDefinitions>
<RowDefinition Height="Auto"/>
<RowDefinition Height="*"/>
<RowDefinition Height="*"/>
<RowDefinition Height="Auto"/>
</Grid.RowDefinitions>
<StackPanel Orientation="Horizontal">
<TextBlock Text="Фильтр:" VerticalAlignment="Center" Margin="0,0,8,0"/>
<TextBox x:Name="filter" Width="215" Height="26"/>
<ComboBox x:Name="mode" Width="350" Margin="10,0,0,0"/>
<Button Content="Обновить из модели" Margin="12,0,0,0" Click="refresh_click"/>
<TextBlock x:Name="count" Margin="16,4,0,0"/>
</StackPanel>
<ListView x:Name="circuits" Grid.Row="1" Margin="0,10,0,8">
<ListView.View>
<GridView>
<GridViewColumn Header="Цепь" DisplayMemberBinding="{Binding Number}" Width="90"/>
<GridViewColumn Header="Панель" DisplayMemberBinding="{Binding Panel}" Width="160"/>
<GridViewColumn Header="Оборудование" DisplayMemberBinding="{Binding EquipmentCount}" Width="90"/>
<GridViewColumn Header="U, V" DisplayMemberBinding="{Binding Voltage}" Width="70"/>
<GridViewColumn Header="I, A" DisplayMemberBinding="{Binding Current}" Width="90"/>
<GridViewColumn Header="P, W" DisplayMemberBinding="{Binding Power}" Width="75"/>
<GridViewColumn Header="S, VA" DisplayMemberBinding="{Binding Load}" Width="80"/>
<GridViewColumn Header="Проводник" DisplayMemberBinding="{Binding Conductor}" Width="180"/>
<GridViewColumn Header="Падение" DisplayMemberBinding="{Binding Drop}" Width="100"/>
<GridViewColumn Header="Типы оборудования" DisplayMemberBinding="{Binding EquipmentTypes}" Width="420"/>
</GridView>
</ListView.View>
</ListView>
<ListView x:Name="equipment" Grid.Row="2">
<ListView.View>
<GridView>
<GridViewColumn Header="Категория" DisplayMemberBinding="{Binding Category}" Width="220"/>
<GridViewColumn Header="Тип" DisplayMemberBinding="{Binding Type}" Width="300"/>
<GridViewColumn Header="U, V" DisplayMemberBinding="{Binding Voltage}" Width="70"/>
<GridViewColumn Header="I, A" DisplayMemberBinding="{Binding CurrentText}" Width="95"/>
<GridViewColumn Header="P, W" DisplayMemberBinding="{Binding Power}" Width="70"/>
<GridViewColumn Header="Имя" DisplayMemberBinding="{Binding Name}" Width="280"/>
</GridView>
</ListView.View>
</ListView>
<TextBlock Grid.Row="3" VerticalAlignment="Center" Text="≈ оценка по P/U. Прочерк — нет данных или разные напряжения. Для тока в мА выберите режим сверху."/>
<Button Grid.Row="3" Content="Закрыть" Width="100" Height="28" HorizontalAlignment="Right" Click="close_click"/>
</Grid>
</Window>'''
        forms.WPFWindow.__init__(self, xaml_i18n.translate(xaml), literal_string=True)
        self.rows = []
        self.mode.SelectionChanged += self.mode_changed
        self.filter.TextChanged += self.filter_changed
        self.circuits.SelectionChanged += self.circuit_selected
        self.refresh_click(None, None)

    def refresh(self, sender=None, args=None):
        selected = self.circuits.SelectedItem
        query = self.filter.Text
        visible = []
        for row in circuit_load.filter_records(self.rows, query):
            visible.append(_Row(row))
        self.circuits.ItemsSource = visible
        if visible:
            self.circuits.SelectedItem = next((v for v in visible if selected and
                                               v.row["id"] == selected.row["id"]), visible[0])
        self.count.Text = tr(u"Показано: {} из {}", u"Showing {} of {}").format(len(visible), len(self.rows))
    filter_changed = refresh
    def circuit_selected(self, sender, args):
        item = self.circuits.SelectedItem
        self.equipment.ItemsSource = circuit_load.equipment_rows(item.row) if item else []
    def close_click(self, sender, args):
        self.Close()
    def refresh_click(self, sender, args):
        selected = self.mode.SelectedItem
        cache = {}
        systems = FilteredElementCollector(revit.doc).OfClass(ElectricalSystem).WhereElementIsNotElementType()
        self.rows = [circuit_load.circuit_record(c, settings, cache) for c in systems]
        modes = sorted(set(k for row in self.rows for e in row["equipment"] for k in e["modes"]))
        self.mode.ItemsSource = [tr(u"По параметрам оборудования", u"Equipment parameters")] + modes
        self.mode.SelectedIndex = modes.index(selected) + 1 if selected in modes else 0

    def mode_changed(self, sender, args):
        if self.mode.SelectedIndex < 0:
            return
        mode = self.mode.SelectedItem if self.mode.SelectedIndex else None
        for row in self.rows:
            circuit_load.apply_mode(row, mode)
        self.refresh()

class _Row(object):
    def __init__(self, row):
        self.row = row
        self.Number = row["number"] or str(row["id"])
        self.Panel = row["panel"]
        self.Name = row["name"]
        self.EquipmentCount = row["element_count"]
        self.EquipmentTypes = circuit_load.equipment_type_summary(row["equipment"])
        self.Voltage = u"{:.1f}".format(float(row["voltage_v"])) if row["voltage_v"] is not None else u"—"
        prefix = u"≈ " if row["estimated"] else u""
        self.Current = prefix + u"{:.5g}".format(float(row["current_a"])) if row["current_a"] is not None else u"—"
        self.Power = u"{:.5g}".format(float(row["power_w"])) if row["power_w"] is not None else u"—"
        self.Load = prefix + u"{:.5g}".format(float(row["load_va"])) if row["load_va"] is not None else u"—"
        conductor = row["conductor"]
        self.Conductor = conductor["label"] or u"—"
        self.Drop = u"{:.3g}%".format(float(row["voltage_drop_pct"])) if row["voltage_drop_pct"] is not None else u"—"

CircuitWindow().ShowDialog()


