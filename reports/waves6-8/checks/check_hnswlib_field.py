"""Wave 7 runnable checks — hnswlib-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + hnswlib_field only.

Honesty about approximation: HNSW search is approximate by design, so
the search expectations are NOT "the algorithm returns what the
algorithm returns". The fixture is two well-separated clusters of
four points in 2D; every expected neighbour set below is computed
INDEPENDENTLY in this script by brute force over the fixture points
(its own distance loops, not the field code's), and the headline
distances are also hand-computed in comments. At this toy scale,
with ef >= the element count, the ported search must reproduce the
brute-force answer exactly — that is the check.

Hand computations (squared L2, the stock 'l2' space):
  q1 = (0.2, 0.1):  A1(0,0): 0.2^2+0.1^2 = 0.05
                    A2(1,0): 0.8^2+0.1^2 = 0.65
                    A3(0,1): 0.2^2+0.9^2 = 0.85
                    A4(1,1): 0.8^2+0.9^2 = 1.45   (B cluster all > 190)
  q2 = (10.1, 10.2): B1(10,10): 0.1^2+0.2^2 = 0.05
                     B3(10,11): 0.1^2+0.8^2 = 0.65
                     B2(11,10): 0.9^2+0.2^2 = 0.85
                     B4(11,11): 0.9^2+0.8^2 = 1.45
  l2_sqr((1,2),(4,6)) = 3^2 + 4^2 = 25
  ip_distance((1,2),(3,4)) = 1 - (1*3 + 2*4) = 1 - 11 = -10
  cosine((3,4),(4,3)) = 1 - 24/(5*5) = 0.04
  cosine((1,0),(1,1)) = 1 - 1/sqrt(2) = 0.29289321881345254...
  level rule, M=4, mult = 1/ln(4): u=0.5 -> int(0.6931/1.3863)=int(0.5)=0
                                   u=0.1 -> int(2.3026/1.3863)=int(1.6609)=1
                                   u=0.01 -> int(4.6052/1.3863)=int(3.3219)=3

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import random
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="hnswlib-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hnswlib-field"))

from hnswlib_field import FieldHNSWIndex, cosine_distance, ip_distance, l2_sqr, level_for_uniform
from hnswlib_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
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


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


# --- distance functions, hand-computed -------------------------------------
check("l2_sqr((1,2),(4,6)) == 25 (hand: 9+16)", l2_sqr((1, 2), (4, 6)) == 25.0)
check("ip_distance((1,2),(3,4)) == -10 (hand: 1-11)", ip_distance((1, 2), (3, 4)) == -10.0)
check("ip_distance of orthogonal vectors == 1", ip_distance((1, 0), (0, 1)) == 1.0)
check("cosine((3,4),(4,3)) == 0.04 (hand: 1-24/25)", close(cosine_distance((3, 4), (4, 3)), 0.04))
check("cosine((1,0),(1,1)) == 1-1/sqrt(2)",
      close(cosine_distance((1, 0), (1, 1)), 1.0 - 1.0 / math.sqrt(2.0)))
check("cosine of a zero vector raises (zero does not exist)",
      raises(lambda: cosine_distance((0, 0), (1, 1)), ValueError))

# --- the documented level rule ----------------------------------------------
MULT4 = 1.0 / math.log(4.0)
check("level rule: u=0.5 -> 0, u=0.1 -> 1, u=0.01 -> 3 (hand, M=4)",
      level_for_uniform(0.5, MULT4) == 0
      and level_for_uniform(0.1, MULT4) == 1
      and level_for_uniform(0.01, MULT4) == 3)
check("level rule refuses u=0 (zero does not exist)",
      raises(lambda: level_for_uniform(0.0, MULT4), ValueError))

# --- fixture: two well-separated clusters ------------------------------------
POINTS = {10: (0.0, 0.0), 11: (1.0, 0.0), 12: (0.0, 1.0), 13: (1.0, 1.0),
          20: (10.0, 10.0), 21: (11.0, 10.0), 22: (10.0, 11.0), 23: (11.0, 11.0)}
SEED, M = 100, 4

idx = FieldHNSWIndex(2, "l2", M=M, ef_construction=100, seed=SEED)
addrs = {label: idx.add(label, pt) for label, pt in POINTS.items()}
space = default_space()

check("element address is 256-bit hex", len(addrs[10]) == 64
      and all(c in "0123456789abcdef" for c in addrs[10]))
check("element round-trip by label", idx.get_vector(12) == [0.0, 1.0]
      and idx.get_vector(23) == [11.0, 11.0])
check("index holds all 8 elements", len(idx) == 8)

# Levels: replicated independently here from the documented rule and
# Python's seeded RNG (one draw per add, in insertion order).
_rng = random.Random(SEED)
expected_levels = {}
for label in POINTS:
    u = _rng.random()
    while u == 0.0:
        u = _rng.random()
    expected_levels[label] = int(-math.log(u) * MULT4)
check("levels match the documented -ln(u)/ln(M) rule, replicated independently",
      all(idx.get_level(l) == expected_levels[l] for l in POINTS),
      str(expected_levels))
exp_max = max(expected_levels.values())
exp_entry = next(l for l in POINTS if expected_levels[l] == exp_max)
check("entry point is the first element at the maximum level",
      idx.max_level() == exp_max and idx.entry_point_label() == exp_entry)
exp_bits, run_max = [], -1
for l in POINTS:
    exp_bits.append(1 if expected_levels[l] > run_max else 0)
    run_max = max(run_max, expected_levels[l])
check("build-log waveform bits match the replicated level history",
      idx.build_bits() == exp_bits, str(exp_bits))

# Waveform round-trip at the layer level.
phases = waveform_phases([0, 0, 1])
check("waveform round-trip: bits [0,0,1] decode back",
      waveform_bits(phases) == [0, 0, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * math.pi for p in phases) and phases[0] != phases[1])
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))

# Dynamic addressing: the identical payload lands again at a NEW address.
idx2 = FieldHNSWIndex(2, "l2", M=M, ef_construction=100, seed=SEED)
addr99 = idx2.add(99, POINTS[10])
check("dynamic: identical vector lands at a new address", addr99 != addrs[10])
check("dynamic: both addresses resolve to the same vector",
      idx2.get_vector(99) == idx.get_vector(10) == [0.0, 0.0])
check("live agreement: verify_address on element and state",
      space.verify_address(addrs[10]) and space.verify_address(idx.state_address()))
check("dispatch inside the 356", 0 <= space.dispatch_unit(addrs[10])["unit"] < FIELD_UNITS_TOTAL == 356)

# Graph structure: degree bounds and layer-0 connectivity.
degrees = {l: len(idx.neighbours(l, 0)) for l in POINTS}
check("layer-0 degrees within [1, maxM0=8]",
      all(1 <= d <= 2 * M for d in degrees.values()), str(degrees))
seen, stack = set(), [idx.entry_point_label()]
while stack:
    cur = stack.pop()
    if cur in seen:
        continue
    seen.add(cur)
    stack.extend(idx.neighbours(cur, 0))
check("layer-0 graph is connected (BFS from entry point reaches all 8)",
      seen == set(POINTS))

# --- search vs independent brute force ---------------------------------------
def brute_force_l2(query, k):
    """Independent brute force: this script's own loops over the fixture."""
    scored = []
    for label, (x, y) in POINTS.items():
        d = (query[0] - x) ** 2 + (query[1] - y) ** 2
        scored.append((d, label))
    scored.sort()
    return [(label, d) for d, label in scored[:k]]


idx.set_ef(50)
got1 = idx.knn_query((0.2, 0.1), 3)
exp1 = brute_force_l2((0.2, 0.1), 3)
check("knn q1 labels == brute force [10, 11, 12]",
      [l for l, _ in got1] == [l for l, _ in exp1] == [10, 11, 12])
check("knn q1 distances == hand values [0.05, 0.65, 0.85]",
      all(close(d, h) for (_, d), h in zip(got1, [0.05, 0.65, 0.85])))
check("knn q1 distances == brute-force distances",
      all(close(d, e) for (_, d), (_, e) in zip(got1, exp1)))
got2 = idx.knn_query((10.1, 10.2), 2)
check("knn q2 labels/dists == hand [20, 22] / [0.05, 0.65]",
      [l for l, _ in got2] == [20, 22]
      and all(close(d, h) for (_, d), h in zip(got2, [0.05, 0.65])))
got_all = idx.knn_query((0.2, 0.1), 8)
check("knn k=8 returns every element in brute-force order",
      [l for l, _ in got_all] == [l for l, _ in brute_force_l2((0.2, 0.1), 8)])

# --- ip and cosine spaces ------------------------------------------------------
ip = FieldHNSWIndex(2, "ip", M=4, ef_construction=50, seed=7)
ip.add(1, (1.0, 0.0)); ip.add(2, (0.0, 1.0)); ip.add(3, (0.5, 1.0))
ip.set_ef(10)
got_ip = ip.knn_query((1.0, 0.0), 3)
check("ip space: knn order [1, 3, 2], dists [0, 0.5, 1] (hand)",
      [l for l, _ in got_ip] == [1, 3, 2]
      and all(close(d, h) for (_, d), h in zip(got_ip, [0.0, 0.5, 1.0])))

co = FieldHNSWIndex(2, "cosine", M=4, ef_construction=50, seed=7)
co.add(5, (1.0, 0.0)); co.add(6, (0.0, 1.0)); co.add(7, (1.0, 1.0))
co.set_ef(10)
got_co = co.knn_query((1.0, 0.0), 2)
check("cosine space: knn [5, 7], dists [0, 1-1/sqrt(2)] (hand)",
      [l for l, _ in got_co] == [5, 7]
      and close(got_co[0][1], 0.0)
      and close(got_co[1][1], 1.0 - 1.0 / math.sqrt(2.0)))

# --- single element + error paths ----------------------------------------------
solo = FieldHNSWIndex(2, "l2", M=4, ef_construction=10, seed=3)
solo.add(42, (3.0, 4.0))
got_solo = solo.knn_query((0.0, 0.0), 1)
check("single-element index: knn returns it, dist 3^2+4^2=25",
      got_solo == [(42, 25.0)])
check("duplicate label raises (stock replace path omitted by name)",
      raises(lambda: idx.add(10, (5.0, 5.0)), ValueError))
check("wrong-dim vector raises",
      raises(lambda: idx.add(77, (1.0, 2.0, 3.0)), ValueError))
check("k larger than the index raises",
      raises(lambda: idx.knn_query((0.0, 0.0), 9), ValueError))
check("searching an empty index raises",
      raises(lambda: FieldHNSWIndex(2, "l2").knn_query((0.0, 0.0), 1), ValueError))

# --- coherence -------------------------------------------------------------------
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact state payload measures coherence 1.0 and is coherent",
      space.coherence(idx.state_address()) == 1.0
      and space.is_coherent(idx.state_address()))

# --- cross-process persistence gate ------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["HNSW_FIELD_PKG"])
from hnswlib_field import FieldHNSWIndex
from hnswlib_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
idx = FieldHNSWIndex.adopt(space, os.environ["HNSW_STATE"])
idx.set_ef(50)
res = idx.knn_query((0.2, 0.1), 3)
out = {
    "labels": [l for l, _ in res],
    "bits": idx.build_bits(),
    "verified": space.verify_address(os.environ["HNSW_STATE"]),
    "level10": idx.get_level(10),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["HNSW_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hnswlib-field")
env["HNSW_STATE"] = idx.state_address()
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted index reproduces knn q1 labels [10, 11, 12]",
      got.get("labels") == [10, 11, 12], proc.stderr.strip()[:200])
check("cross-process: build waveform and levels resolve in the child",
      got.get("bits") == exp_bits and got.get("level10") == expected_levels[10])
check("cross-process: live agreement holds in the child",
      got.get("verified") is True)

total = 40
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
