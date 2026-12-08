"""Wave 1 runnable checks — openblas-field.

Runs the FIELD package only (never imports the pristine clone, never
imports numpy or any stock BLAS: pure Python stdlib + openblas_field
only). Every expected value is hand-computed in the comments.
Corrections record: the first run passed 42/42 with no failures —
no corrections were needed. (One dead line in blas.py's triangular
solver, left over from drafting, was removed after the run and the
checks re-run to confirm 42/42 on the final code.)
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="openblas-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "openblas-field"))

from openblas_field import (
    FieldOperand,
    asum,
    axpy,
    copy,
    dot,
    gemm,
    gemv,
    ger,
    iamax,
    matrix,
    nrm2,
    scal,
    swap,
    symv,
    syrk,
    trmv,
    trsm,
    vector,
    zeros,
)
from openblas_field.field_layer import FIELD_UNITS_TOTAL, default_space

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


def mat_close(a, b, tol=1e-12):
    return len(a) == len(b) and all(
        len(ra) == len(rb) and all(close(x, y, tol) for x, y in zip(ra, rb))
        for ra, rb in zip(a, b)
    )


# --- 0. operand landing ---------------------------------------------------------
v = vector([1.0, 2.0, 3.0])
check("vector shape/dtype", v.shape == (3,) and v.dtype == "float64")
m = matrix([[1.0, 2.0], [3.0, 4.0]])
check("matrix shape", m.shape == (2, 2))
check("operand address is 256-bit hex",
      len(v.address) == 64 and all(c in "0123456789abcdef" for c in v.address),
      v.address[:16] + "…")
unit = v.dispatch_unit()
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("each operand lands its own address", v.address != m.address)
check("ragged matrix raises", raises(lambda: matrix([[1.0, 2.0], [3.0]]), ValueError))

# --- 1. Level 1 -------------------------------------------------------------------
x = vector([1.0, 2.0, 3.0])
y = vector([4.0, 5.0, 6.0])
# axpy: 2*[1,2,3] + [4,5,6] = [6,9,12]
check("axpy", axpy(2.0, x, y).tolist() == [6.0, 9.0, 12.0])
# dot: 1*4 + 2*5 + 3*6 = 32
check("dot", dot(x, y) == 32.0, str(dot(x, y)))
# nrm2: sqrt(3^2+4^2) = 5
check("nrm2", nrm2(vector([3.0, 4.0])) == 5.0)
# scal: 3*[1,-2,0.5] = [3,-6,1.5]
check("scal", scal(3.0, vector([1.0, -2.0, 0.5])).tolist() == [3.0, -6.0, 1.5])
cp = copy(x)
check("copy values, new address", cp.tolist() == [1.0, 2.0, 3.0] and cp.address != x.address)
sw = swap(vector([1.0, 2.0]), vector([3.0, 4.0]))
check("swap", sw[0].tolist() == [3.0, 4.0] and sw[1].tolist() == [1.0, 2.0])
# asum: |1|+|-2|+|3|+|-4| = 10
check("asum", asum(vector([1.0, -2.0, 3.0, -4.0])) == 10.0)
# iamax: max |.| is |-7| at index 1 (0-based)
check("iamax", iamax(vector([1.0, -7.0, 3.0])) == 1)
check("axpy length mismatch raises",
      raises(lambda: axpy(1.0, x, vector([1.0, 2.0])), ValueError))

# --- 2. Level 2 ---------------------------------------------------------------------
A = matrix([[1.0, 2.0], [3.0, 4.0]])
# gemv N: A*[5,6] = [1*5+2*6, 3*5+4*6] = [17, 39]
check("gemv N", gemv("N", 1.0, A, vector([5.0, 6.0]), 0.0, vector([0.0, 0.0])).tolist() == [17.0, 39.0])
# gemv T: A^T*[5,6] = [1*5+3*6, 2*5+4*6] = [23, 34]; alpha=2, beta=1, y=[1,1] -> [47, 69]
check("gemv T alpha/beta",
      gemv("T", 2.0, A, vector([5.0, 6.0]), 1.0, vector([1.0, 1.0])).tolist() == [47.0, 69.0])
# ger: [[1,1],[1,1]] + 1*[1,2]^T*[3,4] = [[1+3, 1+4], [1+6, 1+8]] = [[4,5],[7,9]]
check("ger", ger(1.0, vector([1.0, 2.0]), vector([3.0, 4.0]),
                 matrix([[1.0, 1.0], [1.0, 1.0]])).tolist() == [[4.0, 5.0], [7.0, 9.0]])
# symv U: symmetric [[2,3],[3,5]] stored with junk 999 in the un-read lower triangle;
# A*[1,1] = [5, 8]
check("symv U (unread triangle ignored)",
      symv("U", 1.0, matrix([[2.0, 3.0], [999.0, 5.0]]), vector([1.0, 1.0]),
           0.0, vector([0.0, 0.0])).tolist() == [5.0, 8.0])
# symv L: same matrix, junk in the un-read upper triangle
check("symv L (unread triangle ignored)",
      symv("L", 1.0, matrix([[2.0, 999.0], [3.0, 5.0]]), vector([1.0, 1.0]),
           0.0, vector([0.0, 0.0])).tolist() == [5.0, 8.0])
# trmv U N: [[2,3],[0,5]] * [1,1] = [5, 5]
check("trmv U N", trmv("U", "N", "N", matrix([[2.0, 3.0], [0.0, 5.0]]),
                       vector([1.0, 1.0])).tolist() == [5.0, 5.0])
# trmv U T: op = A^T = [[2,0],[3,5]]; * [1,1] = [2, 8]
check("trmv U T", trmv("U", "T", "N", matrix([[2.0, 3.0], [0.0, 5.0]]),
                       vector([1.0, 1.0])).tolist() == [2.0, 8.0])
# trmv U unit-diag: diagonal read as 1 (stored 999s ignored): [[1,3],[0,1]] * [1,1] = [4, 1]
check("trmv U unit diag", trmv("U", "N", "U", matrix([[999.0, 3.0], [0.0, 999.0]]),
                               vector([1.0, 1.0])).tolist() == [4.0, 1.0])
check("gemv bad trans raises",
      raises(lambda: gemv("X", 1.0, A, vector([5.0, 6.0]), 0.0, vector([0.0, 0.0])), ValueError))

# --- 3. Level 3 -----------------------------------------------------------------------
B = matrix([[5.0, 6.0], [7.0, 8.0]])
Z = zeros((2, 2))
# gemm NN: [[1,2],[3,4]] @ [[5,6],[7,8]] = [[19,22],[43,50]]
check("gemm NN", gemm("N", "N", 1.0, A, B, 0.0, Z).tolist() == [[19.0, 22.0], [43.0, 50.0]])
# gemm alpha/beta: 2*[[19,22],[43,50]] + 1*[[1,1],[1,1]] = [[39,45],[87,101]]
check("gemm alpha/beta",
      gemm("N", "N", 2.0, A, B, 1.0, matrix([[1.0, 1.0], [1.0, 1.0]])).tolist()
      == [[39.0, 45.0], [87.0, 101.0]])
# gemm TN: A stored transposed [[1,3],[2,4]], op(A) = [[1,2],[3,4]] -> same product
check("gemm TN", gemm("T", "N", 1.0, matrix([[1.0, 3.0], [2.0, 4.0]]), B, 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
# gemm NT: B stored transposed [[5,7],[6,8]], op(B) = [[5,6],[7,8]] -> same product
check("gemm NT", gemm("N", "T", 1.0, A, matrix([[5.0, 7.0], [6.0, 8.0]]), 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
# gemm TT: both stored transposed
check("gemm TT", gemm("T", "T", 1.0, matrix([[1.0, 3.0], [2.0, 4.0]]),
                      matrix([[5.0, 7.0], [6.0, 8.0]]), 0.0, Z).tolist()
      == [[19.0, 22.0], [43.0, 50.0]])
check("gemm inner-dim mismatch raises",
      raises(lambda: gemm("N", "N", 1.0, A, matrix([[1.0, 2.0, 3.0]]), 0.0, Z), ValueError))
# syrk U N: A A^T for A=[[1,2],[3,4]] = [[5,11],[11,25]]; C's un-read lower
# triangle holds junk 999 and must not leak into the symmetric result.
check("syrk U N", syrk("U", "N", 1.0, A, 0.0,
                       matrix([[0.0, 0.0], [999.0, 0.0]])).tolist()
      == [[5.0, 11.0], [11.0, 25.0]])
# syrk L T: A=[[1,3],[2,4]] (k x n), A^T A = [[5,11],[11,25]]
check("syrk L T", syrk("L", "T", 1.0, matrix([[1.0, 3.0], [2.0, 4.0]]), 0.0, Z).tolist()
      == [[5.0, 11.0], [11.0, 25.0]])
# syrk beta: 1*A A^T + 2*I = [[7,11],[11,27]]
check("syrk beta", syrk("U", "N", 1.0, A, 2.0,
                        matrix([[1.0, 0.0], [0.0, 1.0]])).tolist()
      == [[7.0, 11.0], [11.0, 27.0]])
# trsm L U N: solve [[2,1],[0,2]] X = [[4,2],[2,6]]
# col0: x2 = 2/2 = 1, 2 x1 + 1 = 4 -> x1 = 1.5 ; col1: x2 = 3, 2 x1 + 3 = 2 -> x1 = -0.5
check("trsm L U N", trsm("L", "U", "N", "N", 1.0, matrix([[2.0, 1.0], [0.0, 2.0]]),
                         matrix([[4.0, 2.0], [2.0, 6.0]])).tolist()
      == [[1.5, -0.5], [1.0, 3.0]])
# trsm alpha=2: solve A X = 2*B -> col0: x2=2, 2x1+2=8 -> 3 ; col1: x2=6, 2x1+6=4 -> -1
check("trsm alpha", trsm("L", "U", "N", "N", 2.0, matrix([[2.0, 1.0], [0.0, 2.0]]),
                         matrix([[4.0, 2.0], [2.0, 6.0]])).tolist()
      == [[3.0, -1.0], [2.0, 6.0]])
# trsm R U N: X [[2,1],[0,2]] = [[3,4],[5,6]]
# row0: 2 x1 = 3 -> 1.5, x1 + 2 x2 = 4 -> x2 = 1.25 ; row1: x1 = 2.5, x2 = 1.75
check("trsm R U N", trsm("R", "U", "N", "N", 1.0, matrix([[2.0, 1.0], [0.0, 2.0]]),
                         matrix([[3.0, 4.0], [5.0, 6.0]])).tolist()
      == [[1.5, 1.25], [2.5, 1.75]])
# trsm L L T: op(A) with A lower [[2,0],[1,2]], trans T -> upper [[2,1],[0,2]] (same as above)
check("trsm L L T", trsm("L", "L", "T", "N", 1.0, matrix([[2.0, 0.0], [1.0, 2.0]]),
                         matrix([[4.0, 2.0], [2.0, 6.0]])).tolist()
      == [[1.5, -0.5], [1.0, 3.0]])
# trsm unit diag: A_eff = [[1,1],[0,1]], B = [[3],[2]] -> x2 = 2, x1 + 2 = 3 -> x1 = 1
check("trsm unit diag", trsm("L", "U", "N", "U", 1.0, matrix([[999.0, 1.0], [0.0, 999.0]]),
                             matrix([[3.0], [2.0]])).tolist() == [[1.0], [2.0]])

# --- 4. float32 + no-promotion ---------------------------------------------------------
x32 = vector([0.5, 1.5], dtype="float32")
y32 = vector([2.0, 4.0], dtype="float32")
# dot f32: 0.5*2 + 1.5*4 = 7 (exact in float32)
r32 = dot(x32, y32)
check("float32 dot", close(r32, 7.0, 1e-6), str(r32))
g32 = gemm("N", "N", 1.0, matrix([[1.0, 2.0], [3.0, 4.0]], dtype="float32"),
           matrix([[5.0, 6.0], [7.0, 8.0]], dtype="float32"), 0.0,
           zeros((2, 2), dtype="float32"))
check("float32 gemm values + dtype carried",
      g32.tolist() == [[19.0, 22.0], [43.0, 50.0]] and g32.dtype == "float32", g32.dtype)
check("mixed dtype raises (no promotion)",
      raises(lambda: axpy(1.0, x32, y), ValueError))

# --- 5. persistence gate: land here, resolve byte-identical in a child process ----------
addr = A.address
parent_digest = hashlib.sha256(default_space().resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'openblas-field')!r})
from openblas_field import FieldOperand
from openblas_field.field_layer import default_space
op = FieldOperand.from_address({addr!r})
print(op.tolist())
print(op.dtype, op.shape)
print(hashlib.sha256(default_space().resolve({addr!r})).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same address unchanged",
      lines == ["[[1.0, 2.0], [3.0, 4.0]]", "float64 (2, 2)", parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
