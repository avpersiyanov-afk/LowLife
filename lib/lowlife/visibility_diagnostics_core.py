# -*- coding: utf-8 -*-
"""Detached visibility evidence; no Revit API, no reporting/UI dependency."""

FINITE = "finite"
UNLIMITED = "unlimited"
UNKNOWN = "unknown"
CONFIRMED = "confirmed"
POSSIBLE = "possible"
UNVERIFIED = "unverified"
INFO = "info"

# Internal feet. One millimetre tolerance for touching planes/boxes.
TOLERANCE = 1.0 / 304.8


def plane(state, value=None):
    if state == FINITE:
        return (FINITE, float(value))
    if state in (UNLIMITED, UNKNOWN):
        return (state, None)
    raise ValueError("Invalid plane state")


def union_bound(first, second, lower):
    """Outermost bound of two planes. Unknown must not become a finite clip."""
    if UNLIMITED in (first[0], second[0]):
        return plane(UNLIMITED)
    if UNKNOWN in (first[0], second[0]):
        return plane(UNKNOWN)
    return plane(FINITE, (min if lower else max)(first[1], second[1]))


def range_bounds(planes, ceiling=False):
    """View depth extends down for ordinary plans, upwards for RCP."""
    if ceiling:
        return planes["bottom"], union_bound(planes["top"], planes["depth"], False)
    return union_bound(planes["bottom"], planes["depth"], True), planes["top"]


def outside_range(zmin, zmax, lower, upper, tolerance=TOLERANCE):
    if zmin > zmax:
        raise ValueError("Invalid element bounds")
    if lower[0] == FINITE and upper[0] == FINITE and lower[1] > upper[1]:
        raise ValueError("Inconsistent view range")
    if upper[0] == FINITE and zmin > upper[1] + tolerance:
        return "above"
    if lower[0] == FINITE and zmax < lower[1] - tolerance:
        return "below"
    return None


def disjoint(bounds, clipping, axes=(0, 1, 2), tolerance=TOLERANCE):
    """Bounding boxes in the same coordinate system; touching is not disjoint."""
    low, high = bounds
    cmin, cmax = clipping
    return any(high[i] < cmin[i] - tolerance or low[i] > cmax[i] + tolerance for i in axes)


def summary(findings, membership):
    """Collector membership is evidence, never proof of rendered visibility."""
    levels = set(row["level"] for row in findings)
    if CONFIRMED in levels:
        return "confirmed"
    if POSSIBLE in levels:
        return "possible"
    if UNVERIFIED in levels or membership is None:
        return "unverified"
    return "candidate" if membership else "unexplained"
