# -*- coding: utf-8 -*-
"""Intersection of printed strokes and filled paths in sheet coordinates."""

from collections import defaultdict, namedtuple
from math import floor

from lowlife.scs_addressing import point_to_segment_distance_xy
from lowlife.slab_marks_core import point_in_polygon, polygon_area, polygon_bbox
from lowlife.tag_layout import rect_inflate, rect_intersection, segments_cross
from lowlife.tray_tags_core import clip_segment, lerp


_EPSILON = 1e-8
Shape = namedtuple("Shape", "points radius filled bounds")
Graphics = namedtuple("Graphics", "shapes uncertain")


def shape(points, width=0.0, filled=False):
    """Make a stroke (two points) or a closed filled path."""
    points = tuple(points)
    radius = max(0.0, width) * 0.5
    bounds = rect_inflate(polygon_bbox(points), max(radius, _EPSILON))
    return Shape(points, radius, filled, bounds)


def _edges(item):
    points = item.points
    return zip(points, points[1:] + (points[:1] if item.filled else ()))


def _edges_touch(a, b, c, d, radius):
    if segments_cross(a, b, c, d):
        return True
    return min(point_to_segment_distance_xy(p, q, r)[0]
               for p, q, r in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))) <= radius + _EPSILON


def _touch(first, second):
    if first.filled and point_in_polygon(second.points[0][0], second.points[0][1], first.points):
        return True
    if second.filled and point_in_polygon(first.points[0][0], first.points[0][1], second.points):
        return True
    second_edges = list(_edges(second))
    radius = first.radius + second.radius
    return any(_edges_touch(a, b, c, d, radius)
               for a, b in _edges(first) for c, d in second_edges)


def _cells(bounds, step):
    left, bottom, right, top = [int(floor(value / step)) for value in bounds]
    return ((x, y) for x in range(left, right + 1) for y in range(bottom, top + 1))


def _clip_polygon(points, region):
    for axis, edge, sign in ((0, region[0], 1), (0, region[2], -1),
                             (1, region[1], 1), (1, region[3], -1)):
        if not points:
            break
        clipped = []
        previous = points[-1]
        previous_inside = sign * (previous[axis] - edge) >= 0.0
        for point in points:
            inside = sign * (point[axis] - edge) >= 0.0
            if inside != previous_inside:
                ratio = (edge - previous[axis]) / float(point[axis] - previous[axis])
                clipped.append(lerp(previous, point, ratio))
            if inside:
                clipped.append(point)
            previous, previous_inside = point, inside
        points = clipped
    return points


def _items_in_region(items, region):
    for item in items:
        if rect_intersection(item.bounds, region) is None:
            continue
        x0, y0, x1, y1 = item.bounds
        if region[0] <= x0 and region[1] <= y0 and x1 <= region[2] and y1 <= region[3]:
            yield item
        elif item.filled:
            points = _clip_polygon(item.points, region)
            if len(points) >= 3 and abs(polygon_area(points)) > _EPSILON * _EPSILON:
                yield shape(points, filled=True)
        else:
            a, b = item.points
            interval = clip_segment(a, b, rect_inflate(region, item.radius + _EPSILON))
            if interval is not None:
                yield shape(tuple(lerp(a, b, t) for t in interval), width=item.radius * 2.0)


def find_contact(first, second, region):
    """Return the common bounds of the first touching pair inside the search region."""
    step = max(0.02, (region[2] - region[0]) / 64.0, (region[3] - region[1]) / 64.0)
    buckets = defaultdict(list)
    second = list(_items_in_region(second, region))
    for index, item in enumerate(second):
        area = rect_intersection(item.bounds, region)
        if area is not None:
            for cell in _cells(area, step):
                buckets[cell].append(index)
    for item in _items_in_region(first, region):
        area = rect_intersection(item.bounds, region)
        if area is None:
            continue
        indices = {index for cell in _cells(area, step) for index in buckets.get(cell, ())}
        for index in sorted(indices):
            other = second[index]
            contact = rect_intersection(area, other.bounds)
            if contact is not None and _touch(item, other):
                return contact
    return None


def uncertain_contact(first, second, region):
    """Return whether uncaptured graphics could affect this candidate area."""
    for source, other in ((first, second), (second, first)):
        for bounds in source.uncertain:
            area = rect_intersection(bounds, region)
            if area is None:
                continue
            if any(rect_intersection(area, bounds) for bounds in other.uncertain):
                return True
            x0, y0, x1, y1 = area
            patch = shape(((x0, y0), (x1, y0), (x1, y1), (x0, y1)), filled=True)
            if any(rect_intersection(area, item.bounds) and _touch(patch, item) for item in other.shapes):
                return True
    return False
