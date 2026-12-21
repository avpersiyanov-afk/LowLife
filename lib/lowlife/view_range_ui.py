# -*- coding: utf-8 -*-
"""Interactive section through the plan range. Heights are in host project feet."""
from Autodesk.Revit.DB import FilteredElementCollector, Floor
from lowlife import geometry, family_section, ui_theme
from lowlife.equipment_tags_links import visible_links
from lowlife.i18n import tr
from lowlife.view_range import MM_IN_FOOT, TOP_OFFSET_MM, cut_offset


def visible_slabs(doc, view):
    spans = set()
    skipped = 0
    for link in [None] + visible_links(doc, view):
        try:
            if link is None:
                floors = FilteredElementCollector(doc, view.Id)
                transform = None
            else:
                floors = FilteredElementCollector(doc, view.Id, link.Id)
                transform = link.GetTotalTransform()
            for floor in floors.OfClass(Floor).WhereElementIsNotElementType():
                box = floor.get_BoundingBox(None)
                if box is None:
                    skipped += 1
                    continue
                ends = [transform.OfPoint(p).Z if transform else p.Z
                        for p in (box.Min, box.Max)]
                spans.add(tuple(sorted(ends)))
        except Exception:
            skipped += 1
    return sorted(spans, reverse=True), skipped


def choose_range(doc, view, template):
    from System.Windows import Window, Thickness, WindowStartupLocation
    from System.Windows.Controls import (StackPanel, Button, ComboBox, Canvas,
                                         TextBlock, Orientation, Border)
    from System.Windows.Media import Brushes

    base = view.GenLevel
    above, note = family_section.level_above(doc, base, template)
    levels = geometry.get_document_levels(doc)
    spans, skipped = visible_slabs(doc, view)
    window = Window()
    window.Title = tr(u"Секущий диапазон")
    window.Width, window.Height = 730, 690
    window.WindowStartupLocation = WindowStartupLocation.CenterScreen
    body = StackPanel()
    body.Margin = Thickness(16)
    window.Content = body

    def label(parent, caption):
        block = TextBlock()
        block.Text = caption
        block.Margin = Thickness(0, 5, 0, 4)
        parent.Children.Add(block)
        return block

    def mark(z):
        return u"{:+.3f}".format(float(z * MM_IN_FOOT / 1000.0))

    def datum(level):
        return mark(level.ProjectElevation) + u"   " + geometry.level_name(level)

    label(body, view.Name + u"   ·   " + datum(base))
    if note:
        label(body, note)
    if not spans:
        label(body, tr(u"На плане не найдено видимых плит.", u"No visible slabs found on this plan."))
    if skipped:
        label(body, tr(u"Пропущено источников или плит: {}", u"Skipped sources or slabs: {}").format(skipped))
    label(body, tr(u"Отметки от нуля проекта, м   ·   Серый — габариты плит",
                   u"Project elevations, m   ·   Grey shows slab extents"))
    from System.Windows.Input import Cursors
    label(body, tr(u"Тяните оранжевые ручки вверх или вниз. У границ плит и уровней работает привязка.",
                   u"Drag the orange handles vertically. They snap to slab faces and levels."))
    canvas = Canvas()
    canvas.Background = Brushes.Transparent
    canvas.ClipToBounds = True
    canvas.Height = 285
    body.Children.Add(canvas)
    unlimited = tr(u"неограниченно")
    upper = [(unlimited, None, 0.0)]
    lower = []
    for level in levels:
        z = level.ProjectElevation
        if z > base.ProjectElevation:
            upper.append((datum(level) + u"   −200 mm", level, TOP_OFFSET_MM))
        if z <= base.ProjectElevation:
            lower.append((datum(level), level, 0.0))
    top_default = next(i for i, item in enumerate(upper) if (item[1] is None and above is None) or (item[1] and above and item[1].Id == above.Id))
    bottom_default = next(i for i, item in enumerate(lower) if item[1].Id == base.Id)
    for lo, hi in spans:
        for z, name in [(lo, tr(u"Низ плиты", u"Slab underside")),
                        (hi, tr(u"Верх плиты", u"Slab top"))]:
            item = (u"{}   {}   [{} … {}]".format(mark(z), name, mark(lo), mark(hi)),
                    base, (z - base.ProjectElevation) * MM_IN_FOOT)
            lower.append(item)
            upper.append(item)

    def picker(title, items, default):
        label(body, title)
        box = ComboBox()
        for caption, level, offset in items:
            box.Items.Add(caption)
        box.SelectedIndex = default
        body.Children.Add(box)
        return box

    top = picker(tr(u"Исходный верх", u"Initial top"), upper, top_default)
    bottom = picker(tr(u"Исходный низ и глубина", u"Initial bottom and depth"), lower, bottom_default)
    status = label(body, u"")
    buttons = StackPanel()
    buttons.Orientation = Orientation.Horizontal
    body.Children.Add(buttons)
    apply_button = Button()
    apply_button.Content = tr(u"Применить")
    cancel = Button()
    cancel.Content = tr(u"Отмена")
    cancel.IsCancel = True
    reset = Button()
    reset.Content = tr(u"Автоподбор", u"Auto range")
    for button in (apply_button, reset, cancel):
        button.MinWidth = 115
        button.Margin = Thickness(0, 6, 8, 0)
        buttons.Children.Add(button)
    selected = []

    manual = {}
    drag = {}
    axis = {}
    anchors = [lv.ProjectElevation for lv in levels] + [z for span in spans for z in span]

    def redraw():
        _, low, delta = lower[bottom.SelectedIndex]
        _, high, shift = upper[top.SelectedIndex]
        if 0 in manual:
            high = high or base
            shift = (manual[0] - high.ProjectElevation) * MM_IN_FOOT
        if 2 in manual:
            delta = (manual[2] - low.ProjectElevation) * MM_IN_FOOT
        b = low.ProjectElevation + delta / MM_IN_FOOT
        t = high.ProjectElevation + shift / MM_IN_FOOT if high else None
        cut_mm = ((manual[1] - base.ProjectElevation) * MM_IN_FOOT if 1 in manual
                  else cut_offset(base, high, shift))
        cut = base.ProjectElevation + cut_mm / MM_IN_FOOT
        depth = manual.get(3, b)
        selected[:] = [low, delta, high, shift, cut_mm, (depth - low.ProjectElevation) * MM_IN_FOOT]
        valid = depth <= b + 1e-9 and b <= cut + 1e-9 and (t is None or cut < t)
        apply_button.IsEnabled = valid
        status.Text = u"" if valid else tr(u"Проверьте порядок: глубина ≤ низ ≤ секущая < верх.",
                                           u"Check order: depth ≤ bottom ≤ cut < top.")
        canvas.Children.Clear()
        if not drag:
            zs = [b, depth, cut, base.ProjectElevation, low.ProjectElevation]
            zs.extend(z for span in spans for z in span)
            if high:
                zs.extend([t, high.ProjectElevation])
            axis['max'] = max(zs)
            axis['scale'] = 210.0 / max(max(zs) - min(zs), 4.0)

        def y(z):
            return 36 + (axis['max'] - z) * axis['scale']

        def bar(x, pos, width, height, brush, opacity=1.0):
            rect = Border()
            rect.Width, rect.Height = width, max(2.0, height)
            rect.Background, rect.Opacity = brush, opacity
            Canvas.SetLeft(rect, x)
            Canvas.SetTop(rect, pos)
            canvas.Children.Add(rect)
            return rect

        start = y(t) if high else 14
        bar(100, y(b), 195, y(depth) - y(b), Brushes.Gray, 0.18)
        bar(100, start, 195, y(b) - start, Brushes.SteelBlue, 0.18)
        for lo, hi in spans:
            slab = bar(15, y(hi), 265, y(lo) - y(hi), Brushes.Gray, 0.6)
            slab.ToolTip = mark(lo) + u" … " + mark(hi)
        marks = sorted(set(z for span in spans for z in span), reverse=True)
        last_mark = -20
        for i, z in enumerate(marks[:14]):
            last_mark = max(last_mark + 19, min(y(z), 264 - 19 * (min(len(marks), 14) - i - 1)))
            block = label(canvas, mark(z))
            Canvas.SetTop(block, last_mark - 12)
        for level in (low, base, high):
            if level is not None:
                bar(95, y(level.ProjectElevation), 200, 1, Brushes.SteelBlue).ToolTip = datum(level)
        rows = [(start, tr(u"Верх", u"Top"), mark(t) if high else unlimited, high),
                (y(cut), tr(u"Секущая", u"Cut"), mark(cut), base),
                (y(b), tr(u"Низ", u"Bottom"), mark(b), low),
                (y(depth), tr(u"Глубина", u"Depth"), mark(depth), low)]
        last = -30
        for index, key in enumerate(sorted(range(4), key=lambda k: rows[k][0])):
            pos, name, value, level = rows[key]
            bar(95, pos, 215, 2, Brushes.DarkOrange)
            last = max(min(pos, 201 + 23 * index), last + 23)
            block = label(canvas, u"{}   {}   {}".format(
                value, name, geometry.level_name(level) if level else u""))
            Canvas.SetLeft(block, 320)
            Canvas.SetTop(block, last - 14)
        # Separate horizontal positions keep coincident planes independently draggable.
        for key, (pos, name, value, level) in enumerate(rows):
            grip = bar(112 + key * 51, pos - 10, 32, 21, Brushes.DarkOrange)
            grip_text = TextBlock()
            grip_text.Text = u"  ↕ " + name[0]
            grip_text.Foreground = Brushes.Black
            grip.Child = grip_text
            grip.Cursor = Cursors.SizeNS
            grip.ToolTip = name + u"   " + value
            grip.Tag = key
            grip.MouseLeftButtonDown += begin_drag

    def begin_drag(sender, event):
        if canvas.CaptureMouse():
            drag.update(key=int(sender.Tag), origin=event.GetPosition(canvas).Y,
                        center=Canvas.GetTop(sender) + 10)
            event.Handled = True

    def move_handle(key, pos):
        z = axis['max'] + (36 - pos) / axis['scale']
        nearest = min(anchors, key=lambda a: abs(a - z))
        if abs(nearest - z) * axis['scale'] <= 4:
            z = nearest
        else:
            z = round(z * MM_IN_FOOT) / MM_IN_FOOT
        if key == 0 and 1 not in manual:
            manual[1] = base.ProjectElevation + selected[4] / MM_IN_FOOT
        manual[key] = z
        redraw()

    def move(sender, event):
        if drag:
            dy = event.GetPosition(canvas).Y - drag['origin']
            if abs(dy) >= 1 or drag.get('moved'):
                drag['moved'] = True
                move_handle(drag['key'], drag['center'] + dy)

    def finish(sender, event):
        if drag:
            drag.clear()
            canvas.ReleaseMouseCapture()
            redraw()

    def pick(sender, event):
        manual.pop(0 if sender == top else 2, None)
        if sender == bottom:
            manual.pop(3, None)
        redraw()

    canvas.MouseMove += move
    canvas.MouseLeftButtonUp += finish
    canvas.LostMouseCapture += finish

    def restore(sender, event):
        manual.clear()
        top.SelectedIndex = top_default
        bottom.SelectedIndex = bottom_default
        redraw()

    reset.Click += restore

    def accept(sender, event):
        window.DialogResult = True

    top.SelectionChanged += pick
    bottom.SelectionChanged += pick
    apply_button.Click += accept
    ui_theme.apply(window)
    redraw()
    return tuple(selected) if window.ShowDialog() else None
