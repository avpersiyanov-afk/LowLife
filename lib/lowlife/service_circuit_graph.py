# -*- coding: utf-8 -*-
import heapq
import math
from collections import defaultdict
from itertools import product

from lowlife.scs_circuits import bfs_component
from lowlife.tray_connection_core import horizontal_distance


class PathResult(object):
    def __init__(self, node_ids, length, edge_ids=None):
        self.node_ids = node_ids
        self.length = length
        self.edge_ids = list(edge_ids or [])
        self.parts = []

class Graph(object):
    def __init__(self):
        self.nodes = {}
        self.edges = {}
        self.neighbors = {}
        self.terminals = {}

        self.index = defaultdict(list)
        self.dirty = False

    def nearby(self, point, radius):
        seen = set()
        for cell in _cells(point, point, radius):
            for edge in self.index.get(cell, ()):
                key = edge["key"]
                if key not in seen:
                    seen.add(key)
                    yield self.edges[key]

    def with_junction(self, point, target, t, node, key):
        """Join just two components. Never intersect or snap to the estimate."""
        local = Graph()
        local.nodes = self.nodes.copy()
        local.terminals = self.terminals
        local.index = self.index
        local.edges = {k: dict(e, cuts=e["cuts"].copy()) for k, e in self.edges.items()}
        local.edges[target["key"]]["cuts"][t] = node
        local.nodes[node] = node
        local.edges[key] = dict(id=key, install="step", length=_distance(point, node),
                                cuts={0.0: point, 1.0: node})
        left, right = self.components[point], self.components[target["a"]]
        local.components = {n: left if root == right else root
                            for n, root in self.components.items()}
        local.components[node] = left
        local.dirty = True
        return local

    def with_waypoints(self, specification):
        """Cut only a private graph at ordered line midpoints or explicit ends."""
        from copy import copy
        local = copy(self)
        local.nodes = self.nodes.copy()
        local.edges = self.edges.copy()
        local.dirty = True
        points = []
        for item in specification.split(","):
            token, sep, end = item.strip().partition("@")
            if (not token or any(ch not in "0123456789" for ch in token)
                    or len(token) > 19 or (sep and end not in ("0", "1"))):
                return None, []
            line_id = int(token)
            matches = [e for e in local.edges.values() if e["id"] == line_id
                       and e["install"] not in ("step", "shaft", "shaft_clearance")]
            if len(matches) != 1:
                return None, []
            edge = matches[0]
            t = float(end) if sep else 0.5
            if t not in edge["cuts"]:
                node = _key([(a+b)/2.0 for a, b in zip(edge["a"], edge["b"])])
                if node in local.nodes and node not in edge["cuts"].values():
                    return None, []
                local.nodes[node] = node
                edge = dict(edge, cuts=edge["cuts"].copy())
                edge["cuts"][t] = node
                local.edges[edge["key"]] = edge
            points.append(edge["cuts"][t])
        return local, points

    def refresh(self):
        """Keep original edges for projection. Route only between consecutive cuts."""
        if not self.dirty:
            return
        self.neighbors = defaultdict(list)
        for edge in self.edges.values():
            cuts = sorted(edge["cuts"].items())
            for (lo, a), (hi, b) in zip(cuts, cuts[1:]):
                part = {"id": edge["id"], "length": edge["length"] * (hi - lo),
                        "install": edge["install"], "a": a, "b": b}
                self.neighbors[a].append((b, part))
                self.neighbors[b].append((a, part))
        self.dirty = False


def _cells(a, b, margin=0.0):
    # 10 ft buckets, including both boundaries and negative coordinates.
    return product(*(range(int(math.floor((min(x, y) - margin) / 10.0)),
                           int(math.floor((max(x, y) + margin) / 10.0)) + 1)
                     for x, y in zip(a, b)))


def _key(point):
    return tuple(round(float(v), 6) for v in point)

def _distance(a, b):
    return abs(a[0]-b[0]) + abs(a[1]-b[1]) + abs(a[2]-b[2])


def _projection(edge, point):
    a, b = edge["a"], edge["b"]
    dx, dy, dz = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    dot = (point[0]-a[0])*dx + (point[1]-a[1])*dy + (point[2]-a[2])*dz
    t = max(0.0, min(1.0, dot / (dx*dx + dy*dy + dz*dz)))
    return t, (a[0]+t*dx, a[1]+t*dy, a[2]+t*dz)


def build_graph(curves, tolerance=0.01, intersections=False):
    graph = Graph()
    buckets = defaultdict(list)
    for curve in curves:
        ends = []
        for point in (curve["p0"], curve["p1"]):
            node = _key(point)
            if tolerance and node not in graph.nodes:
                matches = (n for cell in _cells(node, node, tolerance)
                           for n in buckets.get(cell, ()) if _distance(node, n) <= tolerance)
                node = next(matches, node)
            if node not in graph.nodes:
                graph.nodes[node] = node
                buckets[next(_cells(node, node))].append(node)
            ends.append(node)
        a, b = ends
        for point in curve.get("terminals", ()):
            graph.terminals[_key(point)] = a if point[2] == curve["p0"][2] else b
        if a == b:
            continue
        key = (a, b, curve.get("id"))
        edge = {"key": key, "id": curve.get("id"), "a": a, "b": b,
                "level_id": curve.get("level_id"), "workset_id": curve.get("workset_id"),
                "length": float(curve.get("length", math.hypot(horizontal_distance(a, b), a[2]-b[2]))),
                "install": curve.get("install"), "cuts": {0.0: a, 1.0: b}}
        if not (0 <= edge["length"] < float("inf")):
            from lowlife.i18n import tr
            raise ValueError(tr(u"Некорректная длина участка ID {}", u"Invalid length for edge ID {}").format(edge["id"]))
        graph.edges[key] = edge
        for cell in _cells(a, b):
            graph.index[cell].append(edge)

    # A branch may terminate in the middle of a continuous run.
    for node in graph.nodes:
        for edge in graph.nearby(node, tolerance):
            if node == edge["a"] or node == edge["b"]:
                continue
            t, projected = _projection(edge, node)
            if 0 < t < 1 and _distance(node, projected) <= tolerance:
                edge["cuts"][t] = node
    if intersections:
        # Only drawn routes. Physical crossings require actual junctions.
        from lowlife.fire_boxes_core import line_intersection, sub, cross, dot
        from itertools import combinations
        seen = set()
        for bucket in graph.index.values():
            for e, f in combinations(bucket, 2):
                pair = (e["key"], f["key"])
                if pair in seen or e["install"] in ("shaft", "shaft_clearance", "step") or f["install"] in ("shaft", "shaft_clearance", "step"):
                    continue
                seen.add(pair)
                if any(max(e["a"][i], e["b"][i]) + tolerance < min(f["a"][i], f["b"][i])
                       or max(f["a"][i], f["b"][i]) + tolerance < min(e["a"][i], e["b"][i])
                       for i in range(3)):
                    continue
                d, v = sub(e["b"], e["a"]), sub(f["b"], f["a"])
                normal = cross(d, v)
                if dot(normal, normal) < 1e-8 * dot(d, d) * dot(v, v):
                    continue
                try:
                    node = _key(line_intersection(e["a"], d, f["a"], v, tolerance))
                except ValueError:
                    continue
                t, p = _projection(e, node)
                u, q = _projection(f, node)
                if (0 < t < 1 and 0 < u < 1 and _distance(p, q) <= tolerance
                        and node not in e["cuts"].values() and node not in f["cuts"].values()):
                    graph.nodes[node] = node
                    e["cuts"][t] = f["cuts"][u] = node
    graph.dirty = True
    graph.refresh()
    adjacency = {a: [b for b, _ in links] for a, links in graph.neighbors.items()}
    graph.components = {}
    for node in sorted(adjacency):
        if node not in graph.components:
            for member in bfs_component(adjacency, node):
                graph.components[member] = node
    return graph


def find_path(graph, start, end):
    graph.refresh()
    start = _key(start); end = _key(end)
    if start not in graph.nodes or end not in graph.nodes:
        return PathResult([], None)
    queue = [(0.0, start)]
    costs = {start: 0.0}; previous = {}
    while queue:
        cost, node = heapq.heappop(queue)
        if node == end:
            break
        if cost != costs.get(node):
            continue
        for neighbor, edge in graph.neighbors.get(node, []):
            candidate = cost + edge["length"]
            if candidate < costs.get(neighbor, float("inf")):
                costs[neighbor] = candidate
                previous[neighbor] = (node, edge)
                heapq.heappush(queue, (candidate, neighbor))
    if end not in costs:
        return PathResult([], None)
    nodes = [end]; edges = []; current = end
    parts = []
    while current != start:
        if len(nodes) > len(previous):
            return PathResult([], None)
        parent, edge = previous[current]
        parts.append((edge["length"], edge["install"]))
        nodes.append(parent); edges.append(edge["id"]); current = parent
    nodes.reverse(); edges.reverse()
    path = PathResult(nodes, costs[end], edges)
    path.parts = parts[::-1]
    return path

def nearest_node(graph, point):
    point = _key(point)
    if not graph.nodes:
        return None
    return min(graph.nodes, key=lambda node: _distance(node, point))

def nearest_node_with_distance(graph, point):
    node = nearest_node(graph, point)
    return (node, _distance(node, _key(point))) if node is not None else (None, None)


def attachment_options(graph, point, tolerance, vertical, by_edge=False, scope=None, use_terminal=True,
                       required_level=None):
    """Project in 3D. A separate vertical allowance permits drops to devices."""
    terminal = graph.terminals.get(_key(point))
    if use_terminal and terminal in graph.components and not by_edge:
        return {graph.components[terminal]: (terminal, _distance(point, terminal))}
    # _key rounds coordinates to six decimals in feet.
    tolerance += 0.000002
    if vertical is not None:
        vertical += 0.000002
    radius = tolerance if vertical is None else max(tolerance, vertical)
    best = {}
    preferred = None
    for edge in graph.nearby(point, radius):
        if required_level is not None and edge.get("level_id") != required_level:
            continue
        if edge["install"] in ("shaft", "shaft_clearance", "step"):
            continue
        t, q = _projection(edge, point)
        gap = _distance(point, q)
        if vertical is None:
            if gap > tolerance:
                continue
        elif horizontal_distance(point, q) > tolerance or abs(point[2]-q[2]) > vertical:
            continue
        other_workset = False
        if scope:
            level, device_ws, circuit_ws = scope
            # Keep both the load's and the circuit's components available.
            # A local disconnected stub must not mask a connected main.
            matching = (edge["workset_id"] is not None and edge["workset_id"] in (device_ws, circuit_ws))
            priority = (level is not None and level != edge["level_id"],
                        not matching and (device_ws is not None or circuit_ws is not None))
            other_workset = device_ws is not None and edge["workset_id"] != device_ws
            if preferred is None or priority < preferred:
                preferred = priority
                best.clear()
            elif priority != preferred:
                continue
        rank = (other_workset and gap >= 1e-6, gap, q, edge["a"], edge["b"])
        component = edge["key"] if by_edge else graph.components[edge["a"]]
        if component not in best or rank < best[component][0]:
            best[component] = (rank, edge, t)
    options = {}
    for component, (rank, edge, t) in best.items():
        node = _key(rank[2])
        if t in edge["cuts"]:
            node = edge["cuts"][t]
        elif node not in edge["cuts"].values():
            graph.nodes[node] = node
            edge["cuts"][t] = node
            graph.dirty = True
        options[component] = (node, _distance(point, node))
    # Never move an endpoint already on a route to bypass a real break.
    exact = {key: pair for key, pair in options.items() if pair[1] < 1e-6}
    return exact or options


def shared_run(graph, start, end, tolerance, vertical, start_scope=None, end_scope=None,
               assigned=None, level=None, workset=None):
    """Recover a shared run or compare full routes in a specified workset."""
    left = attachment_options(graph, start, tolerance, vertical, by_edge=True, scope=start_scope)
    right = attachment_options(graph, end, tolerance, vertical, by_edge=True, scope=end_scope)
    if workset is not None:
        eligible = {e["id"] for e in graph.edges.values() if e.get("workset_id") == workset
                    and e.get("level_id") == level and (not assigned or e["id"] in assigned)}
        best = None
        for k, (a, da) in left.items():
            if graph.edges[k]["id"] not in eligible:
                continue
            for j, (b, db) in right.items():
                if (graph.edges[j]["id"] not in eligible or _distance(a, b) <= 0.01
                        or graph.components[graph.edges[k]["a"]] != graph.components[graph.edges[j]["a"]]):
                    continue
                path = find_path(graph, a, b)
                if (not path.length or not eligible.issuperset(path.edge_ids)
                        or any(kind in ("shaft", "shaft_clearance", "step") for _, kind in path.parts)):
                    continue
                candidate = (path.length + da + db, da + db, (a, da), (b, db))
                if best is None or candidate < best:
                    best = candidate
        return best[2:] if best else None
    pairs = [(left[k], right[k]) for k in left if k in right
             and (not assigned or graph.edges[k]["id"] in assigned)
             and (level is None or graph.edges[k].get("level_id") == level)
             and _distance(left[k][0], right[k][0]) > 1e-5]
    return min(pairs, key=lambda pair: (pair[0][1] + pair[1][1], pair)) if pairs else None


def attach_point(graph, point, tolerance=5.0, vertical=None):
    options = attachment_options(graph, point, tolerance, vertical)
    if not options:
        return None, None
    return min(options.values(), key=lambda pair: (pair[1], pair[0]))

