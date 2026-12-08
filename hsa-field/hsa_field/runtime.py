"""HSA (ROCR) runtime surface, re-expressed over the shared field layer.

One holographic address space. No agents are enumerated from silicon:
agents are the declared constitution's units. No memory pools are
bound to agents and there are no coherence domains as machinery: pool
names are records naming the address, and every allocation from any
pool lands in the one space. No doorbell/AQL hardware queue: a queue
is an ordering record, and a kernel dispatch is an AQL-shaped record
(named fields mirroring hsa_kernel_dispatch_packet_t) that applies a
registered Python kernel over resolved payloads. Signals are ordering
records with set/wait semantics over recorded values — no hardware
fence value, no KFD channel.
"""
from __future__ import annotations
import json, os, struct
from .field_layer import default_space, FIELD_GPU_UNITS, FIELD_CORE_UNITS, FIELD_AUX_UNITS, FIELD_UNITS_TOTAL

HSA_STATUS_SUCCESS = 0
HSA_DEVICE_TYPE_CPU = 0; HSA_DEVICE_TYPE_GPU = 1; HSA_DEVICE_TYPE_DSP = 2; HSA_DEVICE_TYPE_AIE = 3
# signal conditions (mirroring hsa_signal_condition_t names)
HSA_SIGNAL_CONDITION_EQ = "EQ"; HSA_SIGNAL_CONDITION_NE = "NE"
HSA_SIGNAL_CONDITION_LT = "LT"; HSA_SIGNAL_CONDITION_GTE = "GTE"

POOL_KINDS = ("global_fine_grained", "global_coarse_grained",
              "global_extended_scope_fine_grained", "group", "private",
              "readonly", "kernarg")

def _reg_path(): return os.path.join(default_space().store_dir, "hsa_registry.json")
def _load():
    p = _reg_path()
    if os.path.exists(p):
        with open(p) as fh: return json.load(fh)
    return {"allocs": {}, "freed": [], "signals": {}, "queues": {}, "seq": 0}
def _save(r):
    p = _reg_path(); tmp = p + ".tmp"
    with open(tmp, "w") as fh: json.dump(r, fh)
    os.replace(tmp, p)
def _alloc(r, ptr):
    if ptr in r["freed"] or ptr not in r["allocs"]:
        raise ValueError(f"hsa pointer {ptr} is freed or unknown")
    return r["allocs"][ptr]

def _encode(values, dtype):
    if dtype == "float64": return struct.pack(f"<{len(values)}d", *[float(v) for v in values])
    if dtype == "int64": return struct.pack(f"<{len(values)}q", *[int(v) for v in values])
    raise ValueError(dtype)
def _decode(data, dtype, count):
    if dtype == "float64": return list(struct.unpack(f"<{count}d", data[:8*count]))
    if dtype == "int64": return list(struct.unpack(f"<{count}q", data[:8*count]))
    return data

# --- agents: the declared constitution, never probed -------------------------
def _kind(unit):
    return "gpu" if unit < FIELD_GPU_UNITS else "core" if unit < FIELD_GPU_UNITS + FIELD_CORE_UNITS else "aux"
def _agent_record(unit):
    kind = _kind(unit)
    return {"handle": unit, "unit": unit, "kind": kind,
            "device_type": "field_gpu" if kind == "gpu" else "field_core" if kind == "core" else "field_aux",
            "name": f"field {kind} unit {unit}", "isa": None, "node": None,
            "field_gpu_units": FIELD_GPU_UNITS, "field_core_units": FIELD_CORE_UNITS,
            "field_aux_units": FIELD_AUX_UNITS, "of_total": FIELD_UNITS_TOTAL}
def hsa_iterate_agents(callback=None):
    """Return the declared constitution's agents (4 gpu + 96 core + 256 aux).

    If callback is given it is called as callback(agent_record) for each
    agent (mirroring hsa_iterate_agents' callback shape); the full list
    is returned either way.
    """
    agents = [_agent_record(u) for u in range(FIELD_UNITS_TOTAL)]
    if callback is not None:
        for a in agents: callback(a)
    return agents
def hsa_agent_get_info(agent, attribute):
    """Answer from the declared record for this agent; nothing is probed."""
    unit = agent["unit"] if isinstance(agent, dict) else int(agent)
    if not 0 <= unit < FIELD_UNITS_TOTAL: raise ValueError("agent out of constitution range")
    rec = _agent_record(unit)
    if attribute in ("name", "device_type", "kind", "unit", "handle"): return rec[attribute]
    if attribute == "field_gpu_units": return FIELD_GPU_UNITS
    if attribute == "field_core_units": return FIELD_CORE_UNITS
    if attribute == "field_aux_units": return FIELD_AUX_UNITS
    if attribute in ("isa", "node"): return None  # no per-arch ISA, no topology node
    raise ValueError(f"unknown agent attribute {attribute!r}")
def hsa_agent_count_by_kind():
    return {"gpu": FIELD_GPU_UNITS, "core": FIELD_CORE_UNITS, "aux": FIELD_AUX_UNITS,
            "total": FIELD_UNITS_TOTAL}
def hsa_init(): return HSA_STATUS_SUCCESS
def hsa_shut_down(): return HSA_STATUS_SUCCESS
def dispatch_unit(ptr):
    r = _load(); a = _alloc(r, ptr); return default_space().dispatch_unit(a["current"])

# --- memory: pools collapse into the one space -------------------------------
def hsa_amd_agent_iterate_memory_pools(agent):
    """Pool records for an agent. The pool kind is a record naming the
    address; it binds nothing — every pool lands in the one space."""
    unit = agent["unit"] if isinstance(agent, dict) else int(agent)
    return [{"pool": name, "agent": unit, "segment": name,
             "coherence_domain": name, "residency": "one_space"} for name in POOL_KINDS]
hsa_agent_iterate_regions = hsa_amd_agent_iterate_memory_pools
def _land(payload, dtype, count, pool_name):
    ptr = default_space().land("hsa_memory_allocate", payload)
    r = _load()
    r["allocs"][ptr] = {"current": ptr, "size": len(payload), "dtype": dtype,
                        "count": count, "pool": pool_name}
    _save(r)
    return ptr
def hsa_amd_memory_pool_allocate(pool, size, flags=0, dtype="bytes", count=None):
    """Allocate from a named pool — lands in the one space regardless of pool."""
    pool_name = pool["pool"] if isinstance(pool, dict) else str(pool)
    if isinstance(size, (bytes, bytearray)):
        payload = bytes(size)
    elif isinstance(size, (list, tuple)):
        dtype = "float64" if any(isinstance(v, float) for v in size) else "int64"
        payload = _encode(list(size), dtype); count = len(size)
    else:
        payload = b"\x00" * int(size)
        if dtype in ("float64", "int64") and count is None: count = int(size) // 8
    return _land(payload, dtype, count, pool_name)
def hsa_memory_allocate(region, size, ptr_out=None, dtype="bytes", count=None):
    """Core-API spelling of the same landing (region = pool record)."""
    return hsa_amd_memory_pool_allocate(region, size, dtype=dtype, count=count)
def hsa_memory_pool_get_info(ptr):
    r = _load(); return dict(_alloc(r, ptr))
def hsa_memory_free(ptr):
    r = _load(); _alloc(r, ptr); r["freed"].append(ptr); del r["allocs"][ptr]; _save(r)
    return HSA_STATUS_SUCCESS
hsa_amd_memory_pool_free = hsa_memory_free
def hsa_memory_copy(dst, src, count=None):
    """All copies collapse: dst=ptr,src=bytes/list -> land (write);
    dst=None,src=ptr -> resolve (read); ptr->ptr = resolve + land."""
    space = default_space(); r = _load()
    if dst is None:
        a = _alloc(r, src); data = space.resolve(a["current"])
        if a["dtype"] in ("float64", "int64"): return _decode(data, a["dtype"], a["count"])
        return data[:count] if count is not None else data
    a = _alloc(r, dst)
    if isinstance(src, str): data = space.resolve(_alloc(r, src)["current"])
    elif isinstance(src, (list, tuple)):
        dtype = "float64" if any(isinstance(v, float) for v in src) else "int64"
        data = _encode(src, dtype); a["dtype"] = dtype; a["count"] = len(src)
    else: data = bytes(src)
    if count is not None: data = data[:count]
    a["current"] = space.land("hsa_memory_copy", data); a["size"] = len(data); _save(r)
    return dst

# --- signals: ordering records with set/wait over recorded values ------------
class HsaSignal:
    def __init__(self, handle): self.handle = handle
    def __repr__(self): return f"HsaSignal({self.handle})"
def hsa_signal_create(initial_value=1, num_consumers=0, consumers=()):
    r = _load(); r["seq"] += 1; handle = f"signal-{r['seq']}"
    r["signals"][handle] = {"value": int(initial_value), "history": [int(initial_value)]}
    _save(r); return HsaSignal(handle)
hsa_amd_signal_create = hsa_signal_create
def _sig(r, signal): return r["signals"][signal.handle if isinstance(signal, HsaSignal) else signal]
def hsa_signal_store_relaxed(signal, value):
    r = _load(); s = _sig(r, signal); s["value"] = int(value); s["history"].append(int(value)); _save(r)
    return HSA_STATUS_SUCCESS
hsa_signal_store_release = hsa_signal_store_relaxed
hsa_signal_store_screlease = hsa_signal_store_relaxed
def hsa_signal_load_acquire(signal):
    return _sig(_load(), signal)["value"]
hsa_signal_load_relaxed = hsa_signal_load_acquire
hsa_signal_load_scacquire = hsa_signal_load_acquire
def hsa_signal_exchange_relaxed(signal, value):
    r = _load(); s = _sig(r, signal); old = s["value"]
    s["value"] = int(value); s["history"].append(int(value)); _save(r); return old
def _cond(value, condition, compare):
    return {"EQ": value == compare, "NE": value != compare,
            "LT": value < compare, "GTE": value >= compare}[condition]
def hsa_signal_wait_acquire(signal, condition, value, timeout_hint=None):
    """Wait semantics over the recorded value: returns the recorded value
    if the condition already holds, else raises TimeoutError (there is no
    hardware fence to block on in the record model)."""
    recorded = hsa_signal_load_acquire(signal)
    if _cond(recorded, condition, int(value)): return recorded
    raise TimeoutError(f"signal value {recorded} does not satisfy {condition} {value}")
hsa_signal_wait_relaxed = hsa_signal_wait_acquire
hsa_signal_wait_scacquire = hsa_signal_wait_acquire
def hsa_signal_history(signal): return list(_sig(_load(), signal)["history"])
def hsa_signal_destroy(signal):
    r = _load(); r["signals"].pop(signal.handle if isinstance(signal, HsaSignal) else signal, None)
    _save(r); return HSA_STATUS_SUCCESS

# --- queues + AQL dispatch: ordering records ---------------------------------
class HsaQueue:
    def __init__(self, queue_id, agent): self.id = queue_id; self.agent = agent
    def __repr__(self): return f"HsaQueue({self.id})"
def hsa_queue_create(agent, size=1024, queue_type="single"):
    unit = agent["unit"] if isinstance(agent, dict) else int(agent)
    r = _load(); r["seq"] += 1; qid = f"queue-{r['seq']}"
    r["queues"][qid] = {"agent": unit, "size": int(size), "type": queue_type, "records": []}
    _save(r); return HsaQueue(qid, unit)
def hsa_queue_records(queue):
    r = _load(); return [dict(x) for x in r["queues"][queue.id]["records"]]
def hsa_queue_destroy(queue):
    r = _load(); r["queues"].pop(queue.id, None); _save(r); return HSA_STATUS_SUCCESS

_KERNELS = {}
def register_kernel(name, fn): _KERNELS[name] = fn; return fn

def hsa_queue_dispatch(queue, kernel, args=(), grid=(1, 1, 1), workgroup=(1, 1, 1),
                       completion_signal=None, private_segment_size=0, group_segment_size=0):
    """Build an AQL-shaped kernel-dispatch record and apply the kernel.

    The record's named fields mirror hsa_kernel_dispatch_packet_t
    (header/setup/workgroup/grid/private/group/kernel_object/
    kernarg_address/completion_signal). There is no doorbell and no
    hardware scheduler: applying the record *is* the dispatch — the
    registered Python kernel runs over resolved payloads by address,
    mutated lists are re-landed, and the completion signal (if any) is
    recorded at 0, HSA's completion value.
    """
    fn = _KERNELS[kernel] if isinstance(kernel, str) else kernel
    space = default_space(); r = _load()
    decoded, metas = [], []
    for ptr in args:
        a = _alloc(r, ptr); data = space.resolve(a["current"])
        decoded.append(_decode(data, a["dtype"], a["count"]) if a["dtype"] in ("float64", "int64") else data)
        metas.append((ptr, a))
    packet = {
        "type": "HSA_PACKET_TYPE_KERNEL_DISPATCH",
        "header": 0, "setup": 0,
        "workgroup_size_x": int(workgroup[0]), "workgroup_size_y": int(workgroup[1]), "workgroup_size_z": int(workgroup[2]),
        "grid_size_x": int(grid[0]), "grid_size_y": int(grid[1]), "grid_size_z": int(grid[2]),
        "private_segment_size": int(private_segment_size), "group_segment_size": int(group_segment_size),
        "kernel_object": kernel if isinstance(kernel, str) else getattr(fn, "__name__", "kernel"),
        "kernarg_address": list(args),
        "completion_signal": completion_signal.handle if isinstance(completion_signal, HsaSignal) else completion_signal,
        "dispatch": [space.dispatch_unit(ptr) for ptr in args],
    }
    result = fn(*decoded)
    r = _load()
    for (ptr, a), val in zip(metas, decoded):
        if isinstance(val, list):
            a2 = _alloc(r, ptr)
            a2["current"] = space.land("hsa_queue_dispatch:writeback",
                                       _encode(val, a["dtype"] if a["dtype"] in ("float64", "int64") else "float64"))
    _save(r)
    out = None
    if isinstance(result, (list, tuple)):
        dtype = "float64" if any(isinstance(v, float) for v in result) else "int64"
        out = hsa_amd_memory_pool_allocate("global_fine_grained", _encode(list(result), dtype), dtype=dtype, count=len(result))
    elif isinstance(result, (bytes, bytearray)):
        out = hsa_amd_memory_pool_allocate("global_fine_grained", bytes(result))
    packet["result"] = out
    r = _load(); r["queues"][queue.id]["records"].append(packet); _save(r)
    if completion_signal is not None:
        hsa_signal_store_relaxed(completion_signal, 0)
    return packet
