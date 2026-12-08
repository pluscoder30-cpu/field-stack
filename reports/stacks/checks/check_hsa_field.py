"""Wave 4 runnable checks — hsa-field.

Runs the FIELD package only (hsa_field only; never imports or executes
the pristine ROCR-Runtime clone). Expected values are hand-computed.
Corrections record: first run 28/29 — the saxpy write-back in
hsa_queue_dispatch mutated the in-memory registry but never persisted
it (a missing _save after the write-back loop, so the following reload
discarded it and y read back unchanged). Fixed in runtime.py; second
run all pass. No check expectation was changed.
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="hsa-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "hsa-field"))
import hsa_field as hsa
from hsa_field.field_layer import FIELD_UNITS_TOTAL
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. agent enumeration vs the constitution (4 gpu + 96 core + 256 aux = 356)
agents = hsa.hsa_iterate_agents()
check("agent count is constitution 356", len(agents) == 356 == FIELD_UNITS_TOTAL, str(len(agents)))
check("kind counts 4/96/256", hsa.hsa_agent_count_by_kind() == {"gpu": 4, "core": 96, "aux": 256, "total": 356},
      str(hsa.hsa_agent_count_by_kind()))
check("agent 0 is gpu", agents[0]["kind"] == "gpu" and agents[3]["kind"] == "gpu")
check("agent 4 and 99 are core", agents[4]["kind"] == "core" and agents[99]["kind"] == "core")
check("agent 100 and 355 are aux", agents[100]["kind"] == "aux" and agents[355]["kind"] == "aux")
check("callback form visits all 356", len([a for a in hsa.hsa_iterate_agents(lambda a: None)]) == 356)
check("agent_get_info answers from declared record",
      hsa.hsa_agent_get_info(agents[0], "name") == "field gpu unit 0"
      and hsa.hsa_agent_get_info(200, "kind") == "aux"
      and hsa.hsa_agent_get_info(0, "field_core_units") == 96)
check("agent_get_info carries no ISA (no per-arch)", hsa.hsa_agent_get_info(0, "isa") is None)
check("agent out of range raises", raises(lambda: hsa.hsa_agent_get_info(356, "kind"), ValueError))

# 2. pool collapse: two differently-named pools, one space, identical round-trip
pools = hsa.hsa_amd_agent_iterate_memory_pools(agents[0])
check("pool records name all kinds", [p["pool"] for p in pools] == list(hsa.POOL_KINDS), str([p["pool"] for p in pools]))
fine = [p for p in pools if p["pool"] == "global_fine_grained"][0]
coarse = [p for p in pools if p["pool"] == "global_coarse_grained"][0]
a = hsa.hsa_amd_memory_pool_allocate(fine, b"field-bytes")
b = hsa.hsa_memory_allocate(coarse, b"field-bytes")
check("allocations return 256-bit hex addresses",
      all(len(p) == 64 and all(c in "0123456789abcdef" for c in p) for p in (a, b)))
check("pool collapse: identical round-trip bytes from both pools",
      hsa.hsa_memory_copy(None, a) == b"field-bytes" == hsa.hsa_memory_copy(None, b))
check("pool names recorded, residency one space",
      hsa.hsa_memory_pool_get_info(a)["pool"] == "global_fine_grained"
      and hsa.hsa_memory_pool_get_info(b)["pool"] == "global_coarse_grained"
      and pools[0]["residency"] == "one_space")
c = hsa.hsa_amd_memory_pool_allocate("group", 3)
hsa.hsa_memory_copy(c, b"grp")
check("string-named pool also lands in the one space", hsa.hsa_memory_copy(None, c) == b"grp")
check("free then resolve raises", (hsa.hsa_memory_free(c), raises(lambda: hsa.hsa_memory_copy(None, c), ValueError))[1])

# 3. queue dispatch: AQL-shaped record applying a kernel, hand-computed
# saxpy y = 2*x + y: x=[1,2,3], y=[10,20,30] -> [12,24,36]
x = hsa.hsa_amd_memory_pool_allocate(fine, 24, dtype="float64", count=3); hsa.hsa_memory_copy(x, [1.0, 2.0, 3.0])
y = hsa.hsa_amd_memory_pool_allocate(coarse, 24, dtype="float64", count=3); hsa.hsa_memory_copy(y, [10.0, 20.0, 30.0])
check("numeric round-trip across pools", hsa.hsa_memory_copy(None, x) == [1.0, 2.0, 3.0])
def saxpy(xv, yv):
    for i in range(len(yv)): yv[i] = 2.0 * xv[i] + yv[i]
hsa.register_kernel("saxpy", saxpy)
sig = hsa.hsa_signal_create(1)
q = hsa.hsa_queue_create(agents[0])
pkt = hsa.hsa_queue_dispatch(q, "saxpy", args=(x, y), grid=(3, 1, 1), workgroup=(3, 1, 1), completion_signal=sig)
check("saxpy result hand-computed", hsa.hsa_memory_copy(None, y) == [12.0, 24.0, 36.0], str(hsa.hsa_memory_copy(None, y)))
check("AQL record mirrors packet fields",
      pkt["type"] == "HSA_PACKET_TYPE_KERNEL_DISPATCH" and pkt["kernel_object"] == "saxpy"
      and pkt["kernarg_address"] == [x, y] and pkt["grid_size_x"] == 3 and pkt["workgroup_size_x"] == 3
      and pkt["private_segment_size"] == 0 and pkt["group_segment_size"] == 0
      and pkt["completion_signal"] == sig.handle, str({k: pkt[k] for k in ("kernel_object", "grid_size_x")}))
check("queue ordering record persisted", [r["kernel_object"] for r in hsa.hsa_queue_records(q)] == ["saxpy"])
check("dispatch completion sets signal to 0", hsa.hsa_signal_load_acquire(sig) == 0)

# 4. signal set/wait semantics over recorded values
s2 = hsa.hsa_signal_create(5)
check("signal initial value recorded", hsa.hsa_signal_load_acquire(s2) == 5)
hsa.hsa_signal_store_relaxed(s2, 3)
check("signal store/load", hsa.hsa_signal_load_relaxed(s2) == 3)
check("signal exchange returns old value", hsa.hsa_signal_exchange_relaxed(s2, 0) == 3 and hsa.hsa_signal_load_acquire(s2) == 0)
check("signal wait EQ holds", hsa.hsa_signal_wait_acquire(s2, hsa.HSA_SIGNAL_CONDITION_EQ, 0) == 0)
check("signal wait LT fails as TimeoutError", raises(lambda: hsa.hsa_signal_wait_acquire(s2, hsa.HSA_SIGNAL_CONDITION_LT, 0), TimeoutError))
check("signal history records every set", hsa.hsa_signal_history(s2) == [5, 3, 0], str(hsa.hsa_signal_history(s2)))

# 5. dispatch sanity
d = hsa.dispatch_unit(x)
check("dispatch_unit sane", d["of_total"] == 356 and 0 <= d["unit"] < 356 and d["kind"] in ("field_gpu", "field_core", "field_aux"), str(d))
check("each allocation lands own address", len({a, b, x, y}) == 4)

# 6. persistence gate: fresh process resolves allocation, signal and queue records unchanged
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'hsa-field')!r})
import hsa_field as hsa
print(hsa.hsa_memory_copy(None, {a!r}))
print(hsa.hsa_signal_load_acquire({sig.handle!r}))
print([r['kernel_object'] for r in hsa.hsa_queue_records(hsa.HsaQueue({q.id!r}, 0))])
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same records unchanged",
      lines == ["b'field-bytes'", "0", "['saxpy']"], child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
