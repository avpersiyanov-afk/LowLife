# -*- coding: utf-8 -*-
"""Revit 2024 smoke test: pyrevit run tools/check_route_load.py --revit=2024."""
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))

from Autodesk.Revit import DB
from lowlife import route_lines_settings as routes
from lowlife.family_adapt_edit import load_route
from lowlife.route_lines import find_route_line_symbols
from lowlife.scs import detect_cable_type


def check(app):
    project = app.NewProjectDocument(DB.UnitSystem.Metric)
    try:
        settings = dict(routes.get_settings_silent())
        settings[routes.family_key('data')] = 'LL Test'
        settings[routes.type_key('data', 'pipe')] = 'LL custom 01'
        settings[routes.type_key('data', 'tray')] = 'LL custom 02'
        settings[routes.type_key('data', 'box')] = 'LL custom 03'
        family, created = load_route(project, 'data', settings)
        assert created
        again, created = load_route(project, 'data', settings)
        assert not created and family.Id == again.Id
        tx = DB.Transaction(project, 'LL test')
        tx.Start()
        try:
            level = DB.Level.Create(project, 0.)
            for index, (role, expected) in enumerate((
                    ('pipe', u'Труба'), ('tray', u'Лоток'), ('box', u'Короб'), ('pipe_open', u'Труба открыто'))):
                matches = find_route_line_symbols(project, settings[routes.type_key('data', role)], 'LL Test')
                assert len(matches) == 1
                symbol = matches[0]
                symbol.Activate()
                axis = DB.Line.CreateBound(DB.XYZ(0, index, 0), DB.XYZ(10, index, 0))
                item = project.Create.NewFamilyInstance(axis, symbol, level, DB.Structure.StructuralType.NonStructural)
                project.Regenerate()
                assert detect_cable_type(item) == expected
        finally:
            tx.RollBack()
    finally:
        project.Close(False)


if __name__ == '__main__' or '__revit__' in globals():
    check(getattr(__revit__, 'Application', __revit__))
    print('LL route load, custom types, repeated load and placement passed')
