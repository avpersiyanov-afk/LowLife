from lowlife.family_adapt_core import missing_ports, SYSTEMS
import pytest


def test_data_counts_only_data():
    assert missing_ports(['PowerCircuit', 'Telephone', 'DataCircuit'], 'Data', 2) == 1
    assert missing_ports(['DataCircuit'] * 4, 'Data', 2) == 0


@pytest.mark.parametrize('system', SYSTEMS)
def test_repeat(system):
    assert missing_ports([], system, 1) == 1
    key = 'DataCircuit' if system == 'Data' else system
    assert missing_ports([key], system, 1) == 0


def test_unsupported_system():
    with pytest.raises(ValueError):
        missing_ports([], 'PowerCircuit', 1)


@pytest.mark.parametrize('detail, expected', [(True, 'Metric Detail Item line based.rft'),
                                               (False, 'Metric Generic Model line based.rft')])
def test_local_and_sibling_template(tmp_path, detail, expected):
    from lowlife.family_adapt_core import template_candidates
    assert template_candidates(str(tmp_path / 'Russian'), detail) == [
        str(tmp_path / 'Russian' / expected), str(tmp_path / 'English' / expected)]


@pytest.mark.parametrize('existing, state', [(None, 'add'), (('abc', True), 'match'),
                                             (('abc', False), 'conflict'),
                                             ((None, True), 'conflict'),
                                             (('other', True), 'conflict')])
def test_shared_parameter_binding(existing, state):
    from lowlife.family_adapt_core import parameter_state
    assert parameter_state(existing, 'abc', True) == state


def test_free_port_fallback(monkeypatch):
    from types import ModuleType, SimpleNamespace
    import sys
    import runpy
    from pathlib import Path

    class SystemType:
        pass

    class Circuit:
        @staticmethod
        def Create(*args):
            if len(args) == 3:
                return None
            port, kind = args
            assert port.ElectricalSystemType == kind
            assert not port.AllRefs and port.MEPSystem is None
            port.MEPSystem = Circuit()
            return port.MEPSystem

    db = ModuleType('Autodesk.Revit.DB')
    db.Domain = SimpleNamespace(DomainElectrical=1)
    db.ElementId = int
    electrical = ModuleType('Autodesk.Revit.DB.Electrical')
    electrical.ElectricalSystem = Circuit
    electrical.ElectricalSystemType = SystemType
    monkeypatch.setitem(sys.modules, db.__name__, db)
    monkeypatch.setitem(sys.modules, electrical.__name__, electrical)
    path = Path(__file__).parents[1] / 'lib/lowlife/electrical_circuits.py'
    module = runpy.run_path(str(path))
    data = SystemType()
    ports = [SimpleNamespace(Domain=1, ElectricalSystemType=t, MEPSystem=None, AllRefs=[])
             for t in (SystemType(), data, data, data)]
    ports[1].AllRefs = [SimpleNamespace(Owner=Circuit())]
    model = SimpleNamespace(ConnectorManager=SimpleNamespace(Connectors=ports))
    doc = SimpleNamespace(GetElement=lambda i: SimpleNamespace(MEPModel=model))
    create = module['_try_create']
    assert create(doc, [1, 2], data, 'Data')[0] is None
    assert create(doc, [1], data, 'Data')[0] is ports[2].MEPSystem
    assert isinstance(ports[2].MEPSystem, Circuit)
    assert create(doc, [1], data, 'Data')[0] is ports[3].MEPSystem
    assert isinstance(ports[3].MEPSystem, Circuit)
    assert create(doc, [1], data, 'Data')[0] is None
    assert not ports[0].MEPSystem and not ports[1].MEPSystem


def test_bundled_route_family_and_filters():
    from pathlib import Path
    from lowlife.family_adapt_core import route_filename
    path = Path(__file__).parents[1] / 'lib/lowlife/assets/LL_Route.rfa'
    assert path.read_bytes()[:8] == bytes.fromhex('d0cf11e0a1b11ae1')
    assert route_filename('', None) == 'LL_Route'
    assert route_filename('Path', 'Data') == 'Path Data LL_Route'
    assert route_filename('Path Data', 'Data') == 'Path Data LL_Route'


def test_route_method_survives_type_rename():
    from types import SimpleNamespace
    from lowlife.scs import detect_cable_type
    for flags, result in [((1, 0, 0), 'Труба'), ((0, 1, 0), 'Лоток'), ((0, 1, 1), 'Короб'), ((1, 0, 0, 1), 'Труба открыто')]:
        values = dict(zip(['LL Circle', 'LL Channel', 'LL Cover', 'LL Exposed'], flags))
        symbol = SimpleNamespace(LookupParameter=lambda n: SimpleNamespace(AsInteger=lambda: values[n]) if n in values else None)
        assert detect_cable_type(SimpleNamespace(Symbol=symbol)) == result
