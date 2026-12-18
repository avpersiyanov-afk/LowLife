# -*- coding: utf-8 -*-
"""Real Revit 2024 integration assertions for the dedicated CLI-created project."""
from Autodesk.Revit import DB
from lowlife import engineering_revit as adapter, equipment_tags, skud_schematic
from lowlife import skud_schematic_sync as sync
from lowlife.skud_schematic_manifest import empty_manifest
from lowlife.element_ids import id_value
from lowlife.params import get_string_param,set_string_param
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.cloud_io import dumps_ascii
from lowlife.link_views import safe_name


ADDRESS=DB.LabelUtils.GetLabelFor(DB.BuiltInParameter.ALL_MODEL_MARK)


def require(ok,reason):
    if not ok:
        raise RuntimeError(reason)


def catalog(doc):
    records={}
    def add(key,entity,**data):
        records[key]=dict(data,id=key,entity=entity,status='approved',active=True,code=key)
    add('project','projects')
    add('model','project_models',project='project')
    add(u'СКУД','systems')
    for symbol in list_symbols_by_categories(doc):
        info=adapter.describe_type(symbol)
        key=info['family']
        if key not in ('LabDevice','LabNode','LabTag'):
            continue
        add(key+'Cat','revit_categories',name=info['category'],builtin=info['category'])
        add(key+'Family','revit_families',name=key,category=key+'Cat')
        add(key,'revit_family_types',family=key+'Family',name=info['name'])
        add(key+'Ref','model_family_bindings',model='model',unique_id=info['unique_id'],symbol=key)
    add('product','equipment',role='reader')
    add('product_type','product_types',product='product',symbol='LabDevice')
    add('tag','equipment_tag_mappings',product='product',tag='LabTag',scale=50)
    add('pair','equipment_schematic_mappings',model_type='LabDevice',node='LabNode',system=u'СКУД',
        project='project',preferred=True,allowed=True,attributes={'category':'reader','designation':'R'})
    for k in ('LabSource','LabTransferred'):
        add(k,'parameter_roles')
        add(k+'def','parameter_definitions',name=ADDRESS if k=='LabSource' else k)
        add(k+'binding','parameter_bindings',parameter=k+'def',role=k,project='project')
    add('copy','schematic_parameter_mappings',mapping='pair',origin='LabSource',destination='LabTransferred',
        operation='template',attributes=dict(template=u'Узел {0}'),direction='forward')
    return adapter.Context(dict(project='project',model='model'),dict(rows=records,number=1),'approved','SKUD')


def check_labels(doc,plan,tags,log):
    require(len(tags)==3,'expected three tags')
    require(not DB.FilteredElementCollector(doc,plan.Id).OfClass(DB.TextNote).GetElementCount(),
            'plan addresses must be native tag labels')
    labels=[]
    for tag in tags:
        expected_value,actual,status=adapter.label_values(doc,tag,ADDRESS)
        require(status=='ok' and expected_value==actual,'label audit')
        require(adapter.label_values(doc,tag,'LabMissing')[2]=='parameter','missing field')
        targets=list(tag.GetTaggedLocalElementIds())
        require(len(targets)==1 and not tag.IsOrphaned,'tag target')
        expected=doc.GetElement(targets[0]).get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).AsString()
        require(expected and tag.TagText==expected and tag.HasLeader,'wrong address label or leader')
        labels.append(tag.TagText)
    log('native labels '+dumps_ascii(sorted(labels)))


def exercise(doc,plan,view,tx,log,export):
    ctx=catalog(doc)
    symbols=ctx.loaded(doc)
    log(sorted(symbols))
    nodes,devices=adapter.scheme(doc,'SKUD',{}, {},context=ctx)
    require(nodes['reader'].Id==symbols['LabNode'].Id,'wrong node')
    cat=skud_schematic.category_of_from_type_map(skud_schematic.invert_category_device_type_ids(devices))
    model=symbols['LabDevice']
    with tx(doc,'Insert synthetic equipment'):
        model.Activate()
        doc.Regenerate()
        items=[]
        for i in range(3):
            el=doc.Create.NewFamilyInstance(DB.XYZ(7*i,0,0),model,plan.GenLevel,DB.Structure.StructuralType.NonStructural)
            require(set_string_param(el,ADDRESS,u'R-0'+str(i+1)),'source')
            items.append(el)
    log('model devices '+str(len(items)))
    cfg=dict(category_of_schematic=lambda el:'reader',schematic_address_param='LabAddress',
             device_marking_param=None,source_uid_param='LabLink',controller_symbol=nodes['reader'],
             pp_group_types_by_name={},category_symbols=nodes,fallback_step_ft=0.075,layout_gap_ft=0.27)
    ctrl=items[0]
    readers=items[1:]
    def desired():
        sig,unknown=skud_schematic.signature_of(readers,cat)
        require(not unknown,'unclassified')
        members=[dict(uid=x.UniqueId,id=int(id_value(x.Id)),category=cat(x),
                      address=get_string_param(x,ADDRESS)) for x in readers]
        return [dict(uid=ctrl.UniqueId,id=int(id_value(ctrl.Id)),address=get_string_param(ctrl,ADDRESS),
                     elevation=0.0,passage_points=[dict(key='entry',signature=sig,uncategorized=0,
                     devices=members,matched_group=None)])]
    state=empty_manifest()
    settings=dict(offset_mm=5.0,gap_mm=3.0,shelf_mm=5.0,cluster_mm=20.0)
    tags=[]
    for i in range(2):
        if i:
            with tx(doc,'Change source'):
                require(set_string_param(readers[0],ADDRESS,u'R-12'),'change source')
            log('before second layout')
            check_labels(doc,plan,[doc.GetElement(uid) for uid in tags],log)
        wanted=desired()
        with tx(doc,'Structure '+str(i)):
            state,report=sync.sync_schematic(doc,view,wanted,state,cfg)
            doc.Regenerate()
        log('structure '+dumps_ascii(report))
        require(report['pp_unchanged' if i else 'pp_created']==1,'repeat')
        require(len(state['line_ids'])==1,'connection')
        members=state['controllers'][ctrl.UniqueId]['passage_points']['entry']['devices']
        current=[doc.GetElement(DB.ElementId(int(members[x.UniqueId]['schematic_id']))) for x in readers]
        if i:
            require(previous==[x.UniqueId for x in current],'duplicate node')
        previous=[x.UniqueId for x in current]
        changes=adapter.transfer_batch(doc,ctx,current,'LabLink')
        log('initial preview '+dumps_ascii(changes))
        require(len(changes)==2-i,'missing preview')
        if not i:
            try:
                with tx(doc,'Stale preview rollback'):
                    require(set_string_param(readers[0],ADDRESS,'STALE'),'failed edit')
                    doc.Regenerate()
                    log('after source edit '+dumps_ascii(adapter.transfer_batch(doc,ctx,current,'LabLink')))
                    adapter.apply_batch(doc,ctx,current,'LabLink',None,changes)
            except ValueError:
                require(get_string_param(readers[0],ADDRESS)=='R-02','rollback failed')
                log('stale preview rejected, source rolled back')
            else:
                raise RuntimeError('stale preview was accepted')
        log('preview '+dumps_ascii(changes))
        with tx(doc,'Confirmed text transfer'):
            writes=adapter.apply_batch(doc,ctx,current,'LabLink',None,changes)
        log('writes '+str(writes))
        require(writes==2-i,'parameter count')
        entries=[(x,None,None) for x in items] if not i else equipment_tags.include_existing_tags(doc,plan,[])
        with tx(doc,'Equipment tags '+str(i)):
            stats=equipment_tags.run(doc,plan,entries,settings,engineering_context=ctx)
        log('tags '+dumps_ascii(stats))
        require(stats['created']==(0 if i else 3) and not stats['failed'],'tags')
        require(not stats['overlaps'] and not stats['crossings'] and not stats['no_bbox'],'layout')
        found=list(DB.FilteredElementCollector(doc,plan.Id).OfClass(DB.IndependentTag))
        if i:
            require(set(tags)==set(x.UniqueId for x in found),'duplicate tags')
        tags=[x.UniqueId for x in found]
        check_labels(doc,plan,found,log)
        if not i:
            export(doc,plan,'Before')
        log('heads '+str([str(x.TagHeadPosition) for x in found]))
    others=other_schemes(doc,view,items,ctx,tx,log)
    from lowlife.sot_schematic import create_room_text
    with tx(doc,'Lab annotations'):
        for node in DB.FilteredElementCollector(doc,view.Id).OfClass(DB.FamilyInstance).ToElements():
            pt=node.Location.Point
            caption=get_string_param(node,'LabTransferred') or get_string_param(node,'LabAddress')
            require(create_room_text(doc,view,caption,pt.X+0.067,pt.Y) is not None,'label')
    return dict(others=others,plan=plan.UniqueId,view=view.UniqueId,items=[x.UniqueId for x in items],tags=tags,nodes=previous,
                lines=[doc.GetElement(DB.ElementId(int(x))).UniqueId for x in state['line_ids']])


def verify(doc,evidence,log):
    view=doc.GetElement(evidence['view'])
    plan=doc.GetElement(evidence['plan'])
    tags=list(DB.FilteredElementCollector(doc,plan.Id).OfClass(DB.IndependentTag))
    check_labels(doc,plan,tags,log)
    require(len(tags)==3 and set(evidence['tags'])==set(x.UniqueId for x in tags),'tag retention')
    require(all(doc.GetElement(x.GetTypeId()).Family.Name=='LabTag' for x in tags),'tag type')
    targets=[doc.GetElement(eid).UniqueId for tag in tags for eid in tag.GetTaggedLocalElementIds()]
    require(sorted(targets)==sorted(evidence['items']),'tag references')
    require(len(evidence['lines'])==1 and all(doc.GetElement(x).OwnerViewId==view.Id for x in evidence['lines']),'connection owner')
    nodes=list(DB.FilteredElementCollector(doc,view.Id).OfClass(DB.FamilyInstance))
    require(len(nodes)==3,'node count')
    require(sorted(get_string_param(n,'LabLink') for n in nodes)==sorted(evidence['items']),'all sources')
    require(sorted(get_string_param(doc.GetElement(x),ADDRESS) for x in evidence['items'])==
            ['R-01','R-03','R-12'],'expected addresses')
    require(len(list(DB.FilteredElementCollector(doc,view.Id).OfClass(DB.CurveElement)))==1,'duplicate lines')
    for node in nodes:
        uid=get_string_param(node,'LabLink')
        require(uid in evidence['items'],'wrong source')
        address=get_string_param(doc.GetElement(uid),ADDRESS)
        require(address==get_string_param(node,'LabAddress'),'address mismatch '+str(address)+' vs '+str(get_string_param(node,'LabAddress')))
        if node.UniqueId in evidence['nodes']:
            require(get_string_param(node,'LabTransferred')==u'Узел '+address,'transfer mismatch')
        log('reopened '+address+' '+str(int(id_value(node.Id))))
    require(len(catalog(doc).documentation())==1,'reverse mapping')
    for name,other in evidence['others'].items():
        drawing=doc.GetElement(other['view'])
        require(all(doc.GetElement(x).OwnerViewId==drawing.Id for x in other['lines']+other['nodes']),name+' view')
        require(sorted(get_string_param(doc.GetElement(x),'LabLink') for x in other['nodes'])==sorted(evidence['items']),name+' links')
    log('verified '+dumps_ascii(evidence))

def other_schemes(doc,view,items,ctx,tx,log):
    from lowlife import sot_schematic as sot, scs_schematic as scs, fire_alarm_schematic as fire
    from lowlife.engineering_core import SYSTEMS
    from collections import OrderedDict
    result={}
    panel=items[0].UniqueId
    outgoing=[x.UniqueId for x in items[1:]]
    for tool in ('SCS','SOT','SPS'):
        code=SYSTEMS[tool]
        records=dict(ctx.rows)
        records[code]=dict(records[u'СКУД'],id=code,code=code)
        records['pair']=dict(records['pair'],system=code)
        trial=adapter.Context(dict(project='project',model='model'),dict(rows=records,number=1),'approved',tool)
        symbols,devices=adapter.scheme(doc,tool,{}, {},context=trial)
        cat=skud_schematic.category_of_from_type_map(skud_schematic.invert_category_device_type_ids(devices))
        with tx(doc,tool+' view'):
            drawing=DB.ViewDrafting.Create(doc,view.GetTypeId())
            drawing.Name='Lab '+tool
            drawing.Scale=1
        state={}
        lines=[]
        rooms=OrderedDict([('Room 01',items[:1]),('Room 02',items[1:])])
        for iteration in range(2):
            unmatched=[]
            with tx(doc,tool+' structure'):
                sot.delete_elements(doc,lines)
                state,_=sot.sync_levels(doc,drawing,['L'],{'L':rooms},{'L':'Lab 01'},symbols,cat,
                                 'LabRoom','LabSource','LabLink',None,5.0,state,unmatched)
                doc.Regenerate()
                if tool=='SCS':
                    lines,_=scs.sync_panel_buses(doc,drawing,state,[],[panel],{panel:set(outgoing+[panel])},{panel:'Lab'})
                elif tool=='SOT':
                    lines=sot.sync_cable_connections(doc,drawing,state,[],panel)
                else:
                    loops=[dict(panel_uid=panel,device_uids=outgoing,branches={})]
                    lines=fire.sync_loop_connections(doc,drawing,[],loops,fire.node_placement_from_state(state))
            actual=list(DB.FilteredElementCollector(doc,drawing.Id).OfClass(DB.FamilyInstance))
            log(tool+' pass '+str(iteration)+' devices '+str(len(actual))+' connections '+str(len(lines)))
            require(not unmatched and len(actual)==len(items) and lines,tool+' incomplete')
            ids=sorted(x.UniqueId for x in actual)
            if iteration:
                require(ids==previous,tool+' replaced nodes')
            previous=ids
        result[tool]=dict(view=drawing.UniqueId,nodes=ids,lines=[
            doc.GetElement(DB.ElementId(int(x))).UniqueId for x in lines])
    return result
