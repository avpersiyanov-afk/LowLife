# -*- coding: utf-8 -*-
import pytest
from lowlife.scs_rack_core import (block_count, selected_ports, check_config,
                                  cabinet_choices, access_rows)


def test_outline_only_when_type_missing():
    sizes = [[12, 600, 730, 800], [42, 800, 2055, 1000]]
    loaded = [(42, 800.0, 2055.0, 1000.0, 'a'), (42, 800, 2055, 1000, 'b')]
    assert cabinet_choices(loaded, sizes) == loaded + [(12, 600, 730, 800, None)]
    assert len(cabinet_choices([], sizes * 2)) == 2
    assert cabinet_choices(loaded, []) == loaded


@pytest.mark.parametrize('panel,switch,n,expected', [
    (48, 48, 49, ['patch', 'access', 'patch', 'access']),
    (24, 48, 48, ['patch', 'access', 'patch']),
    (48, 24, 48, ['patch', 'access', 'access']),
    (24, 48, 49, ['patch', 'access', 'patch', 'access', 'patch']),
])
def test_independent_port_capacity(panel, switch, n, expected):
    p = dict(ports=panel, switch_ports=switch, block=['guide', 'patch', 'guide', 'access'])
    assert access_rows(p, n, 42) == [item for role in expected for item in ('guide', role)]


@pytest.mark.parametrize('n, blocks', [(1, 1), (29, 1), (48, 1), (49, 2), (96, 2),
                                       (97, 3), (144, 3), (145, 4), (192, 4)])
def test_blocks(n, blocks):
    assert block_count(n, 48, 4) == blocks


@pytest.mark.parametrize('n', [0, -1, 97, 1.5, True])
def test_invalid_or_overflow(n):
    with pytest.raises(ValueError):
        block_count(n, 48, 2)


def test_weights_and_spare():
    cfg = dict(port_families={u'Один': 1, u'Два': 2, u'Запас': 1},
               reserve_family=u'Запас')
    assert selected_ports([u'Один', u'Два', u'Запас', None, 'other'], cfg) == (3, 1, 2)
    with pytest.raises(ValueError):
        check_config(cfg)


def test_rows_and_clearance():
    from lowlife.scs_rack_core import layout
    cfg = {'sizes': {'ups': 2, 'din': 3}}
    p = dict(ports=48, top=['fan', None], block=['guide', 'patch', 'guide', 'access'],
             bottom=['ups'], rear=['din'], rear_pdu=True)
    rows, free = layout(cfg, p, 14, 49)
    assert free == 2
    assert [slot for role, slot, rear, size in rows if role == 'access'] == [8, 4]
    assert rows[-3:] == [('ups', 0, False, 2), ('din', 0, True, 3), ('pdu', 3, True, 1)]
    with pytest.raises(ValueError):
        layout(cfg, p, 13, 49)  # rear PDU would overlap the DIN enclosure
    p['rear_pdu'] = False
    assert layout(cfg, p, 12, 49)[1] == 0
    with pytest.raises(ValueError):
        layout(cfg, p, 11, 49)


def test_portable_profile():
    from lowlife.scs_rack_core import layout
    p = dict(name=u'Тест', ports=48, prefix='1', top=[], bottom=[],
             block=['guide', 'patch'], rear=[], positions=['rack', 'guide', 'patch'])
    cfg = dict(version=2, profiles=[p], port_families={'spare': 1}, reserve_family='spare',
               rack_family='frame', fields={'units': 'U'}, sizes={'guide': 1},
               catalog={'guide': ['a', 'b'], 'patch': ['c', 'd']}, nested={'other': {}})
    assert layout(check_config(cfg), p, 12, 288)[1] == 0
    with pytest.raises(ValueError):
        layout(cfg, p, 12, 289)
    cfg['profiles'].append(dict(p))
    with pytest.raises(ValueError):
        check_config(cfg)
    cfg['profiles'].pop()
    p['block'].append('missing')
    with pytest.raises(ValueError):
        check_config(cfg)
