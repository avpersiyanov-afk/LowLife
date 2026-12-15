# -*- coding: utf-8 -*-
"""Snow drawn outside ribbon layout. Only WPF advances animation frames."""

import os

from lowlife import settings_core, winter_icons

_OPTIONS = settings_core.JsonStore('LowLifeSnow_settings.json', share=False)
_KEY = 'LowLife.snow.overlay'

# Coordinates and radii on a 32 DIP icon. Each strip repeats seamlessly.
STRIPS = (
    (6.0, ((5, 3, 0.8), (24, 11, 0.8), (11, 23, 0.8))),
    (3.0, ((17, 7, 1.1), (28, 19, 1.1), (4, 27, 1.1))),
)


def _layer(size):
    from System import TimeSpan
    from System.Windows import Point, Rect, Duration
    from System.Windows.Media import (Brushes, DrawingGroup, EllipseGeometry,
                                      GeometryDrawing, Pen, RectangleGeometry,
                                      TranslateTransform)
    from System.Windows.Media.Animation import DoubleAnimation, RepeatBehavior, Timeline

    scale = size / 32.0
    layer = DrawingGroup()
    layer.ClipGeometry = RectangleGeometry(
        Rect(scale, scale, size - 2*scale, size - 2*scale), 5*scale, 5*scale)
    edge = Pen(Brushes.DeepSkyBlue, 0.45 * scale)
    for seconds, flakes in STRIPS:
        strip = DrawingGroup()
        for x, y, radius in flakes:
            for offset in (-32, 0):
                dot = EllipseGeometry(Point(x*scale, (y+offset)*scale),
                                      radius*scale, radius*scale)
                strip.Children.Add(GeometryDrawing(Brushes.White, edge, dot))
        motion = TranslateTransform()
        fall = DoubleAnimation(0.0, size, Duration(TimeSpan.FromSeconds(seconds)))
        fall.RepeatBehavior = RepeatBehavior.Forever
        Timeline.SetDesiredFrameRate(fall, 8)
        motion.BeginAnimation(TranslateTransform.YProperty, fall)
        strip.Transform = motion
        layer.Children.Add(strip)
    return layer


def enabled():
    folder = settings_core.settings_folder()
    if not winter_icons.in_season() or os.path.exists(os.path.join(folder, 'LowLifeSnow.off')):
        return False
    default = os.path.isfile(os.path.join(folder, 'LowLifeSnow.on'))
    return _OPTIONS.read(strict=True).get('enabled', default)


def set_enabled(value):
    if not _OPTIONS.write({'enabled': bool(value)}):
        return False
    active = restart()
    if value and not active:
        _OPTIONS.write({'enabled': False})
        return False
    return True


def _boxes(ribbon, images):
    from System.Windows import Point
    result = []
    for image in images:
        if not image.IsVisible or not image.IsArrangeValid:
            continue
        size = min(image.ActualWidth, image.ActualHeight)
        if not 14 <= size <= 36:
            continue
        pos = image.TranslatePoint(Point(0, 0), ribbon)
        x = pos.X + (image.ActualWidth - size) / 2
        y = pos.Y + (image.ActualHeight - size) / 2
        if 0 <= x <= ribbon.ActualWidth - size and 0 <= y <= ribbon.ActualHeight - size:
            result.append((round(x, 1), round(y, 1), round(size, 1)))
    return tuple(result)


def _images():
    from System.Windows.Controls import Image
    from System.Windows.Media import VisualTreeHelper
    from lowlife import ribbon_focus
    for image in ribbon_focus.visible_elements():
        if not isinstance(image, Image):
            continue
        parent = image
        while parent is not None:
            context = getattr(parent, 'DataContext', None)
            if ribbon_focus.is_lowlife_item_id(getattr(context, 'Id', None)):
                yield image
                break
            parent = VisualTreeHelper.GetParent(parent)


def _attach(ribbon, boxes):
    from System.Windows.Documents import Adorner, AdornerLayer
    from System.Windows.Media import TranslateTransform

    layer = AdornerLayer.GetAdornerLayer(ribbon)
    if layer is None:
        return None
    drawings = {}
    placements = []
    for x, y, size in boxes:
        if size not in drawings:
            drawings[size] = _layer(size)
        placements.append((TranslateTransform(x, y), drawings[size]))

    class Snow(Adorner):
        def __init__(self, element):
            self.IsHitTestVisible = False
            self.ClipToBounds = True

        def OnRender(self, dc):
            for transform, drawing in self.placements:
                dc.PushTransform(transform)
                dc.DrawDrawing(drawing)
                dc.Pop()

    overlay = Snow(ribbon)
    overlay.placements = placements
    layer.Add(overlay)
    def remove():
        layer.Remove(overlay)
        for drawing in drawings.values():
            for strip in drawing.Children:
                strip.Transform.BeginAnimation(TranslateTransform.YProperty, None)

    return remove


class _Session(object):
    """Wait for two identical geometry samples before adding the overlay."""

    def __init__(self, ribbon, timer):
        self.ribbon = ribbon
        self.timer = timer
        self.stopped = False
        self.remove = None
        self.images = None
        self.previous = None

    def pause(self, *args):
        self.images = self.previous = None
        if self.remove:
            remove, self.remove = self.remove, None
            try:
                remove()
            except Exception:
                pass

    def stop(self):
        if self.stopped:
            return
        self.stopped = True
        self.timer.Stop()
        self.timer.Tick -= self.tick
        self.ribbon.SizeChanged -= self.pause
        self.pause()

    def tick(self, sender, args):
        from lowlife.ribbon_focus import TAB_NAME
        try:
            tab = self.ribbon.ActiveTab
            if (not self.ribbon.IsVisible or not self.ribbon.IsArrangeValid or not tab
                    or TAB_NAME not in (tab.Id, tab.Title)):
                self.pause()
                return
            if self.images is None:
                self.images = list(_images())
            boxes = _boxes(self.ribbon, self.images)
            if not boxes and self.previous == ():
                # Empty/collapsed ribbon: wait for a resize, tab or theme change.
                return
            if not boxes or boxes != self.previous:
                if self.previous is not None:
                    self.pause()
                self.previous = boxes
            elif not self.remove:
                self.remove = _attach(self.ribbon, boxes)
                if self.remove is None:
                    self.stop()
        except Exception:
            self.stop()


def pause():
    """Called before panel visibility changes, including from another engine."""
    try:
        from System import AppDomain
        session = AppDomain.CurrentDomain.GetData(_KEY)
        if session:
            session.pause()
    except Exception:
        pass


def restart():
    """Replace the previous session on reload or an About checkbox change."""
    try:
        from System import AppDomain, TimeSpan
        domain = AppDomain.CurrentDomain
        old = domain.GetData(_KEY)
        if old:
            domain.SetData(_KEY, None)
            old.stop()
        if not enabled():
            return False
        from System.Windows import SystemParameters
        from System.Windows.Threading import DispatcherTimer, DispatcherPriority
        from Autodesk.Windows import ComponentManager
        if not SystemParameters.ClientAreaAnimation:
            return False
        timer = DispatcherTimer(DispatcherPriority.Background)
        timer.Interval = TimeSpan.FromMilliseconds(400)
        session = _Session(ComponentManager.Ribbon, timer)
        session.ribbon.SizeChanged += session.pause
        timer.Tick += session.tick
        domain.SetData(_KEY, session)
        timer.Start()
        return True
    except Exception:
        return False
