"""Synthetic indexed lookup benchmark, separate from database/API contention tests."""

import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from lowlife.engineering_core import Catalog

tracemalloc.start()
start = time.perf_counter()
rows = {}


def add(kind, uid, **data):
    rows[uid] = dict(entity=kind, id=uid, status="approved", active=True, **data)


add("revit_categories", "cat", name="demo")
add("revit_families", "family", category="cat", name="F")
for i in range(10000):
    add("revit_family_types", str(i), name="T" + str(i), family="family")
    for j in range(5):
        add(
            "equipment_schematic_mappings",
            "m%d-%d" % (i, j),
            model_type=str(i),
            node=str((i + j) % 10000),
            priority=j,
            preferred=True,
            allowed=True,
        )
instances = [
    dict(category="demo", family="F", name="T" + str(i % 10000), unique_id=str(i))
    for i in range(100000)
]
catalog = Catalog(rows)
ready = time.perf_counter()


def process(n):
    hits = 0
    for x in instances[n::4]:
        (uid,) = catalog.identify(x)
        if catalog.schematic(dict(model_type=uid))["selected"]["priority"] == 4:
            hits += 1
    return hits


with ThreadPoolExecutor(4) as pool:
    count = sum(pool.map(process, range(4)))
assert count == 100000
print(
    "Build %.2fs; 4 workers, %d decisions %.2fs; peak %.1f MiB (tracemalloc)"
    % (
        ready - start,
        count,
        time.perf_counter() - ready,
        tracemalloc.get_traced_memory()[1] / 1048576,
    )
)
