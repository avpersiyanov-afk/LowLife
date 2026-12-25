# -*- coding: utf-8 -*-
"""Revit 2024 smoke test for shared definitions, binding and RFA import."""
import os
import sys
import tempfile
from Autodesk.Revit import DB
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
from lowlife import fop_catalog as fc, fop_setup as fs, family_adapt_edit as editor


def check(app):
    folder = tempfile.mkdtemp(prefix='LL_Parameters_')
    path = os.path.join(folder, 'test.txt')
    original = fs.connected_path(app)
    project = app.NewProjectDocument(DB.UnitSystem.Metric)
    try:
        assert fs.create_file(path)
        source = fs.open_file(app, path)
        assert source is not None
        rows = [r for r in fc.build_rows(['SCS'], category=fc.DATA)
                if r.key in ('device_address_param', 'designation_param')]
        assert len(rows) == 2
        for row in rows:
            row.Name = 'LL_Test_' + row.key
        off = fs.add_and_bind(project, app, source, 'LL', rows, False)
        assert len(off.skipped) == 2 and not off.successful_keys
        first = fs.add_and_bind(project, app, source, 'LL', rows, True)
        assert len(first.created) == len(first.bound) == len(first.successful_keys) == 2, repr(first.errors)
        second = fs.add_and_bind(project, app, source, 'LL', rows, True)
        assert len(second.already) == 2 and not second.created, repr(second.errors)
        template = os.path.join(os.path.dirname(os.path.normpath(app.FamilyTemplatePath)),
                                'English', 'Metric Generic Model.rft')
        fd = app.NewFamilyDocument(template)
        try:
            with editor.edit(fd):
                fd.OwnerFamily.FamilyCategory = DB.Category.GetCategory(fd, DB.BuiltInCategory.OST_DataDevices)
            choice = dict(rows=rows, group='LL', write_fop=False)
            add = editor.add_catalog_parameters(project, fd, source, choice)
            assert len(add.bound) == 2, repr(add.errors)
            again = editor.add_catalog_parameters(project, fd, source, choice)
            assert len(again.already) == 2 and not again.bound, repr(again.errors)
            for row in rows:
                param = fd.FamilyManager.get_Parameter(row.Name)
                assert param.IsInstance == (row.spec.kind == fc.INSTANCE)
                assert param.GUID == fs.find_definition(source, row.Name)[1].GUID
            extra = next(r for r in fc.build_rows(['SCS'], category=fc.DATA) if r.key == 'nearest_segment_param')
            extra.Name = 'LL_Test_FamilyOnly'
            choice.update(rows=[extra], write_fop=True)
            only = editor.add_catalog_parameters(project, fd, source, choice)
            assert len(only.bound) == len(only.created) == 1, repr(only.errors)
            assert fs.find_binding(project, extra.Name)[0] is None
            extra.Name = 'LL_Test_Incompatible'
            fs.create_definition(source, 'LL', extra.Name, fc.NUMBER)
            invalid = fs.add_and_bind(project, app, source, 'LL', [extra], False)
            assert invalid.errors and not invalid.successful_keys
        finally:
            fd.Close(False)
        other_path = os.path.join(folder, 'other.txt')
        assert fs.create_file(other_path)
        other = fs.open_file(app, other_path)
        fs.create_definition(other, 'LL', rows[0].Name, rows[0].spec.data_type)
        conflict = fs.add_and_bind(project, app, other, 'LL', [rows[0]], False)
        assert conflict.errors and not conflict.successful_keys
        return [len(first.bound), len(second.already), len(add.bound), len(again.already), len(conflict.errors)]
    finally:
        project.Close(False)
        app.SharedParametersFilename = original
        for filename in ('test.txt', 'other.txt'):
            file_path = os.path.join(folder, filename)
            if os.path.isfile(file_path):
                os.remove(file_path)
        os.rmdir(folder)


if __name__ == '__main__' or '__revit__' in globals():
    print(check(getattr(__revit__, 'Application', __revit__)))
