# -*- coding: utf-8 -*-
"""WPF snow for both ribbon sizes. No timer or per-frame Revit API calls."""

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
        Timeline.SetDesiredFrameRate(fall, 12)
        motion.BeginAnimation(TranslateTransform.YProperty, fall)
        strip.Transform = motion
        layer.Children.Add(strip)
    return layer


def compositor():
    """Share one snow layer per size across the ribbon, scoped to this load."""
    from System.Windows import Rect, SystemParameters
    from System.Windows.Media import DrawingGroup, DrawingImage, ImageDrawing
    if not SystemParameters.ClientAreaAnimation:
        return None
    layers = {}

    def compose(bitmap):
        size = float(bitmap.Width)
        if size not in layers:
            layers[size] = _layer(size)
        drawing = DrawingGroup()
        drawing.Children.Add(ImageDrawing(bitmap, Rect(0.0, 0.0, size, size)))
        drawing.Children.Add(layers[size])
        return DrawingImage(drawing)

    return compose
