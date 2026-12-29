# -*- coding: utf-8 -*-
"""Loopback-only navigation for an opening report. No model edits or file service."""


def targets(pages, resolve):
    """Freeze allowed targets on the Revit thread. Requests carry opaque row indices."""
    actions,reverse={},{}
    for page in pages:
        plan=page.get('plan_uid')
        for row in page['items']:
            row.pop('nav',None)
            owner=row.get('box_uid')
            if not plan or not owner or row['state']=='removed':
                continue
            link=row.get('link_uid','')

            def add(source,uid):
                key=str(len(actions)+1)
                actions[key]=(plan,owner,link,source,uid)
                return key

            nav=dict(box=add(link,owner),routes={},blockers={})
            if not link:
                reverse[owner]=nav['box']
            for rid in sorted(row.get('routes',{})):
                uid=resolve(link,int(rid))
                if uid:
                    nav['routes'][rid]=add(link,uid)
            for key in row.get('blockers',[]):
                obstacle=page['obstacles'][key]
                if obstacle.get('uid'):
                    nav['blockers'][key]=add(obstacle['link_uid'],obstacle['uid'])
            row['nav']=nav
    return actions,reverse


def command(method,origin,path,prefix,actions):
    if method!='POST' or origin!='null' or not path.startswith(prefix):
        return None
    key=path[len(prefix):]
    return key if key=='state' or key in actions else None


def _item(doc,link_uid,key):
    """Resolve in one specific link. An unloaded link never falls back to the host."""
    from lowlife.linked_elements import Item
    link=doc.GetElement(link_uid) if link_uid else None
    if link_uid and not link:
        return None
    model=link.GetLinkDocument() if link else doc
    element=model.GetElement(key) if model else None
    return Item(element,model,link) if element else None


def navigate(uidoc,target):
    """Resolve stable IDs again at click time, including the exact link instance."""
    from lowlife import linked_elements as linked, opening_tasks_views as views
    from lowlife import opening_tasks_storage as store, tray_boxes as boxes
    from lowlife.route_preview import zoom_to_fit_points
    doc=uidoc.Document
    plan_uid,owner,box_link,source,uid=target
    plan=doc.GetElement(plan_uid)
    info=store.read(plan) if plan is not None else None
    if not info or info.get('owner_uid')!=plan_uid or plan.IsTemplate:
        return 'stale'

    box=_item(doc,box_link,owner)
    chosen=box if (source,uid)==(box_link,owner) else _item(doc,source,uid)
    if not box or not chosen:
        return 'stale'
    if not box_link:
        if info.get('role')!='coord_plan' or owner not in info.get('members',[]):
            return 'stale'
        views.highlight(uidoc,'VIS','html',[dict(uid=owner)],coordination=True,
                        plan_uid=plan_uid,target=chosen)
    else:
        if info.get('role')!='kr_vis_plan':
            return 'stale'
        uidoc.ActiveView=plan
        linked.select_items(uidoc,[chosen])
        uidoc.RefreshActiveView()
        bounds=box.element.get_BoundingBox(None)
        if bounds:
            zoom_to_fit_points(uidoc,plan,[box.to_host(p) for p in boxes._box_points(bounds)])
    selected=linked.selected_items(uidoc)
    if not any(it.element.UniqueId==uid and (it.link.UniqueId if it.link else '')==source
               for it in selected):
        return 'unselected'
    return 'ok'


def start(uidoc,pages):
    """Start a document-bound session. Only ExternalEvent and UI handlers access Revit."""
    from Autodesk.Revit.UI import ExternalEvent, IExternalEventHandler
    from Autodesk.Revit.DB import ElementId
    from System import AppDomain, Guid
    from System.Net import HttpListener, IPAddress
    from System.Net.Sockets import TcpListener
    from System.Text import Encoding
    from System.Threading import Thread, ThreadStart, ManualResetEvent
    doc=uidoc.Document
    uiapp=uidoc.Application

    def resolve(link_uid,number):
        item=_item(doc,link_uid,ElementId(number))
        return item.element.UniqueId if item else None

    actions,reverse=targets(pages,resolve)
    if not actions:
        return None
    domain=AppDomain.CurrentDomain
    slot='LowLife.BoxReport.'+str(doc.GetHashCode())

    class Bridge(IExternalEventHandler):
        def __init__(self):
            self.closed=False
            self.pending=None
            self.selection='0:'
            self.sequence=0
            self.prefix='/'+Guid.NewGuid().ToString('N')+'/'
            self.http=HttpListener()
            self.event=ExternalEvent.Create(self)
            self.on_selection=self.changed
            self.on_close=self.document_closed

        def GetName(self):
            return 'LowLife HTML - Revit'

        def Execute(self,app):
            request=self.pending
            if request is None or self.closed:
                return
            try:
                current=app.ActiveUIDocument
                if current is None or current.Document!=doc:
                    request[1]='document'
                else:
                    request[1]=navigate(current,actions[request[0]])
            except Exception:
                request[1]='stale'
            finally:
                if self.pending is request:
                    request[2].Set()

        def changed(self,sender,args):
            if self.closed or (args is not None and args.GetDocument()!=doc):
                return
            ids=list(args.GetSelectedElements() if args is not None else uidoc.Selection.GetElementIds())
            element=doc.GetElement(ids[0]) if len(ids)==1 else None
            self.sequence+=1
            self.selection=str(self.sequence)+':'+(reverse.get(element.UniqueId,'') if element else '')

        def reply(self,key):
            if key=='state':
                return self.selection
            request=[key,'busy',ManualResetEvent(False)]
            self.pending=request
            try:
                if str(self.event.Raise()) in ('Accepted','Pending'):
                    if request[2].WaitOne(7000):
                        request[2].Dispose()
                return request[1]
            finally:
                self.pending=None

        def listen(self):
            while not self.closed:
                try:
                    context=self.http.GetContext()
                except Exception:
                    break
                response=context.Response
                try:
                    req=context.Request
                    key=command(req.HttpMethod,req.Headers['Origin'],req.RawUrl,self.prefix,actions)
                    if key is None or req.HasEntityBody or req.Headers['Host']!=self.host:
                        response.StatusCode=403
                        continue
                    response.Headers['Access-Control-Allow-Origin']='null'
                    response.Headers['Cache-Control']='no-store'
                    payload=Encoding.UTF8.GetBytes(self.reply(key))
                    response.ContentType='text/plain; charset=utf-8'
                    response.ContentLength64=payload.Length
                    response.OutputStream.Write(payload,0,payload.Length)
                except Exception:
                    # A closed browser tab must not take down the listener.
                    pass
                finally:
                    try:
                        response.Close()
                    except Exception:
                        pass

        def document_closed(self,sender,args):
            if not doc.IsValidObject:
                self.close()

        def close(self):
            self.closed=True
            self.http.Close()
            self.event.Dispose()
            if hasattr(uiapp,'SelectionChanged'):
                uiapp.SelectionChanged-=self.on_selection
            uiapp.Application.DocumentClosed-=self.on_close
            if domain.GetData(slot) is self:
                domain.SetData(slot,None)

        def open(self):
            probe=TcpListener(IPAddress.Loopback,0)
            try:
                probe.Start()
                self.host='127.0.0.1:'+str(probe.LocalEndpoint.Port)
            finally:
                probe.Stop()
            url='http://'+self.host+self.prefix
            self.http.Prefixes.Add(url)
            self.http.Start()
            if hasattr(uiapp,'SelectionChanged'):
                uiapp.SelectionChanged+=self.on_selection
                self.changed(uiapp,None)
            uiapp.Application.DocumentClosed+=self.on_close
            worker=Thread(ThreadStart(self.listen))
            worker.IsBackground=True
            worker.Start()
            return url

    bridge=Bridge()
    try:
        endpoint=bridge.open()
    except Exception:
        bridge.close()
        raise
    previous=domain.GetData(slot)
    if previous is not None:
        previous.close()
    domain.SetData(slot,bridge)
    return endpoint
