# -*- coding: utf-8 -*-
"""Persistent modeless role interface. All Revit interaction uses ExternalEvent."""
from lowlife import ui_theme
try:
    unicode
except NameError:
    unicode = str

from Autodesk.Revit.UI import ExternalEvent, IExternalEventHandler
from Autodesk.Revit.DB import FamilyInstance, FilteredElementCollector, ElementId
from System.Collections.Generic import List
import clr
clr.AddReference("System.Data")
from System.Windows.Controls import (Button, ComboBox, DataGridTextColumn, DataGridTemplateColumn,
    DataGridLength, DataGridRow, TabItem, WrapPanel, ContextMenu, MenuItem, ItemsControl, SelectionChangedEventHandler)
from System.Windows.Controls.Primitives import Selector
from System.Collections.ObjectModel import ObservableCollection
from System.Windows.Media import VisualTreeHelper
from System.Windows.Data import Binding, BindingMode
from System.Data import DataTable
from System import AppDomain, String, Int32
from System.Windows import Thickness, DataTemplate, FrameworkElementFactory, Visibility
from lowlife.dialogs import Forms
forms = Forms()
from lowlife.i18n import tr
import traceback
from lowlife import opening_tasks_ui as flow
from lowlife import opening_tasks_storage as store
from lowlife import opening_tasks_revit as api
from lowlife import opening_tasks_settings as cfg
from lowlife import opening_tasks_manifest as manifest
from lowlife import text_search
from lowlife import opening_tasks_browser as browser
from lowlife import opening_tasks_remarks as remarks
from lowlife import opening_tasks_parts as parts
from lowlife import opening_tasks_journal as journal
from lowlife import opening_tasks_review as review

_WINDOW_KEY = 'LowLife.OpeningTasks.Window.'


class SelectionHandler(IExternalEventHandler):
    __namespace__ = 'LowLife.OpeningTasks.Selection_' + api.core.guid().replace('-','')
    def __init__(self,window):
        self.window=window
    def GetName(self):
        return 'LowLife opening table selection'
    def Execute(self,uiapp):
        w=self.window
        uidoc=uiapp.ActiveUIDocument
        if w.closed or uidoc is None or uidoc.Document!=w.document:
            return
        ids=[]
        for uid in w.selection_uids:
            element=w.document.GetElement(uid)
            if element is not None:
                ids.append(element.Id)
        if set(uidoc.Selection.GetElementIds())!=set(ids):
            uidoc.Selection.SetElementIds(List[ElementId](ids))


class Handler(IExternalEventHandler):
    __namespace__ = "LowLife.OpeningTasks.Interface_" + api.core.guid().replace("-", "")
    def __init__(self, window):
        self.window=window
    def GetName(self):
        return 'LowLife opening tasks'
    def Execute(self, uiapp):
        w=self.window
        if w.closed or not w.pending:
            return
        action=None
        try:
            if uiapp.ActiveUIDocument is None or uiapp.ActiveUIDocument.Document != w.document:
                forms.alert(tr(u'Вернитесь в модель, для которой открыто окно.',u'Return to the model this window belongs to.'))
                return
            uidoc=uiapp.ActiveUIDocument
            action,rows=w.pending
            manifest.validate_action(w.role,action)
            if action=='refresh':
                w.refresh()
                journal.retry_pending(w)
                return
            if action=='settings':
                cfg.make(w.role,w.document).get_settings_interactive()
                w.refresh()
                return
            settings_form=cfg.make(w.role,w.document)
            settings=cfg.for_document(settings_form.get_settings_silent(),w.document)
            settings['_skipped_issue_fields']=set()
            settings['opening_object_part']=w.object_part
            settings['opening_recipient']='AR' if w.role=='AR' else 'KR'
            if w.role=='AR' and action.startswith('ar_'):
                action=action[3:]
            if action=='box_report':
                from lowlife import box_report, coordination_plans
                with forms.ProgressBar(title=tr(u'Подготовка HTML-отчёта — {value}/{max_value}',
                                                u'Preparing HTML report — {value}/{max_value}'),step=1) as bar:
                    pages,warnings=coordination_plans.report_pages(w.document,settings,bar.update_progress)
                box_report.show(w.document.Title,pages,warnings)
                return
            if action=='project_code' or (w.role=='VIS' and not settings['opening_project']
                                         and not settings.get('opening_project_param')):
                if settings.get('opening_project_param') or (w.document.ProjectInformation.Number or '').strip():
                    forms.alert(tr(u'Шифр берётся из сведений о проекте. Выбрать другой параметр можно в настройках.',
                                   u'Project Information supplies the code. Choose another parameter in Settings.'))
                    return
                code=flow.select_list.show_dropdown(None,title=tr(u'Шифр объекта',u'Project code'),
                    prompt=tr(u'Введите общий шифр для ВИС, АР и КР. Он сохранится только в вашем профиле для этой модели.',
                              u'Enter the shared VIS, AR and KR project code. Saved in your profile for this model only.'),
                    default=settings['opening_project'])
                if code and code.strip():
                    data=parts.store().read()
                    data.setdefault('projects',{})[w.model_uid]=code.strip()
                    parts.store().write(data)
                    w.refresh()
                return
            if not settings['opening_project']:
                if w.role=='VIS':
                    raise ValueError(tr(u'Проверьте параметр шифра объекта в настройках и его значение в сведениях о проекте.',
                                        u'Check the project code parameter in Settings and its value in Project Information.'))
                raise ValueError(tr(u'Откройте «Настройки» и выберите параметр шифра объекта или укажите «Шифр объекта» для пустого номера проекта.',
                                    u'In Settings choose a project code parameter or use Project code if Project Number is empty.'))
            settings_form.require(settings,['opening_project'])
            if action=='summary':
                from lowlife.opening_tasks_summary import show
                show(w.document,settings['opening_project'])
                return
            if action=='change_part':
                flow.change_building_from_table(uidoc,rows,settings,value=w.pending_part)
                w.refresh()
                return
            if action=='delete_boxes':
                flow.delete_boxes_from_list(uidoc,rows)
                w.refresh()
                return
            if action=='vis_plans':
                from lowlife import opening_coordination_kr
                opening_coordination_kr.run(uidoc,settings)
                w.refresh()
                return
            if action in ('box_kr','box_move','box_fix'):
                if action=='box_move':
                    settings_form.require(settings,['opening_json_param','opening_status_param'])
                flow.after_placement(settings,action,rows)
                w.refresh()
                return
            if action=='journal_status':
                journal.show_status(w.document,w.role,settings['opening_project'])
                return
            before_registry=api.core.dumps(store.registry(w.document))
            if action=='parts_refresh':
                if not w.parts_loading:
                    parts.fetch(w,settings)
                return
            if action=='journal_open':
                journal.open_sheet(w.document,w.role,settings['opening_project'])
                return
            if action=='journal_setup':
                journal.setup(w.document,w.role,settings['opening_project'])
                return
            if action=='remark_show':
                from lowlife.opening_tasks_views import show_remark_group
                show_remark_group(uidoc,settings['opening_project'],rows,w.rows)
                return
            if action=='highlight':
                from lowlife.opening_tasks_views import highlight
                highlight(uidoc,w.role,settings['opening_project'],rows,coordination=w.role=='VIS')
                return
            if action in ('comment','agree'):
                flow.review_selection(w.document,w.role,settings,'agreed' if action=='agree' else action,rows)
            elif action in ('kr_plans','kr_sections'):
                from lowlife.opening_tasks_kr_views import build
                from pyrevit import revit, script
                with revit.Transaction(tr(u'Виды контроля КР',u'KR control views')):
                    views=build(w.document,settings['opening_project'],
                                'plans' if action=='kr_plans' else 'sections',
                                [row['record'] for row in rows] if rows else None)
                for view in views:
                    script.get_output().print_md(u'- {}: {}'.format(view.Name,script.get_output().linkify(view.Id)))
                forms.alert(tr(u'Создано/обновлено видов: {}. Ссылки — в окне вывода.',
                               u'Views created/updated: {}. See output links.').format(len(views)))
            elif action=='structures':
                from lowlife.opening_tasks_focus import run
                run(structures=True)
            elif action=='place':
                flow.place_drafts(settings_form,settings)
            elif action=='box_revision':
                settings_form.require(settings,['opening_discipline','opening_json_param','opening_status_param'])
                flow.after_placement(settings,action)
            elif action=='confirm':
                settings_form.require(settings,['opening_json_param'])
                if not rows:
                    raise ValueError(tr(u'Выберите задания для подтверждения.',u'Select tasks to confirm.'))
                flow.confirm(settings,[row['task_id'] for row in rows])
            else:
                if not rows:
                    forms.alert(tr(u'Выберите задания в списке.',u'Select tasks in the list.'))
                    return
                if action=='focus':
                    from lowlife.opening_tasks_focus import focus
                    inst=w.document.GetElement(rows[0]['uid'])
                    if inst is None:
                        raise ValueError(tr(u'Бокс удалён. Обновите список.',u'Box was deleted. Refresh the list.'))
                    from pyrevit import revit
                    with revit.Transaction(tr(u'Просмотр бокса',u'Box preview')):
                        view,crop=focus(w.document,inst)
                    uidoc.ActiveView=view
                    from lowlife.route_preview import zoom_to_fit_points
                    zoom_to_fit_points(uidoc,view,[crop.Min,crop.Max],min_margin_ft=0.0)
                elif w.role in ('KR','AR'):
                    selected=flow.current_records(w.document,settings['opening_project'],w.role,rows)
                    flow.kr(settings,action,selected)
                elif action=='issue':
                    settings_form.require(settings,['opening_discipline','opening_json_param','opening_status_param'])
                    elements=[w.document.GetElement(row['uid']) for row in rows]
                    if any(e is None for e in elements):
                        raise ValueError(tr(u'Часть боксов удалена. Обновите список.',u'Some boxes were deleted. Refresh the list.'))
                    flow.publish(settings,elements)
                elif action=='withdraw':
                    settings_form.require(settings,['opening_json_param'])
                    tasks=store.registry(w.document)['tasks']
                    if any(row['task_id'] not in tasks or tasks[row['task_id']]['status']!='issued' for row in rows):
                        raise ValueError(tr(u'Для отзыва выберите только выданные задания.',u'Select issued tasks only for withdrawal.'))
                    flow.withdraw(settings,[row['task_id'] for row in rows])
            changed=before_registry!=api.core.dumps(store.registry(w.document))
            if changed:
                # A display failure must not prevent journaling a committed release.
                try:
                    w.refresh()
                except Exception as error:
                    w.rows=[]
                    forms.alert(tr(u'Изменения записаны. Обновить список не удалось — {}',
                                   u'Changes saved. Could not refresh the list — {}').format(unicode(error)))
                try:
                    journal.auto_publish(w,settings)
                except Exception:
                    pass  # Journal delivery must not interrupt the engineering workflow.
            else:
                w.refresh()
            if settings['_skipped_issue_fields']:
                w.exchange_hint.Text+=tr(u' Пропущены необязательные поля выпуска — {}. Проверьте настройки.',
                                         u' Optional issue fields skipped — {}. Check settings.').format(
                                             u', '.join(sorted(settings['_skipped_issue_fields'])))
        except Exception as ex:
            if action=='change_part' and not w.closed:
                try:
                    w.refresh()  # restore the cell if the transaction was rejected
                except Exception:
                    pass
            forms.alert(tr(u'Действие не выполнено: {}',u'Action failed: {}').format(unicode(ex)),
                        expanded=traceback.format_exc())
        finally:
            w.finish_action()


class TaskWindow(forms.WPFWindow):
    def __init__(self,role,doc):
        manifest.validate_role(role)
        forms.WPFWindow.__init__(self,u'''<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
            xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Width="1150" Height="720"
            MinWidth="850" MinHeight="500" WindowStartupLocation="CenterScreen">
          <Window.Resources>
            <Style TargetType="Button">
              <Setter Property="FontSize" Value="11"/>
              <Setter Property="Padding" Value="8,3"/>
              <Setter Property="Margin" Value="0,0,5,4"/>
              <Setter Property="MinHeight" Value="24"/>
            </Style>
          </Window.Resources>
          <Grid Margin="12">
            <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>
              <RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
            <TextBlock x:Name="heading" FontSize="16" FontWeight="Bold" Margin="0,0,0,8"/>
            <TabControl x:Name="actions" Grid.Row="1" Margin="0,0,0,8"/>
            <StackPanel Grid.Row="2" Margin="0,0,0,10">
              <WrapPanel x:Name="project_bar" Margin="0,0,0,8">
                <TextBlock x:Name="project_label" VerticalAlignment="Center" Margin="0,0,12,0"/>
                <ComboBox x:Name="part_choice" Width="180" Margin="0,0,12,0"/>
              </WrapPanel>
              <TextBlock x:Name="exchange_hint" TextWrapping="Wrap" Margin="0,0,0,8"/>
              <TextBox x:Name="search" Height="28" Margin="0,0,0,8"/>
              <WrapPanel x:Name="filter_bar">
                <ComboBox x:Name="part_filter" Width="180" Margin="0,0,8,6"/>
                <ComboBox x:Name="state" Width="190" Margin="0,0,8,6"/>
                <ComboBox x:Name="discipline_filter" Width="145" Margin="0,0,8,6"/>
                <ComboBox x:Name="level_filter" Width="170" Margin="0,0,8,6"/>
                <ComboBox x:Name="kind_filter" Width="150" Margin="0,0,8,6"/>
                <ComboBox x:Name="result_filter" Width="220" Margin="0,0,8,6"/>
                <ComboBox x:Name="recipient_filter" Width="145" Margin="0,0,8,6"/>
                <ComboBox x:Name="remark_filter" Width="180" Margin="0,0,8,6"/>
                <ComboBox x:Name="issue_filter" Width="130" Margin="0,0,8,6"/>
                <CheckBox x:Name="show_removed" VerticalAlignment="Center" Margin="0,0,8,6" Visibility="Collapsed"/>
                <CheckBox x:Name="attention" VerticalAlignment="Center" Margin="0,0,8,6"/>
                <Button x:Name="reset" Padding="10,4"/>
              </WrapPanel>
            </StackPanel>
            <DataGrid x:Name="tasks" Grid.Row="3" SelectionMode="Extended" SelectionUnit="FullRow"
                 IsReadOnly="True" AutoGenerateColumns="False" CanUserAddRows="False"
                 CanUserSortColumns="True" CanUserReorderColumns="True"
                 EnableRowVirtualization="True" EnableColumnVirtualization="True"
                 VirtualizingPanel.VirtualizationMode="Recycling"/>
            <ScrollViewer Grid.Row="4" MaxHeight="170" VerticalScrollBarVisibility="Auto"><TextBlock x:Name="details" TextWrapping="Wrap" Margin="0,12,0,0"/></ScrollViewer>
          </Grid>
        </Window>''',literal_string=True)
        self.role,self.document=role,doc
        self.manifest_version=manifest.VERSION
        self.pending=None
        self.pending_part=None
        self.selection_uids=[]
        self.selection_event=None
        self.rendering=False
        self.building_choices=ObservableCollection[String]()
        self.closed=False
        self.rows=[]
        self.object_part=''
        self.project_code=''
        self.model_uid=store.model_id(doc)
        self.parts_loading=False
        self.parts_updating=False
        self.part_choice.SelectionChanged+=self.part_changed
        self.updating=False
        self.visible={}
        self.Title=tr(u'Задания ВИС',u'VIS tasks') if role=='VIS' else tr(u'Задания КР',u'KR tasks') if role=='KR' else tr(u'Задания АР',u'AR tasks')
        purpose=tr(u'Подготовка и выдача заданий',u'Prepare and issue tasks') if role=='VIS' else tr(u'Рассмотрение и создание отверстий',u'Review and create openings')
        self.heading.Text=self.Title+u' — '+purpose+u' | '+doc.Title
        self.heading.ToolTip=tr(u'Обмен: сохраните/синхронизируйте свою модель, обновите связь смежника в Revit, затем нажмите «Обновить обмен». Данные показаны по последней загруженной версии связи.',u'Exchange: save/synchronize your model, reload the other discipline link in Revit, then click Refresh exchange. Results reflect the last loaded link version.')
        self.exchange_text=tr(u'Сохраните или синхронизируйте модель. После обновления RVT-связи нажмите «Обновить обмен».',
                              u'Save or synchronize the model. After reloading the RVT link, click Refresh exchange.')
        if role!='VIS':
            self.part_choice.Visibility=Visibility.Collapsed
        else:
            self.recipient_filter.Visibility=Visibility.Collapsed
            self.show_removed.Visibility=Visibility.Visible
            self.show_removed.ToolTip=tr(u'Показать выданные задания без бокса в модели. История сохраняется до и после отзыва.',
                                         u'Show issued tasks without a box in this model. History remains available after withdrawal.')
        self.filter_controls=[('remark_number',self.remark_filter,tr(u'Все замечания',u'All remarks')),
            ('object_part',self.part_filter,tr(u'Все номера корпусов',u'All building numbers')),
            ('status',self.state,tr(u'Все статусы',u'All statuses')),
            ('discipline',self.discipline_filter,tr(u'Все дисциплины',u'All disciplines')),
            ('level',self.level_filter,tr(u'Все уровни',u'All levels')),
            ('kind',self.kind_filter,tr(u'Все конструкции',u'All hosts')),
            ('issue',self.issue_filter,tr(u'Все выпуски',u'All issues')),
            ('recipient',self.recipient_filter,tr(u'Все получатели',u'All recipients')),
            ('result',self.result_filter,tr(u'Все ответы',u'All responses'))]
        self.attention.Content=tr(u'Требуют внимания',u'Need attention')
        self.reset.Content=tr(u'Сбросить фильтры',u'Reset filters')
        self.search.ToolTip=(tr(u'Поиск по марке на плане, ID бокса, номеру задания, GUID, уровню и размерам',
                                u'Search plan mark, box ID, task number, GUID, level and sizes') if role=='VIS' else
                             tr(u'Поиск по номеру, GUID, модели, уровню и размерам',u'Search number, GUID, model, level and sizes'))
        self.columns=[('ObjectPart',tr(u'Номер корпуса',u'Building number'),100),('Number',tr(u'Задание',u'Task'),150),('Status',tr(u'Статус',u'Status'),170),
            ('Result',tr(u'Ответ получателя',u'Recipient response'),205),
            ('Discussion',tr(u'Последний комментарий',u'Latest comment'),195),
            ('NextAction',tr(u'Что делать',u'Next action'),265),
            ('Recipient',tr(u'Получатель',u'Recipient'),90),('Discipline',tr(u'Дисциплина',u'Discipline'),95),('Model',tr(u'Модель',u'Model'),140),
            ('Level',tr(u'Уровень',u'Level'),120),('Kind',tr(u'Конструкция',u'Host'),100),
            ('Issue',tr(u'Выпуск',u'Issue'),90),('Revision',tr(u'Ревизия',u'Revision'),75),
            ('RemarkNumber',tr(u'Группа замечания',u'Remark group'),140),
            ('ReplyRevision',tr(u'Ревизия ответа',u'Reply revision'),100),
            ('Comment',tr(u'Замечание',u'Comment'),220),
            ('Date',tr(u'Дата выдачи',u'Issue date'),155),('Sizes',tr(u'Размеры, мм',u'Sizes, mm'),150)]
        if role=='VIS':
            self.columns.insert(1,('Position',tr(u'Марка',u'Mark'),150))
        for key,label,width in self.columns:
            if role=='VIS' and key=='Recipient':
                continue
            if role!='VIS' and key=='Result':
                continue  # the receiving team's own decision is already in Status
            if key=='ObjectPart' and role=='VIS':
                column=DataGridTemplateColumn()
                factory=FrameworkElementFactory(clr.GetClrType(ComboBox))
                factory.SetValue(ItemsControl.ItemsSourceProperty,self.building_choices)
                factory.SetValue(Selector.IsSynchronizedWithCurrentItemProperty,False)
                factory.SetValue(ComboBox.IsEditableProperty,True)
                factory.SetValue(ComboBox.IsReadOnlyProperty,True)
                binding=Binding(key)
                binding.Mode=BindingMode.OneWay
                factory.SetBinding(Selector.SelectedItemProperty,binding)
                text_binding=Binding(key)
                text_binding.Mode=BindingMode.OneWay
                factory.SetBinding(ComboBox.TextProperty,text_binding)
                self.part_cell_handler=SelectionChangedEventHandler(self.building_cell_changed)
                factory.AddHandler(Selector.SelectionChangedEvent,self.part_cell_handler)
                template=DataTemplate()
                template.VisualTree=factory
                column.CellTemplate=template
            else:
                column=DataGridTextColumn()
                column.Binding=Binding(key)
            column.Header=label
            column.SortMemberPath=key
            column.Width=DataGridLength(float(width))
            self.tasks.Columns.Add(column)
        if role=='VIS':
            menu=ContextMenu()
            change=MenuItem()
            change.Header=tr(u'Изменить номер корпуса',u'Change building number')
            change.Click+=lambda s,e:self.dispatch('change_part')
            menu.Items.Add(change)
            self.tasks.ContextMenu=menu
            self.tasks.PreviewMouseRightButtonDown+=self.select_context_row
            self.tasks.ToolTip=tr(u'Один щелчок выбирает бокс, двойной открывает его в 3D. Для нескольких строк используйте правую кнопку → «Изменить номер корпуса».',
                                  u'Click to select the box, double-click for 3D. Right-click → Change building number for multiple rows.')
            self.selection_handler=SelectionHandler(self)
            self.selection_event=ExternalEvent.Create(self.selection_handler)
        self.handler=Handler(self)
        self.event=ExternalEvent.Create(self.handler)
        labels=dict(manifest.actions(role))
        labels.update({
            'project_code':tr(u'Шифр объекта',u'Project code'),
            'comment':tr(u'Добавить комментарий',u'Add comment'),
            'summary':tr(u'Сводка РГ и ГИП',u'Lead engineer summary'),
            'remark_show':tr(u'Показать группу',u'Show remark group'),
            'highlight':tr(u'Подсветить на виде',u'Highlight in view'),
            'refresh':tr(u'Обновить обмен',u'Refresh exchange'),
            'settings':tr(u'Настройки',u'Settings'),
            'journal_open':tr(u'Открыть таблицу',u'Open spreadsheet'),
            'journal_status':tr(u'Состояние отправки',u'Send status'),
            'parts_refresh':tr(u'Обновить номера корпусов',u'Refresh building numbers'),
            'journal_setup':tr(u'Подключение таблицы',u'Sheet connection')})
        self.context_buttons={}
        quick=() if role=='VIS' else ('refresh','comment','summary')
        for title,actions in manifest.action_groups(role):
            tab=TabItem()
            tab.Header=tr(title)
            panel=WrapPanel()
            panel.Margin=Thickness(8,6,8,2)
            for action in actions:
                if action in quick:
                    continue
                self.add(action,tr(labels[action]),panel)
            tab.Content=panel
            self.actions.Items.Add(tab)
        self.actions.SelectedIndex=0
        for action in quick:
            self.add(action,labels[action],self.project_bar)
        select_button=Button()
        select_button.Content=tr(u'Выбрать показанные',u'Select visible')
        select_button.Click+=lambda s,e:self.tasks.SelectAll()
        self.filter_bar.Children.Add(select_button)
        self.search.TextChanged+=lambda s,e:self.render()
        for key,control,label in self.filter_controls:
            control.SelectionChanged+=lambda s,e:self.render()
        self.show_removed.Checked+=self.update_filters
        self.show_removed.Unchecked+=self.update_filters
        self.attention.Checked+=lambda s,e:self.render()
        self.attention.Unchecked+=lambda s,e:self.render()
        self.reset.Click+=self.reset_filters
        self.tasks.SelectionChanged+=self.selection_changed
        self.tasks.PreviewMouseLeftButtonUp+=self.row_clicked
        self.tasks.MouseDoubleClick+=self.open_row
        if role=='VIS':
            self.Closing+=self.on_closing
        self.Closed+=self.on_closed
        self.refresh()
        journal.retry_pending(self)

    def load_parts(self):
        self.parts_updating=True
        self.part_choice.Items.Clear()
        values=parts.catalog(self.project_code)
        self.part_choice.IsEnabled=bool(values)
        placeholder=tr(u'Выберите номер корпуса',u'Select building number') if values else tr(u'Без корпуса',u'No building')
        self.part_choice.Items.Add(placeholder)
        for value in list(self.building_choices):
            if value not in values:
                self.building_choices.Remove(value)
        for value in values:
            if value not in self.building_choices:
                self.building_choices.Add(value)
        for value in values:
            self.part_choice.Items.Add(value)
        selected=parts.selection(self.project_code,self.role,self.model_uid)
        self.object_part=selected if selected in values else ''
        self.part_choice.SelectedItem=self.object_part or placeholder
        self.parts_updating=False

    def part_changed(self,sender,event):
        if self.parts_updating:
            return
        selected=unicode(self.part_choice.SelectedItem or '')
        self.object_part=selected if selected in parts.catalog(self.project_code) else ''
        parts.select(self.project_code,self.role,self.model_uid,self.object_part)

    def add(self,action,label,panel):
        button=Button()
        button.Content=label
        button.ToolTip=manifest.action_hint(action)
        button.Click+=lambda s,e,a=action:self.dispatch(a)
        if self.role=='VIS' and action in manifest.VIS_CONTEXT:
            self.context_buttons[action]=button
            button.Visibility=Visibility.Collapsed
        panel.Children.Add(button)

    def dispatch(self,action,rows=None):
        try:
            manifest.validate_action(self.role,action)
        except ValueError as ex:
            forms.alert(unicode(ex))
            return False
        if self.closed or self.pending:
            return False
        self.pending=(action,self.selected_rows() if rows is None else rows)
        try:
            if self.role=='VIS':
                # Keep the window frame movable while Revit owns selection or a dialog.
                self.Content.IsEnabled=False
            else:
                self.IsEnabled=False
                self.Hide()
            if unicode(self.event.Raise()) in ('Accepted','Pending'):
                return True
        except Exception as exc:
            self.finish_action()
            forms.alert(tr(u'Не удалось передать команду в Revit — {}',
                           u'Could not send the command to Revit — {}').format(unicode(exc)))
            return False
        self.finish_action()
        return False

    def finish_action(self):
        self.pending=None
        self.pending_part=None
        if self.closed:
            return
        if self.role=='VIS':
            self.Content.IsEnabled=True
        else:
            self.IsEnabled=True
            ui_theme.apply(self).Show()

    def on_closing(self,sender,event):
        # Do not dispose an ExternalEvent while its handler is queued or running.
        if self.pending:
            event.Cancel=True

    def refresh(self):
        settings=cfg.for_document(cfg.make(self.role,self.document).get_settings_silent(),self.document)
        previous_project=self.project_code
        self.project_code=settings.get('opening_project','')
        self.project_label.Text=tr(u'Объект: {}',u'Project: {}').format(self.project_code or u'—')
        self.load_parts()
        if self.project_code and previous_project!=self.project_code and not self.parts_loading:
            try:
                parts.fetch(self,settings)
            except Exception:
                pass
        registry=store.registry(self.document)
        self.rows=[]
        unloaded=[]
        self.exchange_hint.Text=self.exchange_text if self.project_code else tr(
            u'Укажите шифр объекта на вкладке «Настройки». ВИС, АР и КР должны использовать одинаковый шифр.',
            u'Set the project code in Settings. VIS, AR and KR must use the same code.')
        if self.role=='VIS':
            found=set()
            for inst in FilteredElementCollector(self.document).OfClass(FamilyInstance):
                data=api.metadata(inst)
                if not data or data['owner_uid']!=inst.UniqueId or data.get('recipient','KR')!='KR':
                    continue
                r=registry['tasks'].get(data['task_id'])
                if r and r['project']!=self.project_code:
                    continue
                found.add(data['task_id'])
                self.rows.append(self.row(data['task_id'],inst.UniqueId,r,settings,inst=inst,data=data))
            for tid,r in registry['tasks'].items():
                if tid not in found and r['project']==settings.get('opening_project') and r.get('recipient','KR')=='KR':
                    self.rows.append(self.row(tid,r['owner_uid'],r,settings,True))
        elif settings.get('opening_project'):
            remark_map=remarks.latest_by_task(registry,settings['opening_project'],self.role)
            source_events={}
            own_events=review.events(registry,self.project_code,self.role)
            incoming=api.incoming(self.document,self.project_code,self.role,source_events,unloaded)
            if not incoming:
                self.exchange_hint.Text=tr(u'Нет заданий для этой модели. Проверьте шифр объекта, получателя и загрузку связей ВИС.',
                                           u'No tasks for this model. Check project code, recipient and loaded VIS links.')
            if unloaded:
                self.exchange_hint.Text+=tr(u' Не загружено связей — {}.',u' Unloaded links — {}.').format(len(unloaded))
                self.exchange_hint.ToolTip=u'\n'.join(unloaded)
            else:
                self.exchange_hint.ToolTip=None
            known={api.core.task_key(r):r for r,link in incoming}
            groups={g['id']:g for g in remark_map.values()}
            group_states={gid:remarks.group_state(g,api.core.receipts(registry,self.role),known) for gid,g in groups.items()}
            for r,link in incoming:
                row=self.row(r['task_id'],r['owner_uid'],r,settings)
                state=flow.receipt_state(r,registry,self.document,self.role)
                row['status']=flow.state_label(state)
                row['record']=r
                row['model']=link.Name
                row.update(review.timeline(source_events,own_events,row['key']))
                row['attention']=state not in ('accepted','withdrawn')
                receipt=api.core.receipts(registry,self.role).get(api.core.task_key(r))
                row['reply_revision']=unicode(receipt['revisions'].get(row['key'],'')) if receipt else ''
                row['result']=row['status']
                if state in ('new','changed','agreed'):
                    row['next_action']=tr(u'Проверить и принять или вернуть с замечанием',u'Review and accept or return with a remark')
                elif state=='withdraw_pending':
                    row['next_action']=tr(u'Отработать отзыв',u'Process withdrawal')
                group=remark_map.get(api.core.task_key(r))
                row.update(remark_group_id=group['id'] if group else '',remark_number=group['number'] if group else '',
                           remark_state=remarks.state(r,receipt,group) if group else '',
                           remark_group_state=group_states[group['id']] if group else '')
                row['comment']=group['comment'] if group else receipt.get('comment','') if receipt else ''
                if receipt:
                    prior=api.core.received_task(receipt,r)
                    if prior:
                        row['previous_sizes']=self.sizes(prior['geometry']['size_mm'])
                self.rows.append(row)
        if self.role=='VIS':
            replies=api.recipient_feedback(self.document,settings.get('opening_project'),registry=registry)
            for row in self.rows:
                reply=replies.get(row['key'])
                if reply:
                    needs_attention=row['attention'] or reply['attention']
                    row.update(reply)
                    row['attention']=needs_attention
                    if row['status']==tr(u'Бокс удалён',u'Box deleted'):
                        row['next_action']=tr(u'ВИС: согласовать отзыв задания',u'VIS: agree task withdrawal')
                    elif row['status']==tr(u'Изменено после выдачи'):
                        row['next_action']=tr(u'ВИС: проверить изменения и перевыдать задание',u'VIS: review changes and reissue the task')
        if self.role=='VIS':
            from lowlife.opening_tasks_remark_views import sync
            try:
                sync(self.document,self.project_code,self.rows,registry)
                self.remark_annotation_error=''
            except Exception as ex:
                error=unicode(ex)
                if error!=getattr(self,'remark_annotation_error',''):
                    forms.alert(tr(u'Таблица обновлена, но подписи замечаний не обновлены: {}',
                                   u'The table was refreshed, but remark labels were not updated: {}').format(error),
                                expanded=traceback.format_exc())
                self.remark_annotation_error=error
        for row in self.rows:
            row.setdefault('discussion','')
            row['search_text']=browser.search_text(row)
        if self.role=='VIS':
            removed=sum(1 for row in self.rows if row.get('missing_box'))
            self.show_removed.Content=tr(u'Показать удалённые ({})',u'Show deleted boxes ({})').format(removed)
        self.update_filters()

    def update_filters(self,sender=None,event=None):
        """Keep the full issue list for the journal and rebuild only the displayed scope."""
        if self.updating:
            return
        self.updating=True
        self.list_rows=browser.select_rows(self.rows,include_removed=bool(self.show_removed.IsChecked))
        for key,control,label in self.filter_controls:
            previous=control.SelectedItem
            control.Items.Clear()
            control.Items.Add(label)
            for value in sorted(set(row.get(key,'') for row in self.list_rows)):
                if value:
                    control.Items.Add(value)
            control.SelectedItem=previous if previous in list(control.Items) else label
        self.updating=False
        self.render()

    def row(self,tid,uid,r,settings,missing=False,inst=None,data=None):
        status=(u'Отозвано' if r and r['status']=='withdrawn' else u'Выдано' if r else u'Черновик')
        if inst is None and self.role=='VIS':
            inst=self.document.GetElement(uid)
        if data is None and inst is not None:
            data=api.metadata(inst)
        link=self.document.GetElement(data['host_link_uid']) if data else None
        linked=link.GetLinkDocument() if link else None
        current_geometry=None
        if inst and settings.get('opening_status_param'):
            p=inst.LookupParameter(settings['opening_status_param'])
            if p and p.AsString():
                status=p.AsString()
        if missing:
            status=tr(u'Бокс удалён',u'Box deleted')
        if inst and r and linked is not None:
            try:
                current_geometry=api.host_geometry(inst,data,link)
                if r['status']=='issued' and (
                        (('source_uids' in data or 'source_uids' in r) and api.core.source_ids(r)!=api.core.source_ids(data)) or
                        not api.core.geometry_equal(r['geometry'],current_geometry) or
                        r.get('level')!=data.get('level') or r.get('object_part','')!=data.get('object_part','')):
                    status=u'Изменено после выдачи'
            except Exception:
                if r['status']=='issued':
                    status=tr(u'Нужна проверка геометрии',u'Geometry requires review')
        if inst and r and r['status']=='issued' and linked is None:
            status=tr(u'Связь не загружена',u'Link unloaded')
        raw_status=status
        status=tr(status)
        dimensions=u' × '.join(u'{:.0f}'.format(float(v)) for v in r['geometry']['size_mm']) if r else u'—'
        if current_geometry is not None:
            dimensions=self.sizes(current_geometry['size_mm'])
        elif inst:
            try:
                dimensions=u' × '.join(u'{:.0f}'.format(float(api.boxes.mm(api.read_size(inst,name)))) for name in data['size_params'])
            except Exception:
                pass
        geometry=r['geometry'] if r else None
        resolved_level=(data.get('level') if data else None) if self.role=='VIS' else (r.get('level') if r else None)
        level=None
        if not resolved_level:
            host_doc=linked if self.role=='VIS' and data else self.document
            host_uid=data['host_uid'] if self.role=='VIS' and data else geometry['host_uid'] if geometry else None
            host=host_doc.GetElement(host_uid) if host_doc and host_uid else None
            level=host_doc.GetElement(host.LevelId) if host is not None else None
        kind=geometry['kind'] if geometry else data.get('kind','') if data else ''
        discipline=r.get('discipline','') if r else settings.get('opening_discipline','')
        position=(data or {}).get('coord_position','')
        element_id=unicode(api.boxes._id_int(inst.Id)) if inst is not None else ''
        number=api.core.task_label(discipline,(r or {}).get('task_number'),u'{}-{}'.format(discipline,tid[:8])) if r or not position else ''
        displacement=u'—'
        if inst and r and data:
            if current_geometry is not None:
                try:
                    current=current_geometry['center_mm']
                    displacement=api.core.displacement(current,r['geometry']['center_mm'])
                except Exception:
                    pass
        return dict(missing_box=self.role=='VIS' and missing,position=position,element_id=element_id,
                    remark_group_id='',remark_number='',remark_state='',remark_group_state='',task_id=tid,uid=uid,status=status,record=r,key=browser.row_key(r,tid),displacement=displacement,
                    object_part=(data.get('object_part','') if self.role=='VIS' and data else r.get('object_part','') if r else ''),
                    result='',next_action='',reply_revision='',number=number,recipient=(r.get('recipient','KR') if r else data.get('recipient','KR') if data else 'KR'),discipline=discipline,model=self.document.Title,
                    level=resolved_level['name'] if resolved_level else level.Name if level else u'—',
                    kind=tr(u'Кровля',u'Roof') if (geometry or data or {}).get('host_category')=='roof' else tr(u'Стена',u'Wall') if kind=='wall' else tr(u'Перекрытие',u'Floor') if kind=='floor' else u'—',
                    issue=unicode(r.get('issue_number',r.get('issue_id',''))) if r else '',
                    revision=r['revision'] if r else 0,date=r['issued_at'] if r else '',sizes=dimensions,
                    previous_sizes=self.sizes(r['geometry']['size_mm']) if r else u'—',comment='',
                    attention=missing or raw_status not in (u'Выдано',u'Отозвано'))

    def sizes(self,values):
        return api.core.dimensions(values)

    def open_row(self,sender,event):
        node=event.OriginalSource
        try:
            while node is not None and not isinstance(node,DataGridRow):
                node=VisualTreeHelper.GetParent(node)
        except Exception:
            return
        if node is not None and self.selected_rows():
            event.Handled=True
            column=self.tasks.CurrentCell.Column
            if self.role=='VIS' and column is not None and column.SortMemberPath=='ObjectPart':
                return  # the cell dropdown handles this column
            else:
                self.dispatch('focus' if self.role=='VIS' else 'ar_show' if self.role=='AR' else 'show')

    def select_context_row(self,sender,event):
        row=ItemsControl.ContainerFromElement(self.tasks,event.OriginalSource)
        if isinstance(row,DataGridRow) and not row.IsSelected:
            self.tasks.SelectedItem=row.Item

    def queue_model_selection(self):
        if self.role!='VIS' or self.closed or self.rendering or self.selection_event is None:
            return
        self.selection_uids=[row['uid'] for row in self.selected_rows()]
        self.selection_event.Raise()  # a pending event reads the newest selection

    def row_clicked(self,sender,event):
        row=ItemsControl.ContainerFromElement(self.tasks,event.OriginalSource)
        if isinstance(row,DataGridRow):
            self.queue_model_selection()

    def building_cell_changed(self,sender,event):
        if self.parts_updating or self.rendering or self.pending or self.closed:
            return
        value=unicode(sender.SelectedItem or '')
        item=sender.DataContext
        if item is None or not value or value not in self.building_choices:
            return
        row=self.visible.get(item['Key'])
        if row is None or value==row['object_part']:
            return
        self.tasks.SelectedItem=item
        self.pending_part=value
        if not self.dispatch('change_part',rows=[row]):
            self.pending_part=None
            sender.SelectedItem=row['object_part']

    def selected_rows(self):
        return [self.visible[item['Key']] for item in self.tasks.SelectedItems if item['Key'] in self.visible]

    def reset_filters(self,sender,event):
        self.updating=True
        self.search.Text=''
        for key,control,label in self.filter_controls:
            control.SelectedIndex=0
        self.attention.IsChecked=False
        self.show_removed.IsChecked=False
        self.updating=False
        self.update_filters()

    def render(self):
        if self.updating:
            return
        selected=set(row['key'] for row in self.selected_rows())
        filters={key:unicode(control.SelectedItem) for key,control,label in self.filter_controls if control.SelectedIndex>0}
        visible=browser.select_rows(self.list_rows,filters,self.search.Text,bool(self.attention.IsChecked),include_removed=True)
        table=DataTable()
        table.Columns.Add('Key',String)
        for key,label,width in self.columns:
            table.Columns.Add(key,Int32 if key=='Revision' else String)
        self.visible={row['key']:row for row in visible}
        for row in visible:
            item=table.NewRow()
            item['Key']=row['key']
            if self.role=='VIS':
                item['Position']=row['position']
            for column,key in [('Discussion','discussion'),('ObjectPart','object_part'),('Number','number'),('Status','status'),('Recipient','recipient'),('Discipline','discipline'),('Model','model'),
                               ('Result','result'),('RemarkNumber','remark_number'),('ReplyRevision','reply_revision'),('Comment','comment'),('NextAction','next_action'),
                               ('Level','level'),('Kind','kind'),('Issue','issue'),('Revision','revision'),('Date','date'),('Sizes','sizes')]:
                if key=='revision' and self.role=='VIS' and not row[key]:
                    continue
                item[column]=row[key]
            table.Rows.Add(item)
        self.rendering=True
        try:
            self.tasks.ItemsSource=table.DefaultView
            for item in self.tasks.Items:
                if item['Key'] in selected:
                    self.tasks.SelectedItems.Add(item)
        finally:
            self.rendering=False
        self.show_details()
        if self.selected_rows():
            return
        if self.role=='VIS' and not self.list_rows:
            self.details.Text=tr(u'В модели нет боксов ВИС–КР. Нажмите «Расставить боксы», чтобы создать черновики.',
                                 u'No VIS–KR boxes in this model. Click Place boxes to create drafts.')
            return
        self.details.Text=tr(u'Всего: {}. По фильтрам: {}. Ctrl/Shift — выбор нескольких строк. Фильтры не меняют данные заданий.',
                             u'Total: {}. Filtered: {}. Ctrl/Shift selects multiple rows. Filters do not change task data.').format(len(self.list_rows),len(visible))

    def selection_changed(self,sender,event):
        if event.OriginalSource!=self.tasks or self.rendering:
            return  # ignore SelectionChanged bubbling from a cell ComboBox
        self.queue_model_selection()
        self.show_details()

    def show_details(self):
        rows=self.selected_rows()
        if self.context_buttons:
            visible=manifest.vis_context(rows)
            for key,button in self.context_buttons.items():
                button.Visibility=Visibility.Visible if key in visible else Visibility.Collapsed
        if rows:
            row=rows[0]
            self.details.Text=tr(u'Выбрано: {} | {} | {}\nВыданные / ранее принятые размеры: {} мм → Текущие: {} мм\nСмещение XYZ от выдачи, мм: {}\nGUID: {} | Элемент: {}\nЗамечание получателя: {}',
                                u'Selected: {} | {} | {}\nIssued / previously accepted sizes: {} mm → Current: {} mm\nXYZ movement since issue, mm: {}\nGUID: {} | Element: {}\nRecipient comment: {}').format(
                len(rows),row['position'] or row['number'],row['status'],row['previous_sizes'],row['sizes'],row['displacement'],row['task_id'],row['uid'],row.get('comment','') or u'—')
            if row['element_id']:
                self.details.Text+=tr(u'\nID бокса: {}',u'\nBox ID: {}').format(row['element_id'])
            if row.get('remark_number'):
                self.details.Text+=tr(u'\nГруппа: {} · {}',u'\nGroup: {} · {}').format(row['remark_number'],
                    tr(u'Закрыта',u'Closed') if row.get('remark_group_state')=='closed' else tr(u'На рассмотрении',u'Open'))
            if row.get('history'):
                self.details.Text+=u'\n'+review.history_text(row['history'])
        else:
            self.details.Text=''

    def on_closed(self,sender,event):
        self.closed=True
        key=_WINDOW_KEY+self.role
        if AppDomain.CurrentDomain.GetData(key) is self:
            AppDomain.CurrentDomain.SetData(key,None)
        self.event.Dispose()
        if self.selection_event is not None:
            self.selection_event.Dispose()


def show(role,config_mode=False):
    from pyrevit import revit
    manifest.validate_role(role)
    if config_mode:
        cfg.make(role,revit.doc).get_settings_interactive()
        return
    # Ribbon and personal-panel commands can run in separate IronPython engines.
    key=_WINDOW_KEY+role
    existing=AppDomain.CurrentDomain.GetData(key)
    if existing is not None and existing.pending:
        return
    if existing and not existing.closed and (getattr(existing,'manifest_version',None)!=manifest.VERSION or existing.document!=revit.doc or existing.role!=role):
        existing.Close()
        existing=None
    if existing and not existing.closed:
        if role=='VIS':
            existing.refresh()
        ui_theme.apply(existing).Show()
        existing.Activate()
        return
    window=TaskWindow(role,revit.doc)
    AppDomain.CurrentDomain.SetData(key,window)
    ui_theme.apply(window).Show()
