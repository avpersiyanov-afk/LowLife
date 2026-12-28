"""Native drawing lifecycle and isolation; Revit geometry is verified in Revit."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest


class Event:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def __isub__(self, handler):
        if handler in self.handlers:
            self.handlers.remove(handler)
        return self


class Point:
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z

    def __add__(self, other):
        return Point(self.X+other.X, self.Y+other.Y, self.Z+other.Z)

    def __sub__(self, other):
        return Point(self.X-other.X, self.Y-other.Y, self.Z-other.Z)

    def __mul__(self, scale):
        return Point(self.X*scale, self.Y*scale, self.Z*scale)

    def GetLength(self):
        return (self.X**2+self.Y**2+self.Z**2)**0.5

    def Normalize(self):
        return self*(1/self.GetLength())

    @staticmethod
    def IsWithinLengthLimits(point):
        return True


def adapter():
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes_placement.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))]
    registered, env, alerts, applied = set(), {}, [], []
    table = NS(active=1)
    table.GetActiveWorksetId = lambda: table.active
    table.SetActiveWorksetId = lambda value: setattr(table, 'active', value)
    elements = {'type': NS(Id=10), 'system': NS(Id=20)}
    doc = NS(IsWorkshared=True, IsValidObject=True, IsModifiable=False,
             ActiveView=NS(GenLevel=object()), GetElement=elements.get,
             GetWorksetTable=lambda: table)
    doc.Equals = lambda other: other is doc
    binding = NS(BeforeExecuted=Event())
    uiapp = NS(ActiveAddInId=1, Idling=Event(), Application=NS(DocumentClosing=Event()),
               CreateAddInCommandBinding=lambda command: binding, RemoveAddInCommandBinding=lambda command: None)
    requests = []
    uiapp.PostCommand = requests.append
    uiapp.CanPostCommand = lambda command: True
    uidoc = NS(Application=uiapp)
    registry = NS(RegisterUpdater=lambda updater, doc, optional: registered.add(updater.GetUpdaterId()),
                  AddTrigger=lambda *args: None,
                  IsUpdaterRegistered=lambda identifier, doc: identifier in registered,
                  UnregisterUpdater=lambda identifier, doc: registered.remove(identifier))
    db = NS(IUpdater=object, UpdaterId=lambda *args: 42, UpdaterRegistry=registry,
            BuiltInCategory=int, ElementMulticategoryFilter=lambda cats: cats,
            Element=NS(GetChangeTypeElementAddition=lambda: 'addition'))
    class GenericList:
        def __class_getitem__(cls, key):
            return list
    fb = NS(resolve_workset=lambda doc, name: 2, CURVE_CATS=(1,), FITTING_CATS=(2,),
            in_categories=lambda el, cats: el is not None and el.category in cats,
            connected_curves=lambda el: el.connections, is_duct_type=lambda el: True,
            dimensions=lambda el: (0, 0))
    scope = dict(DB=db, UI=NS(RevitCommandId=NS(LookupPostableCommandId=lambda cmd: cmd),
                             PostableCommand=NS(CreateSimilar='similar')),
                 List=GenericList, UPDATER_GUID='guid', SESSION_KEY='session', SOURCE_KEY='source', copy=copy,
                 fb=fb, core=NS(mounting_section=lambda settings: dict(width=500, height=400)),
                 script=NS(get_envvar=env.get, set_envvar=lambda key, value: env.update({key: value})),
                 forms=NS(alert=alerts.append), tr=lambda ru, en: en, unicode=str)
    exec(compile(tree, str(source), 'exec'), scope)
    prepare = scope['PlacementSession'].prepare
    scope['PlacementSession'].prepare = lambda session: None
    settings = dict(box_type_uid='type', system_type_uid='system', elevation_mm=3000)
    return NS(scope=scope, doc=doc, uiapp=uiapp, uidoc=uidoc, settings=settings,
              registered=registered, env=env, alerts=alerts, table=table, elements=elements,
              requests=requests, applied=applied, prepare=prepare)


def test_native_request_keeps_session_until_idle_then_restores_workset():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    assert a.requests == ['similar']
    assert session.active and a.registered and a.table.active == 2
    assert a.env['session'] is session
    a.settings['elevation_mm'] = 999
    assert session.settings['elevation_mm'] == 3000
    a.doc.IsModifiable = True
    session.on_idle(None, None)
    assert session.active
    a.doc.IsModifiable = False
    session.on_idle(None, None)  # Queued command has not started yet.
    assert session.active
    session.on_begin(None, None)
    session.on_idle(None, NS(SetRaiseWithoutDelay=lambda: None))
    session.on_idle(None, None)
    assert not session.active and not a.registered and a.table.active == 1
    assert not a.uiapp.Idling.handlers and not a.uiapp.Application.DocumentClosing.handlers
    assert a.env['session'] is None
    session.stop()  # Cleanup is idempotent.


def test_workset_selected_by_user_is_preserved():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    a.table.active = 3
    session.stop()
    assert a.table.active == 3


def test_failed_request_cleans_up_registration_and_events():
    a = adapter()
    def fail(element_type):
        raise RuntimeError('request rejected')
    a.uiapp.PostCommand = fail
    with pytest.raises(RuntimeError, match='request rejected'):
        a.scope['start'](a.doc, a.uidoc, a.settings)
    assert not a.registered and a.table.active == 1
    assert not a.uiapp.Idling.handlers and not a.uiapp.Application.DocumentClosing.handlers
    assert a.env['session'] is None


def test_only_new_matching_curves_and_their_fittings_are_processed():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    def curve(uid, type_id=10):
        return NS(UniqueId=uid, category=1, GetTypeId=lambda: type_id)
    own, other, existing = curve('own'), curve('other', 11), curve('existing')
    fitting = NS(UniqueId='fitting', category=2, connections={1: own})
    foreign = NS(UniqueId='foreign', category=2, connections={1: existing})
    a.elements.update(own=own, other=other, fitting=fitting, foreign=foreign)
    session.apply = a.applied.append
    session.process(['fitting', 'other', 'missing', 'foreign', 'own'])
    assert a.applied == [own, fitting]
    assert session.created == {'own', 'fitting'}
    # A later fitting can connect to an earlier session segment.
    session.process(['fitting'])
    assert a.applied[-1] is fitting


def test_errors_are_reported_after_exit_only_for_surviving_elements():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    element = NS(UniqueId='own', category=1, GetTypeId=lambda: 10)
    a.elements['own'] = element
    def fail(el):
        raise ValueError('parameter unavailable')
    session.apply = fail
    session.process(['own'])
    session.errors['deleted'] = 'already undone'
    assert not a.alerts
    session.on_begin(None, None)
    session.starting_idle = False
    session.on_idle(None, None)
    assert len(a.alerts) == 1
    assert 'parameter unavailable' in a.alerts[0] and 'already undone' not in a.alerts[0]


def test_preflight_rejects_missing_type_or_system_and_non_plan():
    for missing in ('type', 'system', 'level'):
        a = adapter()
        if missing == 'level':
            a.doc.ActiveView.GenLevel = None
        else:
            del a.elements[missing]
        with pytest.raises(ValueError):
            a.scope['start'](a.doc, a.uidoc, a.settings)
        assert not a.requests and not a.registered


def test_unavailable_native_command_does_not_leave_handlers():
    a = adapter()
    a.uiapp.CanPostCommand = lambda command: False
    with pytest.raises(ValueError, match='cannot start modeling'):
        a.scope['start'](a.doc, a.uidoc, a.settings)
    assert not a.requests and not a.registered and not a.uiapp.Idling.handlers


def test_seed_is_removed_inside_first_native_transaction():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    a.elements['seed'] = NS(Id=55)
    session.seed_uid = 'seed'
    deleted = []
    a.doc.Delete = deleted.append
    a.doc.IsModifiable = True
    session.remove_seed()
    assert deleted == [55] and session.seed_uid is None


def test_new_curve_receives_section_elevation_system_and_metadata():
    a = adapter()
    session = a.scope['start'](a.doc, a.uidoc, a.settings)
    writes = []
    db, fb = a.scope['DB'], a.scope['fb']
    db.BuiltInParameter = NS(RBS_DUCT_SYSTEM_TYPE_PARAM='system', RBS_OFFSET_PARAM='offset')
    parameters = {'system': NS(AsElementId=lambda: 99),
                  'offset': NS(IsReadOnly=False, AsDouble=lambda: 0,
                               Set=lambda value: writes.append(('offset', value)) or True)}
    fb.size = lambda el, w, h: writes.append(('size', w, h))
    fb.assign_workset = lambda el, ws: writes.append(('workset', ws))
    fb.note = lambda el, settings: writes.append(('note', settings))
    fb.write_data = lambda el, data: writes.append(('data', data))
    element = NS(category=1, get_Parameter=parameters.get,
                 SetSystemType=lambda identifier: writes.append(('system', identifier)))
    session.apply(element)
    assert writes[:4] == [('size', 500, 400), ('system', 20), ('offset', 3000/304.8), ('workset', 2)]
    assert writes[-1][1] == dict(version=1, settings=session.settings)


@pytest.mark.parametrize('config_mode', [False, True])
@pytest.mark.parametrize('accepted', [False, True])
def test_model_settings_ok_starts_with_edited_values_cancel_and_shift_do_not(config_mode, accepted):
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'run']
    function = tree.body[0]
    function.body = [node for node in function.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    saved = dict(box_type_uid='valid', elevation_mm=3000)
    edited = dict(box_type_uid='changed', elevation_mm=4000) if accepted else None
    dialogs, models = [], []
    def show(doc, values=None):
        dialogs.append(values)
        return edited
    scope = dict(EXEC_PARAMS=NS(config_mode=config_mode), cfg=NS(load=lambda: saved),
                 fire_boxes_ui=NS(show=show), draw=lambda doc, uidoc, values: models.append(values))
    exec(compile(tree, str(source), 'exec'), scope)
    scope['run'](object(), object(), 'draw')
    assert dialogs == [None if config_mode else saved]
    assert models == ([edited] if accepted and not config_mode else [])


@pytest.mark.parametrize('action', ['box', 'mark'])
@pytest.mark.parametrize('config_mode,saved_flag,chosen_flag,save_ok,expected', [
    (False, 'Existing flag', None, True, ['trays']),
    (False, '', 'Chosen flag', True, ['parameter', 'save', 'trays']),
    (False, '', None, True, ['parameter']),
    (False, '', 'Chosen flag', False, ['parameter', 'save']),
    (True, '', None, True, ['settings']),
])
def test_enclosure_commands_request_only_missing_parameter(action, config_mode, saved_flag, chosen_flag, save_ok, expected):
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'run']
    function = tree.body[0]
    function.body = [node for node in function.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    saved = dict(box_type_uid='valid', product='OSK', rating=180, inside_flag_param=saved_flag)
    calls = []

    from contextlib import nullcontext

    def choose_flag(doc, checkbox):
        assert checkbox == (action == 'mark')
        calls.append('parameter')
        return chosen_flag

    def show(doc, values=None):
        calls.append('settings')

    def update(values):
        calls.append('save')
        assert values == {'inside_flag_param': chosen_flag}
        return save_ok

    def pick_elements(*args, **kwargs):
        calls.append('trays')
        assert saved['inside_flag_param'] == (saved_flag or chosen_flag)
        assert kwargs['cable_trays_only'] == (action == 'box')
        return []

    scope = dict(EXEC_PARAMS=NS(config_mode=config_mode),
                 cfg=NS(load=lambda: saved, STORE=NS(update=update)),
                 _choose_inside_flag=choose_flag, fire_boxes_ui=NS(show=show), pick=pick_elements,
                 mark_targets=lambda doc, settings, progress, **kwargs: calls.append('scan'),
                 forms=NS(alert=lambda *args: None, ProgressBar=lambda **kw: nullcontext()), tr=lambda ru, en: en,
                 script=NS(get_logger=lambda: NS(exception=lambda: None)))
    exec(compile(tree, str(source), 'exec'), scope)
    scope['run'](object(), object(), action)
    if action == 'mark':
        expected = ['scan' if item == 'trays' else item for item in expected]
    assert calls == expected


@pytest.mark.parametrize('storage,spec,readonly,expected', [
    ('Integer', 'YesNo', False, 1),
    ('Integer', 'Integer', False, 1),
    ('String', 'Text', False, '1'),
    ('Double', 'Number', False, 1.0),
    ('Double', 'Length', False, None),
    ('ElementId', 'Reference', False, None),
    ('String', 'Text', True, None),
])
def test_inside_mark_writes_value_in_parameter_storage_type(storage, spec, readonly, expected):
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    names = {'_inside_mark_value', 'mark'}
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    writes = []
    param = NS(IsReadOnly=readonly, StorageType=storage,
               Definition=NS(GetDataType=lambda: spec),
               Set=lambda value: writes.append(value) or True)
    element = NS(Id=1, LookupParameter=lambda name: param)
    db = NS(StorageType=NS(Integer='Integer', String='String', Double='Double'),
            SpecTypeId=NS(Number='Number'))
    scope = dict(DB=db, eid=int, tr=lambda ru, en: en)
    exec(compile(tree, str(source), 'exec'), scope)
    if expected is None:
        with pytest.raises(ValueError, match='no writable marking parameter'):
            scope['mark'](element, {'inside_flag_param': 'Flag'})
        assert writes == []
    else:
        scope['mark'](element, {'inside_flag_param': 'Flag'})
        assert writes == [expected]
        assert type(writes[0]) is type(expected)


def reusable_adapter():
    a = adapter()
    a.doc.ActiveView.GenLevel = NS(Id=5)
    a.doc.ActiveView.get_Parameter = lambda key: NS(AsElementId=lambda: 7)
    db, fb = a.scope['DB'], a.scope['fb']
    db.BuiltInParameter = NS(RBS_OFFSET_PARAM='offset', RBS_DUCT_SYSTEM_TYPE_PARAM='system', VIEW_PHASE='phase')
    db.ElementId = int
    db.StorageType = NS(String='string')
    fb.note_parameter = lambda el, settings: NS(IsReadOnly=False, StorageType='string')
    element = NS(Id=55, UniqueId='last', category=1, type_id=10, dimensions=(500, 400),
                 ReferenceLevel=NS(Id=5), WorksetId=2, offset=3000/304.8, system=20,
                 DesignOption=None, CreatedPhaseId=7, rise=0, up=1)
    element.GetTypeId = lambda: element.type_id
    element.get_Parameter = lambda key: NS(AsDouble=lambda: element.offset, AsElementId=lambda: element.system)
    element.Location = NS(Curve=NS(GetEndPoint=lambda index: NS(Z=index*element.rise)))
    fb.dimensions = lambda el: el.dimensions
    fb.connectors = lambda el: [NS(CoordinateSystem=NS(BasisY=NS(Z=el.up)))]
    a.elements['last'] = element
    a.env['source'] = 'last'
    a.source = element
    a.selected = []
    a.uiapp.ActiveUIDocument = NS(Selection=NS(SetElementIds=a.selected.append))
    a.session = a.scope['PlacementSession'](a.uiapp, a.doc, a.settings)
    return a


def test_repeated_launch_reuses_source_without_transaction_or_deleting_existing_element():
    a = reusable_adapter()
    # No Transaction/XYZ mocks: reaching the seed path would fail this test.
    a.prepare(a.session)
    assert a.selected == [[55]]
    assert a.session.seed_uid is None
    a.session.stop()
    assert a.elements['last'] is a.source


@pytest.mark.parametrize('reverse', [False, True])
def test_seed_is_outside_current_viewport_and_keeps_configured_elevation(reverse):
    a = adapter()
    a.scope['DB'].XYZ = Point
    a.doc.ActiveView.Id = 3
    a.doc.ActiveView.GenLevel = NS(Elevation=10)
    corners = [Point(0, 0, 0), Point(10, 10, 0)]
    if reverse:
        corners.reverse()
    view = NS(ViewId=3, GetZoomCorners=lambda: corners)
    # A different open view must not determine the sample position.
    a.uiapp.ActiveUIDocument = NS(GetOpenUIViews=lambda: [NS(ViewId=9), view])
    session = a.scope['PlacementSession'](a.uiapp, a.doc, a.settings)
    point = session.seed_origin()
    expected = -20 if reverse else 30
    assert point.X == pytest.approx(expected) and point.Y == pytest.approx(expected)
    assert point.Z == pytest.approx(10+3000/304.8)


def test_missing_viewport_fails_before_creating_sample():
    a = adapter()
    a.doc.ActiveView.Id = 3
    a.uiapp.ActiveUIDocument = NS(GetOpenUIViews=lambda: [])
    session = a.scope['PlacementSession'](a.uiapp, a.doc, a.settings)
    with pytest.raises(ValueError, match='viewport'):
        session.seed_origin()


@pytest.mark.parametrize('change', ['deleted', 'type', 'size', 'level', 'offset', 'workset',
                                    'phase', 'option', 'slope', 'roll', 'inverted', 'system', 'note'])
def test_cached_source_is_revalidated_before_reuse(change):
    a = reusable_adapter()
    if change == 'deleted':
        del a.elements['last']
    elif change == 'type':
        a.source.type_id = 11
    elif change == 'size':
        a.source.dimensions = (600, 400)
    elif change == 'level':
        a.source.ReferenceLevel = NS(Id=6)
    elif change == 'offset':
        a.source.offset += 1
    elif change == 'workset':
        a.source.WorksetId = 3
    elif change == 'phase':
        a.source.CreatedPhaseId = 8
    elif change == 'option':
        a.source.DesignOption = object()
    elif change == 'slope':
        a.source.rise = 1
    elif change == 'roll':
        a.source.up = 0
    elif change == 'inverted':
        a.source.up = -1
        a.scope['fb'].is_duct_type = lambda el: False
    elif change == 'system':
        a.source.system = 21
    elif change == 'note':
        a.scope['fb'].note_parameter = lambda *args: None
    assert a.session.reusable_source() is None


@pytest.mark.parametrize('duct,up,expected', [(True, 1, True), (True, -1, True),
                                             (False, 1, True), (False, -1, False), (True, 0, False)])
def test_native_duct_half_turn_is_symmetric_but_tray_open_side_is_preserved(duct, up, expected):
    a = reusable_adapter()
    a.scope['fb'].is_duct_type = lambda el: duct
    a.source.up = up
    assert (a.session.reusable_source() is a.source) is expected


def test_correct_section_does_not_rewrite_dimensions():
    a = adapter()
    session = a.scope['PlacementSession'](a.uiapp, a.doc, a.settings)
    a.scope['fb'].dimensions = lambda el: (500, 400)
    a.scope['fb'].size = lambda *args: pytest.fail('unnecessary dimension write')
    a.scope['fb'].is_duct_type = lambda el: False
    a.scope['DB'].BuiltInParameter = NS(RBS_OFFSET_PARAM='offset')
    a.scope['fb'].assign_workset = lambda *args: None
    a.scope['fb'].note = lambda *args: None
    a.scope['fb'].write_data = lambda *args: None
    element = NS(category=1, get_Parameter=lambda key: NS(IsReadOnly=False, AsDouble=lambda: 3000/304.8))
    session.apply(element)


def test_mark_targets_whole_model(monkeypatch):
    import sys
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in ('mark_targets', 'nearby_enclosures') or isinstance(node, ast.Assign)
                 and getattr(node.targets[0], 'id', '') == '_BOX_LABELS']

    def tray(key, checked):
        flag = NS(StorageType='int', AsInteger=lambda: checked)
        return NS(Id=key, GetParameters=lambda name: [flag], GetTypeId=lambda: 'tray')

    # 1 partially inside, 2 just touching, 3 far away, 4 already correct,
    # 5 a cable tray used as an enclosure, 6 in an unrelated routing zone.
    trays = [tray(i, i in (2, 3, 4)) for i in range(1, 7)]
    trays[4].GetTypeId = lambda: u'Короб_огнезащитный'
    trays[4].get_BoundingBox = lambda view: NS(Min=0, Max=1)
    zone = NS(Id=7, GetTypeId=lambda: u'Зона прокладки')

    class Collector:
        def __init__(self, doc):
            self.items = []

        def OfCategory(self, cat):
            self.items = {'tray': trays, 'duct': [zone]}.get(cat, [])
            return self

        def WherePasses(self, rule):
            return self

        def WhereElementIsNotElementType(self):
            return self

        def ToElementIds(self):
            return [1, 2, 4, 5]

        def __iter__(self):
            return iter(self.items)

    db = NS(FilteredElementCollector=Collector, StorageType=NS(Integer='int'),
            ElementMulticategoryFilter=list, BoundingBoxIntersectsFilter=tuple,
            Outline=lambda a, b: (a, b), BuiltInCategory='cat')
    scope = dict(DB=db, CURVE_CATS=('duct', 'tray'), FITTING_CATS=('bend', 'elbow'),
                 List={'cat': type('Categories', (list,), {'Add': list.append})}, eid=int, type_label=str, read_data=lambda el: None,
                 in_categories=lambda el, cats: True, resolve_route=lambda curves: ({}, {}),
                 geometry_solids=lambda e: [e.Id], tr=lambda ru, en: en)
    monkeypatch.setitem(sys.modules, 'lowlife.cable_tray', NS(find_trays_and_fittings=lambda doc: trays))
    monkeypatch.setitem(sys.modules, 'lowlife.ss1_easy_settings', NS(is_yes_no_param=lambda p: True))
    monkeypatch.setitem(sys.modules, 'lowlife.opening_tasks_neighbors',
                        NS(overlaps_volume=lambda s, v, retry_scaled=False: retry_scaled and s in (1, 4) and v == 5))
    exec(compile(tree, str(source), 'exec'), scope)
    doc = NS(GetElement=lambda tid: tid)
    settings = {'inside_flag_param': 'Flag'}
    changes = scope['mark_targets'](doc, settings)
    assert [(el.Id, value) for el, value in changes] == [(1, True), (2, False), (3, False)]
    # A missing flag must not block listing. Only cable trays are shown,
    # even if a fitting intersects the same enclosure.
    scope['in_categories'] = lambda el, cats: el.Id != 4
    inside = scope['mark_targets'](doc, {}, list_trays=True)
    assert [el.Id for el, value in inside] == [1]
    scope['in_categories'] = lambda el, cats: True
    assert [el.Id for el, value in scope['mark_targets'](doc, {}, list_trays=True)] == [1, 4]
    # A symbolic cover has no solid. Keep its old flag and check the other trays.
    scope['geometry_solids'] = lambda e: [] if e.Id in (2, 4) else [e.Id]
    changes = scope['mark_targets'](doc, settings)
    assert [(el.Id, value) for el, value in changes] == [(1, True), (3, False)]
    assert [el.Id for el, value in scope['mark_targets'](doc, {}, list_trays=True)] == [1]
    scope['geometry_solids'] = lambda e: []
    with pytest.raises(ValueError, match='Missing enclosure geometry'):
        scope['mark_targets'](doc, settings)
    trays.pop(4)
    with pytest.raises(ValueError, match='No enclosures'):
        scope['mark_targets'](doc, settings)


def test_mark_summary_only_reports_worksharing_conflicts():
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == '_mark_summary']
    messages = []
    scope = dict(forms=NS(alert=messages.append), tr=lambda ru, en: en, unicode=str)
    exec(compile(tree, str(source), 'exec'), scope)
    scope['_mark_summary']([], {'no_geometry': [1971573], 'owned': [8201]})
    assert '1971573' not in messages[0] and '8201' in messages[0]
    assert 'Reload Latest' in messages[0]


def test_enclosed_tray_list_passes_sorted_snapshot_to_window(monkeypatch):
    import sys
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_boxes.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == 'select_enclosed_trays']
    shown = []
    monkeypatch.setitem(sys.modules, 'lowlife.fire_box_tray_window',
                        NS(show=lambda doc, rows: shown.append((doc, rows))))
    scope = dict(eid=int, type_name=lambda el: 'Tray', tr=lambda ru, en: en)
    exec(compile(tree, str(source), 'exec'), scope)
    hits = [(NS(Id=i, UniqueId='uid%d' % i), True) for i in [20, 2, 10]]
    scope['select_enclosed_trays'](NS(Document='source'), hits)
    assert shown == [('source', [(2, 'Tray', 'uid2'), (10, 'Tray', 'uid10'), (20, 'Tray', 'uid20')])]


def test_enclosed_tray_selection_updates_without_closing():
    source = Path(__file__).parents[1] / 'lib/lowlife/fire_box_tray_window.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
                and n.name == '_select')
    scope = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), scope)
    events = []
    window = NS(closed=False, filtering=False, selection_uids=[],
                selection_event=NS(Raise=lambda: events.append(window.selection_uids)))
    grid = NS(SelectedItems=[{'Uid': 'a'}])
    for uid in ('a', 'b'):
        grid.SelectedItems = [{'Uid': uid}]
        scope['_select'](window, grid, None)
    grid.SelectedItems.append({'Uid': 'c'})
    scope['_select'](window, grid, None)
    window.filtering = True
    scope['_select'](window, grid, None)
    window.filtering = False
    window.closed = True
    scope['_select'](window, grid, None)
    assert events == [['a'], ['b'], ['b', 'c']]


def test_okk_worksharing_filter_preserves_flags_and_reports_blocked_ids():
    folder = Path(__file__).parents[1] / 'lib/lowlife'
    scope = dict(eid=int, tr=lambda ru, en: en, unicode=str,
                 WorksharingUtils=NS(GetCheckoutStatus=lambda doc, i: 'busy' if i == 2 else None,
                                     GetModelUpdatesStatus=lambda doc, i: {3: 'deleted', 4: 'updated'}.get(i)),
                 CheckoutStatus=NS(OwnedByOtherUser='busy'),
                 ModelUpdatesStatus=NS(DeletedInCentral='deleted', UpdatedInCentral='updated'))
    for filename, name in [('params.py', 'worksharing_conflict'), ('fire_boxes.py', 'editable_marks')]:
        tree = ast.parse((folder / filename).read_text(encoding='utf-8'))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        exec(compile(ast.Module(body=[node], type_ignores=[]), filename, 'exec'), scope)
    changes = [(NS(Id=i), i != 5) for i in range(1, 6)]
    editable = scope['editable_marks']
    assert editable(NS(IsWorkshared=False), changes) == (changes, {})
    allowed, skipped = editable(NS(IsWorkshared=True), changes)
    assert allowed == [changes[0], changes[4]]
    assert skipped == {'owned': [2], 'deleted': [3], 'updated': [4]}
    assert editable(NS(IsWorkshared=True), changes[1:4]) == ([], skipped)
