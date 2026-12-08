"""Wave 1 runnable checks — triton-field.

Runs the FIELD package only (never imports the pristine clone or
stock triton: pure Python stdlib + triton_field only).
Expected values are hand-computed. Corrections record: the first
run passed 8 checks then crashed in the reduction kernel — a real
library bug: `tl.max` / `tl.min` in language.py shadow the builtins,
so `_reduce(block, max, ...)` called the module's own `max` again
and recursed into a TypeError. Fixed in the library by routing
through `builtins.max` / `builtins.min` (same treatment as `tl.sum`);
the check script was unchanged. Re-run: 22/22 PASS.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="triton-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "triton-field"))

import triton_field as tf
from triton_field import tl
from triton_field.field_layer import FIELD_UNITS_TOTAL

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


# --- kernels under test ---------------------------------------------------------

@tf.jit
def vec_add(x_ptr, y_ptr, out_ptr, n, BLOCK):
    pid = tl.program_id(0)
    offs = pid * BLOCK + tl.arange(0, BLOCK)
    mask = offs < n
    x = tl.load(x_ptr + offs, mask=mask)
    y = tl.load(y_ptr + offs, mask=mask)
    tl.store(out_ptr + offs, x + y, mask=mask)


@tf.jit
def scale_masked(x_ptr, out_ptr, n, BLOCK):
    pid = tl.program_id(0)
    offs = pid * BLOCK + tl.arange(0, BLOCK)
    mask = offs < n
    x = tl.load(x_ptr + offs, mask=mask, other=0)
    tl.store(out_ptr + offs, x * 2, mask=mask)


@tf.jit
def scale(x_ptr, out_ptr, BLOCK):
    pid = tl.program_id(0)
    offs = pid * BLOCK + tl.arange(0, BLOCK)
    v = tl.load(x_ptr + offs)
    tl.store(out_ptr + offs, v * 3)


@tf.jit
def reduce_kernel(x_ptr, sum_ptr, max_ptr, min_ptr, BLOCK):
    offs = tl.arange(0, BLOCK)
    v = tl.load(x_ptr + offs)
    tl.store(sum_ptr, tl.sum(v))
    tl.store(max_ptr, tl.max(v))
    tl.store(min_ptr, tl.min(v))


@tf.jit
def pid_kernel(out_ptr):
    pid0 = tl.program_id(0)
    pid1 = tl.program_id(1)
    tl.store(out_ptr + (pid0 * 3 + pid1), pid0 * 100 + pid1)


@tf.jit
def bad_load(x_ptr, out_ptr, BLOCK):
    offs = tl.arange(0, BLOCK)
    v = tl.load(x_ptr + offs)  # no mask: offsets run past the end -> must raise
    tl.store(out_ptr + offs, v)


@tf.autotune(configs=[{"BLOCK": 4}, {"BLOCK": 8}], key=["n"])
@tf.jit
def vec_add_tuned(x_ptr, y_ptr, out_ptr, n, BLOCK):
    pid = tl.program_id(0)
    offs = pid * BLOCK + tl.arange(0, BLOCK)
    mask = offs < n
    x = tl.load(x_ptr + offs, mask=mask)
    y = tl.load(y_ptr + offs, mask=mask)
    tl.store(out_ptr + offs, x + y, mask=mask)


# --- 1. vector add across a multi-program grid, hand-computed -------------------
# x = 1..12, y = 10,20,...,120 -> sums 11,22,...,132 ; n=12, BLOCK=4, grid=(3,)
x = tf.payload([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
y = tf.payload([10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120])
out = tf.payload([0] * 12)
res = vec_add[(3,)](x, y, out, 12, BLOCK=4)
check("vector-add grid result", out.tolist() == [11, 22, 33, 44, 55, 66, 77, 88, 99, 110, 121, 132],
      str(out.tolist()))
check("launch report", res == {"grid": (3,), "programs": 3}, str(res))
check("kernel registered", "vec_add" in tf.KERNEL_REGISTRY and "scale" in tf.KERNEL_REGISTRY)
check("direct call raises", raises(lambda: vec_add(x, y, out, 12, BLOCK=4), TypeError))

# --- 2. masked load/store edge case: n=10 not divisible by BLOCK=4 --------------
# programs cover offsets 0-3, 4-7, 8-11; lanes 10,11 masked off on load AND store.
xin = tf.payload([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
xout = tf.payload([0] * 10)
scale_masked[(3,)](xin, xout, 10, BLOCK=4)
check("masked edge result", xout.tolist() == [2, 4, 6, 8, 10, 12, 14, 16, 18, 20], str(xout.tolist()))
check("masked load other=0 fills lanes",
      tl.load(xin + tl.arange(8, 12), mask=tl.arange(8, 12) < 10, other=0).tolist() == [9, 10, 0, 0])
bad_out = tf.payload([0] * 4)
check("unmasked OOB load raises",
      raises(lambda: bad_load[(1,)](xin, bad_out, BLOCK=16), IndexError))

# --- 3. scale kernel + reduction kernel ------------------------------------------
sin = tf.payload([1, 2, 3, 4, 5, 6, 7, 8])
sout = tf.payload([0] * 8)
scale[(2,)](sin, sout, BLOCK=4)
check("scale kernel x3", sout.tolist() == [3, 6, 9, 12, 15, 18, 21, 24], str(sout.tolist()))

psum = tf.payload([0])
pmax = tf.payload([0])
pmin = tf.payload([0])
reduce_kernel[(1,)](sin, psum, pmax, pmin, BLOCK=8)
check("reduction sum 1..8 = 36", psum.tolist() == [36], str(psum.tolist()))
check("reduction max = 8", pmax.tolist() == [8])
check("reduction min = 1", pmin.tolist() == [1])

# float payload keeps its encoding through a kernel (no promotion, P7)
fx = tf.payload([0.5, 1.5, 2.5, 3.5], dtype="float64")
fout = tf.payload([0.0] * 4, dtype="float64")
scale[(1,)](fx, fout, BLOCK=4)
check("float scale result", fout.tolist() == [1.5, 4.5, 7.5, 10.5], str(fout.tolist()))
check("float encoding kept", fout.dtype == "float64" and fx.dtype == "float64")
check("int encoding kept", x.dtype == "int64")

# --- 4. program_id correctness on a 2-D grid --------------------------------------
pout = tf.payload([0] * 6)
pid_kernel[(2, 3)](pout)
check("program_id 2-D grid", pout.tolist() == [0, 1, 2, 100, 101, 102], str(pout.tolist()))
check("num_programs outside launch is 1", tl.num_programs(0) == 1)

# --- 5. autotune as registry note ---------------------------------------------------
tx = tf.payload([5, 6, 7, 8])
ty = tf.payload([1, 1, 1, 1])
tout = tf.payload([0] * 4)
vec_add_tuned[(1,)](tx, ty, tout, 4)
check("autotuned kernel result (first config)", tout.tolist() == [6, 7, 8, 9], str(tout.tolist()))
note = tf.registry_note(vec_add_tuned.registry_note_address)
check("autotune registry note landed",
      note["kernel"] == "vec_add_tuned" and note["chosen"] == 0
      and note["configs"] == [{"BLOCK": 4}, {"BLOCK": 8}] and note["key"] == ["n"],
      str(note)[:80])

# --- 6. field address + dispatch sanity ----------------------------------------------
addr = x.address
check("field address is 256-bit hex",
      len(addr) == 64 and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
unit = x.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("each payload lands its own address", x.address != y.address != out.address)

# --- 7. persistence gate: land here, resolve unchanged in a fresh process --------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'triton-field')!r})
from triton_field import FieldPayload
p = FieldPayload.from_address({addr!r})
print(p.tolist())
print(p.dtype, len(p))
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]", "int64 12"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
