# -*- coding: utf-8 -*-
"""Standalone schematic plans from AR snapshots in host coordinates."""
import io
from lowlife import ar_levels_core as core
from lowlife.documentation_html import render_template
from lowlife.i18n import tr


def render(before, current, changes, plans=None, impact=None):
    labels = dict(
        title=tr(u"Изменения АР", u"AR changes"),
        added=tr(u"Добавлено", u"Added"), removed=tr(u"Удалено", u"Removed"),
        changed=tr(u"Изменено", u"Changed"), levels=tr(u"Уровней с изменениями", u"Levels with changes"),
        all=tr(u"Все изменения", u"All changes"), empty=tr(u"Изменений нет", u"No changes"),
        categories=tr(u"Все категории", u"All categories"),
        old=tr(u"Было", u"Before"), new=tr(u"Стало", u"After"),
        fit=tr(u"Весь этаж", u"Fit level"), mm=tr(u"мм", u"mm"),
        hint=tr(u"Выберите элемент, чтобы приблизить его. Колесо мыши меняет масштаб.",
                u"Select an element to zoom in. Scroll to zoom."),
        legend=tr(u"Красный — прежнее положение, зелёный — новое, оранжевый — изменение на месте.",
                  u"Red marks previous positions, green new positions and orange in-place changes."),
        plan=tr(u"План АР", u"AR plan"), skipped=tr(u"Пропущено при чтении", u"Skipped while reading"),
        fallback=tr(u"План недоступен. Показана схема по снимку.", u"Plan unavailable. Showing snapshot bounds."),
        marks=tr(u"Подсветка", u"Highlights"), names=tr(u"Помещения", u"Rooms"),
        coords=tr(u"Центр XY, низ Z и размеры XYZ в мм", u"XY centre, bottom Z and XYZ dimensions in mm"))
    model = current.get('source', [])[:1] == ['model']
    title = current.get('link_name', '')
    if model:
        title = u" → ".join((before['link_name'], title))
        labels['coords'] += tr(u". XYZ — точка вставки или ось стены в мм",
                               u". XYZ shows the insertion point or wall axis in mm")
    if impact is not None:
        from lowlife.ar_impact import SYSTEMS
        labels.update(dict((key, tr(value, key)) for key, value in SYSTEMS.items()))
        labels.update(arch=tr(u"АР", u"AR"), instance=tr(u"Связь", u"Link"),
                      ss=tr(u"Элементы СС", u"Low voltage"),
                      systems=tr(u"Все системы", u"All systems"),
                      statuses=tr(u"Все статусы", u"All statuses"),
                      collision=tr(u"Коллизия", u"Collision"),
                      review=tr(u"Требуется проверка", u"Review required"),
                      history=tr(u"Прежнее положение", u"Previous position"),
                      support=tr(u"Изменение основания", u"Host changed"),
                      room=tr(u"Граница помещения", u"Room boundary"),
                      unknown=tr(u"Не определено", u"Unclassified"),
                      copy=tr(u"Копировать ID", u"Copy ID"))
    fields = dict(box=tr(u"Габариты и положение", u"Bounds and position"),
                  location=tr(u"Расположение", u"Location"), type=tr(u"Тип", u"Type"),
                  type_id=tr(u"ID типа", u"Type ID"), name=tr(u"Имя", u"Name"),
                  category=tr(u"Категория", u"Category"), number=tr(u"Номер", u"Number"),
                  boundary=tr(u"Контур", u"Boundary"), area=tr(u"Площадь", u"Area"),
                  Flipped=tr(u"Отражение", u"Flip"), HandFlipped=tr(u"Сторона", u"Hand"),
                  FacingFlipped=tr(u"Ориентация", u"Facing"))
    pages = []
    levels = set(core.level_differences(before, current))
    for uid in sorted(levels.union(changes), key=lambda k: -len(changes.get(k, []))):
        items = []
        for change in changes.get(uid, []):
            kind, a, b = change
            obj = b or a
            delta = [fields.get(k, k) for k in sorted(set(a) | set(b))
                     if a.get(k) != b.get(k) and (k != 'number' or
                         before.get('room_number_param') == current.get('room_number_param'))] if a and b else []
            if obj.get('room') and a and b:
                delta = [tr(u"Название помещения", u"Room name")]
            boxes = [(key, core.rectangle(box, pad)) for key, box, pad in core.markers(change)]
            items.append(dict(kind=kind, id=str(obj['id']), category=obj['category'],
                              old=core.description(a, model), new=core.description(b, model), delta=delta, boxes=boxes))
        plan = (plans or {}).get(uid)
        rows = {} if plan else current['rows'][uid] or before['rows'][uid]
        rooms = [loop for row in rows.values() for loop in row.get('boundary') or [] if loop]
        bounds = [row['box'] for row in rows.values() if row.get('box') and not row.get('boundary')]
        note = u""
        if uid in levels:
            note = u" \u2192 ".join(u"{} \u00b7 {} {}".format(s['level_names'].get(uid, u"\u2014"),
                                s.get('level_z_mm', {}).get(uid, u"\u2014"), labels['mm']) for s in (before, current))
        pages.append(dict(level=uid, name=current['level_names'].get(uid) or before['level_names'][uid],
                          items=items, rooms=rooms, bounds=bounds, note=note, plan=plan))
    moved = 'link_frame_mm' in before and before['link_frame_mm'] != current.get('link_frame_mm')
    warning = tr(u"Изменено положение связи АР.", u"The AR link placement changed.") if moved else u""
    if before.get('missing_room_names'):
        warning = tr(u"В первом снимке нет названий помещений. Сравнены только стены, двери и окна.",
                     u"The first snapshot has no room names. Only walls, doors and windows were compared.")
    return render_template('ar_levels.html', dict(labels=labels, impact=impact, pages=pages, warning=warning,
                           link=title, times=[before['time'], current['time']],
                           total=len(current['levels'])))


def save(path, before, current, changes, plans=None, impact=None):
    html = render(before, current, changes, plans, impact)
    with io.open(path, 'w', encoding='utf-8') as out:
        out.write(html)
