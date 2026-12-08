"""Wave 8 runnable checks — hwloc-field.

Runs the FIELD package only (never imports or executes the pristine
hwloc clone: pure Python stdlib + hwloc_field only). Expectations are
hand-computed below from the hand-drawn machine and from hwloc's own
documented model (include/hwloc.h: os_index is the OS-provided number,
logical_index the horizontal index among similar objects, gp_index
unique across the topology; hwloc/bitmap.h: weight = number of set
bits). No corrections: first run is the run recorded in the output
file unless a failure note appears here.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="hwloc-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hwloc-field"))

from hwloc_field import (
    FIELD_UNITS_TOTAL,
    Topology,
    bitmap_and,
    bitmap_clr,
    bitmap_first,
    bitmap_isset,
    bitmap_last,
    bitmap_or,
    bitmap_set,
    bitmap_singlify,
    bitmap_weight,
    bitmap_xor,
    build_constitution_topology,
    hand_machine_spec,
    land_bitmap,
    resolve_bitmap,
    unit_kind,
)
from hwloc_field.field_layer import default_space, phase_at, waveform_bits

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


space = default_space()

# --- 1. cpuset bitmap ops, hand-computed -------------------------------------
# A={0,2,3,7}, B={2,3,4}: and={2,3} (w2), or={0,2,3,4,7} (w5), xor={0,4,7} (w3)
A = frozenset({0, 2, 3, 7})
B = frozenset({2, 3, 4})
check("bitmap_and hand-computed", bitmap_and(A, B) == frozenset({2, 3}))
check("bitmap_or hand-computed", bitmap_or(A, B) == frozenset({0, 2, 3, 4, 7}))
check("bitmap_xor hand-computed", bitmap_xor(A, B) == frozenset({0, 4, 7}))
check("bitmap weight/first/last", bitmap_weight(A) == 4 and bitmap_first(A) == 0
      and bitmap_last(A) == 7 and bitmap_weight(bitmap_and(A, B)) == 2)
check("bitmap set/clr/isset", bitmap_set(A, 5) == frozenset({0, 2, 3, 5, 7})
      and bitmap_clr(A, 3) == frozenset({0, 2, 7})
      and bitmap_isset(A, 3) and not bitmap_isset(A, 1))
check("bitmap_singlify keeps first bit only", bitmap_singlify(A) == frozenset({0}))
check("empty bitmap: first/last are None, weight 0",
      bitmap_first(frozenset()) is None and bitmap_last(frozenset()) is None
      and bitmap_weight(frozenset()) == 0)
baddr = land_bitmap(space, "hwloc:cpuset-check", A)
check("landed bitmap resolves identical", resolve_bitmap(space, baddr) == A
      and len(baddr) == 64)

# --- 2. hand-drawn machine: pack:2 l3:1 core:2 l2:1 pu:2 ----------------------
# Pre-order gp_index (from 1): machine1, pack2, l3 3, core4, l2 5, pu6(os0),
# pu7(os4), core8, l2 9, pu10(os1), pu11(os5), pack12, l3 13, core14, l2 15,
# pu16(os2), pu17(os6), core18, l2 19, pu20(os3), pu21(os7). Total 21 objects.
topo = Topology().build(hand_machine_spec())
check("hand machine object count is 21", len(topo) == 21, f"len={len(topo)}")
check("hand machine counts by type",
      topo.count_by_type("machine") == 1 and topo.count_by_type("package") == 2
      and topo.count_by_type("l3cache") == 2 and topo.count_by_type("core") == 4
      and topo.count_by_type("l2cache") == 4 and topo.count_by_type("pu") == 8)
check("hand machine depth is 6 (machine..pu)", topo.depth() == 6)
check("root is machine gp1 logical0", topo.root()["type"] == "machine"
      and topo.root()["gp_index"] == 1 and topo.root()["logical_index"] == 0)
# PU logical->os by hand: L0->0, L1->4, L2->1, L3->5, L4->2, L5->6, L6->3, L7->7
pu_map = {r["logical_index"]: r["os_index"] for r in topo.objects_by_type("pu")}
check("PU logical->os_index interleaving, by hand",
      pu_map == {0: 0, 1: 4, 2: 1, 3: 5, 4: 2, 5: 6, 6: 3, 7: 7}, str(pu_map))
pu5 = topo.get_pu_by_os_index(5)
check("get_pu_by_os_index(5) is logical 3, gp 11",
      pu5["logical_index"] == 3 and pu5["gp_index"] == 11, str(pu5))
pu6 = topo.get_obj_by_logical_index("pu", 6)
check("PU logical 6 is os 3, gp 20", pu6["os_index"] == 3 and pu6["gp_index"] == 20)
check("missing PU os_index returns None", topo.get_pu_by_os_index(99) is None)
# cpusets by hand: package A (gp2) holds PUs os {0,4,1,5}; package B {2,6,3,7};
# core gp4 holds {0,4}; core gp18 holds {3,7}; machine holds all 8.
check("package A cpuset by hand", topo.cpuset_of(2) == frozenset({0, 1, 4, 5}),
      str(sorted(topo.cpuset_of(2))))
check("package B cpuset by hand", topo.cpuset_of(12) == frozenset({2, 3, 6, 7}))
check("core cpusets by hand", topo.cpuset_of(4) == frozenset({0, 4})
      and topo.cpuset_of(18) == frozenset({3, 7}))
check("machine cpuset is all 8 PUs, weight 8",
      topo.cpuset_of(1) == frozenset(range(8)) and bitmap_weight(topo.cpuset_of(1)) == 8)
# cpuset algebra across the tree: packA and packB are disjoint, union = machine
check("tree cpuset algebra: disjoint packages, union = machine",
      bitmap_and(topo.cpuset_of(2), topo.cpuset_of(12)) == frozenset()
      and bitmap_or(topo.cpuset_of(2), topo.cpuset_of(12)) == topo.cpuset_of(1))
l3 = topo.get_obj_by_logical_index("l3cache", 1)
check("L3 #1 attrs + parentage", l3["attrs"]["size"] == 8388608
      and l3["parent_gp"] == 12 and l3["gp_index"] == 13)
addr6 = topo.object_address(6)
check("object address is 256-bit hex and verifies live",
      len(addr6) == 64 and space.verify_address(addr6) is True)
check("unknown object type refused",
      raises(lambda: Topology(space=space).build({"type": "fluxgate"}), ValueError))

# --- 3. constitution topology: the tree IS the 356-unit dispatch table --------
ctopo = build_constitution_topology()
check("constitution has machine + 356 units", len(ctopo) == 357
      and ctopo.count_by_type("os_device") == FIELD_UNITS_TOTAL == 356)
units = ctopo.objects_by_type("os_device")
kinds = {}
for u in units:
    kinds[u["attrs"]["unit_kind"]] = kinds.get(u["attrs"]["unit_kind"], 0) + 1
check("constitution unit kinds are 4 GPU + 96 core + 256 aux",
      kinds == {"field_gpu": 4, "field_core": 96, "field_aux": 256}, str(kinds))
check("unit numbering matches the layer's dispatch numbering",
      [u["attrs"]["unit"] for u in units] == list(range(356))
      and unit_kind(0) == "field_gpu" and unit_kind(3) == "field_gpu"
      and unit_kind(4) == "field_core" and unit_kind(99) == "field_core"
      and unit_kind(100) == "field_aux" and unit_kind(355) == "field_aux")
check("every constitution unit address verifies + dispatches inside the 356",
      all(space.verify_address(ctopo.object_address(u["gp_index"]))
          and 0 <= space.dispatch_unit(ctopo.object_address(u["gp_index"]))["unit"] < 356
          for u in units))

# --- 4. layer v2 physics gates --------------------------------------------------
check("phase_at(0) raises — zero does not exist",
      raises(lambda: phase_at(0), ValueError))
waddr = space.land_waveform("hwloc:wave-check", [1, 0, 1, 1, 0])
phases = json.loads(space.resolve(waddr).decode())
check("waveform round-trip, phases never rest",
      waveform_bits(phases) == [1, 0, 1, 1, 0] and len(set(phases)) == 5)
check("coherence of intact topology record is 1.0 and passes 0.5618",
      space.coherence(addr6) == 1.0 and space.is_coherent(addr6) is True)

# --- 5. persistence gate: land here, resolve unchanged in a child process -------
parent_digest = hashlib.sha256(space.resolve(addr6)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'hwloc-field')!r})
from hwloc_field import Topology
from hwloc_field.field_layer import default_space
t = Topology.from_index_address({topo.index_address!r})
print(len(t))
print(t.get_pu_by_os_index(5)['logical_index'])
print(sorted(t.cpuset_of(2)))
print(hashlib.sha256(default_space().resolve(t.object_address(6))).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same topology unchanged",
      lines == ["21", "3", "[0, 1, 4, 5]", parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
