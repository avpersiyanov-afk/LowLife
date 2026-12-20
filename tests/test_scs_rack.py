# -*- coding: utf-8 -*-
import pytest
from lowlife.scs_rack_core import infer_rows, layout
from lowlife.scs_rack_core import (block_count, selected_ports, check_config,
                                  cabinet_choices, access_rows)


def test_learn_paired_banks_resizes_without_moving_power_or_rear():
    roles = ['fan', 'fiber', 'guide', 'patch', 'patch', 'guide', 'access', 'access',
             'guide', 'dist', 'dist']
    rows = [(role, 23 - i, False) for i, role in enumerate(roles)]
    rows.extend([('battery', 0, False), ('ups', 2, False), ('din', 1, True)])
    sizes = dict(battery=2, ups=2, din=3)
    sample = infer_rows(rows, sizes, 24)
    sample.update(ports=48)
    assert sample['group_size'] == 2
    assert sample['after_access'] == ['guide', 'dist', 'dist']
    assert sample['bottom'] == ['battery', 'ups']
    assert sample['rear'] == [None, 'din']
    planned, free = layout(dict(sizes=sizes), sample, 24, 96)
    assert free == 9
    assert set(r[:3] for r in planned) == set(rows)
    more, free = layout(dict(sizes=sizes), sample, 24, 97)
    assert free == 5
    assert [row[0] for row in more][:12] == [
        'fan', 'fiber', 'guide', 'patch', 'patch', 'guide', 'patch',
        'guide', 'access', 'access', 'guide', 'access']
    assert more[-3:] == planned[-3:]
    with pytest.raises(ValueError):
        layout(dict(sizes=sizes), sample, 18, 97)


@pytest.mark.parametrize('observed,group', [
    (['guide', 'patch', 'access'], 0),
    (['guide', 'patch', 'guide', 'access', 'guide', 'patch', 'guide', 'access'], 0),
    (['guide', 'patch', 'guide', 'patch', 'guide', 'access', 'guide', 'access', 'guide'], 1),
])
def test_sample_patterns(observed, group):
    p = infer_rows([(r, 17 - i, False) for i, r in enumerate(observed)], {}, 18)
    p.update(ports=48)
    assert p['group_size'] == group
    assert access_rows(p, 48 * observed.count('patch'), 18) == observed
    scaled = access_rows(p, 144, 18)
    assert scaled.count('patch') == scaled.count('access') == 3
    assert (scaled[-1] == 'guide') == (observed[-1] == 'guide')


def test_invalid_samples():
    for rows in [[('battery', 0, False)], [('patch', 1, False), ('ups', 0, False)],
                 [('patch', 18, False)], [('patch', 5, False), ('fan', 4, False),
                                        ('access', 3, False)]]:
        with pytest.raises(ValueError):
            infer_rows(rows, {'ups': 2}, 18)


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
    for invalid in [dict(heights={'patch': 0}), dict(preferred=[18, 600, 900]),
                    dict(items={'patch': ['no type']})]:
        with pytest.raises(ValueError):
            check_config(dict(cfg, profiles=[dict(p, **invalid)]))
    p['block'].append('missing')
    with pytest.raises(ValueError):
        check_config(cfg)
