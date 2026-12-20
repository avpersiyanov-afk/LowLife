# -*- coding: utf-8 -*-
"""Read-only project overview. Group and search operate on a single RVT snapshot."""
try:
    unicode
except NameError:
    unicode = str

from lowlife import opening_tasks_review as review
from lowlife import text_search
from lowlife.i18n import tr


def groups(rows):
    buckets={}
    for row in rows:
        t=row['record']
        key=(t['discipline'],t.get('recipient','KR'),t.get('object_part',''))
        buckets.setdefault(key,[]).append(row)
    return [(None,rows)]+[(k,buckets[k]) for k in sorted(buckets)]


def counts(rows):
    states=[row['review_state'] for row in rows]
    accepted=states.count('accepted')+states.count('confirmed')
    return [sum(r['record']['status']=='issued' for r in rows),
            states.count('pending')+states.count('outdated'),states.count('agreed'),
            states.count('rejected'),accepted,states.count('confirmed'),
            states.count('modified')+states.count('missing'),states.count('unavailable'),
            states.count('withdraw_pending'),states.count('withdrawn')]


def show(doc,project):
    from lowlife import opening_tasks_revit as api
    from lowlife import ui_theme
    from pyrevit import forms
    from System.Data import DataTable
    from System import String,Int32
    from System.Windows.Controls import DataGridTextColumn,DataGridLength
    from System.Windows.Data import Binding
    rows,missing,models=api.project_review(doc,project)
    grouped=groups(rows)

    def populate(grid,columns,values,numeric=100):
        table=DataTable()
        table.Columns.Add('Index',Int32)
        for i,(label,width) in enumerate(columns):
            name='Field'+str(i)
            table.Columns.Add(name,Int32 if i>=numeric else String)
            if grid.Columns.Count<=i:
                column=DataGridTextColumn()
                column.Header=label
                column.Width=DataGridLength(float(width))
                column.Binding=Binding(name)
                column.SortMemberPath=name
                grid.Columns.Add(column)
        for index,fields in enumerate(values):
            item=table.NewRow()
            item[0]=index
            for i,value in enumerate(fields):
                item[i+1]=value
            table.Rows.Add(item)
        grid.ItemsSource=table.DefaultView

    class Summary(forms.WPFWindow):
        def __init__(self):
            forms.WPFWindow.__init__(self,u'''<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
                xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Width="1190" Height="750"
                MinWidth="780" MinHeight="500" WindowStartupLocation="CenterScreen">
              <Window.Resources>
                <Style TargetType="DataGrid">
                  <Setter Property="IsReadOnly" Value="True"/>
                  <Setter Property="AutoGenerateColumns" Value="False"/>
                  <Setter Property="SelectionMode" Value="Single"/>
                  <Setter Property="CanUserAddRows" Value="False"/>
                </Style>
              </Window.Resources>
              <Grid Margin="16"><Grid.RowDefinitions>
                <RowDefinition Height="Auto"/><RowDefinition Height="2*"/>
                <RowDefinition Height="Auto"/><RowDefinition Height="3*"/>
                <RowDefinition Height="Auto"/><RowDefinition Height="1.5*"/>
              </Grid.RowDefinitions>
              <TextBlock x:Name="scope" TextWrapping="Wrap" Margin="0,0,0,10"/>
              <DataGrid Grid.Row="1" x:Name="totals"/>
              <DockPanel Grid.Row="2" Margin="0,10">
                <TextBlock x:Name="caption" VerticalAlignment="Center" Margin="0,0,12,0"/>
                <TextBox x:Name="query" Height="28"/>
              </DockPanel>
              <DataGrid Grid.Row="3" x:Name="tasks"/>
              <TextBlock x:Name="subtitle" Grid.Row="4" Margin="0,10,0,6" FontWeight="Bold"/>
              <TextBox x:Name="log" Grid.Row="5" IsReadOnly="True" TextWrapping="Wrap"
                       VerticalScrollBarVisibility="Auto"/>
              </Grid>
            </Window>''',literal_string=True)
            self.Title=tr(u'Сводка РГ и ГИП',u'Lead engineer summary')+u'  ·  '+project
            self.scope.Text=tr(u'Моделей в сводке — {}. Незагруженных связей — {}. Выберите строку сводки, затем задание. Данные по последней загруженной версии RVT.',
                               u'Models in scope — {}. Unloaded links — {}. Select a summary row, then a task. Data reflects the last loaded RVT versions.').format(models,len(missing))
            if missing:
                self.scope.ToolTip=u'\n'.join(missing)
            self.caption.Text=tr(u'Поиск по заданиям и истории',u'Search tasks and history')
            self.subtitle.Text=tr(u'История задания · UTC',u'Task history · UTC')
            columns=[(tr(u'Раздел',u'Discipline'),80),(tr(u'Кому',u'To'),65),(tr(u'Корпус',u'Building'),85),
                     (tr(u'В работе',u'Active'),85),(tr(u'Ждут решения',u'Pending'),110),
                     (tr(u'Согласовано',u'Agreed'),100),(tr(u'Замечания',u'Remarks'),90),
                     (tr(u'Принято',u'Accepted'),80),(tr(u'Из них подтверждено ВИС',u'Of these, VIS confirmed'),180),
                     (tr(u'Проверить проём',u'Check opening'),130),(tr(u'Нет связи',u'No link'),90),
                     (tr(u'Ждут отзыва',u'Withdrawal pending'),110),(tr(u'Отозвано',u'Withdrawn'),90)]
            populate(self.totals,columns,[list(key or (tr(u'Все',u'All'),'',''))+counts(items)
                                         for key,items in grouped],3)
            self.totals.SelectionChanged+=self.render
            self.query.TextChanged+=self.render
            self.tasks.SelectionChanged+=self.select
            self.totals.SelectedIndex=0

        def render(self,sender,args):
            group=self.totals.SelectedItem
            if group is None:
                return
            columns=[(tr(u'Задание',u'Task'),125),(tr(u'Кому',u'To'),60),(tr(u'Ревизия',u'Revision'),70),
                     (tr(u'Результат',u'Result'),210),(tr(u'Что делать',u'Next action'),285),
                     (tr(u'Автор выдачи',u'Issued by'),130),(tr(u'Дата выдачи',u'Issue date'),160),
                     (tr(u'Модель ВИС',u'VIS model'),170),(tr(u'Получатель',u'Recipient'),170),
                     (tr(u'Последний комментарий',u'Latest comment'),220),(tr(u'GUID задания',u'Task GUID'),260)]
            self.items=[]
            values=[]
            for row in grouped[group['Index']][1]:
                t=row['record']
                fields=[u'{}-ОТВ-{:05d}'.format(t['discipline'],t['task_number']) if t.get('task_number') else t['task_id'],
                        t.get('recipient','KR'),unicode(t['revision']),row['result'],row['next_action'],
                        t['author'],t['issued_at'],row['source'],row['target'],row['discussion'],t['task_id']]
                if self.query.Text and not text_search.matches(u' '.join(fields)+u' '+review.history_text(row['history']),self.query.Text):
                    continue
                values.append(fields)
                self.items.append(row)
            self.log.Text=''
            populate(self.tasks,columns,values)
            if values:
                self.tasks.SelectedIndex=0
            else:
                self.log.Text=tr(u'Нет заданий. Проверьте поиск, шифр объекта и загрузку связей ВИС.',
                                 u'No tasks. Check search, project code and loaded VIS links.')

        def select(self,sender,args):
            item=self.tasks.SelectedItem
            if item is not None:
                self.log.Text=review.history_text(self.items[item['Index']]['history'])

    ui_theme.apply(Summary()).ShowDialog()
