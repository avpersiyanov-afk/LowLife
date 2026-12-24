# -*- coding: utf-8 -*-
class LengthBreakdown(object):
    def __init__(self, total, tray, pipe, pipe_open, unknown, box=0.0):
        self.box = box
        self.total = total; self.tray = tray; self.pipe = pipe; self.pipe_open = pipe_open; self.unknown = unknown

def classify_lengths(parts, unknown_as="pipe"):
    total = tray = pipe = pipe_open = box = unknown = 0.0
    for length, install in parts:
        length = float(length); total += length
        value = (install or "").lower()
        if value in ("box", u"короб", u"в коробе"):
            box += length
        elif "tray" in value or "лот" in value:
            tray += length
        elif "pipe_open" in value or "open" in value or "откры" in value:
            pipe_open += length
        elif "pipe" in value or "труб" in value:
            pipe += length
        else:
            unknown += length
            if unknown_as == "pipe":
                pipe += length
    return LengthBreakdown(total, tray, pipe, pipe_open, unknown, box)


def apply_route_stock(row, percent):
    """Apply one allowance after all shared sections and drops have been counted."""
    if row["status"] != "ok":
        return
    if not 0 <= percent < float("inf"):
        from lowlife.i18n import tr
        raise ValueError(tr(u"Проверьте процент запаса.", u"Check the extra length percentage."))
    factor = 1.0 + percent / 100.0
    row["adjusted"] = LengthBreakdown(**{k: v * factor for k, v in vars(row["parts"]).items()})
    row["stock_percent"] = percent


def apply_scs_stock(row, factors):
    """Apply spare length once, preserving the raw graph and lead lengths."""
    if row["status"] != "ok" or row["circuit"].system_kind != "SCS":
        return
    if not all(1.0 <= k < float("inf") for k in factors):
        from lowlife.i18n import tr
        raise ValueError(tr(u"Проверьте коэффициенты запаса СКС. Минимум 1.",
                            u"Check SCS spare length factors. Minimum 1."))
    tray, pipe, vertical = factors
    weighted = []
    for path, lead, dz in zip(row["paths"], row["leads"], row["lead_vertical"]):
        for (length, kind), a, b in zip(path.parts, path.node_ids, path.node_ids[1:]):
            # Only split the measured length, never add height to a slope twice.
            rise = min(length, abs(b[2] - a[2]))
            factor = pipe if kind in ("pipe", "pipe_open") else tray
            weighted.append(((length - rise) * factor + rise * vertical, kind))
        weighted.append(((lead - dz) * pipe + dz * vertical, "pipe"))
    row["adjusted"] = classify_lengths(weighted, unknown_as=None)
    row["factors"] = factors
