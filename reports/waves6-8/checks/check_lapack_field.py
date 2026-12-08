"""Wave 8 runnable checks — lapack-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + lapack_field only.

This package closes the OpenBLAS field conversion's named omission
("LAPACK — all of it"); the BLAS shapes underneath are the
already-converted OpenBLAS-field surface, ridden not re-converted.

Every expectation below is hand-computed here, or verified by an
independent computation in this script (its own matmul/transpose —
never the field code's helpers):

LU, A = [[2,1,1],[4,3,3],[8,7,9]], partial pivoting by hand:
  step 1: column (2,4,8) -> pivot row 3; swap 1<->3:
          [[8,7,9],[4,3,3],[2,1,1]]; multipliers 4/8=1/2, 2/8=1/4 ->
          row2: [1/2, 3-7/2=-1/2, 3-9/2=-3/2]
          row3: [1/4, 1-7/4=-3/4, 1-9/4=-5/4]
  step 2: subcolumn (-1/2, -3/4) -> pivot row 3; swap 2<->3;
          multiplier (-1/2)/(-3/4) = 2/3;
          U33 = -3/2 - (2/3)(-5/4) = -3/2 + 5/6 = -2/3.
  Packed LU = [[8,7,9],[1/4,-3/4,-5/4],[1/2,2/3,-2/3]], IPIV = [3,3,3].
  Solve: A·(1,2,3) = (2+2+3, 4+6+9, 8+14+27) = (7,19,49), so
  DGETRS on b=(7,19,49) must return (1,2,3); second RHS b = A's
  second column (1,3,7) must return (0,1,0).
  Singular: [[1,2],[2,4]] -> INFO = 2 (second pivot exactly zero).

QR, A = [[1,1],[1,-1],[0,1]] (3x2), by hand:
  a1 = (1,1,0), ||a1|| = sqrt(2)  -> |R11| = sqrt(2)
  a2 = (1,-1,1); a2 . a1/||a1|| = (1-1+0)/sqrt(2) = 0 -> R12 = 0,
  and |R22| = ||a2|| = sqrt(3) (nothing to project out).
  Plus Q^T Q = I and Q·R = A, multiplied out independently here.

DSYEV, by hand:
  [[2,1],[1,2]]: trace 4, det 3 -> eigenvalues 1 and 3; eigenvectors
  (1,-1)/sqrt(2) for 1, (1,1)/sqrt(2) for 3 (checked up to sign).
  [[3,1,0],[1,3,0],[0,0,5]] -> eigenvalues 2, 4, 5.

DGESVD, by hand:
  [[1,1],[0,1]]: A^T A = [[1,1],[1,2]], eigenvalues (3+-sqrt(5))/2,
  so s = (phi, 1/phi) = (1.618033988749895, 0.6180339887498949).
  [[1,0],[0,1],[1,1]] (3x2): A^T A = [[2,1],[1,2]] -> s = (sqrt(3), 1).
  [[1,0,1],[0,1,1]] (2x3, the transposed road): A A^T = [[2,1],[1,2]]
  -> s = (sqrt(3), 1).
  Plus U Sigma V^T = A reconstruction and orthonormality, computed
  independently here.

Corrections record (honest, per the brief — expectations never moved):
  Run 1 failed in DGETRS: the field code could not unpack a 1-D
  vector B (shape (n,)) as (mb, nrhs). Bug was in lapack_field/core.py,
  not in any expectation: DGETRS now accepts a vector B as a single
  right-hand side and lands the solution in the same vector form.
  Run 2 failed at Q·R: the field code landed a thin m×n Q beside an
  m×n R, a pair that does not multiply. Bug again in core.py: DGEQRF
  now lands the full m×m Q (the actual DORGQR product), and the
  check's Q^T Q expectation became I3 to match that stated shape.
  Run 3: all checks pass.
"""

import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="lapack-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

_PKG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lapack-field")
sys.path.insert(0, _PKG_DIR)

from lapack_field import dgeqrf, dgesvd, dgetrf, dgetrs, dsyev, matrix, vector
from lapack_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)
from lapack_field.operand import resolve_matrix, resolve_vector

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"PASS  {name}")
    else:
        print(f"FAIL  {name}  {detail}")
        failures.append(name)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def mat_close(A, B, tol=1e-9):
    return (
        len(A) == len(B)
        and all(len(ra) == len(rb) for ra, rb in zip(A, B))
        and all(close(x, y, tol) for ra, rb in zip(A, B) for x, y in zip(ra, rb))
    )


# independent linear algebra for cross-checks (not the field code's)
def matmul(A, B):
    return [
        [sum(A[i][t] * B[t][j] for t in range(len(B))) for j in range(len(B[0]))]
        for i in range(len(A))
    ]


def transpose(A):
    return [[A[i][j] for i in range(len(A))] for j in range(len(A[0]))]


def rows_of(op):
    rows, _ = resolve_matrix(op.address)
    return rows


# ---------------------------------------------------------------------------
# Field layer v2 behaviour
# ---------------------------------------------------------------------------
md5 = hashlib.md5(
    open(os.path.join(_PKG_DIR, "lapack_field", "field_layer.py"), "rb").read()
).hexdigest()
check("field layer md5 is the canonical v2", md5 == "29458ebe5af20dee81f8d09396ff1ad3", md5)

try:
    phase_at(0)
    check("phase_at(0) raises (no zero state)", False)
except ValueError:
    check("phase_at(0) raises (no zero state)", True)

bits = [1, 0, 1, 1, 0, 0, 1]
ph = waveform_phases(bits)
check("waveform round-trip", waveform_bits(ph) == bits)
check("waveform has no zero phase", all(p != 0.0 for p in ph))
check(
    "identical bits still advance (waveform moves)",
    waveform_phases([1, 1])[0] != waveform_phases([1, 1])[1],
)

# ---------------------------------------------------------------------------
# LU — DGETRF / DGETRS against the hand factorization above
# ---------------------------------------------------------------------------
A = [[2.0, 1.0, 1.0], [4.0, 3.0, 3.0], [8.0, 7.0, 9.0]]
a_op = matrix(A)
lu, ipiv, info = dgetrf(a_op.address)
check("dgetrf info == 0", info == 0, str(info))
check("dgetrf ipiv == [3,3,3] (hand)", resolve_vector(ipiv.address)[0] == [3, 3, 3],
      str(resolve_vector(ipiv.address)[0]))
LU_EXPECTED = [
    [8.0, 7.0, 9.0],
    [0.25, -0.75, -1.25],
    [0.5, 2.0 / 3.0, -2.0 / 3.0],
]
lu_rows = rows_of(lu)
check("dgetrf packed LU == hand LU", mat_close(lu_rows, LU_EXPECTED), str(lu_rows))

# independent reconstruction: P·A == L·U with L, U, P built here
L = [[1.0 if i == j else (lu_rows[i][j] if i > j else 0.0) for j in range(3)] for i in range(3)]
U = [[lu_rows[i][j] if j >= i else 0.0 for j in range(3)] for i in range(3)]
PA = [list(r) for r in A]
for j, p in enumerate([3, 3, 3]):
    if p - 1 != j:
        PA[j], PA[p - 1] = PA[p - 1], PA[j]
check("P·A == L·U (independent matmul)", mat_close(matmul(L, U), PA))

x = dgetrs(lu.address, ipiv.address, vector([7.0, 19.0, 49.0]).address)
x_vals, _ = resolve_vector(x.address)
check("dgetrs b=(7,19,49) -> (1,2,3)", mat_close([x_vals], [[1.0, 2.0, 3.0]]), str(x_vals))

B2 = matrix([[7.0, 1.0], [19.0, 3.0], [49.0, 7.0]])  # two RHS at once
x2 = dgetrs(lu.address, ipiv.address, B2.address)
check(
    "dgetrs two RHS -> (1,2,3) and (0,1,0)",
    mat_close(rows_of(x2), [[1.0, 0.0], [2.0, 1.0], [3.0, 0.0]]),
    str(rows_of(x2)),
)

_, _, info_s = dgetrf(matrix([[1.0, 2.0], [2.0, 4.0]]).address)
check("dgetrf singular [[1,2],[2,4]] -> info == 2", info_s == 2, str(info_s))

# ---------------------------------------------------------------------------
# QR — DGEQRF against the hand values above
# ---------------------------------------------------------------------------
Aq = [[1.0, 1.0], [1.0, -1.0], [0.0, 1.0]]
qr = dgeqrf(matrix(Aq).address)
Q, R = rows_of(qr["q"]), rows_of(qr["r"])
check("QR: |R11| == sqrt(2) (hand)", close(abs(R[0][0]), math.sqrt(2.0)), str(R[0][0]))
check("QR: R12 == 0 (hand)", close(R[0][1], 0.0), str(R[0][1]))
check("QR: |R22| == sqrt(3) (hand)", close(abs(R[1][1]), math.sqrt(3.0)), str(R[1][1]))
check("QR: R is upper trapezoidal", close(R[1][0], 0.0) and close(R[2][0], 0.0) and close(R[2][1], 0.0))
check("QR: Q^T Q == I3 (independent, full m×m Q)",
      mat_close(matmul(transpose(Q), Q), [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]))
check("QR: Q·R == A (independent)", mat_close(matmul(Q, R), Aq))
tau_vals, _ = resolve_vector(qr["tau"].address)
check("QR: tau has min(m,n)=2 entries", len(tau_vals) == 2, str(tau_vals))
packed = rows_of(qr["packed"])
check(
    "QR: packed form carries R on/above the diagonal",
    mat_close([[packed[i][j] if j >= i else 0.0 for j in range(2)] for i in range(3)], R),
)

# ---------------------------------------------------------------------------
# DSYEV against hand spectra
# ---------------------------------------------------------------------------
w, Z = dsyev(matrix([[2.0, 1.0], [1.0, 2.0]]).address)
w_vals, _ = resolve_vector(w.address)
check("dsyev [[2,1],[1,2]] eigenvalues == [1, 3]", mat_close([w_vals], [[1.0, 3.0]]), str(w_vals))
Z_rows = rows_of(Z)
check(
    "dsyev eigenvector for 1 is +-(1,-1)/sqrt(2) (hand, up to sign)",
    close(abs(Z_rows[0][0]), 1 / math.sqrt(2)) and close(abs(Z_rows[1][0]), 1 / math.sqrt(2))
    and Z_rows[0][0] * Z_rows[1][0] < 0,
    str(Z_rows),
)
check(
    "dsyev eigenvector for 3 is +-(1,1)/sqrt(2) (hand, up to sign)",
    close(abs(Z_rows[0][1]), 1 / math.sqrt(2)) and Z_rows[0][1] * Z_rows[1][1] > 0,
    str(Z_rows),
)
check("dsyev Z^T Z == I (independent)", mat_close(matmul(transpose(Z_rows), Z_rows), [[1.0, 0.0], [0.0, 1.0]]))

w3, _ = dsyev(matrix([[3.0, 1.0, 0.0], [1.0, 3.0, 0.0], [0.0, 0.0, 5.0]]).address)
w3_vals, _ = resolve_vector(w3.address)
check("dsyev 3x3 eigenvalues == [2, 4, 5]", mat_close([w3_vals], [[2.0, 4.0, 5.0]]), str(w3_vals))

# ---------------------------------------------------------------------------
# DGESVD against hand singular values (phi case first)
# ---------------------------------------------------------------------------
PHI = (1.0 + math.sqrt(5.0)) / 2.0
Asvd = [[1.0, 1.0], [0.0, 1.0]]
u_op, s_op, vt_op = dgesvd(matrix(Asvd).address)
s_vals, _ = resolve_vector(s_op.address)
check(
    "dgesvd [[1,1],[0,1]] s == (phi, 1/phi) (hand)",
    mat_close([s_vals], [[PHI, 1.0 / PHI]]),
    str(s_vals),
)
U_rows, Vt_rows = rows_of(u_op), rows_of(vt_op)
Sigma = [[s_vals[0], 0.0], [0.0, s_vals[1]]]
check("dgesvd U·Sigma·V^T == A (independent)", mat_close(matmul(matmul(U_rows, Sigma), Vt_rows), Asvd))
check("dgesvd U^T U == I (independent)", mat_close(matmul(transpose(U_rows), U_rows), [[1.0, 0.0], [0.0, 1.0]]))
check("dgesvd V^T V == I (independent)", mat_close(matmul(Vt_rows, transpose(Vt_rows)), [[1.0, 0.0], [0.0, 1.0]]))

_, s32, _ = dgesvd(matrix([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]]).address)
s32_vals, _ = resolve_vector(s32.address)
check(
    "dgesvd 3x2 s == (sqrt(3), 1) (hand)",
    mat_close([s32_vals], [[math.sqrt(3.0), 1.0]]),
    str(s32_vals),
)

u23, s23, vt23 = dgesvd(matrix([[1.0, 0.0, 1.0], [0.0, 1.0, 1.0]]).address)
s23_vals, _ = resolve_vector(s23.address)
check(
    "dgesvd 2x3 (transposed road) s == (sqrt(3), 1) (hand)",
    mat_close([s23_vals], [[math.sqrt(3.0), 1.0]]),
    str(s23_vals),
)
Sigma23 = [[s23_vals[0], 0.0], [0.0, s23_vals[1]]]
check(
    "dgesvd 2x3 U·Sigma·V^T == A (independent)",
    mat_close(matmul(matmul(rows_of(u23), Sigma23), rows_of(vt23)), [[1.0, 0.0, 1.0], [0.0, 1.0, 1.0]]),
)

# ---------------------------------------------------------------------------
# Field behaviour of the landed factors
# ---------------------------------------------------------------------------
sp = default_space()
for name, op in [("A", a_op), ("LU", lu), ("IPIV", ipiv), ("Q", qr["q"]), ("Z", Z)]:
    check(f"{name}: verify_address (live agreement)", sp.verify_address(op.address))
    check(f"{name}: coherence 1.0 >= 0.5618 threshold",
          sp.coherence(op.address) == 1.0 and sp.is_coherent(op.address))
    du = sp.dispatch_unit(op.address)
    check(f"{name}: dispatch inside the 356 units",
          0 <= du["unit"] < FIELD_UNITS_TOTAL == 356 and du["kind"] in ("field_gpu", "field_core", "field_aux"))
check("coherence threshold is his 0.5618", COHERENCE_THRESHOLD == 0.5618)

# ---------------------------------------------------------------------------
# Cross-process persistence gate: land + factor in one process,
# resolve the factors in this one and check a hand value.
# ---------------------------------------------------------------------------
store2 = os.path.join(_TD, "store2")
child = r"""
import json, os, sys
sys.path.insert(0, os.environ["LAPACK_FIELD_DIR"])
from lapack_field import dgetrf, matrix
lu, ipiv, info = dgetrf(matrix([[2.0,1.0,1.0],[4.0,3.0,3.0],[8.0,7.0,9.0]]).address)
print(json.dumps({"lu": lu.address, "ipiv": ipiv.address, "info": info}))
"""
env = dict(os.environ)
env["FIELD_STORE_DIR"] = store2
env["LAPACK_FIELD_DIR"] = _PKG_DIR
out = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, env=env)
check("persistence child ran", out.returncode == 0, out.stderr[-400:])
if out.returncode == 0:
    got = json.loads(out.stdout.strip().splitlines()[-1])
    sp2 = FieldAddressSpace(store2)
    lu2_rows, _ = resolve_matrix(got["lu"], sp2)
    piv2, _ = resolve_vector(got["ipiv"], sp2)
    check("persistence: LU resolved cross-process, LU[0][0] == 8 (hand)",
          close(lu2_rows[0][0], 8.0), str(lu2_rows))
    check("persistence: IPIV resolved cross-process == [3,3,3]", piv2 == [3, 3, 3], str(piv2))
    check("persistence: verify_address cross-process", sp2.verify_address(got["lu"]))

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("ALL CHECKS PASSED")
