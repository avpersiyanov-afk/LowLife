# -*- coding: utf-8 -*-
from lowlife import ar_impact as ai, ar_levels_html


def test_history_z_and_dedup():
    a = dict(id=1, box=[0, 0, 0, 10, 10, 5])
    b = dict(id=1, box=[0, 0, 10, 10, 10, 15])
    snapshot = dict(rows={'L': {'uid': a}})
    index = ai.Changes({'L': [('changed', a, b)]}, snapshot, snapshot)
    assert index.candidates(a['box'], None)[0][3:] == (['history'], False)
    assert index.candidates(b['box'], None)[0][3:] == ([], True)
    assert not index.candidates([0, 0, 6, 10, 10, 7], None)
    assert index.candidates([40]*6, 1)[0][3:] == (['support'], False)
    assert index.candidates([0, 0, 0, 10, 10, 15], 1) == [
        ('L', 0, 'uid', ['support', 'history'], True)]


def test_volume_errors():
    def overlap(a, b, tol):
        return a > tol
    assert ai.check_solids([None], [1], overlap) == 'review'
    assert ai.check_solids([], [1], overlap) == 'review'
    assert ai.check_solids([0, 1e-9], [1], overlap) is None
    assert ai.check_solids([None, 1], [1], overlap) == 'collision'


def test_systems():
    for key, name in ai.SYSTEMS.items():
        assert ai.classify(name, []) == key
    assert ai.classify('abc', [('SPA', 'AB')]) == 'SPA'
    assert ai.classify('abc', [('SPA', 'AB'), ('SOT', 'BC')]) == 'unknown'
    assert ai.classify('', [], True) == 'KNS'


def test_room_hole_and_edge():
    rings = [ai.rectangle([0, 0, 0, 10, 10, 1], 0), ai.rectangle([3, 3, 0, 7, 7, 1], 0)]
    assert ai.room_hit([4, 4, 0, 5, 5, 1], rings) == (0, False)
    assert ai.room_hit([2, 2, 0, 4, 4, 1], rings)[1]


def test_html_copy_and_safe_identity():
    snap = dict(levels=[], level_names={}, time='t')
    html = ar_levels_html.render(snap, snap, {}, impact=dict(rows=[dict(uid='</script>')]))
    assert 'navigator.clipboard' in html and 'window.prompt' in html
    assert 'r.doc,r.link,r.uid' in html and 'statuses.onchange' in html
    assert html.count('</script>') == 1
