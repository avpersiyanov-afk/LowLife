# -*- coding: utf-8 -*-
"""Read-only document adapter. Network calls belong to engineering_client."""
try:
    unicode
except NameError:
    unicode = str

from collections import defaultdict
from lowlife import documentation_mapping as legacy
from lowlife.engineering_client import Cache, choose
from lowlife.engineering_core import Catalog, transfer
from lowlife.element_ids import id_value
from lowlife.settings_core import JsonStore
from lowlife.i18n import tr


from lowlife.engineering_core import SYSTEMS


def describe_type(symbol):
    from lowlife.equipment_tags import _builtin_category
    from lowlife.link_views import safe_name
    cat = symbol.Family.FamilyCategory
    return dict(unique_id=unicode(symbol.UniqueId), category=unicode(_builtin_category(cat) or cat.Name),
                family=unicode(safe_name(symbol.Family)), name=unicode(safe_name(symbol)))


def scan(doc, designation_param=None, parameters=True):
    from Autodesk.Revit.DB import FilteredElementCollector
    from lowlife.scs_settings import list_symbols_by_categories
    from lowlife.wire_catalog import list_key_schedules
    from lowlife.params import get_string_param
    used = set(int(id_value(x.GetTypeId())) for x in
               FilteredElementCollector(doc).WhereElementIsNotElementType())
    types = []
    for symbol in list_symbols_by_categories(doc):
        row = describe_type(symbol)
        row.update(used=int(id_value(symbol.Id)) in used,
                   parameters=sorted(set(unicode(p.Definition.Name) for p in symbol.Parameters if p.Definition)) if parameters else [],
                   designation=unicode(get_string_param(symbol, designation_param) or '') if designation_param else u'')
        types.append(row)
    return dict(types=types, schedules=[unicode(s.name) for s in list_key_schedules(doc)],
                pairs=[legacy.signature(x) for x in legacy.load_rows(doc.Title)])


def local(doc, tool):
    cfg = connection(doc)
    mode = cfg.get(tool, 'legacy')
    if mode == 'legacy' or not cfg.get('project'):
        return None
    if not matches_document(doc, cfg):
        return None
    try:
        data = Cache(cfg['url'], cfg['project']).read()
    except (ValueError, KeyError, IOError):
        return None
    if not data:
        return None
    if cfg.get('model') and data['rows'].get(cfg['model'],{}).get('project')!=cfg['project']:
        return None
    return Context(cfg, data, mode, tool)


class Context(object):
    def __init__(self, cfg, data, mode, tool):
        self.mode, self.tool = mode, tool
        self.catalog = Catalog(data['rows'])
        self.rows = data['rows']
        self.version = data['number']
        self.facts = dict(project=cfg['project'], model=cfg.get('model'),
                          customer=self.rows[cfg['project']].get('customer'))
        code = SYSTEMS.get(tool) or cfg.get('system')
        self.facts['system'] = next((x['id'] for x in self.catalog.by_kind['systems'] if x['code']==code),None)

    def report(self, old, new):
        print(tr(u"Инженерная база · различия", u"Engineering database · differences"))
        print((self.tool, self.version, old, new))

    def identify(self, item):
        return self.catalog.identify(item, self.facts['model'])

    def decisions(self, type_id, mode='build', **extra):
        typ = self.rows[type_id]
        family = self.rows[typ['family']]
        facts = dict(self.facts, model_type=type_id, role=typ.get('role') or family.get('role'),
                     family=family['name'], category=self.rows[family['category']]['code'], name=typ['name'])
        if not facts['role']:
            roles=set(self.rows[p['product']]['role'] for p in self.catalog.by_kind['product_types']
                      if p['active'] and not p.get('conditions') and p['symbol']==type_id)
            if len(roles)==1:
                facts['role']=next(iter(roles))
        facts.update(extra)
        return self.catalog.schematic(facts, mode)

    def audit_selection(self, doc, edition, elements):
        """Keep local IDs for the report. Never send selected model data to the server."""
        inventory = {}
        resolved = {}
        for element in elements:
            if not element.Document.Equals(doc) or element.ViewSpecific or not getattr(element,'Symbol',None):
                raise ValueError('select model instances only')
            symbol = element.Symbol
            if symbol.UniqueId not in resolved:
                ids = self.identify(describe_type(symbol))
                products = []
                if len(ids) == 1:
                    facts = dict(self.facts, model_type=ids[0])
                    products = self.catalog.products(ids[0], facts)
                resolved[symbol.UniqueId] = products[0] if len(products) == 1 else None
            inventory[unicode(id_value(element.Id))] = resolved[symbol.UniqueId]
        if not inventory:
            raise ValueError('empty selection')
        return self.catalog.audit_solution(edition, self.facts, inventory)

    def loaded(self, doc):
        from lowlife.scs_settings import list_symbols_by_categories
        found = defaultdict(list)
        for symbol in list_symbols_by_categories(doc):
            ids = self.identify(describe_type(symbol))
            if len(ids)==1:
                found[ids[0]].append(symbol)
        return dict((k,v[0]) for k,v in found.items() if len(v)==1)

    def parameters(self, mapping, values, direction):
        return [transfer(r,values,direction) for r in self.catalog.by_kind['schematic_parameter_mappings']
                if r['active'] and r['mapping']==mapping and r['direction']==direction]

    def bound_names(self):
        names = defaultdict(lambda: defaultdict(set))
        for row in self.catalog.by_kind['parameter_bindings']:
            project=row.get('project')
            systems=(row.get('attributes') or {}).get('systems')
            if systems and self.tool not in systems:
                continue
            if row['active'] and not row.get('category') and project in (None,self.facts['project']):
                names[row['role']][bool(project)].add(self.rows[row['parameter']]['name'])
        return dict((key,next(iter(values[max(values)]))) for key,values in names.items()
                    if len(values[max(values)])==1)

    def preview_values(self, mapping, element):
        from lowlife.params import get_param_any
        names=self.bound_names()
        values={}
        for uid,name in names.items():
            value=get_param_any(element,name)
            if value is None:
                value=get_param_any(element.Symbol,name)
            if value is not None:
                values[uid]=value
        changes=[]
        for r in self.catalog.by_kind['schematic_parameter_mappings']:
            if r['active'] and r['mapping']==mapping and r['direction']=='forward':
                try:
                    dest,value=transfer(r,values,'forward')
                    changes.append((names[dest],value))
                except (KeyError,ValueError,TypeError,IndexError):
                    changes.append((r['code'],None))
        return changes

    def text_plan(self, source, node, designation=None):
        """Prepare explicit, instance-only text transfers. Never change type parameters."""
        from Autodesk.Revit.DB import StorageType, BuiltInCategory
        if not source.Document.Equals(node.Document) or source.Id==node.Id:
            raise ValueError('document / source')
        if node.Category.BuiltInCategory!=BuiltInCategory.OST_DetailComponents:
            raise ValueError('detail component required')
        models=self.identify(describe_type(source.Symbol))
        nodes=self.identify(describe_type(node.Symbol))
        if len(models)!=1 or len(nodes)!=1:
            raise ValueError('unknown or ambiguous type')
        result=self.decisions(models[0],designation=designation)
        if len(result['matches'])!=1 or result['matches'][0].get('node')!=nodes[0]:
            raise ValueError('unconfirmed or ambiguous mapping')
        mapping=result['matches'][0]['id']
        changes=self.preview_values(mapping,source)
        names=self.bound_names()
        for rule in self.catalog.by_kind['schematic_parameter_mappings']:
            if not rule['active'] or rule['mapping']!=mapping or rule['direction']!='forward':
                continue
            for key in [rule['origin']]+(rule.get('attributes') or {}).get('extra',[]):
                param=names.get(key)
                if not param or len(list(source.GetParameters(param))+list(source.Symbol.GetParameters(param)))!=1:
                    raise ValueError('missing or ambiguous source parameter')
        plan=[]
        seen=set()
        for name,value in changes:
            targets=list(node.GetParameters(name))
            if value is None or name in seen or len(targets)!=1:
                raise ValueError('missing or ambiguous destination')
            seen.add(name)
            target=targets[0]
            if target.IsReadOnly or target.StorageType!=StorageType.String:
                raise ValueError('writable text instance parameter required')
            old=target.AsString() or u''
            if old!=unicode(value):
                plan.append((name,old,unicode(value)))
        return plan

    def apply_text(self,source,node,preview,designation=None):
        """Caller owns the transaction and confirmation. Recheck the plan before writing."""
        from lowlife.params import set_param_text
        if not node.Document.IsModifiable or self.text_plan(source,node,designation)!=preview:
            raise ValueError('stale preview or missing transaction')
        for name,old,value in preview:
            p=list(node.GetParameters(name))[0]
            if not set_param_text(p,value,project_units_only=True):
                raise ValueError('parameter write rejected: '+name)
        return len(preview)

    def documentation(self):
        result = []
        for r in self.catalog.by_kind['legacy_mappings']:
            if (r['active'] and r['project']==self.facts['project'] and
                    (r.get('attributes') or {}).get('model') in (None,self.facts['model'])):
                result.append(r)
        for uid in self.catalog.by_type:
            for rule in self.catalog.by_type[uid]:
                code = rule.get('designation') or (rule.get('attributes') or {}).get('designation')
                if not code or not rule.get('node'):
                    continue
                choices = self.decisions(uid,'check',designation=code)['matches']
                if rule not in choices:
                    continue
                a,b = self.rows[uid], self.rows[rule['node']]
                result.append(dict(enabled=True,designation=code,model_type=a['name'],node_type=b['name'],
                    model_family=self.rows[a['family']]['name'],node_family=self.rows[b['family']]['name']))
        return legacy.approved(result)


def documentation_rules(doc, old):
    ctx = local(doc,'documentation')
    if not ctx:
        return old
    new = ctx.documentation()
    if ctx.mode=='fallback':
        merged = dict(old)
        merged.update(new)
        return merged
    return choose(ctx.mode,old,new,ctx.report)


def scheme(doc, tool, symbols, devices, designation_param=None, context=None):
    from lowlife.params import get_string_param
    ctx = context if context is not None else local(doc,tool)
    if not ctx:
        return symbols,devices
    loaded = ctx.loaded(doc)
    groups = defaultdict(set)
    targets = defaultdict(set)
    for uid in ctx.catalog.by_type:
        if uid not in loaded:
            continue
        code = get_string_param(loaded[uid],designation_param) if designation_param else None
        result = ctx.decisions(uid,designation=code)
        r = result['selected']
        if not r or r.get('node') not in loaded:
            if result['ambiguous']:
                ctx.report(uid,result['matches'])
            continue
        group = (r.get('attributes') or {}).get('category') or ctx.rows[r['node']]['name']
        groups[group].add(int(id_value(loaded[uid].Id)))
        targets[group].add(r['node'])
    new_symbols,new_devices = {},{}
    for group,ids in targets.items():
        if len(ids)!=1:
            ctx.report(group, sorted(ids))
            continue
        new_symbols[group]=loaded[next(iter(ids))]
        new_devices[group]=groups[group]
    if ctx.mode=='fallback':
        merged = dict(symbols)
        existing = dict((k,set(v)) for k,v in devices.items())
        for group,ids in new_devices.items():
            if group in merged and merged[group].Id!=new_symbols[group].Id and existing.get(group,set())-ids:
                continue
            for values in existing.values():
                values.difference_update(ids)
            merged[group]=new_symbols[group]
            existing.setdefault(group,set()).update(ids)
        return merged,existing
    return choose(ctx.mode,(symbols,devices),(new_symbols,new_devices),ctx.report)


def label_values(doc,tag,name):
    """Compare native tag text to one unambiguous instance field, including linked devices."""
    from lowlife.equipment_tags_links import tagged_equipment
    from lowlife.params import get_string_param
    targets=tagged_equipment(doc,tag)
    actual=tag.TagText or u''
    if len(targets)!=1 or targets[0] is None or tag.IsOrphaned:
        return None,actual,'target'
    device=getattr(targets[0],'element',targets[0])
    if len(list(device.GetParameters(name)))!=1:
        return None,actual,'parameter'
    expected=get_string_param(device,name)
    if expected and actual==expected:
        return expected,actual,'ok'
    if expected and expected in actual:
        # A substring is a review hint, never proof of a correct label binding.
        return expected,actual,'contains'
    return expected,actual,'different'


def tags(doc,view,entries,settings,context=None):
    from lowlife.engineering_core import condition
    ctx=context if context is not None else local(doc,'tags')
    if not ctx:
        return entries,settings
    profiles=[p for p in ctx.catalog.by_kind['tag_profiles'] if p['active'] and p['model']==ctx.facts.get('model')]
    if len(profiles)==1:
        candidate=dict(settings)
        for k in ('offset_mm','gap_mm','shelf_mm','cluster_mm','attach_to_family'):
            if profiles[0].get(k) is not None:
                candidate[k]=profiles[0][k]
        settings=choose(ctx.mode,settings,candidate,ctx.report)
    facts=dict(ctx.facts,scale=int(view.Scale),view_kind=unicode(view.ViewType))
    loaded=ctx.loaded(doc)
    selected={}
    for product in ctx.catalog.by_kind['product_types']:
        facts.update(product=product['product'],model_type=product['symbol'])
        if not product['active'] or not condition(product.get('conditions') or {},facts) or product['symbol'] not in loaded:
            continue
        for rule in ctx.catalog.by_kind['equipment_tag_mappings']:
            if not rule['active'] or rule['product']!=product['product'] or not condition(rule.get('conditions') or {},facts):
                continue
            if rule.get('scale') not in (None,view.Scale) or rule.get('view_kind') not in (None,unicode(view.ViewType)):
                continue
            if rule['tag'] in loaded:
                selected.setdefault(loaded[product['symbol']].Id,set()).add(loaded[rule['tag']].Id)
    result=[]
    for el,tag,old in entries:
        choices=selected.get(el.GetTypeId(),set())
        if tag or len(choices)!=1:
            if tag or ctx.mode!='approved':
                result.append((el,tag,old))
            continue
        result.append((el,tag,choose(ctx.mode,old,next(iter(choices)),ctx.report)))
    return result,settings

def parameter_settings(doc, tool, settings):
    """Apply unambiguous project bindings for existing LowLife keys in memory only."""
    from lowlife.fop_catalog import CATALOG
    ctx = local(doc, tool)
    if not ctx:
        return settings
    roles = dict((ctx.rows[k]['code'],name) for k,name in ctx.bound_names().items())
    changes = {}
    for spec in CATALOG:
        if spec.key not in roles or tool not in spec.categories:
            continue
        for key in spec.keys_for(tool):
            if key in settings:
                changes[key]=roles[spec.key]
    if changes:
        prior=dict((k,settings[k]) for k in changes)
        settings.update(choose(ctx.mode,prior,changes,ctx.report))
    return settings

def legend_defaults(doc, saved):
    """Offer defaults for unsaved symbols only. Hand-edited blanks stay blank."""
    ctx=local(doc,'legends')
    if not ctx:
        return saved
    loaded=ctx.loaded(doc)
    groups=defaultdict(set)
    for row in ctx.catalog.by_kind['equipment_schematic_mappings']:
        if not row['active'] or row.get('node') not in loaded:
            continue
        if row.get('project') not in (None,ctx.facts['project']) or row.get('model') not in (None,ctx.facts['model']):
            continue
        groups[row['node']].add(ctx.rows[row['system']]['name'])
    new=dict(saved)
    for member in ctx.catalog.by_kind['legend_members']:
        uid=member['symbol']
        parent=ctx.rows[member['list_id']]
        if not member['active'] or not parent['active'] or parent['model']!=ctx.facts.get('model') or uid not in loaded:
            continue
        label=member.get('label')
        new.setdefault(loaded[uid].UniqueId,dict(label=member['name'] if label is None else label,
                                              systems=member.get('systems') or u''))
    for uid,systems in groups.items():
        new.setdefault(loaded[uid].UniqueId,dict(label=ctx.rows[uid]['name'],systems=u', '.join(sorted(systems))))
    return choose(ctx.mode,saved,new,ctx.report)

def migration_preview(doc, cfg):
    """Resolve legacy numeric IDs only in the explicitly selected source document."""
    from lowlife import scs_settings, skud_settings, sot_settings, fire_alarm_settings
    from lowlife import equipment_tags_settings, ugo_revit, wire_catalog, fop_catalog
    from lowlife.settings_core import read_shared
    if not matches_document(doc, cfg):
        raise ValueError('source document')
    by_id = dict((int(id_value(x.Id)), x) for x in scs_settings.list_symbols_by_categories(doc))
    sources = [('SCS',scs_settings), ('SKUD',skud_settings), ('SOT',sot_settings)]
    settings = {}
    pairs,missing = [],[]
    previous=fire_alarm_settings._current_system
    try:
        for tool,module in sources+[(k,fire_alarm_settings) for k in ('SPS','SOUE','SPA')]:
            if module is fire_alarm_settings:
                module.set_system(tool)
            settings[tool]=module.get_settings_silent()
            nodes=module.get_schematic_category_symbols(doc,settings[tool])
            for category,ids in module.get_schematic_category_device_type_ids(settings[tool]).items():
                for eid in sorted(ids):
                    if eid not in by_id or category not in nodes:
                        missing.append([tool,category])
                        continue
                    pairs.append(dict(system=tool,category=category,
                                      model=describe_type(by_id[eid]),node=describe_type(nodes[category])))
    finally:
        fire_alarm_settings.set_system(previous)
    shared=read_shared()
    roles={}
    for spec in fop_catalog.CATALOG:
        for system in fop_catalog.spec_systems(spec,list(settings)):
            value=fop_catalog.saved_name(spec,[system],settings,shared)
            if value:
                roles.setdefault(spec.key,{})[system]=value
    saved=[]
    for r in legacy.load_rows(doc.Title):
        sig=legacy.signature(r)
        item=dict(zip(legacy.FIELDS,sig))
        item.update(origin=list(r.get('origin') or sig),enabled=bool(r.get('enabled')),signature=list(sig))
        saved.append(item)
    registry=ugo_revit.load(doc)
    legend_types=[describe_type(symbol) for symbol in by_id.values()
                  if unicode(symbol.UniqueId) in registry['rows']]
    return dict(model=cfg['model'],project=cfg['project'],schema='lowlife-1',pairs=pairs,missing=missing,
                parameters=roles,documentation=saved,tags=dict(equipment_tags_settings.load_settings()),
                legends=dict(rows=registry['rows'],groups=registry['groups'],types=legend_types),
                cables=[dict(schedule=unicode(s.name),catalog=True,
                             keys=[unicode(wire_catalog.key_name(x) or '') for x in s.rows])
                        for s in wire_catalog.find_wire_catalogs(doc)])

def connection(doc):
    if not profile_token(doc):
        return {}
    cfg = profile_store(doc).read()
    return cfg if matches_document(doc, cfg) else {}


def profile_token(doc, path=None):
    """Hash the local path by default, or a shared path for cross-model exchange."""
    import ntpath
    from lowlife.datum_filter_presets import document_key
    from lowlife.documentation_history import digest
    if doc is None or getattr(doc,'IsFamilyDocument',False) or getattr(doc,'IsDetached',False):
        return None
    path = document_key(None, path or getattr(doc,'PathName',None))
    if not path or not getattr(doc,'ProjectInformation',None):
        return None
    return digest([unicode(doc.ProjectInformation.UniqueId), ntpath.normcase(ntpath.normpath(path))])


def matches_document(doc, cfg):
    token = profile_token(doc)
    return bool(token and cfg and cfg.get('scope_token') == token and
                cfg.get('document') == unicode(doc.ProjectInformation.UniqueId))


def profile_store(doc):
    token = profile_token(doc)
    if not token:
        raise ValueError('saved project required')
    return JsonStore('LowLifeEngineeringProfile_'+token+'.json',share=False)


def check_options(doc, original):
    from lowlife.engineering_checks import eligible
    from lowlife.documentation_check_core import custom_check_key
    ctx=local(doc,'checks')
    if not ctx:
        return original,None,{}
    available=eligible(ctx.catalog,ctx.facts)
    old=dict((custom_check_key(x.name),x) for x in original)
    new=dict((k,r) for k,(edition,r) in available.items() if r is not None)
    if ctx.mode=='fallback':
        for k,r in old.items():
            new.setdefault(k,r)
            if new[k]!=r:
                ctx.report(r,new[k])
                new[k]=r
                available.pop(k,None)
    chosen=choose(ctx.mode,old,new,ctx.report)
    return sorted(chosen.values(),key=lambda x:x.name.lower()),ctx,available


def findings_payload(ctx, keys, by_check, started):
    from lowlife.link_views import safe_name
    from uuid import uuid4
    rows=[]
    for key in sorted(keys):
        for f in by_check.get(key,[]):
            target=f.target
            value=getattr(f,'observed',f.actual)
            rows.append(dict(key=key,description=unicode(f.detail or u''),
                element_id=int(id_value(target.Id)) if target else None,
                unique_id=unicode(target.UniqueId) if target else u'',
                view_name=unicode(safe_name(f.view)) if f.view else u'',
                sheet=unicode(f.number or u''),expected=unicode(f.expected) if f.expected is not None else None,
                actual=unicode(value) if value is not None else None))
    return dict(token=str(uuid4()),release=ctx.version,model=ctx.facts['model'],
                system=ctx.facts['system'],started=started,keys=sorted(keys),results=rows)

class CableIndex(object):
    """Match approved cable rules to unique Revit key schedule rows without writing."""
    def __init__(self, doc, ctx, system):
        from lowlife import wire_catalog
        self.ctx = ctx
        self.system = system
        self.keys = defaultdict(list)
        self.links = defaultdict(set)
        self.types = {}
        for row in wire_catalog.list_wire_catalog_rows(doc):
            self.keys[wire_catalog.key_name(row)].append(row.Id)
        for link in ctx.catalog.by_kind['cable_catalog_mappings']:
            if link['active'] and link['system'] == system:
                self.links[link['cable']].add(link['schedule_key'])

    def evaluate(self, device, role, circuit=None):
        def unresolved(state):
            return dict(state=state, row=None, selected=None)
        if not role or not self.system:
            return unresolved('context')
        symbol = getattr(device, 'Symbol', None)
        if symbol is None:
            return unresolved('type')
        if symbol.UniqueId not in self.types:
            self.types[symbol.UniqueId] = self.ctx.identify(describe_type(symbol))
        ids = self.types[symbol.UniqueId]
        if len(ids) != 1:
            return unresolved('type')
        facts = dict(self.ctx.facts, system=self.system, model_type=ids[0], connection_role=role)
        if circuit is not None:
            facts['circuit_system'] = unicode(circuit.SystemType)
        products = self.ctx.catalog.products(ids[0], facts)
        if len(products) != 1:
            return unresolved('product')
        result = self.ctx.catalog.cable(products[0], role, facts)
        result['row'] = None
        if result['selected']:
            links = self.links[result['selected']['cable']]
            rows = self.keys[next(iter(links))] if len(links) == 1 else []
            if len(rows) == 1:
                result['row'] = rows[0]
            else:
                result['state'] = 'schedule'
        return result


def cable_selector(doc):
    """Resolve each circuit separately, reusing the catalog index throughout the command."""
    ctx=local(doc,'cables')
    if not ctx:
        return None
    cfg=connection(doc)
    codes=[r['id'] for r in ctx.catalog.by_kind['connection_roles']
           if r['active'] and r['code']==cfg.get('connection_code')]
    role=codes[0] if len(codes)==1 else None
    if not role:
        ctx.report('connection_code',cfg.get('connection_code'))
        if ctx.mode!='approved':
            return None
    system=next((x['id'] for x in ctx.catalog.by_kind['systems']
                 if x['active'] and x['code']==SYSTEMS['SKUD']),None)
    index=CableIndex(doc,ctx,system)
    def pick(device,old,single=True,circuit=None):
        value=index.evaluate(device,role,circuit)['row'] if single else None
        if old!=value:
            ctx.report(old,value)
        if ctx.mode=='compare' or (ctx.mode=='fallback' and value is None):
            return old
        return value
    return pick

def profile_settings(doc,tool,settings):
    ctx=local(doc,tool)
    if not ctx:
        return settings
    try:
        values=ctx.catalog.overrides(connection(doc).get('profile_code'),tool,ctx.facts)
    except ValueError as exc:
        ctx.report(tool,unicode(exc))
        return settings
    if not values:
        return settings
    merged=dict(settings)
    for k,v in values.items():
        if ctx.mode=='fallback' and settings.get(k) is not None:
            continue
        merged[k]=v
    return choose(ctx.mode,settings,merged,ctx.report)

def transfer_batch(doc,ctx,nodes,uid_name,designation_name=None):
    """Resolve sources solely from the diagram's link field, in the same project."""
    from lowlife.params import get_string_param
    from Autodesk.Revit.DB import BuiltInCategory, ViewType
    if not uid_name or ctx.mode!='approved':
        raise ValueError('missing link field or approval')
    result=[]
    seen=set()
    for node in nodes:
        if not node.Document.Equals(doc) or not getattr(node,'Symbol',None) or not node.Category or (
                node.Category.BuiltInCategory!=BuiltInCategory.OST_DetailComponents or
                doc.GetElement(node.OwnerViewId).ViewType!=ViewType.DraftingView):
            raise ValueError('select only diagram nodes')
        if node.UniqueId in seen:
            continue
        seen.add(node.UniqueId)
        if id_value(node.GroupId)!=-1 or len(list(node.GetParameters(uid_name)))!=1:
            raise ValueError('grouped node or ambiguous link')
        uid=get_string_param(node,uid_name)
        source=doc.GetElement(uid) if uid else None
        if not source or not getattr(source,'Symbol',None) or source.UniqueId!=uid or source.ViewSpecific:
            raise ValueError('invalid model link')
        code=get_string_param(source.Symbol,designation_name) if designation_name else None
        changes=ctx.text_plan(source,node,code)
        if any(name==uid_name for name,_,_ in changes):
            raise ValueError('protected link parameter')
        if changes:
            result.append((source.UniqueId,node.UniqueId,code,changes))
    return result


def apply_batch(doc,ctx,nodes,uid_name,designation_name,confirmed):
    if not doc.IsModifiable:
        raise ValueError('missing transaction')
    doc.Regenerate()
    if transfer_batch(doc,ctx,nodes,uid_name,designation_name)!=confirmed:
        raise ValueError('stale preview or missing transaction')
    count=sum(ctx.apply_text(doc.GetElement(source),doc.GetElement(node),changes,code)
              for source,node,code,changes in confirmed)
    doc.Regenerate()
    for source,node,code,changes in confirmed:
        for name,old,value in changes:
            if list(doc.GetElement(node).GetParameters(name))[0].AsString()!=value:
                raise ValueError('readback failed: '+name)
    return count
