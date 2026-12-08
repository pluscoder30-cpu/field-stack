"""Batch 2 runnable checks — numpy-field.

Runs the FIELD package only (never imports the pristine clone, and —
because this build replaces the stock array library — never imports
that either: pure Python stdlib + numpy_field only).
Expected values are hand-computed. Corrections record: the first run
failed on a path-depth bug in THIS check script (batch2 nests one
level deeper than batch1, so the package path needed three "..", in
both the main insert and the persistence-gate child insert). The
library code was right; the check script was fixed and re-run —
50/50 PASS on the corrected run.
"""
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="numpy-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "numpy-field"))

from numpy_field import FieldArray, array, full, ones, zeros
from numpy_field.field_layer import FIELD_UNITS_TOTAL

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


# --- 1. creation / shape / dtype --------------------------------------------
a = array([[1, 2, 3], [4, 5, 6]])
check("creation shape", a.shape == (2, 3), str(a.shape))
check("creation dtype int inference", a.dtype == "int64", a.dtype)
check("creation tolist", a.tolist() == [[1, 2, 3], [4, 5, 6]])
f = array([1.5, 2.0, -0.25])
check("float inference", f.dtype == "float64" and f.shape == (3,), f.dtype)
check("mixed int/float promotes", array([1, 2.5]).dtype == "float64")
check("ndim/size", a.ndim == 2 and a.size == 6)
z = zeros((2, 2))
check("zeros", z.tolist() == [[0.0, 0.0], [0.0, 0.0]] and z.dtype == "float64")
o = ones(3, dtype="int64")
check("ones", o.tolist() == [1, 1, 1] and o.dtype == "int64")
fu = full((2, 2), 7)
check("full", fu.tolist() == [[7, 7], [7, 7]] and fu.dtype == "int64")
check("ragged raises", raises(lambda: array([[1, 2], [3]]), ValueError))

# --- 2. elementwise ops incl. scalar broadcast --------------------------------
b = array([[10, 20, 30], [40, 50, 60]])
check("add same-shape", (a + b).tolist() == [[11, 22, 33], [44, 55, 66]])
check("sub same-shape", (b - a).tolist() == [[9, 18, 27], [36, 45, 54]])
check("mul same-shape", (a * a).tolist() == [[1, 4, 9], [16, 25, 36]])
check("scalar mul broadcast", (a * 3).tolist() == [[3, 6, 9], [12, 15, 18]])
check("scalar rsub broadcast", (10 - array([1, 2, 3])).tolist() == [9, 8, 7])
check("scalar add broadcast", (array([1, 2]) + 0.5).tolist() == [1.5, 2.5])
d = array([1, 2, 4]) / 2
check("div gives float", d.tolist() == [0.5, 1.0, 2.0] and d.dtype == "float64", d.dtype)
check("shape mismatch raises",
      raises(lambda: a + array([1, 2]), ValueError))

# --- 3. matmul, hand-computed 2x3 @ 3x2 ---------------------------------------
# [[1,2,3],[4,5,6]] @ [[7,8],[9,10],[11,12]]
# row0: 1*7+2*9+3*11=58, 1*8+2*10+3*12=64 ; row1: 4*7+5*9+6*11=139, 4*8+5*10+6*12=154
mm = a @ array([[7, 8], [9, 10], [11, 12]])
check("matmul 2x3@3x2", mm.tolist() == [[58, 64], [139, 154]], str(mm.tolist()))
check("matmul shape", mm.shape == (2, 2))
check("matmul mismatch raises",
      raises(lambda: a @ array([[1, 2], [3, 4]]), ValueError))

# --- 4. reductions incl. axis cases --------------------------------------------
check("sum all", a.sum() == 21, str(a.sum()))
check("mean all", a.mean() == 3.5)
check("max all", a.max() == 6)
check("min all", a.min() == 1)
check("sum axis=0", a.sum(axis=0).tolist() == [5, 7, 9])
check("sum axis=1", a.sum(axis=1).tolist() == [6, 15])
check("mean axis=0", a.mean(axis=0).tolist() == [2.5, 3.5, 4.5])
check("mean axis=1", a.mean(axis=1).tolist() == [2.0, 5.0])
check("max axis=1", a.max(axis=1).tolist() == [3, 6])
check("min axis=0", a.min(axis=0).tolist() == [1, 2, 3])

# --- 5. reshape / transpose -------------------------------------------------------
r = array([1, 2, 3, 4, 5, 6]).reshape(2, 3)
check("reshape", r.tolist() == [[1, 2, 3], [4, 5, 6]] and r.shape == (2, 3))
check("reshape -1", array([1, 2, 3, 4, 5, 6]).reshape(3, -1).shape == (3, 2))
check("reshape bad raises", raises(lambda: a.reshape(4, 2), ValueError))
t = a.transpose()
check("transpose values", t.tolist() == [[1, 4], [2, 5], [3, 6]], str(t.tolist()))
check("transpose shape", t.shape == (3, 2))
check("T property", a.T.tolist() == t.tolist())

# --- 6. indexing --------------------------------------------------------------------
v = array([10, 20, 30, 40])
check("1-D int index", v[1] == 20)
check("1-D negative index", v[-1] == 40)
check("1-D slice", v[1:3].tolist() == [20, 30])
check("1-D slice step", v[::2].tolist() == [10, 30])
check("2-D scalar index", a[0, 1] == 2 and a[1, 2] == 6)
check("2-D row index", a[1].tolist() == [4, 5, 6])
check("2-D column slice", a[:, 1].tolist() == [2, 5])
check("2-D block slice", a[0:2, 0:2].tolist() == [[1, 2], [4, 5]])
check("index out of bounds raises", raises(lambda: v[9], IndexError))

# --- 7. field address + dispatch -------------------------------------------------------
addr = a.address
check("field address is 256-bit hex",
      len(addr) == 64 and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
unit = a.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("each array lands its own address", a.address != b.address)

# --- 8. persistence gate: land here, resolve unchanged in a fresh process ---------------
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'numpy-field')!r})
from numpy_field import FieldArray
arr = FieldArray.from_address({addr!r})
print(arr.tolist())
print(arr.dtype, arr.shape)
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[[1, 2, 3], [4, 5, 6]]", "int64 (2, 3)"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
