# -*- coding: utf-8 -*-
"""Build category tags with an existing native Mark label (Revit 2024)."""
import os
import sys
import traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
from Autodesk.Revit import DB
from lowlife.family_adapt_edit import edit
from lowlife.starter_catalog import TAGS
from lowlife.family_catalog import find_family_by_name


def generate(app):
    folder = os.path.join(ROOT, 'lib', 'lowlife', 'assets', 'tags')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    template = os.path.join(os.path.dirname(os.path.dirname(os.path.normpath(app.FamilyTemplatePath))),
                            'Templates', 'English', 'Electrical-Default_Metric.rte')
    doc = app.NewProjectDocument(template)
    try:
        for category, name in TAGS:
            path = os.path.join(folder, name + u'.rfa')
            if os.path.exists(path):
                continue
            tray = category == 'OST_CableTrayTags'
            source = find_family_by_name(doc, 'M_Cable Tray Size Tag' if tray else 'M_Door Tag')
            if category == 'OST_RoomTags':
                from lowlife.room_tags import get_room_tag_types
                symbols = get_room_tag_types(doc)
                if not symbols:
                    raise ValueError('Missing source room tag')
                source = symbols[0].Family
            fd = doc.EditFamily(source)
            try:
                with edit(fd):
                    if not tray and category != 'OST_RoomTags':
                        fd.OwnerFamily.FamilyCategory = DB.Category.GetCategory(
                            fd, getattr(DB.BuiltInCategory, category))
                    fm = fd.FamilyManager
                    if fm.CurrentType is None:
                        fm.NewType(name)
                    else:
                        fm.RenameCurrentType(name)
                fd.SaveAs(path)
            finally:
                fd.Close(False)
    finally:
        doc.Close(False)


if __name__ == '__main__' or '__revit__' in globals():
    try:
        generate(getattr(__revit__,'Application',__revit__))
        print('Tags built')
    except Exception:
        print(repr(traceback.format_exc()))
        raise
