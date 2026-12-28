# -*- coding: utf-8 -*-
"""Read-only explanation of model-element visibility on a Revit view.

Do not use visibility guesses to modify the model. The collector can include
obscured elements; absence may also be caused by mechanisms outside this tool.
"""
try:
    unicode
except NameError:
    unicode = str

from lowlife import visibility_diagnostics_core as core
from lowlife import link_views, equipment_tags_links
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.link_views import _db
from lowlife.view_rotate import _xyz_tuple as _xyz
from lowlife.view_visibility_queries import workset_visibility


MAX_TARGETS = 200
_VIEW_TYPES = ("FloorPlan", "EngineeringPlan", "CeilingPlan", "AreaPlan",
               "Section", "Elevation", "Detail", "ThreeD")


def _name(obj):
    return link_views.safe_name(obj) if obj is not None else u"?"


def _view_type(view):
    return unicode(view.ViewType)


def _valid_id(value):
    return value is not None and value != _db().ElementId.InvalidElementId


def _row(code, level, scope, message, action=u"", template=None):
    return dict(code=code, level=level, scope=scope, message=message,
                action=action, template=template)


def _bounds(points):
    values = [_xyz(p) for p in points]
    if not values:
        raise ValueError("No bounding box")
    return (tuple(min(p[i] for p in values) for i in range(3)),
            tuple(max(p[i] for p in values) for i in range(3)))


def _ft(z):
    return tr(u"{:+.3f} м", u"{:+.3f} m").format(float(z) * 0.3048)


def _plane_text(p):
    if p[0] == core.FINITE:
        return _ft(p[1])
    if p[0] == core.UNLIMITED:
        return tr(u"неограниченно", u"unlimited")
    return tr(u"не определено", u"unresolved")


def _plan_planes(doc, view):
    db = _db()
    vr = view.GetViewRange()
    try:
        planes = {}
        for key, name in (("top", "TopClipPlane"), ("cut", "CutPlane"),
                          ("bottom", "BottomClipPlane"), ("depth", "ViewDepthPlane")):
            try:
                enum = getattr(db.PlanViewPlane, name)
                lid = vr.GetLevelId(enum)
                if lid == db.PlanViewRange.Unlimited:
                    planes[key] = core.plane(core.UNLIMITED)
                else:
                    level = doc.GetElement(lid) if _valid_id(lid) else None
                    if not isinstance(level, db.Level):
                        planes[key] = core.plane(core.UNKNOWN)
                    else:
                        # Level.Elevation may depend on the elevation base.
                        planes[key] = core.plane(core.FINITE,
                            float(level.ProjectElevation) + float(vr.GetOffset(enum)))
            except Exception:
                planes[key] = core.plane(core.UNKNOWN)
        return planes
    finally:
        vr.Dispose()


class _Context(object):
    def __init__(self, doc, view, scope, level=core.CONFIRMED):
        self.doc, self.view, self.scope = doc, view, scope
        self.level = level
        self.rows = []
        self._template_cache = {}

    def add(self, code, message, action=u"", level=None, parameter=None):
        severity = self.level if level is None else level
        template = self.template(parameter) if parameter else None
        self.rows.append(_row(code, severity, self.scope, message, action, template))

    def error(self, code, exc):
        self.add(code + "_unverified",
                 tr(u"Проверка {} недоступна: {}", u"Check {} unavailable: {}").format(code, unicode(exc)),
                 level=core.UNVERIFIED)

    def check(self, code, callback, *args):
        try:
            callback(*args)
        except Exception as exc:
            self.error(code, exc)

    def template(self, parameter):
        """Attribute only the actual controlled setting, not template presence."""
        if parameter not in self._template_cache:
            name = None
            try:
                if not self.view.IsTemporaryViewPropertiesModeEnabled():
                    p = getattr(_db().BuiltInParameter, parameter)
                    if link_views.template_controls(self.doc, self.view, p):
                        name = _name(self.doc.GetElement(self.view.ViewTemplateId))
            except Exception as exc:
                self.error("template_" + parameter, exc)
            self._template_cache[parameter] = name
        return self._template_cache[parameter]

    def settings_view(self, parameter):
        if self.template(parameter) is not None:
            return self.doc.GetElement(self.view.ViewTemplateId)
        return self.view

    def context(self):
        if _valid_id(self.view.ViewTemplateId):
            self.add("view_template",
                     tr(u"Назначен шаблон «{}»; сам по себе не является причиной.",
                        u"Template '{}' is assigned; assignment alone is not a cause.")
                     .format(_name(self.doc.GetElement(self.view.ViewTemplateId))), level=core.INFO)
        if self.view.IsTemporaryViewPropertiesModeEnabled():
            self.add("temporary_properties",
                     tr(u"Временные свойства вида включены; проверяется текущее состояние.",
                        u"Temporary view properties enabled; current state is checked."), level=core.INFO)


def _hidden(ctx, el):
    if el.IsHidden(ctx.view):
        ctx.add("element_hidden", tr(u"Элемент скрыт на виде.", u"Element is hidden in the view."),
                tr(u"Проверьте «Показать скрытые элементы».", u"Check Reveal Hidden Elements."))
    if ctx.view.IsTemporaryHideIsolateActive():
        try:
            if not ctx.view.IsElementVisibleInTemporaryViewMode(
                    _db().TemporaryViewMode.TemporaryHideIsolate, el.Id):
                # Temporary state of a *linked source view* is not necessarily
                # propagated to the host; its Context is deliberately possible.
                ctx.add("temporary_hidden", tr(u"Элемент исключён временным скрытием/изоляцией.",
                                              u"Element excluded by temporary hide/isolate."),
                        tr(u"Проверьте временную изоляцию.", u"Check temporary isolation."))
        except Exception as exc:
            ctx.error("temporary_hidden", exc)


def _categories(ctx, category, linked=False):
    if category is None:
        ctx.add("category_unverified", tr(u"Категория отсутствует.", u"No category."),
                level=core.UNVERIFIED)
        return
    seen = set()
    while category is not None:
        cid = id_value(category.Id)
        if cid in seen:
            break
        seen.add(cid)
        # Only built-in categories have the same ID in the host and link.
        if (not linked or cid < 0) and ctx.view.GetCategoryHidden(category.Id):
            links_id = int(_db().BuiltInCategory.OST_RvtLinks)
            parameter = "VIS_GRAPHICS_RVT_LINKS" if cid == links_id else "VIS_GRAPHICS_MODEL"
            if unicode(getattr(category, "CategoryType", "")) == "Annotation":
                parameter = "VIS_GRAPHICS_ANNOTATION"
            ctx.add("linked_host_category" if linked else "category_hidden",
                    tr(u"Скрыта категория «{}» (ID {}).", u"Category '{}' (ID {}) is hidden.")
                    .format(category.Name, cid),
                    tr(u"Проверьте видимость категории в ВГ.", u"Check the category in Visibility/Graphics."),
                    level=core.POSSIBLE if linked else ctx.level,
                    parameter=parameter)
        category = category.Parent


def _workset(ctx, el, global_only=False):
    doc, db = ctx.doc, _db()
    if not doc.IsWorkshared:
        return
    ws = doc.GetWorksetTable().GetWorkset(el.WorksetId)
    if ws is None:
        raise ValueError(tr(u"Рабочий набор недоступен.", u"Workset unavailable."))
    if not ws.IsOpen:
        # Closure belongs to the source document, irrespective of view mode.
        ctx.add("workset_closed", tr(u"Рабочий набор «{}» закрыт.", u"Workset '{}' is closed.").format(ws.Name),
                tr(u"Проверьте загрузку набора в документе-источнике.", u"Check workset loading in the source document."),
                level=core.CONFIRMED)
    if global_only:
        return
    source = ctx.settings_view("VIS_GRAPHICS_WORKSETS")
    mode, visible = workset_visibility(doc, source, ws)
    if not visible:
        default = mode == db.WorksetVisibility.UseGlobalSetting
        ctx.add("workset_default_hidden" if default else "workset_hidden",
                (tr(u"Набор «{}» скрыт глобальной настройкой.", u"Workset '{}' is hidden by the global default.")
                 if default else tr(u"Набор «{}» скрыт на виде.", u"Workset '{}' is hidden in this view.")).format(ws.Name),
                tr(u"Проверьте ВГ → Рабочие наборы и общую видимость.", u"Check Visibility/Graphics > Worksets and global visibility."),
                parameter="VIS_GRAPHICS_WORKSETS")


def _filter_matches(doc, el, f):
    """Never evaluate a filter against an element of another document."""
    db = _db()
    if isinstance(f, db.SelectionFilterElement):
        return any(id_value(x) == id_value(el.Id) for x in f.GetElementIds())
    if isinstance(f, db.ParameterFilterElement):
        if el.Category is None:
            return False
        if not any(id_value(x) == id_value(el.Category.Id) for x in f.GetCategories()):
            return False
        rule = f.GetElementFilter()
        # A category-only parameter filter has no additional rules.
        return True if rule is None else bool(rule.PassesFilter(doc, el.Id))
    raise ValueError(tr(u"Тип фильтра не поддерживается.", u"Unsupported filter type."))


def _filters(ctx, el):
    for fid in ctx.view.GetFilters():
        try:
            if ctx.view.GetFilterVisibility(fid):
                continue
            # Missing enable-state is unknown, not an enabled filter.
            if not ctx.view.GetIsFilterEnabled(fid):
                continue
            f = ctx.doc.GetElement(fid)
            if f is None:
                raise ValueError(tr(u"Фильтр недоступен.", u"Filter unavailable."))
            if _filter_matches(ctx.doc, el, f):
                ctx.add("view_filter",
                        tr(u"Активный фильтр «{}» (ID {}) скрывает элемент.",
                           u"Enabled filter '{}' (ID {}) hides the element.").format(_name(f), id_value(fid)),
                        tr(u"Проверьте ВГ → Фильтры и условия фильтра.", u"Check Visibility/Graphics > Filters and filter rules."),
                        parameter="VIS_GRAPHICS_FILTERS")
        except Exception as exc:
            ctx.error("filter_{}".format(id_value(fid)), exc)


def _above_cut_restricted(el):
    """Conservative version of pyRevit's category/family graphics rule."""
    db = _db()
    try:
        category = el.Category
        if category is None:
            return None
        if not category.IsCuttable:
            return False
        if isinstance(el, db.FamilyInstance):
            exceptions = [int(getattr(db.BuiltInCategory, name)) for name in
                          ("OST_Windows", "OST_Casework", "OST_GenericModel")]
            if id_value(category.Id) in exceptions:
                return False
            parameter = getattr(db.BuiltInParameter, "FAMILY_ENABLE_CUTTING_IN_VIEWS", None)
            if parameter is not None:
                enabled = el.Symbol.Family.get_Parameter(parameter)
                if enabled is not None and enabled.AsInteger() == 0:
                    return False
        return True
    except Exception:
        return None


def _plan_range(ctx, points, el):
    view, db = ctx.view, _db()
    if not isinstance(view, db.ViewPlan):
        return
    if _view_type(view) == "EngineeringPlan":
        # Structural plans may face upward. Do not apply a downwards envelope
        # without confirming the type's direction.
        vft = ctx.doc.GetElement(view.GetTypeId())
        if unicode(vft.PlanViewDirection) != "Down":
            ctx.add("range_unverified", tr(u"Диапазон плана направлен вверх или направление не подтверждено.",
                                          u"Plan range is upward or its direction is unconfirmed."),
                    level=core.UNVERIFIED)
            return
    planes = _plan_planes(ctx.doc, view)
    text = tr(u"Верх: {}; секущая: {}; низ: {}; глубина: {}.",
              u"Top: {}; cut: {}; bottom: {}; depth: {}.").format(
        *[_plane_text(planes[k]) for k in ("top", "cut", "bottom", "depth")])
    ctx.add("range_planes", text, level=core.INFO, parameter="PLAN_VIEW_RANGE")
    lower, upper = core.range_bounds(planes, _view_type(view) == "CeilingPlan")
    if core.UNKNOWN in (lower[0], upper[0], planes["cut"][0]):
        ctx.add("range_unverified", tr(u"Не все опорные плоскости разрешены.",
                                      u"Not all reference planes could be resolved."), level=core.UNVERIFIED)
    lo, hi = _bounds(points)
    side = core.outside_range(lo[2], hi[2], lower, upper)
    detail = tr(u"Габарит по Z: {} … {}. {}", u"Z envelope: {} … {}. {}").format(
        _ft(lo[2]), _ft(hi[2]), text)
    if side:
        message = (tr(u"Габарит полностью выше верхней границы. ",
                      u"Bounding box is completely above the upper bound. ") if side == "above"
                   else tr(u"Габарит полностью ниже нижней границы с учётом глубины. ",
                           u"Bounding box is completely below the lower bound including depth. "))
        ctx.add("range_" + side, message + detail,
                tr(u"Сверьте секущий диапазон, подложку и области плана; не меняйте диапазон автоматически.",
                   u"Check view range, underlay and plan regions; do not change range automatically."),
                level=core.POSSIBLE, parameter="PLAN_VIEW_RANGE")
    elif (_view_type(view) != "CeilingPlan" and planes["cut"][0] == core.FINITE
          and lo[2] > planes["cut"][1] + core.TOLERANCE):
        restriction = _above_cut_restricted(el)
        if restriction is False:
            return
        if restriction is None:
            ctx.add("above_cut_unverified",
                    tr(u"Габарит выше секущей; правила категории/семейства не подтверждены.",
                       u"Envelope above cut; category/family rule unverified."),
                    level=core.UNVERIFIED, parameter="PLAN_VIEW_RANGE")
            return
        ctx.add("above_cut", tr(u"Габарит целиком выше секущей плоскости. ", u"Bounding box entirely above the cut plane. ") + detail,
                tr(u"Проверьте правила отображения категории/семейства выше секущей.",
                   u"Check category/family graphics above the cut plane."),
                level=core.POSSIBLE, parameter="PLAN_VIEW_RANGE")


def _crop(ctx, points):
    view = ctx.view
    if _view_type(view) == "ThreeD":
        if not view.IsSectionBoxActive:
            return
        box, axes, code = view.GetSectionBox(), (0, 1, 2), "section_box"
    else:
        if not view.CropBoxActive:
            return
        box, axes, code = view.CropBox, (0, 1), "crop_box"
    if box is None:
        raise ValueError(tr(u"Границы обрезки недоступны.", u"Clipping box unavailable."))
    local = _bounds([box.Transform.Inverse.OfPoint(p) for p in points])
    if core.disjoint(local, (_xyz(box.Min), _xyz(box.Max)), axes):
        ctx.add(code, tr(u"Габарит целиком вне внешней рамки подрезки/3D-бокса.",
                         u"Bounding box is entirely outside crop/section-box envelope."),
                tr(u"Проверьте рамку подрезки/границы 3D-бокса.", u"Check crop/section-box bounds."),
                level=core.POSSIBLE)


def _points(ctx, el, link=None):
    try:
        box = el.get_BoundingBox(None)
        if box is None:
            raise ValueError(tr(u"Габарит элемента недоступен.", u"Model bounding box unavailable."))
        return equipment_tags_links.bbox_points(box, link)
    except Exception as exc:
        ctx.error("geometry", exc)
        return None


def _local(ctx, el, geometry=True):
    ctx.check("template", ctx.context)
    ctx.check("hidden", _hidden, ctx, el)
    ctx.check("category", _categories, ctx, el.Category)
    ctx.check("workset", _workset, ctx, el)
    ctx.check("filter", _filters, ctx, el)
    if geometry:
        points = _points(ctx, el)
        if points:
            ctx.check("range", _plan_range, ctx, points, el)
            ctx.check("crop", _crop, ctx, points)


def _linked(host, item):
    link, el, doc, db = item.link, item.element, item.doc, _db()
    # Host instance restrictions are independent of linked element IDs.
    instance = _Context(host.doc, host.view, "link_instance")
    _local(instance, link, geometry=False)
    host.rows.extend(instance.rows)
    if link.GetLinkDocument() is None:
        host.add("link_unloaded", tr(u"Связь выгружена.", u"Link is unloaded."),
                 tr(u"Проверьте управление связями.", u"Check Manage Links."))
        return
    points = _points(host, el, link)
    if points:
        host.check("crop", _crop, host, points)
    try:
        # Revit 2024 can reject GetLinkOverrides on a template-controlled view.
        settings = link_views.current_settings(host.settings_view("VIS_GRAPHICS_RVT_LINKS"), link)
        mode = db.LinkVisibility.ByHostView if settings is None else settings.LinkVisibilityType
    except Exception as exc:
        host.error("link_settings", exc)
        mode = None
        settings = None
    if mode is not None and mode == db.LinkVisibility.ByLinkView:
        source_view = doc.GetElement(settings.LinkedViewId)
        if not isinstance(source_view, db.View) or source_view.IsTemplate:
            host.add("linked_view_unverified", tr(u"Назначенный вид связи недоступен.", u"Assigned linked view unavailable."),
                     level=core.UNVERIFIED, parameter="VIS_GRAPHICS_RVT_LINKS")
        else:
            host.add("linked_view", tr(u"Отображение по виду связи «{}».", u"Display by linked view '{}'.").format(_name(source_view)),
                     level=core.INFO, parameter="VIS_GRAPHICS_RVT_LINKS")
            source = _Context(doc, source_view, "linked_view", level=core.POSSIBLE)
            _local(source, el)
            host.rows.extend(source.rows)
            return
    elif mode is not None and mode == db.LinkVisibility.ByHostView:
        host.add("linked_by_host", tr(u"Связь отображается по основному виду.", u"Link displayed by host view."),
                 level=core.INFO, parameter="VIS_GRAPHICS_RVT_LINKS")
        if points:
            host.check("range", _plan_range, host, points, el)
        host.check("linked_host_category", _categories, host, el.Category, True)
    else:
        host.add("link_custom_unverified",
                 tr(u"Пользовательские/неизвестные настройки связи требуют ручной проверки.",
                    u"Custom/unknown link settings require manual inspection."),
                 level=core.UNVERIFIED, parameter="VIS_GRAPHICS_RVT_LINKS")
    # Read source workset loading only. Do not pass a foreign workset to the
    # host view and do not apply host parameter filters to foreign elements.
    source = _Context(doc, host.view, "linked_document")
    source.check("linked_workset", _workset, source, el, True)
    source.add("linked_rules_unverified",
               tr(u"Фильтры, рабочие наборы и графические правила элемента связи не удалось полностью подтвердить.",
                  u"Linked element filters, workset overrides and graphics rules are not fully verified."),
               level=core.UNVERIFIED)
    host.rows.extend(source.rows)


def resolve_query(doc, text):
    """ID search, explicit host:id or instance-id:linked-element-id.

    The caller must ask which candidate is wanted when a bare ID is ambiguous.
    A missing/unloaded child is never replaced silently by an instance.
    Returns (candidates, note); the note explains instance-only diagnosis.
    """
    from lowlife import linked_elements
    db = _db()
    parts = [part.strip() for part in text.strip().split(":")]
    hint = tr(u"Введите положительный ID. Примеры ввода — 123, host:123 или 456:123.",
              u"Enter a positive ID. Examples include 123, host:123 or 456:123.")
    if len(parts) not in (1, 2):
        raise ValueError(hint)

    def parse(value):
        if not value or len(value) > 19 or not all(c in "0123456789" for c in value):
            raise ValueError(hint)
        result = int(value)
        if result <= 0 or result > 9223372036854775807:
            raise ValueError(hint)
        return result

    eid = parse(parts[-1])
    if len(parts) == 1:
        items = linked_elements.find_by_id(doc, eid)
        return [i for i in items if not isinstance(i.element, db.ElementType)], None
    if parts[0].lower() == "host":
        el = doc.GetElement(db.ElementId(eid))
        return ([linked_elements.Item(el, doc)] if el is not None
                and not isinstance(el, db.ElementType) else []), None
    link = doc.GetElement(db.ElementId(parse(parts[0])))
    if not isinstance(link, db.RevitLinkInstance):
        return [], tr(u"Указанный ID не является экземпляром связи.", u"Specified ID is not a link instance.")
    source = link.GetLinkDocument()
    el = source.GetElement(db.ElementId(eid)) if source is not None else None
    if el is None or isinstance(el, db.ElementType):
        return [linked_elements.Item(link, doc)], tr(
            u"Элемент {} в связи {} недоступен. Проверяется ТОЛЬКО экземпляр связи.",
            u"Element {} in link {} unavailable. ONLY the link instance is checked.").format(eid, id_value(link.Id))
    return [linked_elements.Item(el, source, link)], None


def diagnose(doc, view, items, membership_factory=None):
    """List of detached reports. Items use LowLife linked_elements.Item."""
    from lowlife import linked_elements
    db = _db()
    if (view is None or view.Document != doc or view.IsTemplate
            or _view_type(view) not in _VIEW_TYPES):
        raise ValueError(tr(u"Выберите графический вид текущей модели.", u"Choose a graphical view in the current model."))
    unique = []
    seen = set()
    for item in items:
        key = (id_value(item.link.Id) if item.link is not None else None, id_value(item.element.Id))
        if key in seen:
            continue
        if item.element.Document != item.doc or (item.link is None and item.doc != doc):
            raise ValueError(tr(u"Элемент принадлежит другой модели.", u"Target document mismatch."))
        if item.link is not None and (item.link.Document != doc or item.link.GetLinkDocument() != item.doc):
            raise ValueError(tr(u"Элемент не принадлежит этой связи.", u"Link instance/source mismatch."))
        if isinstance(item.element, db.ElementType):
            continue
        seen.add(key)
        unique.append(item)
    if len(unique) > MAX_TARGETS:
        raise ValueError(tr(u"За один запуск — не более {} элементов.", u"Maximum {} targets per run.").format(MAX_TARGETS))
    if not unique:
        return []
    try:
        membership = (membership_factory or linked_elements.Visibility)(doc, view, unique)
        membership_error = None
    except Exception as exc:
        membership = None
        membership_error = unicode(exc)
    reports = []
    for item in unique:
        el = item.element
        ctx = _Context(doc, view, "host")
        if isinstance(el, db.RevitLinkInstance) and item.link is None:
            ctx.check("link", _local, ctx, el, False)
            if el.GetLinkDocument() is None:
                ctx.add("link_unloaded", tr(u"Связь выгружена.", u"Link is unloaded."),
                        tr(u"Проверьте управление связями.", u"Check Manage Links."))
            else:
                ctx.add("link_instance_only", tr(u"Проверен экземпляр связи, не её внутренние элементы.",
                                                 u"Link instance checked, not its internal elements."), level=core.INFO)
        elif item.link is not None:
            ctx.check("linked", _linked, ctx, item)
        elif el.ViewSpecific:
            ctx.check("template", ctx.context)
            ctx.add("view_specific", tr(u"Элемент зависит от вида; пространственная диагностика не применена.",
                                       u"View-specific element; spatial diagnostics omitted."), level=core.UNVERIFIED)
            ctx.check("hidden", _hidden, ctx, el)
            ctx.check("category", _categories, ctx, el.Category)
            ctx.check("filter", _filters, ctx, el)
        else:
            _local(ctx, el)
        try:
            candidate = membership.collector_membership(item) if membership is not None else None
            if membership_error is not None:
                ctx.error("collector", membership_error)
        except Exception as exc:
            candidate = None
            ctx.error("collector", exc)
        if candidate is None:
            ctx.add("collector_unverified", tr(u"Сбор по виду недоступен.", u"View collector unavailable."), level=core.UNVERIFIED)
        elif candidate:
            ctx.add("collector_candidate", tr(u"Элемент есть в сборе по виду; это не доказывает его отрисовку.",
                                             u"Element is a view collector candidate; rendering is not proven."), level=core.INFO)
        else:
            ctx.add("collector_absent", tr(u"Элемента нет в сборе по виду; причина не следует из этого факта.",
                                          u"Element absent from view collector; this alone does not establish a cause."), level=core.INFO)
        if not any(row["level"] == core.CONFIRMED for row in ctx.rows):
            ctx.add("other_causes", tr(u"Дополнительно проверьте фазу, вариант, детализацию, дисциплину, подкатегории и перекрытие геометрией.",
                                      u"Also check phase, design option, detail level, discipline, subcategories and occlusion."),
                    level=core.INFO)
        reports.append(dict(element_id=id_value(el.Id), link_id=id_value(item.link.Id) if item.link is not None else None,
                            view_id=id_value(view.Id), label=item.label(), membership=candidate,
                            status=core.summary(ctx.rows, candidate), findings=ctx.rows))
    return reports
