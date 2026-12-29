# -*- coding: utf-8 -*-
import pytest
from lowlife import absolute_elevation as ae


@pytest.mark.parametrize('index, text, delta', [
    (0, u'126,500', 350), (1, u'126.500', 450), (2, u'+126,500', 550),
    (0, u'125.950', -200), (1, u' 126,050 ', 0),
])
def test_move_by_reference(index, text, delta):
    marks = (126150., 126050., 125950.)
    assert ae.shift_mm(marks, index, text) == pytest.approx(delta)


def test_negative_and_zero():
    assert ae.shift_mm((0, -100, -200), 2, u'0') == 200
    assert ae.shift_mm((0, -100, -200), 0, u'-0.2') == -200


@pytest.mark.parametrize('value', [u'', u'1,2.3', u'NaN', u'-inf', u'1e400', u'отметка'])
def test_bad_input(value):
    with pytest.raises(ValueError):
        ae.shift_mm((1, 0, -1), 0, value)


def test_shared_extents_are_independent_of_insertion_point():
    class Location(object):
        def GetProjectPosition(self, point):
            return type('Position', (), {'Elevation': point.Z + 410.0})()
    points = [type('Point', (), {'Z': z})() for z in (4., -1., 2., 1.)]
    assert ae.shared_marks(Location(), points) == pytest.approx(
        [414 * 304.8, 411.5 * 304.8, 409 * 304.8])


def test_reject_incomplete_move_and_height_change():
    before = (500, 300, 100)
    ae.check_move(before, (450, 250, 50), -50)
    for after in (before, (450, 300, 150)):
        with pytest.raises(ValueError):
            ae.check_move(before, after, -50)


def test_ok_rechecks_document_and_instance(monkeypatch):
    class View(object):
        Document = object()

    class Instance(object):
        UniqueId = 'original'

    view, instance = View(), Instance()
    preview = ((500, 300, 100), False)
    calls = []
    monkeypatch.setattr(ae, 'selected', lambda _: instance)
    monkeypatch.setattr(ae, 'move', lambda *args: calls.append(args))
    for current, uid in [(None, 'original'), (view, 'different')]:
        with pytest.raises(ValueError):
            ae.apply_request(current, view.Document, uid, 50, preview)
    with pytest.raises(ValueError):
        ae.apply_request(view, object(), 'original', 50, preview)
    ae.apply_request(view, view.Document, 'original', 50, preview)
    monkeypatch.setattr(ae, 'selected', lambda _: None)
    with pytest.raises(ValueError):
        ae.apply_request(view, view.Document, 'original', 50, preview)
    assert calls == [(view.Document, instance, 50, preview)]


def test_read_only_conditions():
    class Document(object):
        IsReadOnly = False

    class GroupId(object):
        Value = -1

    class Instance(object):
        GroupId = None
        Pinned = False
        SuperComponent = None

    instance = Instance()
    instance.GroupId = GroupId()
    doc = Document()
    assert ae.blocked_reason(doc, instance) is None
    for obj, attr, value in [(instance, 'Pinned', True), (doc, 'IsReadOnly', True),
                             (instance, 'SuperComponent', object()), (instance.GroupId, 'Value', 10)]:
        setattr(obj, attr, value)
        assert ae.blocked_reason(doc, instance)
        delattr(obj, attr)
