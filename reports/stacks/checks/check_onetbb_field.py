"""Wave 2 runnable checks — onetbb-field.

Runs the FIELD package only (onetbb_field only; never imports or
executes the pristine oneTBB clone — it is a C++ library, and this
build replaces its work-scheduling surface). Expected values are
hand-computed. Corrections record: first run 30/30 PASS — no library
or script corrections were needed.
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="onetbb-field-check-")
_STORE = os.path.join(_TD, "store")
os.environ["FIELD_STORE_DIR"] = _STORE

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "onetbb-field"))

from onetbb_field import (
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    TaskArena,
    TaskGroup,
    parallel_for,
    parallel_reduce,
    parallel_scan,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


space = FieldAddressSpace(_STORE)
arena = TaskArena("check-arena", space=space)

# --- 1. arena: the constitution is declared, not probed ------------------------
check("arena max_concurrency is the 356 constitution",
      arena.max_concurrency == FIELD_UNITS_TOTAL == 356, str(arena.max_concurrency))
info = arena.info()
check("arena info reports 4+96+256",
      info["units"] == {"field_gpu": 4, "field_core": 96, "field_aux": 256}
      and info["max_concurrency"] == 356, str(info["units"]))

# --- 2. parallel_for: squaring a known range -----------------------------------
sq = parallel_for(lambda i: i * i, 0, 10, grainsize=3, arena=arena)
check("parallel_for squares 0..10",
      sq.values == [0, 1, 4, 9, 16, 25, 36, 49, 64, 81], str(sq.values))
off = parallel_for(lambda i: i * i, 3, 8, grainsize=2, arena=arena)
check("parallel_for offset range 3..8", off.values == [9, 16, 25, 36, 49])
check("parallel_for empty range", parallel_for(lambda i: i, 5, 5, arena=arena).values == [])
check("parallel_for reversed range raises",
      raises(lambda: parallel_for(lambda i: i, 8, 3, arena=arena), ValueError))
check("parallel_for bad grainsize raises",
      raises(lambda: parallel_for(lambda i: i, 0, 4, grainsize=0, arena=arena), ValueError))

# --- 3. chunk partitioning covers the range exactly once ------------------------
bounds = [(c.start, c.end) for c in sq.chunks]
check("grainsize=3 chunks over 0..10",
      bounds == [(0, 3), (3, 6), (6, 9), (9, 10)], str(bounds))
covered = [i for (s, e) in bounds for i in range(s, e)]
check("chunks cover the range exactly once (union, no overlap)",
      covered == list(range(10)) and len(covered) == len(set(covered)))
big = parallel_for(lambda i: i, 0, 1000, arena=arena)
big_bounds = [(c.start, c.end) for c in big.chunks]
big_covered = [i for (s, e) in big_bounds for i in range(s, e)]
check("default grainsize: at most one chunk per field unit",
      len(big_bounds) <= 356, f"{len(big_bounds)} chunks")
check("default grainsize: 0..1000 covered exactly once",
      big_covered == list(range(1000)))

# --- 4. dispatch sanity ------------------------------------------------------------
all_records = sq.chunks + big.chunks
check("every chunk address is 256-bit hex",
      all(len(c.address) == 64 and all(ch in "0123456789abcdef" for ch in c.address)
          for c in all_records))
check("every chunk dispatches inside the 356",
      all(0 <= c.unit["unit"] < 356 and c.unit["of_total"] == 356
          and c.unit["kind"] in ("field_gpu", "field_core", "field_aux")
          for c in all_records))
check("each chunk lands its own address",
      len({c.address for c in all_records}) == len(all_records))
check("arena dispatch log records every dispatch",
      len(arena.dispatch_log) >= len(all_records))

# --- 5. parallel_reduce ---------------------------------------------------------------
check("parallel_reduce sum 1..100 = 5050",
      parallel_reduce(range(1, 101), lambda a, b: a + b, 0, arena=arena) == 5050)
check("parallel_reduce sum, grainsize=7, same answer",
      parallel_reduce(range(1, 101), lambda a, b: a + b, 0, grainsize=7, arena=arena) == 5050)
check("parallel_reduce product 1..5 = 120",
      parallel_reduce([1, 2, 3, 4, 5], lambda a, b: a * b, 1, arena=arena) == 120)
check("parallel_reduce max",
      parallel_reduce([3, 1, 4, 1, 5, 9, 2, 6], max, float("-inf"), grainsize=3, arena=arena) == 9)
check("parallel_reduce empty gives identity",
      parallel_reduce([], lambda a, b: a + b, 42, arena=arena) == 42)

# --- 6. parallel_scan ---------------------------------------------------------------------
check("parallel_scan prefix sums [1..5]",
      parallel_scan([1, 2, 3, 4, 5], lambda a, b: a + b, 0, arena=arena) == [1, 3, 6, 10, 15])
check("parallel_scan prefix sums, grainsize=2, same answer",
      parallel_scan([1, 2, 3, 4, 5], lambda a, b: a + b, 0, grainsize=2, arena=arena) == [1, 3, 6, 10, 15])
check("parallel_scan prefix products",
      parallel_scan([1, 2, 3, 4], lambda a, b: a * b, 1, arena=arena) == [1, 2, 6, 24])
check("parallel_scan empty", parallel_scan([], lambda a, b: a + b, 0, arena=arena) == [])

# --- 7. task_group: named tasks, recorded order ----------------------------------------------
group = TaskGroup("check-group", arena=arena)
group.add("first", lambda: 10)
group.add("second", lambda: 20)
group.add("third", lambda: 30)
results = group.run()
check("task_group runs in recorded order", group.order == ["first", "second", "third"])
check("task_group results by name",
      results == {"first": 10, "second": 20, "third": 30}, str(results))
check("task_group run record landed",
      group.record_address is not None and len(group.record_address) == 64)
rec = json.loads(space.resolve(group.record_address).decode("utf-8"))
check("task_group record resolves with order + results",
      rec["order"] == ["first", "second", "third"] and rec["results"]["second"] == 20)

# --- 8. persistence gate: land here, resolve unchanged in a fresh process ----------------------
child_code = f"""
import json, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'onetbb-field')!r})
from onetbb_field.field_layer import FieldAddressSpace
sp = FieldAddressSpace({_STORE!r})
print(json.loads(sp.resolve({sq.address!r}).decode('utf-8')))
print(sp.dispatch_unit({sq.address!r}))
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves result address unchanged",
      len(lines) >= 1 and lines[0] == "[0, 1, 4, 9, 16, 25, 36, 49, 64, 81]",
      lines[0] if lines else (child.stderr.strip() or "no output"))
check("persistence gate: dispatch of the same address is stable across processes",
      len(lines) >= 2 and "'of_total': 356" in lines[1], lines[1] if len(lines) >= 2 else "")

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
