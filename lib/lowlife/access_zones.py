# -*- coding: utf-8 -*-
"""Persistent DirectShapes for access to straight trays and three-sided OSK."""
try:
    unicode
except NameError:
    unicode = str

import json

from Autodesk.Revit import DB
from Autodesk.Revit.DB.Electrical import CableTray
from Autodesk.Revit.DB.ExtensibleStorage import (
    AccessLevel, DataStorage, Entity, ExtensibleStorageFilter, Schema, SchemaBuilder)
from Autodesk.Revit.Exceptions import OperationCanceledException
from System import Guid, String
from System.Collections.Generic import List
from lowlife.dialogs import Forms
from pyrevit import script
forms = Forms()

from lowlife import access_zones_core as core, fire_boxes, fire_boxes_core as box_core, select_list
from lowlife.i18n import tr

SCHEMA_GUID = Guid("46f5af16-0ce6-4d81-a147-18691593fe40")
UPDATER_GUID = Guid("82f90985-eb35-4ae3-9592-8d843eb47d1e")
APP_ID = "LowLife.AccessZones"
MODEL_MARK = "LowLife.AccessZone"
CATEGORY = DB.BuiltInCategory.OST_GenericModel
FT_PER_MM = 1.0 / 304.8


def _schema(create=False):
    found = Schema.Lookup(SCHEMA_GUID)
    if found is None and create:
        builder = SchemaBuilder(SCHEMA_GUID)
        builder.SetSchemaName("LowLifeAccessZones")
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.AddSimpleField("Data", String)
        found = builder.Finish()
    return found


def _read(el, schema):
    entity = el.GetEntity(schema)
    return json.loads(entity.Get[String](schema.GetField("Data"))) if entity.IsValid() else {}


def _write(el, schema, values):
    entity = Entity(schema)
    entity.Set[String](schema.GetField("Data"), json.dumps(values, ensure_ascii=True))
    el.SetEntity(entity)


def _members(doc, cls):
    return DB.FilteredElementCollector(doc).OfClass(cls).WherePasses(ExtensibleStorageFilter(SCHEMA_GUID))


def _settings(doc, schema):
    for el in _members(doc, DataStorage):
        values = _read(el, schema)
        if values.get("type") == "control":
            return el, values
    return None, {}


def _eligible(el):
    metadata = fire_boxes.read_data(el)
    if metadata is not None:
        opts = metadata.get("settings") or {}
        if opts.get("product") == "OSK":
            wall = box_core.wall_configuration(opts)
            if wall in core.BLOCKED:
                return "osk", wall
        return None, None  # a CableTray used as a box is not an ordinary tray
    return ("tray", None) if isinstance(el, CableTray) else (None, None)


def _section(el, strict=False):
    loc = el.Location
    line = loc.Curve if isinstance(loc, DB.LocationCurve) else None
    if not isinstance(line, DB.Line) or not line.IsBound:
        return None
    start, end = sorted([fire_boxes.coords(line.GetEndPoint(i)) for i in (0, 1)])
    direction = box_core.unit(box_core.sub(end, start))
    canonical_right, canonical_up = box_core.frame(start, end)
    port = (fire_boxes.nearest_connector(el, fire_boxes.xyz(start))
            if fire_boxes.connectors(el) else None)
    if strict and port is None:
        raise ValueError("Missing connector")
    u = fire_boxes.coords(port.CoordinateSystem.BasisY) if port is not None else canonical_up
    # Keep the actual roll, but orient it independently of connector/end reversal.
    if box_core.dot(u, canonical_up) < 0:
        u = box_core.mul(u, -1.0)
    right = box_core.unit(box_core.cross(direction, u))
    up = box_core.unit(box_core.cross(right, direction))
    width, height = fire_boxes.dimensions(el)
    if strict and abs(box_core.dot(direction, u)) > 1e-6:
        raise ValueError("Invalid connector axis")
    return start, end, right, up, width * FT_PER_MM, height * FT_PER_MM


def _geometry(el, kind, side):
    section = _section(el)
    if not section:
        return None
    return core.zone_profile(*section,
                             side=side, tray_depth=core.TRAY_CLEARANCE_MM * FT_PER_MM if kind == "tray" else None)


def _diagnose(el, reason):
    script.get_logger().warning(tr(u"Зоны доступа. Не определена геометрия {} ({})",
                                   u"Access zones. Unknown geometry {} ({})").format(
                                       el.Id if el is not None else "OSK", reason))


def _cavity(box):
    try:
        data = fire_boxes.read_data(box)
        if not data:
            raise ValueError("Missing enclosure data")
        settings = data["settings"]
        if settings["product"] != "OSK":
            return []
        if not fire_boxes.in_categories(box, fire_boxes.CURVE_CATS):
            raise ValueError("Unsupported fitting")
        section = box_core.layout(settings)
        return [core.envelope(*_section(box, True), section=section)]
    except Exception as exc:
        _diagnose(box, exc)
        return []


def _shape(geometry):
    vertices, direction, length = geometry
    loop = DB.CurveLoop()
    points = [fire_boxes.xyz(p) for p in vertices]
    for i, point in enumerate(points):
        loop.Append(DB.Line.CreateBound(point, points[(i + 1) % len(points)]))
    loops = List[DB.CurveLoop]()
    loops.Add(loop)
    return DB.GeometryCreationUtilities.CreateExtrusionGeometry(
        loops, fire_boxes.xyz(direction), length)


def _editable(doc, elem):
    return (not doc.IsWorkshared or DB.WorksharingUtils.GetCheckoutStatus(doc, elem.Id)
            != DB.CheckoutStatus.OwnedByOtherUser)


def _apply(doc, schema, el, geometries, desired):
    """Apply one source in a subtransaction; don't block a route edit on a zone failure."""
    tx = DB.SubTransaction(doc)
    tx.Start()
    try:
        by_key = dict(geometries)
        for key in sorted(set(by_key).union(desired)):
            entries = by_key.get(key, [])
            item = desired.get(key)
            keep = entries[0] if item and entries else None
            if item:
                geometry = item["geometry"]
                signature = json.dumps(geometry, separators=(",", ":"))
                if (not keep or keep[1].get("geometry_key") != signature
                        or bool(keep[1].get("selected_face")) != item["selected_face"]):
                    if keep and not _editable(doc, keep[0]):
                        raise ValueError("Access zone owned by another user")
                    ds = keep[0] if keep else DB.DirectShape.CreateElement(doc, DB.ElementId(CATEGORY))
                    ds.Name = tr(u"Зона доступа LowLife", u"LowLife access zone")
                    ds.ApplicationId = APP_ID
                    ds.ApplicationDataId = "|".join(key)
                    objects = List[DB.GeometryObject]()
                    objects.Add(_shape(geometry))
                    ds.SetShape(objects)
                    p = ds.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                    if p is not None and not p.IsReadOnly:
                        p.Set(MODEL_MARK)
                    _write(ds, schema, dict(type="zone", uid=unicode(el.UniqueId),
                                            source_id=int(fire_boxes.eid(el.Id)), kind=key[1],
                                            side=key[2], geometry_key=signature, selected_face=item["selected_face"]))
            for zone, _meta in entries[(1 if keep else 0):]:
                if not _editable(doc, zone):
                    raise ValueError("Access zone owned by another user")
                doc.Delete(zone.Id)
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Access zone subtransaction was not committed")
    except Exception:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        raise


def _filter():
    return DB.LogicalOrFilter(DB.ElementCategoryFilter(DB.BuiltInCategory.OST_CableTray),
                              DB.ElementCategoryFilter(DB.BuiltInCategory.OST_DuctCurves))


def _all_sources(doc):
    return DB.FilteredElementCollector(doc).WherePasses(_filter()).WhereElementIsNotElementType()


def _group_zones(doc, schema):
    sources = {}
    for zone in _members(doc, DB.DirectShape):
        if zone.ApplicationId != APP_ID:
            continue
        meta = _read(zone, schema)
        if meta.get("type") == "zone":
            key = core.source_key(meta["uid"], meta["kind"], meta["side"])
            sources.setdefault(meta["uid"], {}).setdefault(key, []).append((zone, meta))
    return sources


def reconcile(doc, schema, elements, side, auto=False, full=False, deleted=(),
              explicit_selection=False, config=None, control=None, refresh_trays=False):
    grouped = _group_zones(doc, schema)
    deleted = set(int(fire_boxes.eid(i)) for i in deleted)
    result = {"updated": 0, "skipped": [], "failed": []}
    for uid, zones in grouped.items():
        first = next(iter(zones.values()))[0][1]
        if (full or first["source_id"] in deleted) and doc.GetElement(uid) is None:
            try:
                _apply(doc, schema, None, zones, {})
            except Exception:
                result["failed"].append(first["source_id"])

    exclude = bool(config and config.get("exclude_enclosed_trays") is True)
    candidates = {}
    if config is not None:
        # Migrate legacy zones before removing any shape. Only write on membership changes.
        tracked = set(config.get("tracked_trays", []))
        tracked.update(uid for uid, zones in grouped.items() if any(k[1] == "tray" for k in zones))
        unique = dict((unicode(el.UniqueId), el) for el in elements if el is not None)
        revisit = exclude or refresh_trays
        for uid in (list(tracked) if revisit or deleted or full else ()):
            el = doc.GetElement(uid)
            if el is None:
                tracked.discard(uid)
            elif revisit:
                if fire_boxes.read_data(el) is None:
                    unique[uid] = el
                else:
                    tracked.discard(uid)
        elements = list(unique.values())
        for el in elements:
            if isinstance(el, CableTray) and fire_boxes.read_data(el) is None:
                tracked.add(unicode(el.UniqueId))
        tracked_ids = sorted(tracked)
        if tracked_ids != config.get("tracked_trays", []):
            config["tracked_trays"] = tracked_ids
            _write(control, schema, config)
        if exclude:
            try:
                from lowlife import fire_boxes_settings
                _, candidates = fire_boxes.nearby_enclosures(doc, fire_boxes_settings.load(), _cavity)
            except Exception as exc:
                _diagnose(None, exc)
    for el in elements:
        if el is None:
            continue
        uid = unicode(el.UniqueId)
        element_id = int(fire_boxes.eid(el.Id))
        existing = grouped.get(uid, {})
        try:
            kind, wall = _eligible(el)
            face = side if kind == "osk" else ""
            selected_face = False
            if kind == "osk":
                saved = [(k[2], entries[0][1].get("selected_face", False))
                         for k, entries in sorted(existing.items()) if k[1] == "osk"]
                face, selected_face = core.service_face(side, saved, explicit_selection)
            geometry = None
            if kind == "tray" or (kind == "osk" and face in core.SIDES and face != core.BLOCKED[wall]):
                geometry = _geometry(el, kind, face)
            if geometry is None and (kind or not auto):
                result["skipped"].append(element_id)
            if kind == "tray" and exclude and geometry is None:
                _diagnose(el, "Unsupported tray")
                continue
            if kind == "tray" and exclude and element_id in candidates:
                try:
                    if core.fully_enclosed(core.envelope(*_section(el, True)), candidates[element_id]):
                        geometry = None
                except Exception as exc:
                    _diagnose(el, exc)
            desired = {core.source_key(uid, kind, face): {
                "geometry": geometry, "selected_face": selected_face}} if geometry else {}
            if existing or desired:
                _apply(doc, schema, el, existing, desired)
            if desired:
                result["updated"] += 1
        except Exception as exc:
            if exclude:
                _diagnose(el, exc)
            result["failed"].append(element_id)
    return result


class AccessZoneUpdater(DB.IUpdater):
    def __init__(self, addin):
        self._id = DB.UpdaterId(addin, UPDATER_GUID)

    def GetUpdaterId(self):
        return self._id

    def GetUpdaterName(self):
        return "LowLife: route access zones"

    def GetAdditionalInformation(self):
        return "Keeps generated access zones in sync with their route segments."

    def GetChangePriority(self):
        return DB.ChangePriority.MEPAccessoriesFittingsSegmentsWires

    def Execute(self, data):
        schema = _schema()
        if schema is None:
            return
        try:
            doc = data.GetDocument()
            _control, config = _settings(doc, schema)
            auto = config.get("auto") is True
            modified = list(data.GetModifiedElementIds())
            deleted = data.GetDeletedElementIds()
            if auto:
                ids = modified + list(data.GetAddedElementIds())
            else:
                sources = set(_group_zones(doc, schema)).union(config.get("tracked_trays", []))
                if not sources:
                    return
                ids = [i for i in modified
                       if doc.GetElement(i) is not None and unicode(doc.GetElement(i).UniqueId) in sources]
            result = reconcile(doc, schema, [doc.GetElement(i) for i in ids],
                               config.get("side") if auto else None, auto=auto, deleted=deleted,
                               config=config if _control is not None else None, control=_control)
            if result["failed"]:
                script.get_logger().warning("Access zones could not be updated for IDs: %s", result["failed"])
        except Exception:
            script.get_logger().exception("Access-zone updater failed")


def install(app, force=False):
    if app.ActiveAddInId is None:
        return False
    updater = AccessZoneUpdater(app.ActiveAddInId)
    key = updater.GetUpdaterId()
    if DB.UpdaterRegistry.IsUpdaterRegistered(key):
        if not force:
            return True
        DB.UpdaterRegistry.UnregisterUpdater(key)
    DB.UpdaterRegistry.RegisterUpdater(updater, True)
    try:
        for change in (DB.Element.GetChangeTypeAny(), DB.Element.GetChangeTypeElementAddition(),
                       DB.Element.GetChangeTypeElementDeletion()):
            DB.UpdaterRegistry.AddTrigger(key, _filter(), change)
    except Exception:
        DB.UpdaterRegistry.UnregisterUpdater(key)
        raise
    return True


def run(doc, uidoc, app):
    title = tr(u"Зоны доступа", u"Access zones")
    selected = tr(u"Выбранные участки", u"Selected segments")
    entire = tr(u"Вся модель: включить автообновление", u"Whole model: enable automatic updates")
    off = tr(u"Вся модель: выключить автообновление", u"Whole model: disable automatic updates")
    schema = _schema(create=True)
    control, config = _settings(doc, schema)
    exclude = config.get("exclude_enclosed_trays") is True
    toggle = (tr(u"Вернуть зоны лотков внутри ОСК", u"Restore tray zones inside OSK") if exclude else
              tr(u"Исключить лотки полностью внутри ОСК", u"Exclude trays fully inside OSK"))
    mode = select_list.CommandSwitchWindow.show([selected, entire, off, toggle], message=title)
    if not mode:
        return
    if not install(app):
        forms.alert(tr(u"Не удалось зарегистрировать обновление зон.", u"Could not register zone updates."), title=title)
        return
    elements, face = None, None
    if mode == selected:
        try:
            elements = fire_boxes.pick(uidoc)
        except OperationCanceledException:
            return
        elements = [el for el in elements if fire_boxes.in_categories(el, fire_boxes.CURVE_CATS)]
        if not elements:
            return
    if mode == entire or (elements and any(_eligible(el)[0] == "osk" for el in elements)):
        labels = dict(zip(core.SIDES, [tr(u"Сверху", u"Top"), tr(u"Снизу", u"Bottom"),
                                      tr(u"Слева", u"Left"), tr(u"Справа", u"Right")]))
        answer = select_list.CommandSwitchWindow.show(
            [labels[k] for k in core.SIDES], message=tr(u"Грань обслуживания ОСК", u"OSK service face"))
        if not answer:
            return
        face = next(k for k in core.SIDES if labels[k] == answer)
    tx = DB.Transaction(doc, title)
    tx.Start()
    try:
        previous = dict(config)
        config.update(type="control", exclude_enclosed_trays=not exclude if mode == toggle else exclude)
        if mode in (entire, off):
            config["auto"] = mode == entire
        if mode == entire:
            config["side"] = face
        if control is None:
            control = DataStorage.Create(doc)
        if config != previous:
            _write(control, schema, config)
        if mode != off:
            result = reconcile(doc, schema, list(_all_sources(doc)) if mode == entire else elements or [],
                               face, auto=mode == entire, full=mode == entire,
                               explicit_selection=mode == selected, config=config, control=control,
                               refresh_trays=mode == toggle)
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError("Access zone transaction was not committed")
    except Exception:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        raise
    if mode != off:
        output = script.get_output()
        output.print_md(tr(u"Готовых зон: {}. Пропущено: {}. Ошибок: {}.",
                           u"Zones ready: {}. Skipped: {}. Errors: {}.").format(
                           result["updated"], len(result["skipped"]), len(result["failed"])))
        for key in ("skipped", "failed"):
            if result[key]:
                output.print_md(u"{}: {}".format(
                    tr(u"Пропущено", u"Skipped") if key == "skipped" else tr(u"Ошибки", u"Errors"),
                    u", ".join(unicode(i) for i in result[key][:30])))
