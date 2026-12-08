"""Wave 2 runnable checks — openmp-field.

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed. Corrections record: the first
run passed 42/42 with no corrections — no failures to record.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="openmp-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "openmp-field"))

from openmp_field import (
    FieldPayload, assignment_for_index, land_payload, omp_dispatch_unit,
    omp_get_max_threads, omp_get_num_procs, omp_get_num_threads,
    omp_get_thread_kind, omp_get_thread_num, parallel_for,
    partition_indices, reduction, sections,
)
from openmp_field.field_layer import (
    FIELD_AUX_UNITS, FIELD_CORE_UNITS, FIELD_GPU_UNITS, FIELD_UNITS_TOTAL,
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


def kind_of(unit):
    # hand-stated constitution boundaries: 0-3 gpu, 4-99 core, 100-355 aux
    if unit < 4:
        return "field_gpu"
    if unit < 100:
        return "field_core"
    return "field_aux"


# --- 1. the query surface: team size is the constitution, never the host ------
check("omp_get_num_threads is 356", omp_get_num_threads() == 356)
check("omp_get_max_threads is 356", omp_get_max_threads() == 356)
check("omp_get_num_procs is 356 (no host probing)", omp_get_num_procs() == 356)
check("constitution split 4/96/256",
      (FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS) == (4, 96, 256)
      and FIELD_UNITS_TOTAL == 4 + 96 + 256 == 356)

# --- 2. payload landing / resolution -------------------------------------------
p = land_payload([1, 2, 3, 4, 5, 6], name="six")
check("payload round-trip", p.values() == [1, 2, 3, 4, 5, 6])
check("payload dtype int", p.dtype == "int64", p.dtype)
check("payload address is 256-bit hex",
      len(p.address) == 64 and all(c in "0123456789abcdef" for c in p.address),
      p.address[:16] + "…")
fp = land_payload([1.5, -0.25], name="floats")
check("float payload round-trip", fp.values() == [1.5, -0.25] and fp.dtype == "float64")
check("each payload lands its own address", p.address != fp.address)
check("non-numeric element refused",
      raises(lambda: land_payload([1, "x"]), TypeError))

# --- 3. thread num = dispatch unit resolved from the address -------------------
# hand-computed from the shared layer's rule: int(address[:8], 16) % 356
expected_unit = int(p.address[:8], 16) % 356
check("omp_get_thread_num resolves from address",
      omp_get_thread_num(p) == expected_unit, str(expected_unit))
check("thread num inside the 356", 0 <= omp_get_thread_num(p) < 356)
check("thread kind matches hand-stated boundaries",
      omp_get_thread_kind(p) == kind_of(expected_unit), kind_of(expected_unit))
du = omp_dispatch_unit(p)
check("dispatch unit dict", du == {"unit": expected_unit,
                                   "kind": kind_of(expected_unit),
                                   "of_total": 356}, str(du))

# --- 4. partition by address dispatch: exact coverage ---------------------------
part5 = partition_indices(5, p)
base = expected_unit
check("small partition: consecutive units from the base, singletons in order",
      [r["unit"] for r in part5] == [(base + i) % 356 for i in range(5)]
      and [r["indices"] for r in part5] == [[i] for i in range(5)],
      str(part5))
check("small partition kinds follow the boundaries",
      all(r["kind"] == kind_of(r["unit"]) for r in part5))
check("assignment_for_index agrees with the partition",
      assignment_for_index(3, p) == {"index": 3, "unit": (base + 3) % 356,
                                     "kind": kind_of((base + 3) % 356)})

big = land_payload(list(range(720)), name="big")
big_part = partition_indices(720, big)
all_indices = [i for r in big_part for i in r["indices"]]
check("720-item partition covers every index exactly once (no overlap/gap)",
      sorted(all_indices) == list(range(720)) and len(all_indices) == 720)
check("720-item partition reaches all 356 units", len(big_part) == 356,
      str(len(big_part)))
check("all three dispatch kinds reachable in the partition",
      {r["kind"] for r in big_part} == {"field_gpu", "field_core", "field_aux"})
# 720 = 2*356 + 8: the first 8 units in assignment order carry 3, the rest 2
check("720-item partition loads: first 8 units x3, remaining x2",
      [len(r["indices"]) for r in big_part[:8]] == [3] * 8
      and [len(r["indices"]) for r in big_part[8:]] == [2] * 348)
check("empty partition is empty", partition_indices(0, p) == [])
check("negative partition raises", raises(lambda: partition_indices(-1, p), ValueError))

# --- 5. parallel-for over a landed payload, hand-computed -----------------------
src = land_payload([1, 2, 3, 4, 5, 6], name="to-double")
doubled, dpart = parallel_for(src, lambda i, v: v * 2)
check("parallel-for doubling", doubled.values() == [2, 4, 6, 8, 10, 12],
      str(doubled.values()))
check("parallel-for result is a new landed payload",
      doubled.address != src.address and len(doubled.address) == 64)
check("parallel-for partition matches partition_indices",
      dpart == partition_indices(6, src))
indexed, _ = parallel_for(land_payload([10, 10, 10], name="idx"),
                          lambda i, v: v + i)
check("parallel-for passes the index", indexed.values() == [10, 11, 12],
      str(indexed.values()))
check("parallel-for over a plain list lands it first",
      parallel_for([3, 1, 4], lambda i, v: v + 100)[0].values() == [103, 101, 104])

# --- 6. reduction clause ---------------------------------------------------------
ten = land_payload(list(range(1, 11)), name="ten")
check("reduction sum 1..10 = 55", reduction(ten, "sum") == 55, str(reduction(ten)))
check("reduction prod 1..5 = 120",
      reduction(land_payload([1, 2, 3, 4, 5], name="five"), "prod") == 120)
check("reduction min/max", reduction(ten, "min") == 1 and reduction(ten, "max") == 10)
check("reduction with (callable, identity)",
      reduction(ten, (lambda a, b: a + b, 0)) == 55)
check("reduction sum of empty is the identity 0",
      reduction(land_payload([], name="empty"), "sum") == 0)
check("reduction min of empty raises",
      raises(lambda: reduction(land_payload([], name="empty2"), "min"), ValueError))
check("unknown reduction raises", raises(lambda: reduction(ten, "xor"), ValueError))

# --- 7. sections as named task records --------------------------------------------
recs = sections({"alpha": lambda: [1, 2], "beta": lambda: 7,
                 "gamma": lambda: [3.5]})
check("section records keep names and order",
      [r.name for r in recs] == ["alpha", "beta", "gamma"])
check("section results", [r.result for r in recs] == [[1, 2], 7, [3.5]])
check("each section lands its own address",
      len({r.address for r in recs}) == 3
      and all(len(r.address) == 64 for r in recs))
check("section dispatch inside the 356 with hand-stated kind",
      all(0 <= r.dispatch["unit"] < 356
          and r.dispatch["kind"] == kind_of(r.dispatch["unit"]) for r in recs))
check("section record as_dict",
      recs[1].as_dict()["name"] == "beta" and recs[1].as_dict()["result"] == 7
      and recs[1].as_dict()["unit"] == recs[1].dispatch["unit"])

# --- 8. persistence gate: land here, resolve unchanged in a fresh process ---------
addr = doubled.address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'openmp-field')!r})
from openmp_field import FieldPayload, omp_get_thread_num
pl = FieldPayload.from_address({addr!r})
print(pl.values())
print(pl.dtype, len(pl), omp_get_thread_num(pl))
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      len(lines) == 2 and lines[0] == "[2, 4, 6, 8, 10, 12]"
      and lines[1].startswith("int64 6 "),
      child.stdout.strip() or child.stderr.strip())
# the thread num in the child must be the one resolved from that same address
expected_doubled_unit = int(addr[:8], 16) % 356
check("persistence gate: dispatch is stable across processes",
      len(lines) == 2 and lines[1] == f"int64 6 {expected_doubled_unit}",
      lines[1] if len(lines) == 2 else child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
