"""Checks — armadillo_field (wave 8).

Pure stdlib + armadillo_field only (never the pristine clone, never
numpy). Every expectation is hand-computed or taken from Armadillo's
own documented example (examples/example1.cpp in the upstream tree):

* A = [[1,2],[3,4]]: A*A = [[7,10],[15,22]] (matrix product),
  A%A = [[1,4],[9,16]] (elementwise — the MATLAB-style distinction
  Armadillo exists to keep), trace 5, det -2,
  inv = [[-2,1],[1.5,-0.5]], solve(A,[5,11]) = [1,2],
  ||A||_F = sqrt(30), vectorise column-major = [1,3,2,4].
* det of [[2,0,1],[1,3,2],[0,1,1]] = 2*(3*1-2*1) + 1*(1*1-0*3) = 3.
* example1.cpp's 5x5 matrix A (== B after the raw_ascii round-trip):
  trace = 0.165300+0.036549+0.506228+0.874724+0.385736 = 1.968537;
  accu = 11.565414; first column sum = 1.597226;
  B(span(0,2), span(3,4)) is read straight off the literal;
  as_scalar(r*q) for the example's r and q = 1.1563355833
  (products summed by hand arithmetic, cross-checked once with the
  interpreter before being written here as a literal).
"""

import math
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.expanduser("~/workspace/field-stack-teardown/armadillo-field"))

from field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace  # noqa: E402
import armadillo_field as af  # noqa: E402

PASS = 0


def check(name, cond):
    global PASS
    assert cond, f"FAIL: {name}"
    PASS += 1
    print(f"ok {PASS:2d} - {name}")


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def mat_close(m, rows, tol=1e-9):
    got = m.tolist()
    return len(got) == len(rows) and all(
        len(got[i]) == len(rows[i]) and all(close(got[i][j], rows[i][j], tol) for j in range(len(rows[i])))
        for i in range(len(rows))
    )


tmp = tempfile.mkdtemp(prefix="arma-field-check-")
space = FieldAddressSpace(os.path.join(tmp, "store"))
os.environ["FIELD_STORE_DIR"] = os.path.join(tmp, "store")

# --- landing / addressing / waveform -------------------------------------
A = af.Mat([[1, 2], [3, 4]], space=space)
check("address is 256-bit hex", len(A.address) == 64 and all(c in "0123456789abcdef" for c in A.address))
check("live agreement verify_address", space.verify_address(A.address))
du = A.dispatch_unit()
check("dispatch inside the 356", du["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= du["unit"] < 356)
entry = space.entry(A.address)
check("carrier shape recorded, phase nonzero", len(entry["carrier_shape"]) >= 1 and entry["phase"] != 0.0)
check("coherence intact = 1.0, above 0.5618", space.coherence(A.address) == 1.0 and space.is_coherent(A.address) and COHERENCE_THRESHOLD == 0.5618)
A2 = af.Mat([[1, 2], [3, 4]], space=space)
check("identical matrix lands at a NEW dynamic address", A2.address != A.address and mat_close(A2, [[1, 2], [3, 4]]))

# --- the MATLAB-style core: * is matrix, % is elementwise -------------------
check("A * A is the matrix product [[7,10],[15,22]]", mat_close(A * A, [[7, 10], [15, 22]]))
check("A % A (schur) is elementwise [[1,4],[9,16]]", mat_close(A.schur(A), [[1, 4], [9, 16]]))
check("matrix * and % genuinely differ", (A * A).tolist() != A.schur(A).tolist())
check("A + A", mat_close(A + A, [[2, 4], [6, 8]]))
check("A - A is the zero matrix (values, not a zero state)", mat_close(A - A, [[0, 0], [0, 0]]))
check("scalar 2 * A", mat_close(2.0 * A, [[2, 4], [6, 8]]))
check("element access A(1,0) = 3 (0-based, arma operator())", A(1, 0) == 3.0)

# --- trans / vectorise / views ---------------------------------------------
check("trans(A) = [[1,3],[2,4]]", mat_close(af.trans(A), [[1, 3], [2, 4]]))
check("vectorise is COLUMN-major: [1,3,2,4]", af.vectorise(A).to_flat() == [1.0, 3.0, 2.0, 4.0])
check("row(0) = [1,2], col(1) = [2,4]", A.row(0).to_flat() == [1.0, 2.0] and A.col(1).to_flat() == [2.0, 4.0])
M = af.Mat([[1, 2, 3], [4, 5, 6], [7, 8, 9]], space=space)
sub = M.submat(0, 1, 1, 2)
check("submat(0,1,1,2) view reads [[2,3],[5,6]]", sub.tolist() == [[2.0, 3.0], [5.0, 6.0]])
old_addr = M.address
sub.assign(af.Mat([[20, 30], [50, 60]], space=space))
check("submat assignment writes through to the parent", M.tolist() == [[1.0, 20.0, 30.0], [4.0, 50.0, 60.0], [7.0, 8.0, 9.0]])
check("write-through is a NEW landing (no in-place mutation)", M.address != old_addr and space.verify_address(M.address))

# --- LAPACK-shaped entry points (dispatch to the converted layer) ----------
check("trace(A) = 5", af.trace(A) == 5.0)
check("det(A) = -2", close(af.det(A), -2.0))
check("inv(A) = [[-2,1],[1.5,-0.5]]", mat_close(af.inv(A), [[-2, 1], [1.5, -0.5]]))
check("solve(A, [5,11]) = [1,2]", mat_close(af.solve(A, af.Vec([5, 11], space=space)), [[1], [2]]))
D3 = af.Mat([[2, 0, 1], [1, 3, 2], [0, 1, 1]], space=space)
check("det 3x3 = 3 (hand expansion)", close(af.det(D3), 3.0))
check("D3 * inv(D3) = I", mat_close(D3 * af.inv(D3), [[1, 0, 0], [0, 1, 0], [0, 0, 1]]))
check("norm fro = sqrt(30)", close(af.norm(A), math.sqrt(30)))
check("accu(A) = 10", af.accu(A) == 10.0)
check("sum(A) column sums = [4,6]; sum(A,1) row sums = [3,7]",
      af.sum_(A).to_flat() == [4.0, 6.0] and af.sum_(A, 1).to_flat() == [3.0, 7.0])
check("max(A) per column = [3,4]", af.max_(A).to_flat() == [3.0, 4.0])
check("eye(2) and diagmat/diag round-trip",
      mat_close(af.eye(2, space=space), [[1, 0], [0, 1]]) and af.diagmat(af.Vec([7, 8], space=space)).diag().to_flat() == [7.0, 8.0])

# --- example1.cpp documented values ------------------------------------------
B = af.Mat([
    [0.165300, 0.454037, 0.995795, 0.124098, 0.047084],
    [0.688782, 0.036549, 0.552848, 0.937664, 0.866401],
    [0.348740, 0.479388, 0.506228, 0.145673, 0.491547],
    [0.148678, 0.682258, 0.571154, 0.874724, 0.444632],
    [0.245726, 0.595218, 0.409327, 0.367827, 0.385736],
], space=space)
check("example1 trace(B) = 1.968537", close(af.trace(B), 1.968537, 1e-6))
check("example1 accu(B) = 11.565414", close(af.accu(B), 11.565414, 1e-6))
check("example1 sum(B) first column = 1.597226", close(af.sum_(B).to_flat()[0], 1.597226, 1e-6))
check("example1 B(span(0,2), span(3,4)) off the literal",
      B.submat(0, 3, 2, 4).tolist() == [[0.124098, 0.047084], [0.937664, 0.866401], [0.145673, 0.491547]])
r = af.RowVec([0.59119, 0.77321, 0.60275, 0.35887, 0.51683], space=space)
q = af.Vec([0.14333, 0.59478, 0.14481, 0.58558, 0.60809], space=space)
check("example1 as_scalar(r*q) = dot = 1.1563355833", close(af.dot(r, q), 1.1563355833, 1e-9))
check("example1 r*q (1x5 * 5x1) agrees as a 1x1 Mat", close((r * q)(0, 0), 1.1563355833, 1e-9))
outer = q * r
check("example1 outer q*r: (0,0)=0.14333*0.59119, (4,4)=0.60809*0.51683",
      close(outer(0, 0), 0.14333 * 0.59119, 1e-12) and close(outer(4, 4), 0.60809 * 0.51683, 1e-12))

# --- error paths ---------------------------------------------------------------
for name, fn in [
    ("shape mismatch on +", lambda: A + af.Mat([[1, 2, 3]], space=space)),
    ("inner-dimension mismatch on *", lambda: A * af.Mat([[1, 2, 3]], space=space)),
    ("singular solve raises", lambda: af.solve(af.Mat([[1, 2], [2, 4]], space=space), af.Vec([1, 2], space=space))),
    ("trace of non-square raises", lambda: af.trace(af.Mat([[1, 2, 3], [4, 5, 6]], space=space))),
    ("submat out of bounds raises", lambda: A.submat(0, 0, 5, 5)),
]:
    try:
        fn()
        raised = False
    except (ValueError, IndexError):
        raised = True
    check(f"error path: {name}", raised)

# --- cross-process persistence gate ---------------------------------------------
child = r"""
import os, sys
sys.path.insert(0, os.path.expanduser("~/workspace/field-stack-teardown/armadillo-field"))
from field_layer import FieldAddressSpace
import armadillo_field as af
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
m = af.Mat.from_address(sys.argv[1], space=sp)
assert m.tolist() == [[1.0, 2.0], [3.0, 4.0]], m.tolist()
assert sp.verify_address(sys.argv[1])
assert sp.coherence(sys.argv[1]) == 1.0
print("child-ok", af.det(m))
"""
out = subprocess.run([sys.executable, "-c", child, A.address], capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate (child resolves, verifies, det=-2)",
      out.returncode == 0 and "child-ok -2.0" in out.stdout)

print(f"\n{PASS} checks passed")
