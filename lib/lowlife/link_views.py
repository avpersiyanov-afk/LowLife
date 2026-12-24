# -*- coding: utf-8 -*-
"""Display Revit link instances by their own views on multiple host views.

Revit imports are deferred so validation and transaction behaviour can be
tested without Revit. No changes are made to linked documents or link types.
"""

try:
    unicode
except NameError:
    unicode = str

from lowlife.i18n import tr

CUSTOM_VIEW = '__custom__'


class CustomView(object):
    """Custom display with an explicitly selected linked view (or keep current)."""
    def __init__(self, view=None):
        self.view = view


def _choice(choice):
    if isinstance(choice, CustomView):
        return True, choice.view
    return (True, None) if choice == CUSTOM_VIEW else (False, choice)


def supports_custom(doc):
    """SetLinkOverrides supports Custom only starting with Revit 2025."""
    return int(doc.Application.VersionNumber) >= 2025


def _db():
    from Autodesk.Revit import DB
    return DB


def safe_name(element, fallback_to_id=True):
    try:
        return _db().Element.Name.GetValue(element)
    except Exception:
        # Python.NET exposes Name directly instead of GetValue on the descriptor.
        try:
            return element.Name
        except Exception:
            return unicode(element.Id) if fallback_to_id else None


def template_controls(doc, view, parameter):
    """Whether the assigned template controls a particular view parameter."""
    db = _db()
    template = doc.GetElement(view.ViewTemplateId)
    if template is None:
        return False
    param = db.ElementId(parameter)
    return (any(p == param for p in template.GetTemplateParameterIds())
            and not any(p == param for p in template.GetNonControlledTemplateParameterIds()))


def availability(doc, view):
    """Explain unsupported views/templates before showing an editable dialog."""
    db = _db()
    if not hasattr(view, 'SetLinkOverrides') or not hasattr(db, 'RevitLinkGraphicsSettings'):
        return tr(u"Настройка видов связей требует Revit 2024 или новее.",
                  u"Linked view settings require Revit 2024 or later.")
    if view.IsTemplate or not view.AreGraphicsOverridesAllowed():
        return tr(u"На текущем виде нельзя настроить отображение связей.",
                  u"Link display cannot be configured on the current view.")
    template = doc.GetElement(view.ViewTemplateId)
    if template is not None:
        if template_controls(doc, view, db.BuiltInParameter.VIS_GRAPHICS_RVT_LINKS):
            return tr(u"Отображение связей задаёт шаблон «{}». Исключите «Связи Revit» из управления шаблоном и повторите команду.",
                      u"Link display is controlled by template “{}”. Exclude “Revit Links” from template control and run the command again.").format(safe_name(template))
    return None


def compatible_views(link_doc, host_view):
    """Conservative candidates: the same view type, never templates."""
    db = _db()
    return sorted([v for v in db.FilteredElementCollector(link_doc).OfClass(db.View)
                   if not v.IsTemplate and v.ViewType == host_view.ViewType],
                  key=lambda v: safe_name(v).lower())


def host_views(doc):
    """Return all non-template project views for the host-view tree."""
    db = _db()
    return sorted([v for v in db.FilteredElementCollector(doc).OfClass(db.View)
                   if not v.IsTemplate], key=lambda v: safe_name(v).lower())


def current_settings(host_view, link):
    """Use instance settings, or inherited type settings if no override exists."""
    settings = host_view.GetLinkOverrides(link.Id)
    if settings is None:
        settings = host_view.GetLinkOverrides(link.GetTypeId())
    return settings


def collect_rows(doc, host_view):
    db = _db()
    custom_available = supports_custom(doc)
    rows = []
    for link in db.FilteredElementCollector(doc).OfClass(db.RevitLinkInstance):
        linked_doc = link.GetLinkDocument()
        reason = None
        settings = None
        if linked_doc is None:
            reason = tr(u"Связь не загружена", u"Link is unloaded")
        else:
            try:
                settings = current_settings(host_view, link)
            except Exception:
                reason = tr(u"Этот вид не поддерживает графические переопределения связей.",
                            u"This view does not support linked model graphics overrides.")
        views = compatible_views(linked_doc, host_view) if linked_doc and reason is None else []
        if linked_doc and not views and not custom_available and reason is None:
            reason = tr(u"Нет видов такого же типа", u"No views of the same type")
        current = tr(u"По основному виду", u"By host view")
        if settings is not None:
            if settings.LinkVisibilityType == db.LinkVisibility.ByLinkView:
                linked_view = linked_doc.GetElement(settings.LinkedViewId)
                current = (safe_name(linked_view) if linked_view else
                           tr(u"Связанный вид недоступен", u"Linked view is unavailable"))
            elif settings.LinkVisibilityType == db.LinkVisibility.Custom:
                current = tr(u"Пользовательские настройки", u"Custom settings")
        rows.append(dict(link=link, name=u"{} [Id {}]".format(safe_name(link), link.Id),
                         views=views, reason=reason, current=current,
                         custom_available=custom_available and linked_doc is not None))
    return sorted(rows, key=lambda row: row['name'].lower())


def collect_many_rows(doc, host_views):
    """Show shared settings, or an explicit mixed value across host views."""
    rows = collect_rows(doc, host_views[0])
    for host in host_views[1:]:
        other = dict((unicode(r['link'].Id), r) for r in collect_rows(doc, host))
        for row in rows:
            if row['current'] != other[unicode(row['link'].Id)]['current']:
                row['current'] = tr(u"Разные значения", u"Mixed values")
    return rows


def apply(doc, host_view, choices):
    return apply_many(doc, [host_view], choices)


def apply_many(doc, host_views, choices):
    choices = list(choices)
    return apply_assignments(doc, [(host, choices) for host in host_views])


def apply_assignments(doc, assignments):
    """Apply (instance, linked view or CustomView) pairs in one Revit Undo step.

    Read the existing settings so other supported graphics properties survive.
    Revit validates the actual compatibility in SetLinkOverrides. Any rejection
    rolls back the entire batch, including failures during commit.
    """
    db = _db()
    assignments = [(host, list(choices)) for host, choices in assignments]
    seen = set()
    for host_view, choices in assignments:
        problem = availability(doc, host_view)
        if problem:
            raise ValueError(u"{}: {}".format(safe_name(host_view), problem))
        for link, choice in choices:
            custom, linked_view = _choice(choice)
            key = (host_view, unicode(link.Id))
            if key in seen:
                raise ValueError(tr(u"Связь выбрана повторно: {}", u"Link selected twice: {}").format(safe_name(link)))
            seen.add(key)
            linked_doc = link.GetLinkDocument()
            if custom:
                if not supports_custom(doc):
                    raise ValueError(tr(u"Пользовательские настройки связей требуют Revit 2025 или новее.",
                                        u"Custom link settings require Revit 2025 or later."))
                if linked_doc is None:
                    raise ValueError(tr(u"Связь не загружена", u"Link is unloaded"))
                if linked_view is None:
                    continue
            if (linked_doc is None or linked_view.Document != linked_doc
                    or linked_view.IsTemplate
                    or linked_view.ViewType != host_view.ViewType):
                raise ValueError(tr(u"Вид не подходит для связи: {}", u"View is incompatible with link: {}").format(safe_name(link)))
    if not seen:
        return 0
    transaction = db.Transaction(doc, tr(u"Виды связанных моделей", u"Linked model views"))
    try:
        transaction.Start()
        for host_view, choices in assignments:
            for link, choice in choices:
                custom, linked_view = _choice(choice)
                settings = current_settings(host_view, link)
                if settings is None:
                    settings = db.RevitLinkGraphicsSettings()
                if custom:
                    settings.LinkVisibilityType = db.LinkVisibility.Custom
                else:
                    settings.LinkVisibilityType = db.LinkVisibility.ByLinkView
                if linked_view is not None:
                    settings.LinkedViewId = linked_view.Id
                host_view.SetLinkOverrides(link.Id, settings)
        status = transaction.Commit()
        if status != db.TransactionStatus.Committed:
            raise RuntimeError(tr(u"Revit не сохранил настройки связей.", u"Revit did not commit the link settings."))
    except Exception:
        if transaction.GetStatus() == db.TransactionStatus.Started:
            transaction.RollBack()
        raise
    finally:
        transaction.Dispose()
    return len(seen)

