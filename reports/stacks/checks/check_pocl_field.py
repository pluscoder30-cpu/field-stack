"""Wave 1 runnable checks — pocl-field.

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed. Corrections record: the first run
passed 27/27 with no corrections — no failures to record.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="pocl-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "pocl-field"))

from pocl_field import (
    CommandQueue, Context, Program, create_buffer, enqueue_nd_range,
    enqueue_read_buffer, enqueue_write_buffer, get_device_ids, get_platforms,
)
from pocl_field.field_layer import (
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


# --- 1. platform / device enumeration against the constitution ---------------
platforms = get_platforms()
check("exactly one platform (the one address space)", len(platforms) == 1)
devices = get_device_ids(platforms[0])
check("enumeration returns the constitution total",
      len(devices) == FIELD_UNITS_TOTAL == 356, str(len(devices)))
kinds = {}
for d in devices:
    kinds[d.kind] = kinds.get(d.kind, 0) + 1
check("field_gpu count", kinds.get("field_gpu") == FIELD_GPU_UNITS == 4, str(kinds))
check("field_core count", kinds.get("field_core") == FIELD_CORE_UNITS == 96)
check("field_aux count", kinds.get("field_aux") == FIELD_AUX_UNITS == 256)
check("device indices are 0..355 in order",
      [d.index for d in devices] == list(range(356)))
check("boundary kinds", devices[3].kind == "field_gpu" and devices[4].kind == "field_core"
      and devices[99].kind == "field_core" and devices[100].kind == "field_aux"
      and devices[355].kind == "field_aux")

ctx = Context(devices)
queue = CommandQueue(ctx)

# --- 2. buffer write/read round-trip -------------------------------------------
buf = create_buffer(ctx, [1, 2, 3, 4], name="roundtrip")
check("buffer dtype kept", buf.dtype == "int64", buf.dtype)
check("buffer read round-trip", buf.read() == [1, 2, 3, 4])
enqueue_write_buffer(queue, buf, [5, 6, 7, 8])
check("enqueue_write then read", enqueue_read_buffer(queue, buf) == [5, 6, 7, 8])
fbuf = create_buffer(ctx, [1.5, -0.25, 2.0], name="floats")
check("float buffer round-trip", fbuf.read() == [1.5, -0.25, 2.0]
      and fbuf.dtype == "float64")
check("cross-dtype write refused (no promotion)",
      raises(lambda: buf.write([1.0, 2.0, 3.0, 4.0]), TypeError))
check("length-mismatched write raises",
      raises(lambda: buf.write([1, 2]), ValueError))
check("queue is an ordering record",
      [r["kind"] for r in queue.records] == ["write_buffer", "read_buffer"]
      and [r["seq"] for r in queue.records] == [0, 1], str(queue.records))

# --- 3. vector-add kernel over an ND range, hand-computed -----------------------
# a = [1,2,3,4,5], b = [10,20,30,40,50] -> out = [11,22,33,44,55]
prog = Program(ctx)
a = create_buffer(ctx, [1, 2, 3, 4, 5], name="a")
b = create_buffer(ctx, [10, 20, 30, 40, 50], name="b")
out = create_buffer(ctx, [0, 0, 0, 0, 0], name="out")


def vadd(gid, x, y, o):
    o[gid] = x[gid] + y[gid]


prog.register_kernel("vadd", vadd)
res = enqueue_nd_range(queue, prog.create_kernel("vadd"), 5, a, b, out)
check("vector-add over ND range", out.read() == [11, 22, 33, 44, 55], str(out.read()))
check("nd_range result record", res == {"global_size": 5, "kernel": "vadd"}, str(res))
check("tuple global_size accepted",
      enqueue_nd_range(queue, prog.create_kernel("vadd"), (5,), a, b, out)["global_size"] == 5)
check("2-D range refused in ported subset",
      raises(lambda: enqueue_nd_range(queue, prog.create_kernel("vadd"), (2, 3), a, b, out),
             ValueError))
check("unregistered kernel raises",
      raises(lambda: prog.create_kernel("nope"), KeyError))

# --- 4. second kernel: saxpy, hand-computed -------------------------------------
# saxpy: o = alpha*x + y ; alpha=2, x=[1,2,3], y=[100,200,300] -> [102,204,306]
x = create_buffer(ctx, [1, 2, 3], name="x")
y = create_buffer(ctx, [100, 200, 300], name="y")
o2 = create_buffer(ctx, [0, 0, 0], name="o2")


def saxpy(gid, alpha, xv, yv, ov):
    ov[gid] = alpha * xv[gid] + yv[gid]


prog.register_kernel("saxpy", saxpy)
enqueue_nd_range(queue, prog.create_kernel("saxpy"), 3, 2, x, y, o2)
check("saxpy kernel with scalar arg", o2.read() == [102, 204, 306], str(o2.read()))

# scale kernel on floats: [1.5,-0.25,2.0] * 4.0 -> [6.0,-1.0,8.0]
fout = create_buffer(ctx, [0.0, 0.0, 0.0], name="fout")


def scale(gid, s, v, o):
    o[gid] = s * v[gid]


prog.register_kernel("scale", scale)
enqueue_nd_range(queue, prog.create_kernel("scale"), 3, 4.0, fbuf, fout)
check("scale kernel on float buffer", fout.read() == [6.0, -1.0, 8.0], str(fout.read()))
check("float buffer dtype unpromoted after kernels", fout.dtype == "float64")

# --- 5. dispatch sanity ------------------------------------------------------------
addr = out.address
check("buffer address is 256-bit hex",
      len(addr) == 64 and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
unit = out.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("each buffer lands its own address", a.address != b.address != out.address)
check("address spacing accounting present",
      ctx.space.address_spacing_bytes() >= 0)

# --- 6. persistence gate: land here, resolve unchanged in a fresh process ----------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'pocl-field')!r})
from pocl_field import Buffer
buf = Buffer.from_address({addr!r})
print(buf.read())
print(buf.dtype, buf.size)
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[11, 22, 33, 44, 55]", "int64 5"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
