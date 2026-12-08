"""Wave 2 runnable checks — blis-field (delta over wave-1 openblas-field).

Runs the FIELD packages only (blis_field, and through it the wave-1
openblas_field it rides — never the pristine clones, never numpy or
any stock BLAS/BLIS: pure Python stdlib + the field packages only).
Every expected value is hand-computed in the comments, and where a
routine overlaps wave 1 the SAME hand-computed values as
check_openblas_field.py are used, so the delta is checked against
the identical expectations.
Corrections record: two check-script bugs, library code unchanged
in both cases. (1) The first run passed 30 checks then failed on a
NameError in this script — BLIS_UNIT_DIAG was used but not imported;
the import was added. (2) The second run's persistence-gate child
imported openblas_field before blis_field, but openblas_field only
reaches sys.path when blis_field is imported (it adds the sibling
path); the child now imports blis_field first, then openblas_field.
Re-run to all-pass after both fixes.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="blis-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
sys.path.insert(0, os.path.join(_ROOT, "blis-field"))

import blis_field
from blis_field import (
    BLIS_LOWER,
    BLIS_NONUNIT_DIAG,
    BLIS_NO_TRANSPOSE,
    BLIS_TRANSPOSE,
    BLIS_UNIT_DIAG,
    BLIS_UPPER,
    bli_amaxv,
    bli_axpyv,
    bli_copyv,
    bli_daxpyv,
    bli_ddotv,
    bli_dgemm,
    bli_dgemv,
    bli_dotv,
    bli_finalize,
    bli_gemm,
    bli_gemv,
    bli_init,
    bli_is_initialized,
    bli_lifecycle_records,
    bli_obj_from_address,
    bli_saxpyv,
    bli_sgemm,
    bli_scalv,
    matrix,
    vector,
    zeros,
)
from blis_field.field_layer import FIELD_UNITS_TOTAL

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


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


# --- 0. the delta rides wave 1, it does not re-implement it ---------------------
import openblas_field

check("blis_field rides openblas_field (same operand type)",
      blis_field.BliObj is openblas_field.FieldOperand)
check("delta module imports the wave-1 package",
      blis_field.blis._ob is openblas_field if hasattr(blis_field, "blis") else
      __import__("blis_field.blis", fromlist=["_ob"])._ob is openblas_field)

# --- 1. lifecycle: init/finalize as registry records ----------------------------
check("not initialized before bli_init", not bli_is_initialized())
addr_init = bli_init()
check("bli_init returns a 256-bit field address",
      len(addr_init) == 64 and all(c in "0123456789abcdef" for c in addr_init),
      addr_init[:16] + "…")
check("initialized after bli_init", bli_is_initialized())
recs = bli_lifecycle_records()
check("init record resolves from the registry",
      len(recs) == 1 and recs[0]["event"] == "bli_init" and recs[0]["address"] == addr_init,
      str(recs))
addr_fin = bli_finalize()
check("not initialized after bli_finalize", not bli_is_initialized())
recs = bli_lifecycle_records()
check("finalize record lands after init, in landing order",
      [r["event"] for r in recs] == ["bli_init", "bli_finalize"] and recs[1]["address"] == addr_fin,
      str([r["event"] for r in recs]))
bli_init()  # leave the surface initialized for the routine checks below

# --- 2. operand landing / dispatch (through BLIS-named constructors) ------------
v = vector([1.0, 2.0, 3.0])
check("vector shape/dtype", v.shape == (3,) and v.dtype == "float64")
m = matrix([[1.0, 2.0], [3.0, 4.0]])
check("operand address is 256-bit hex",
      len(v.address) == 64 and all(c in "0123456789abcdef" for c in v.address),
      v.address[:16] + "…")
unit = v.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("BliObj is the operand record (obj_t field form)",
      isinstance(v, blis_field.BliObj) and v.field_address == v.address)

# --- 3. Level 1 — BLIS names, same hand-computed values as wave 1 ----------------
x = vector([1.0, 2.0, 3.0])
y = vector([4.0, 5.0, 6.0])
# axpyv: 2*[1,2,3] + [4,5,6] = [6,9,12] (object + typed d)
check("bli_axpyv", bli_axpyv(2.0, x, y).tolist() == [6.0, 9.0, 12.0])
check("bli_daxpyv", bli_daxpyv(2.0, x, y).tolist() == [6.0, 9.0, 12.0])
# dotv: 1*4 + 2*5 + 3*6 = 32 (object + typed d)
check("bli_dotv", bli_dotv(x, y) == 32.0, str(bli_dotv(x, y)))
check("bli_ddotv", bli_ddotv(x, y) == 32.0)
# scalv: 3*[1,-2,0.5] = [3,-6,1.5]
check("bli_scalv", bli_scalv(3.0, vector([1.0, -2.0, 0.5])).tolist() == [3.0, -6.0, 1.5])
cp = bli_copyv(x)
check("bli_copyv values, new address", cp.tolist() == [1.0, 2.0, 3.0] and cp.address != x.address)
# amaxv: max |.| is |-7| at index 1 (0-based)
check("bli_amaxv", bli_amaxv(vector([1.0, -7.0, 3.0])) == 1)
# typed prefix is a dtype check, not a promotion: s-name on float64 raises
check("bli_saxpyv on float64 operands raises (no promotion)",
      raises(lambda: bli_saxpyv(1.0, x, y), ValueError))
check("bli_saxpyv on float32 operands works",
      bli_saxpyv(2.0, vector([1.0, 2.0], dtype="float32"),
                 vector([4.0, 5.0], dtype="float32")).tolist() == [6.0, 9.0])

# --- 4. Level 2 — BLIS names, same hand-computed values as wave 1 ----------------
A = matrix([[1.0, 2.0], [3.0, 4.0]])
# gemv N: A*[5,6] = [17, 39] (typed d, BLIS flag constant)
check("bli_dgemv N", bli_dgemv(BLIS_NO_TRANSPOSE, 1.0, A, vector([5.0, 6.0]),
                               0.0, vector([0.0, 0.0])).tolist() == [17.0, 39.0])
# gemv T: A^T*[5,6] = [23, 34]; alpha=2, beta=1, y=[1,1] -> [47, 69]
# (object API, long enum spelling accepted)
check("bli_gemv BLIS_TRANSPOSE alpha/beta",
      bli_gemv("BLIS_TRANSPOSE", 2.0, A, vector([5.0, 6.0]), 1.0,
               vector([1.0, 1.0])).tolist() == [47.0, 69.0])
check("BLIS_TRANSPOSE constant is the T flag", BLIS_TRANSPOSE == "T" and BLIS_NO_TRANSPOSE == "N")
check("bli_gemv bad trans raises",
      raises(lambda: bli_gemv("X", 1.0, A, vector([5.0, 6.0]), 0.0, vector([0.0, 0.0])), ValueError))

# --- 5. Level 3 — BLIS names, same hand-computed values as wave 1 ----------------
B = matrix([[5.0, 6.0], [7.0, 8.0]])
Z = zeros((2, 2))
# gemm NN: [[1,2],[3,4]] @ [[5,6],[7,8]] = [[19,22],[43,50]] (typed d + object)
check("bli_dgemm NN", bli_dgemm(BLIS_NO_TRANSPOSE, BLIS_NO_TRANSPOSE, 1.0, A, B, 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
check("bli_gemm NN", bli_gemm(BLIS_NO_TRANSPOSE, BLIS_NO_TRANSPOSE, 1.0, A, B, 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
# gemm TN: A stored transposed [[1,3],[2,4]], op(A) = [[1,2],[3,4]] -> same product
check("bli_dgemm TN", bli_dgemm(BLIS_TRANSPOSE, BLIS_NO_TRANSPOSE, 1.0,
                                matrix([[1.0, 3.0], [2.0, 4.0]]), B, 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
# float32 typed gemm: same values, dtype carried through
g32 = bli_sgemm(BLIS_NO_TRANSPOSE, BLIS_NO_TRANSPOSE, 1.0,
                matrix([[1.0, 2.0], [3.0, 4.0]], dtype="float32"),
                matrix([[5.0, 6.0], [7.0, 8.0]], dtype="float32"), 0.0,
                zeros((2, 2), dtype="float32"))
check("bli_sgemm values + dtype carried",
      g32.tolist() == [[19.0, 22.0], [43.0, 50.0]] and g32.dtype == "float32", g32.dtype)
check("bli_dgemm on float32 operands raises (no promotion)",
      raises(lambda: bli_dgemm(BLIS_NO_TRANSPOSE, BLIS_NO_TRANSPOSE, 1.0,
                               matrix([[1.0]], dtype="float32"),
                               matrix([[1.0]], dtype="float32"), 0.0,
                               zeros((1, 1), dtype="float32")), ValueError))
check("flag constants for uplo/diag", BLIS_UPPER == "U" and BLIS_LOWER == "L"
      and BLIS_NONUNIT_DIAG == "N" and BLIS_UNIT_DIAG == "U")

# --- 6. persistence gate: records + operand resolved in a fresh process ----------
addr = A.address
parent_digest = hashlib.sha256(openblas_field.default_space().resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(_ROOT, 'blis-field')!r})
from blis_field import bli_lifecycle_records, bli_obj_from_address
import openblas_field
op = bli_obj_from_address({addr!r})
print(op.tolist())
print([r['event'] for r in bli_lifecycle_records()])
print(hashlib.sha256(openblas_field.default_space().resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves operand + lifecycle records unchanged",
      lines == ["[[1.0, 2.0], [3.0, 4.0]]",
                "['bli_init', 'bli_finalize', 'bli_init']",
                parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
