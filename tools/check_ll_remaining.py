# -*- coding: utf-8 -*-
"""Run in pyRevit CLI. No user model, network, browser or real media key events."""
import os
import sys
import io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_starter_more import check, DB, XYZ, pyrevit, ui_theme, circuit_manager_ui, architecture


def desktop(t):
    from lowlife import media_keys, command_probe as probe, export_watcher
    from lowlife import panel_themes, command_pane, favorites_ui, ribbon_language, i18n
    from pnotes import feedback, core, ui
    t.ActiveUIDocument = t
    t.patch(pyrevit, 'HOST_APP', t)
    t.uiapp = t
    t.windll = t.user32 = t
    t.keybd_event = lambda *args: t.tables.append(args)
    t.patch(media_keys, 'ctypes', t)
    for button, key in [('Previous', 0xb1), ('Next', 0xb0), ('PlayPause', 0xb3),
                        ('VolumeDown', 0xae), ('VolumeUp', 0xaf)]:
        t.run(button, verify=lambda s: t.tables == [(key, 0, 0, 0), (key, 0, 2, 0)])
    t.patch(export_watcher, 'ensure_installed', lambda: None)
    t.patch(probe, 'forms', t)
    t.patch(probe, '_log_path', lambda: os.path.join(t.folder, 'capture.log'))
    t.patch(probe, '_kick_watcher', lambda: 'offline')

    def captured(scope):
        if not probe._subscribed:
            return False
        t.Item = t
        t.Id = 'LL_Export_Test'
        try:
            probe._handler(None, t)
            with io.open(probe._log_path(), encoding='utf-8-sig') as file:
                data = file.read()
            return probe.MARKER in data and t.Id in data
        finally:
            manager = probe._component_manager()
            manager.ItemExecuted -= probe._handler
            probe._subscribed = False
    t.run('CaptureExportCommand', verify=captured)

    t.patch(command_pane, 'switch', lambda *args: None)
    t.patch(panel_themes, 'active_window', lambda: None)
    t.patch(i18n, 'save', lambda lang: lang)
    t.patch(ribbon_language, 'apply_language', lambda lang: t.tables.append(lang))
    t.options['Language'] = lambda values: values[1]
    t.run('Language', verify=lambda s: t.tables == [i18n.LANGUAGES[1]])
    t.patch(favorites_ui.favorites, 'load', lambda: {'panels': [{'title': 'LL Test', 'buttons': []}]})
    for key in ('USER_CONFIG', 'SETTINGS_CACHE', 'NOTES_CACHE', 'QUEUE_FILE', 'STATE_FILE'):
        t.patch(core, key, os.path.join(t.folder, key + '.json'))
    t.patch(core, 'USER_DIR', t.folder)
    core._write_json(core.SETTINGS_CACHE, dict(key_param=core.FILE_KEY))
    t.patch(core, 'is_configured', lambda: True)
    t.patch(core, 'load_config', lambda: dict(url='', token=''))
    t.patch(ui, 'ERROR_LOG', os.path.join(t.folder, 'error.log'))
    t.patch(core, 'send_queue_detached', lambda: None)
    t.patch(ui, '_balloon', lambda *a: None)
    t.patch(ui, 'in_background', lambda *a: None)
    t.patch(feedback, '_load_state', lambda: {})
    t.patch(feedback, 'load_history', lambda: [])
    for module in (ui, feedback, favorites_ui):
        t.patch(module, 'forms', t)

    # Build and lay out real WPF controls. Stop before ShowDialog and Loaded callbacks.
    apply_theme = ui_theme.apply
    def layout(window, *args, **kw):
        from System.Windows import Size
        apply_theme(window, *args, **kw)
        window.Measure(Size(1600, 1000))
        assert window.Content is not None
        t.tables.append(window)
        return t
    t.patch(ui_theme, 'apply', layout)
    t.ShowDialog = lambda: None

    def inspect(scope):
        w = t.tables[-1]
        try:
            if t.key == 'About':
                return bool(w.version_tb.Text)
            if t.key == 'Search':
                w.txtQuery.Text = 'LL'
                w.refresh()
                return 0 < w.lstResults.Items.Count < len(t.entries) and w.btnRun.IsEnabled
            if t.key == 'MyPanels':
                w.add()
                return w.lstButtons.Items.Count == len(w.current_panel()['buttons']) == 1
            if t.key == 'Feedback':
                assert not w.btnSend.IsEnabled
                w.chkConsent.IsChecked = True
                return w.btnSend.IsEnabled and w.cmbPanel.Items.Count > 0
            if t.key == 'NewNote':
                w.txtText.Text = 'LL offline note'
                w.on_save(None, None)
                return core.queue_size() == 1 and w.result
            if t.key == 'Summary':
                return w.notes[0]['text'] == 'LL offline note'
            if t.key == 'Setup':
                w.update_preview()
                return w.cmbKey.Items.Count > 1
            return t.key == 'Greeting' and w.Title == 'LowLife' and w.Content is not None
        finally:
            w.Close()
    for key in ('About', 'Search', 'MyPanels', 'Feedback', 'Greeting', 'NewNote', 'Summary', 'Setup'):
        t.run(key, verify=inspect)


def engineering(t):
    import webbrowser
    from lowlife import engineering_ui as ui, engineering_client as client
    from pnotes import core
    project = '11111111-1111-4111-8111-111111111111'
    cfg = dict(url='http://127.0.0.1:8765', project=project)
    rows = {project: dict(id=project, entity='projects', status='approved')}
    delta = dict(project=project, base=0, number=1, rows=rows, removed=[], digest=client.digest(rows))
    t.patch(ui.adapter, 'connection', lambda doc: cfg)
    t.patch(ui.adapter, 'matches_document', lambda doc, settings: doc == t.doc)
    t.patch(webbrowser, 'open', lambda url: t.tables.append(url))
    t.patch(core, 'run_detached', lambda name, work: work())
    t.patch(client.Transport, 'windows_json', lambda self, url: delta)
    t.run('Engineering', verify=lambda s: t.tables == [cfg['url']])
    t.run('SyncEngineering', verify=lambda s: client.Cache(cfg['url'], project).read()['rows'] == rows)


def managers(t):
    from lowlife import opening_tasks_window as windows
    t.patch(windows.journal, 'retry_pending', lambda *a: None)
    t.patch(windows.parts, 'fetch', lambda *a: None)

    def verify_role(scope):
        w = windows._WINDOWS[role]
        w.search.Text = 'LL filter'
        w.attention.IsChecked = True
        w.reset_filters(None, None)
        return w.role == role and w.actions.Items.Count and not w.search.Text and not w.attention.IsChecked

    for role in ('VIS', 'KR', 'AR'):
        t.run(role + 'Interface', verify=verify_role)
        if role in windows._WINDOWS:
            windows._WINDOWS[role].Close()

    def verify_circuit(scope):
        m = circuit_manager_ui._WINDOWS[load]
        m.circuits.SelectedIndex = 0
        m._circuit_changed()
        assert m.showDevices.IsEnabled and m.showPanel.IsEnabled
        if not load:
            return m.members.Items[0]['Uid'] == t.dev.UniqueId
        m.loads.SelectedIndex = 0
        m._load_details()
        return m.loads.Items.Count > 0 and m._selected()[0].members[0].uid == t.dev.UniqueId

    for load in (False, True):
        t.run('CircuitLoad' if load else 'CircuitManager', verify=verify_circuit)
        if load in circuit_manager_ui._WINDOWS:
            circuit_manager_ui._WINDOWS[load].window.Close()



def links(t):
    from lowlife import link_views, link_views_dialog, link_worksets_dialog, link_worksets
    from lowlife import link_hide, link_hide_settings
    doc = t.doc
    ar = os.path.join(t.folder, 'Shared.rvt')
    architecture(doc.Application, ar, with_tray=True, shared=True)
    with t.Transaction('Load temporary link'):
        path = DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(ar)
        link = DB.RevitLinkType.Create(doc, path, DB.RevitLinkOptions(False))
        instance = DB.RevitLinkInstance.Create(doc, link.ElementId)

    def choose(views, rows, active_view):
        row = next(group[0] for host, group in zip(views, rows) if host.Id == active_view.Id)
        view = row['views'][0]
        t.tables.append(view.Id)
        return [(active_view, [(row['link'], view)])]

    t.patch(link_views_dialog, 'show', choose)
    t.run('LinkViews', verify=lambda s: link_views.current_settings(t.plan, instance).LinkedViewId == t.tables[0])
    t.patch(link_hide_settings.SETTINGS, 'get_settings_interactive',
            lambda: dict(field='type', operator='not_empty', value='', parameter=''))
    door = DB.FilteredElementCollector(instance.GetLinkDocument()).OfCategory(
        DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType().FirstElement()
    t.patch(t, 'PickObjects', lambda *args: [DB.Reference(door).CreateLinkReference(instance)])
    t.GetReferences = lambda: []
    t.SetReferences = lambda refs: t.tables.extend(refs)
    t.CanPostCommand = lambda command: command is not None
    t.PostCommand = lambda command: t.notes.append(command)
    t.run('HideLinkedElements', verify=lambda s: len(t.notes) == 1 and t.tables and all(
        r.ElementId == instance.Id and instance.GetLinkDocument().GetElement(r.LinkedElementId)
        for r in t.tables))
    t.patch(link_worksets_dialog, 'show', lambda rows: [(rows[0], [
        w['id'] for w in rows[0]['worksets'] if w['name'] != 'LL spare'])])
    t.run('LinkWorksets', verify=lambda s: len(s['changed']) == 1 and not s['errors'] and
          any(w['name'] == 'LL spare' and not w['opened'] for w in link_worksets.collect_rows(doc)[0]['worksets']))


def filters(t):
    from lowlife import datum_filter_panel as pane
    with t.Transaction('Test grid'):
        grid = DB.Grid.Create(t.doc, DB.Line.CreateBound(XYZ.Zero, XYZ(20, 0, 0)))
        grid.Name = 'LL-1'

    def create(app, definition):
        t.panel_test = pane.Panel(app, definition)
        return t.panel_test

    def inspect(scope):
        p = t.panel_test
        assert p.groups and p._visible
        p.search_box.Text = 'LL_no_such_name'
        assert not p._visible
        p.search_box.Text = ''
        items = p.groups[0]['items']
        element = t.doc.GetElement(items[0]['id'])
        for show in (False, True):
            changed, skipped = p.api.apply_visibility(t.doc, t.plan, items, show)
            assert changed and not skipped and element.IsHidden(t.plan) != show
        return p._visible and p.view_id == t.plan.Id

    t.patch(pane, 'install', create)
    t.patch(pane, 'DockablePane', t)
    t.PaneExists = lambda key: True
    t.GetDockablePane = lambda key: t
    for key in ('DatumFilter', 'ModelFilter'):
        t.panel_test = None
        t.run(key, verify=inspect)
        if t.panel_test is not None:
            t.panel_test.event.Dispose()


def enclosure(t):
    from lowlife import fire_boxes as fb, fire_boxes_ui, fire_boxes_placement as placement
    t.patch(fb, 'forms', t)
    t.patch(fb, 'script', t)
    t.patch(fire_boxes_ui, 'show', lambda doc, settings: settings)
    t.ActiveAddInId = DB.AddInId(placement.UPDATER_GUID)

    def draw(doc, uidoc, settings):
        session = placement.PlacementSession(t, doc, settings)
        with t.Transaction('Draw enclosure'):
            box = fb.create_curve(doc, session.type, session.system, t.plan.GenLevel.Id,
                                  XYZ(0, 3, 5), XYZ(8, 3, 5), 200., 100.)
            session.apply(box)
        t.tables.append(session.matches_section(box) and box.GetTypeId() == session.type.Id)
    t.patch(placement, 'start', draw)
    t.run('DrawFireBox', verify=lambda s: t.tables == [True])


def export(t):
    from lowlife import view_export
    cfg = dict(folder=t.folder, formats=['PDF'], setups={}, open_folder=False)
    t.patch(view_export.settings, 'load', lambda db: cfg)
    picks = iter([lambda values: values[0], lambda values: [next(x for x in values if x.value.Id == t.plan.Id)]])
    t.options['ExportViews'] = lambda values: next(picks)(values)

    def pdf(scope):
        for folder, dirs, names in os.walk(t.folder):
            for name in names:
                if name.lower().endswith('.pdf'):
                    with open(os.path.join(folder, name), 'rb') as stream:
                        return stream.read(5) == b'%PDF-'
        return False
    t.run('ExportViews', verify=pdf)


def annotations(t):
    from lowlife import selection, select_list, change_clouds_ui
    root = os.path.dirname(os.path.normpath(t.Application.FamilyTemplatePath))
    fd = t.Application.NewFamilyDocument(os.path.join(root, 'English', 'Metric Detail Item.rft'))
    try:
        tx = DB.Transaction(fd, 'Test annotation')
        tx.Start()
        try:
            manager = fd.FamilyManager
            manager.NewType('LL test')
            for name in 'ABCDEF':
                manager.AddParameter(name, DB.GroupTypeId.Data, DB.SpecTypeId.String.Text, name in 'DEF')
            tx.Commit()
        finally:
            tx.Dispose()
        fd.SaveAs(os.path.join(t.folder, 'LL_TEST.rfa'))
        family = fd.LoadFamily(t.doc)
    finally:
        fd.Close(False)
    symbol = next(iter(family.GetFamilySymbolIds()))
    t.settings['LowLifeChangeClouds_settings.json'] = dict(family_name=family.Name, cipher_param='A',
                number_param='B', date_param='C', code_param='D', content_param='E', order_param='F')
    actions = iter([('instance', symbol), None])
    codes = iter(['2', None])
    t.patch(change_clouds_ui, 'show_changes_window', lambda name, rows: next(actions))
    t.options['ChangeClouds'] = lambda values: next(codes)
    t.patch(select_list, 'show_dropdown', lambda *a, **k: 'LL update')
    t.patch(selection, 'pick_point', lambda *a: XYZ(1, 1, 0))

    def verify(scope):
        inst = next(x for x in DB.FilteredElementCollector(t.doc).OfClass(DB.FamilyInstance)
                    if x.GetTypeId() == symbol)
        return [inst.LookupParameter(key).AsString() for key in 'DEF'] == ['2', 'LL update', '1']
    t.run('ChangeClouds', verify=verify)


def writing(t):
    from check_starter_interfaces import offline
    from lowlife import email_tasks_excel, spellcheck_ui
    outputs = []
    t.patch(email_tasks_excel, 'save_tasks', lambda rows, path: outputs.extend(rows))
    t.patch(spellcheck_ui, 'review', lambda proposals, notes: proposals)
    with t.Transaction('Test text'):
        typ = t.doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)
        note = DB.TextNote.Create(t.doc, t.plan.Id, XYZ.Zero, 'Check calbe connection', typ)

    def answer(key, request):
        if key == 'EmailTasks':
            return '{"tasks":[{"email_id":1,"task":"Check cable"}]}'
        assert 'Check calbe connection' in request
        return '{"fixes":[{"id":1,"text":"Check cable connection"}]}'
    offline(t, answer, lambda s: outputs and not s['result'].batch_errors,
            lambda s: s['applied'] and note.Text.strip() == 'Check cable connection')


if __name__ == '__main__' or '__revit__' in globals():
    check(getattr(__revit__, 'Application', __revit__),
          (desktop, engineering, managers, links, filters, enclosure, annotations, writing, export))
