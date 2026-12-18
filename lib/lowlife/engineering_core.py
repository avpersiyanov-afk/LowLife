# -*- coding: utf-8 -*-
"""Portable engineering rules. No document, network or database access."""
try:
    unicode
except NameError:
    unicode = str

from collections import defaultdict
from datetime import date
import re
from lowlife.documentation_check_core import contains
from lowlife.grid_dimensions import matches_mask
from lowlife.text_search import matches


def check_graph(edges):
    links, count = defaultdict(list), defaultdict(int)
    for a, b in edges:
        links[a].append(b)
        count[a] += 0
        count[b] += 1
    queue = [a for a in count if not count[a]]
    while queue:
        for b in links[queue.pop()]:
            count[b] -= 1
            if not count[b]:
                queue.append(b)
    if any(count.values()):
        raise ValueError("cycle")


SYSTEMS = {'SCS': u'СКС', 'SKUD': u'СКУД', 'SOT': u'СОТ', 'SPS': u'СПС'}
OPERATIONS = ('copy', 'join', 'split', 'template', 'convert', 'lookup', 'sum')


def transfer(rule, values, direction):
    """Return a proposed (destination, value), never write to Revit."""
    if direction != rule['direction'] or rule['status'] != 'approved' or not rule.get('active',True):
        return None
    opts = rule.get('attributes') or {}
    args = [values[k] for k in [rule['origin']] + opts.get('extra', [])]
    first = args[0]
    op = rule['operation']
    if op == 'copy':
        value = first
    elif op == 'join':
        value = opts.get('separator', u' ').join(map(unicode, args))
    elif op == 'split':
        value = unicode(first).split(opts['separator'])[opts['index']]
    elif op == 'template':
        value = opts['template']
        for i, arg in enumerate(args):
            value = value.replace(u'{' + unicode(i) + u'}', unicode(arg))
    elif op == 'convert':
        value = float(first) * float(opts['factor'])
    elif op == 'lookup':
        value = opts['lookup'][unicode(first)]
    elif op == 'sum':
        value = sum(map(float, args))
    else:
        raise ValueError(op)
    return rule['destination'], value



SCOPES = ('corporate', 'customer', 'project', 'model', 'local')
KINDS = ('identify','classify','allow','build','transfer','check','suggest')


def condition(expr, facts, depth=0):
    """Bounded boolean tree. Regex permits literals, anchors, dot and character escapes only."""
    if depth > 12 or not isinstance(expr, dict) or len(expr)>64:
        raise ValueError('condition')
    results = []
    for key, wanted in expr.items():
        if key in ('AND','OR'):
            if not isinstance(wanted,list) or not 1<=len(wanted)<=64:
                raise ValueError(key)
            values = [condition(x,facts,depth+1) for x in wanted]
            results.append(all(values) if key=='AND' else any(values))
        elif key=='NOT':
            results.append(not condition(wanted,facts,depth+1))
        elif isinstance(wanted,dict):
            if len(wanted)!=1:
                raise ValueError('operator')
            op, pattern = next(iter(wanted.items()))
            text = unicode(facts.get(key,u''))
            if not isinstance(pattern,type(u'')) and not isinstance(pattern,str):
                raise ValueError('pattern')
            if not pattern or len(pattern)>128:
                raise ValueError('pattern length')
            if op=='regex':
                if re.search(r'[*+?{}()\[\]|]|\\(?![dsw.])',pattern):
                    raise ValueError('restricted regex')
                hit = bool(re.search(pattern,text,re.UNICODE))
            elif op=='mask':
                if pattern.count('*')>2 or '[' in pattern:
                    raise ValueError('mask')
                hit = matches_mask(text,pattern)
            elif op=='keyword':
                hit = contains(text,pattern)
            else:
                raise ValueError('operator')
            results.append(key in facts and len(text)<=1024 and hit)
        else:
            results.append(key in facts and facts[key]==wanted and
                           isinstance(wanted,bool)==isinstance(facts[key],bool))
    return all(results)


def resolve(rows, facts, mode='build'):
    if mode not in ('build','check'):
        raise ValueError(mode)
    hits, skipped, hidden = [], {}, set()
    rows=list(rows)
    parents=dict((r['id'],r['overrides']) for r in rows if r.get('overrides'))
    today = facts.get('date') or date.today().isoformat()
    for r in rows:
        uid = r['id']
        if r['status']!='approved':
            skipped[uid]=r['status']
            continue
        if (r.get('valid_from') or '')>today or (r.get('valid_to') or '9999-12-31')<today:
            skipped[uid]='expired'
            continue
        if any(r.get(k) and facts.get(k)!=r[k] for k in ('customer','project','model')):
            continue
        if r.get('overrides'):
            parent=r['overrides']
            while parent and parent not in hidden:
                hidden.add(parent)
                parent=parents.get(parent)
        if not r.get('active',True):
            skipped[uid]='disabled'
            continue
        if 'relation' in r:
            if r.get('kind')=='suggest' or any(facts.get(k)!=r[k] for k in ('relation','kind','direction')):
                continue
            if facts.get('origin')!=r['origin']:
                continue
        elif 'cable' not in r and not r.get('preferred' if mode=='build' else 'allowed'):
            continue
        keys = ('system','model_type','designation','purpose','role','port')
        if any(r.get(k) and facts.get(k)!=r[k] for k in keys):
            continue
        if mode=='check' and facts.get('node') and facts['node']!=r.get('node'):
            continue
        if not condition(r.get('conditions') or {},facts):
            continue
        rank=(SCOPES.index(r.get('scope') or 'corporate'),r.get('priority') or 0)
        hits.append((rank,r))
    hits.sort(key=lambda pair:pair[1]['id'])
    hits.sort(key=lambda pair:pair[0],reverse=True)
    hits=[(score,r) for score,r in hits if r['id'] not in hidden]
    best=[r for score,r in hits if mode=='check' or score==hits[0][0]]
    targets=set((r.get('node'),r.get('group_id'),r.get('cable'),r.get('destination')) for r in best)
    conflict=mode=='build' and len(targets)>1
    state='conflict' if conflict else 'none' if not best else 'alternatives' if len(best)>1 else 'exact'
    return dict(matches=best, ambiguous=conflict, state=state,
                selected=best[0] if best and not conflict and mode=='build' else None,
                alternatives=[r for score,r in hits if r not in best], skipped=skipped,
                overridden=sorted(hidden), reason='scope > priority' if mode=='build' else 'all allowed')


def validate_component(row):
    if row['quantity'] < 1:
        raise ValueError('quantity')
    if row['kind'] not in ('required', 'optional', 'alternative'):
        raise ValueError('component kind')


class Catalog(object):
    def __init__(self, rows):
        self.rows=rows
        self.by_kind=defaultdict(list)
        self.names=defaultdict(list)
        self.by_type=defaultdict(list)
        self.bindings={}
        for r in rows.values():
            if r['status']!='approved':
                continue
            kind=r['entity']
            self.by_kind[kind].append(r)
            if kind=='equipment_schematic_mappings':
                self.by_type[r['model_type']].append(r)
            if not r.get('active',True):
                continue
            if kind=='model_family_bindings':
                self.bindings[r['model'],r['unique_id']]=r['symbol']
            if kind=='revit_family_types':
                family=rows[r['family']]
                category=rows[family['category']]
                for cat in set([category.get('builtin'),category['name']]):
                    if cat:
                        self.names[cat,family['name'],r['name']].append(r['id'])

    def identify(self,item,model=None):
        bound=self.bindings.get((model,item.get('unique_id')))
        if bound:
            return [bound]
        return self.names.get((item['category'],item['family'],item['name']),[])

    def suggestions(self,query):
        return [r for r in self.by_kind['revit_family_types'] if matches(r['name'],query)]

    def schematic(self,facts,mode='build'):
        return resolve(self.by_type.get(facts['model_type'],[]),facts,mode)

    def applicable(self,product):
        item=self.rows[product]
        role=self.rows[item['role']]
        return [x for x in self.by_kind['check_applicability'] if x.get('active') and
                x.get('role') in (None,role['id']) and x.get('class_id') in (None,role['class_id'])]

    def products(self,symbol,facts):
        return sorted(set(link['product'] for link in self.by_kind['product_types']
                          if link['active'] and link['symbol']==symbol and
                          condition(link.get('conditions') or {},facts)))

    def cable(self,product,connection_role,facts):
        """A cable recommendation requires a specific port and a live requirement."""
        from lowlife.engineering_checks import current_requirement
        ports=[p['id'] for p in self.by_kind['equipment_connections']
               if p['active'] and p['role']==connection_role and p['product']==product]
        guards=defaultdict(list)
        for rule in self.by_kind['connection_rules']:
            if rule['active'] and rule['port'] in ports:
                guards[rule['port']].append(rule.get('conditions') or {})
        ports=[p for p in ports if all(condition(expr,dict(facts,port=p,product=product,
               connection_role=connection_role)) for expr in guards[p])]
        if len(ports)!=1:
            return dict(selected=None,ambiguous=len(ports)>1,state='port',matches=[])
        context=dict(facts,port=ports[0],product=product,connection_role=connection_role)
        candidates=[r for r in self.by_kind['cable_selection_rules']
                    if r['port']==ports[0] and current_requirement(self,r['requirement'],context)]
        return resolve(candidates,context)

    def components(self,edition,facts):
        """Expand a nested bill of materials with multiplicities. Keep alternatives explicit."""
        from collections import defaultdict
        from lowlife.engineering_checks import current_requirement
        groups=defaultdict(list)
        alternatives=defaultdict(list)
        constraints=defaultdict(list)
        for link in self.by_kind['solution_conditions']:
            if link['active']:
                constraints[link['edition']].append(condition(link.get('conditions') or {},facts))
        for link in self.by_kind['solution_requirements']:
            if link['active']:
                constraints[link['edition']].append(current_requirement(self,link['requirement'],facts))
        for row in self.by_kind['solution_components']:
            if row['active']:
                groups[row['edition']].append(row)
        for row in self.by_kind['solution_variants']:
            if row['active']:
                alternatives[row['component']].append(row['product'])
        result=[]
        visited_count=0
        stack=[(edition,1,(),False)]
        while stack:
            uid,n,path,optional=stack.pop()
            if uid in path:
                raise ValueError('cycle')
            if not all(constraints[uid]):
                raise ValueError('inapplicable edition '+uid)
            for x in groups[uid]:
                visited_count+=1
                if visited_count>10000:
                    raise ValueError('too many components')
                validate_component(x)
                quantity=n*x['quantity']
                extra=optional or x['kind']!='required'
                if x.get('nested'):
                    stack.append((x['nested'],quantity,path+(uid,),extra))
                else:
                    result.append(dict(component=x['id'],quantity=quantity,optional=extra,
                        product=x.get('product'),role=x.get('role'),variants=sorted(alternatives[x['id']]),
                        editions=list(path+(uid,))))
                if len(result)+len(stack)>10000:
                    raise ValueError('too many components')
        return result

    def audit_solution(self, edition, facts, inventory):
        """Allocate each instance at most once, even across nested and overlapping roles."""
        from collections import deque
        version = self.rows.get(edition, {})
        template = self.rows.get(version.get('solution'), {})
        for row, kind in ((version,'solution_versions'), (template,'solution_templates')):
            if row.get('entity') != kind or row.get('status') != 'approved' or not row.get('active'):
                raise ValueError('inactive solution')
        if not facts.get('system') or template.get('system') != facts['system']:
            raise ValueError('solution system')
        parts = self.components(edition, facts)
        if not parts:
            raise ValueError('empty solution')
        stock = defaultdict(list)
        unresolved = []
        for uid, product in sorted(inventory.items()):
            item = self.rows.get(product, {})
            if item.get('entity') == 'equipment' and item.get('active') and item.get('status') == 'approved':
                stock[product].append(uid)
            else:
                unresolved.append(uid)
        if len(parts) * len(stock) > 1000000:
            raise ValueError('too many product combinations')
        choices = {}
        allocated = defaultdict(dict)
        holders = defaultdict(set)
        for i, part in enumerate(parts):
            allowed = set(part['variants'])
            if part['product']:
                allowed.add(part['product'])
            choices[i] = sorted(p for p in stock if
                (not allowed or p in allowed) and
                (not part['role'] or self.rows[p]['role'] == part['role']))

        # An augmenting path can free a scarce product for a more constrained position.
        def take(start):
            pending = deque([start])
            parent = {start: None}
            visited = set()
            while pending:
                i = pending.popleft()
                for product in choices[i]:
                    if product in visited:
                        continue
                    visited.add(product)
                    if stock[product]:
                        instance = stock[product].pop()
                        while True:
                            allocated[i].setdefault(product, []).append(instance)
                            holders[product].add(i)
                            if i == start:
                                return True
                            prev, product = parent[i]
                            instance = allocated[i][product].pop()
                            if not allocated[i][product]:
                                holders[product].remove(i)
                            i = prev
                    for j in sorted(holders[product]):
                        if j not in parent:
                            parent[j] = (i, product)
                            pending.append(j)
            return False

        order = sorted(choices, key=lambda i: (parts[i]['optional'],len(choices[i]),parts[i]['component']))
        for i in order:
            left = parts[i]['quantity']
            while left > 0 and take(i):
                left -= 1
        missing = 0
        for i, part in enumerate(parts):
            part['instances'] = sorted(uid for ids in allocated[i].values() for uid in ids)
            part['missing'] = 0 if part['optional'] else part['quantity'] - len(part['instances'])
            missing += part['missing']
        return dict(parts=parts, missing=missing, unresolved=unresolved,
                    unused=sorted(uid for ids in stock.values() for uid in ids))

    def overrides(self,profile_code,tool,facts):
        profiles=set(x['id'] for x in self.by_kind['project_profiles'] if x['active'] and
                     x['project']==facts['project'] and x['code']==profile_code)
        changes={}
        for rule in self.by_kind['project_overrides']:
            if not rule['active'] or rule['profile'] not in profiles:
                continue
            attrs=rule.get('attributes') or {}
            if tool!=attrs.get('tool') or not condition(rule.get('conditions') or {},facts):
                continue
            for key,value in profile_values(attrs).items():
                if key in changes and changes[key]!=value:
                    raise ValueError('conflict: '+key)
                changes[key]=value
        return changes


PROFILE_FIELDS={
    'CheckLOI':('floor_param_name','labels_text','param_map','category_names'),
    'TrayOpeningBoxes':('box_family_words','box_type_words','box_host_filter_param',
                        'box_width_param','box_height_param','box_depth_param','size_extra_mm','depth_extra_mm'),
    'OpeningVIS':('box_family_words','box_type_words','box_width_param','box_height_param',
                  'box_depth_param','size_extra_mm','depth_extra_mm'),
    'ARTaskAnnotations':('offset_mm','gap_mm','shelf_mm','cluster_mm'),
}


def profile_values(attrs):
    """Only explicit engineering fields. No file names, URLs, credentials or journal identities."""
    tool=attrs.get('tool')
    values=attrs.get('values')
    if tool not in PROFILE_FIELDS or not isinstance(values,dict) or not values:
        raise ValueError('profile tool / values')
    def text(x):
        return isinstance(x,(unicode,str)) and bool(x.strip())
    for k,v in values.items():
        valid=k in PROFILE_FIELDS[tool]
        if k.endswith('_mm'):
            valid=valid and type(v) in (float,int) and 0<=v<float('inf')
        elif k=='category_names':
            valid=valid and isinstance(v,list) and bool(v) and all(text(x) for x in v)
        elif k=='param_map':
            valid=valid and isinstance(v,dict) and all(text(x) and text(y) for x,y in v.items())
        else:
            valid=valid and text(v)
        if not valid:
            raise ValueError(k)
    return values
