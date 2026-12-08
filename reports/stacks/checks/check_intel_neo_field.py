"""Wave 4 runnable checks — intel-neo-field (Intel NEO + Level Zero).

Runs the FIELD package only (never imports the pristine clones).
Expected values are hand-computed. Corrections record: the first run
passed 35/35 with no corrections — no failures to record.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="intel-neo-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "intel-neo-field"))

from intel_neo_field import (
    Allocation,
    ze_command_list_append_launch_kernel,
    ze_command_list_close,
    ze_command_list_create,
    ze_command_queue_create,
    ze_command_queue_execute_command_lists,
    ze_command_queue_group_properties,
    ze_context_create,
    ze_device_get,
    ze_device_get_dispatch_kinds,
    ze_driver_get,
    ze_kernel_create,
    ze_mem_alloc_device,
    ze_mem_alloc_host,
    ze_mem_alloc_shared,
    ze_mem_free,
    ze_module_create,
)
from intel_neo_field.field_layer import (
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


# --- 1. driver / device enumeration vs the constitution -----------------------
drivers = ze_driver_get()
check("exactly one driver", len(drivers) == 1)
devices = ze_device_get(drivers[0])
check("enumeration returns the constitution total",
      len(devices) == FIELD_UNITS_TOTAL == 356, str(len(devices)))
kinds = {}
for d in devices:
    kinds[d.kind] = kinds.get(d.kind, 0) + 1
check("dispatch-kind counts gpu/core/aux = 4/96/256",
      kinds == {"gpu": 4, "core": 96, "aux": 256}, str(kinds))
check("kind counts match field-layer constants",
      kinds["gpu"] == FIELD_GPU_UNITS and kinds["core"] == FIELD_CORE_UNITS
      and kinds["aux"] == FIELD_AUX_UNITS)
check("declared dispatch kinds table",
      ze_device_get_dispatch_kinds(drivers[0]) == [
          {"kind": "gpu", "count": 4}, {"kind": "core", "count": 96},
          {"kind": "aux", "count": 256}])
check("device indices are 0..355 in order",
      [d.index for d in devices] == list(range(356)))
check("boundary kinds", devices[3].kind == "gpu" and devices[4].kind == "core"
      and devices[99].kind == "core" and devices[100].kind == "aux"
      and devices[355].kind == "aux")
groups = ze_command_queue_group_properties(devices[0])
check("command-queue groups are dispatch kinds, not hardware engines",
      [g["dispatch_kind"] for g in groups] == ["gpu", "core", "aux"]
      and [g["count"] for g in groups] == [4, 96, 256], str(groups))

# --- 2. context is a space record ----------------------------------------------
ctx = ze_context_create(drivers[0])
check("context record landed and resolves",
      ctx.record() == {"record": "context", "driver": "Field Driver",
                       "units_total": 356}, str(ctx.record()))
check("context address is 256-bit hex",
      len(ctx.address) == 64
      and all(c in "0123456789abcdef" for c in ctx.address))

# --- 3. the three allocation kinds collapse into the one space ------------------
payload = b"field-bytes-\x00\x01\x02"
dev = ze_mem_alloc_device(ctx, payload, name="dev-bytes")
host = ze_mem_alloc_host(ctx, payload, name="host-bytes")
shared = ze_mem_alloc_shared(ctx, payload, name="shared-bytes")
check("alloc kinds recorded as labels only",
      (dev.kind, host.kind, shared.kind) == ("device", "host", "shared"))
check("each allocation lands its own address",
      len({dev.address, host.address, shared.address}) == 3)
check("all three addresses are 256-bit hex",
      all(len(a.address) == 64 for a in (dev, host, shared)))
check("identical round-trip bytes, device", dev.read() == payload)
check("identical round-trip bytes, host", host.read() == payload)
check("identical round-trip bytes, shared", shared.read() == payload)
check("landed payloads are byte-identical across the three kinds (one space)",
      dev.raw_payload() == host.raw_payload() == shared.raw_payload())
check("all three live in the same space object",
      dev.space is host.space is shared.space is ctx.space)
sized = ze_mem_alloc_device(ctx, 5, name="sized")
check("size-only allocation is zero-filled", sized.read() == b"\x00" * 5)
check("ze_mem_free is a label record; payload still resolvable",
      ze_mem_free(dev)["still_resolvable"] is True and dev.read() == payload)

# --- 4. command list with a kernel, executed in order ---------------------------
# a = [1,2,3,4,5], b = [10,20,30,40,50] -> out = [11,22,33,44,55]
module = ze_module_create(ctx)
a = ze_mem_alloc_device(ctx, [1, 2, 3, 4, 5], name="a")
b = ze_mem_alloc_shared(ctx, [10, 20, 30, 40, 50], name="b")
out = ze_mem_alloc_host(ctx, [0, 0, 0, 0, 0], name="out")


def vadd(gid, x, y, o):
    o[gid] = x[gid] + y[gid]


module.register_kernel("vadd", vadd)
kernel = ze_kernel_create(module, "vadd")
cmdlist = ze_command_list_create(ctx, dispatch_kind="gpu")
ze_command_list_append_launch_kernel(cmdlist, kernel, 5, a, b, out)
ze_command_list_close(cmdlist)
check("append after close refused",
      raises(lambda: ze_command_list_append_launch_kernel(cmdlist, kernel, 5, a, b, out),
             ValueError))
queue = ze_command_queue_create(ctx, dispatch_kind="gpu")
results = ze_command_queue_execute_command_lists(queue, [cmdlist])
check("vector-add via command list, hand-computed",
      out.read() == [11, 22, 33, 44, 55], str(out.read()))
check("execution result record",
      results == [{"kernel": "vadd", "global_size": 5, "dispatch_kind": "gpu"}],
      str(results))
check("queue is an ordering record",
      [r["kind"] for r in queue.records] == ["execute_command_list"]
      and queue.records[0]["commands"][0]["kind"] == "launch_kernel"
      and queue.records[0]["commands"][0]["seq"] == 0)
check("unregistered kernel raises",
      raises(lambda: ze_kernel_create(module, "nope"), KeyError))
check("bad dispatch kind refused",
      raises(lambda: ze_command_list_create(ctx, dispatch_kind="tensor"), ValueError))

# ordered execution: two launches in one list run in append order.
# step1: t = a + b = [11,22,33,44,55]; step2: out2 = t + t = [22,44,66,88,110]
t = ze_mem_alloc_device(ctx, [0, 0, 0, 0, 0], name="t")
out2 = ze_mem_alloc_device(ctx, [0, 0, 0, 0, 0], name="out2")
lst2 = ze_command_list_create(ctx)
lst2.append_launch_kernel(kernel, 5, a, b, t)
lst2.append_launch_kernel(kernel, 5, t, t, out2)
lst2.execute()
check("two launches execute in append order",
      t.read() == [11, 22, 33, 44, 55] and out2.read() == [22, 44, 66, 88, 110],
      str(out2.read()))
check("command list records preserve order",
      [rec["seq"] for rec, _ in lst2.records] == [0, 1]
      and [rec["kernel"] for rec, _ in lst2.records] == ["vadd", "vadd"])

# memory copy record: copy in the one space, no device transfer
dst = ze_mem_alloc_host(ctx, [0, 0, 0], name="dst")
src = ze_mem_alloc_device(ctx, [7, 8, 9], name="src")
lst3 = ze_command_list_create(ctx, dispatch_kind="core")
lst3.append_memory_copy(dst, src)
check("memory copy record executes in the one space",
      lst3.execute() == [{"copy_values": 3}] and dst.read() == [7, 8, 9])

# scalar arg passes through unchanged (saxpy): 2*[1,2,3]+[100,200,300]=[102,204,306]
x = ze_mem_alloc_shared(ctx, [1, 2, 3], name="x")
y = ze_mem_alloc_shared(ctx, [100, 200, 300], name="y")
o3 = ze_mem_alloc_shared(ctx, [0, 0, 0], name="o3")


def saxpy(gid, alpha, xv, yv, ov):
    ov[gid] = alpha * xv[gid] + yv[gid]


module.register_kernel("saxpy", saxpy)
lst4 = ze_command_list_create(ctx, dispatch_kind="aux")
lst4.append_launch_kernel(ze_kernel_create(module, "saxpy"), 3, 2, x, y, o3)
lst4.execute()
check("saxpy with scalar arg on aux dispatch kind", o3.read() == [102, 204, 306],
      str(o3.read()))
check("cross-dtype write refused (no promotion)",
      raises(lambda: o3.write_values([1.0, 2.0, 3.0]), TypeError))

# --- 5. dispatch sanity -----------------------------------------------------------
addr = out.address
unit = out.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("dispatch matches hand computation int(address[:8],16) % 356",
      unit["unit"] == int(addr[:8], 16) % 356)
check("address spacing accounting present", ctx.space.address_spacing_bytes() >= 0)

# --- 6. persistence gate ------------------------------------------------------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'intel-neo-field')!r})
from intel_neo_field import Allocation
alloc = Allocation.from_address({addr!r})
print(alloc.read())
print(alloc.dtype, alloc.size)
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[11, 22, 33, 44, 55]", "int64 5"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
