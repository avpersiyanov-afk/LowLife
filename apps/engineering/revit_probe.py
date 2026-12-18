# -*- coding: utf-8 -*-
"""MCP run_query with workspace=<repo>/lib. Never submit model metadata to the server."""
from lowlife import engineering_revit as adapter
from lowlife.engineering_checks import eligible
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.element_ids import id_value
from lowlife.cloud_io import dumps_ascii
from pyrevit.api import DB


def verify(doc):
    before=doc.IsModified
    items=list_symbols_by_categories(doc)
    detail=next(s for s in items if s.Family.FamilyCategory.BuiltInCategory==DB.BuiltInCategory.OST_DetailComponents)
    device=next(s for s in items if s.Family.FamilyCategory.CategoryType==DB.CategoryType.Model)
    data={}
    def add(key,entity,**kw):
        data[key]=dict(kw,id=key,entity=entity,status='approved',active=True,code=key)
    add('p','projects')
    add('m','project_models',project='p')
    add('s','systems',name=u'СКУД')
    data['s']['code']=u'СКУД'
    for k,symbol in [('model',device),('node',detail)]:
        item=adapter.describe_type(symbol)
        add(k+'cat','revit_categories',name=item['category'],builtin=item['category'])
        add(k+'fam','revit_families',name=item['family'],category=k+'cat')
        add(k,'revit_family_types',family=k+'fam',name=item['name'])
        add(k+'link','model_family_bindings',model='m',symbol=k,unique_id=item['unique_id'])
    add('pair','equipment_schematic_mappings',model_type='model',node='node',system='s',
        preferred=True,allowed=True,attributes={'category':'test','designation':'TEST'})
    add('check','checks',handler='sheet.parameter',attributes=dict(parameter='Synthetic',scope='sheet',operation='filled'))
    add('rev','check_versions',rule='check',revision=1)
    ctx=adapter.Context(dict(project='p',model='m'),dict(rows=data,number=1),'approved','SKUD')
    symbols,groups=adapter.scheme(doc,'SKUD',{}, {},context=ctx)
    return dict(same=before==doc.IsModified,types=len(items),selected=symbols['test'].Id==detail.Id,
                group=int(id_value(device.Id)) in groups['test'],rules=len(ctx.documentation()),
                checks=len(eligible(ctx.catalog,ctx.facts)),serialized=bool(dumps_ascii(data)))


result=verify(doc)
