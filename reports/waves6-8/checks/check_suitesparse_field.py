"""Checks for the SuiteSparse field build.

Expectations are hand-computed from the CSC model documented in
CHOLMOD/Include/cholmod.h (cholmod_sparse: p / i / x arrays) and
UMFPACK's documented triplet->col semantics (duplicates summed), and
worked by hand below — never read back from the build's own output:

* M = [[2,0,1],[0,3,0],[4,0,5]] in CSC: col_ptr [0,2,3,5],
  row_idx [0,2,1,0,2], values [2,4,3,1,5]; M @ [1,2,3] = [5,6,19].
* L = [[2,0,0],[1,3,0],[4,1,5]], b = [2,7,20] -> x = [1, 2, 14/5].
* U = [[2,1],[0,3]], b = [4,6] -> x = [1,2].
* A = [[2,1,0],[4,3,1],[0,1,2]], x_true = [1,2,3] -> b = [4,13,8].
  Hand LU with partial pivoting: swap rows 0/1, then 1/2, so
  perm = [1,2,0]; L = [[1,0,0],[0,1,0],[1/2,-1/2,1]] (nnz 5),
  U = [[4,3,1],[0,1,2],[0,0,1/2]] (nnz 6); L@U == A[perm] by hand.

Run: python3 check_suitesparse_field.py
"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "suitesparse-field"))
import field_layer as fl  # noqa: E402
import suitesparse_field as sf  # noqa: E402

RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


def close(a, b, tol=1e-9):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


store = tempfile.mkdtemp(prefix="ss-field-check-")
space = fl.FieldAddressSpace(store)

# --- the CSC record itself -------------------------------------------------
M = sf.land_matrix("M", 3, 3, [0, 2, 3, 5], [0, 2, 1, 0, 2],
                   [2, 4, 3, 1, 5], space=space)
m = sf.get_matrix(M, space)
check("CSC record round-trips exactly (p/i/x as landed)",
      m["col_ptr"] == [0, 2, 3, 5] and m["row_idx"] == [0, 2, 1, 0, 2]
      and m["values"] == [2, 4, 3, 1, 5] and m["nrow"] == 3 and m["ncol"] == 3)
check("nnz counts only carried entries (5 of 9)", sf.nnz(M, space) == 5)
check("density = 5/9", abs(sf.density(M, space) - 5 / 9) < 1e-12)
check("dense expansion matches the hand matrix",
      sf.to_dense(M, space) == [[2, 0, 1], [0, 3, 0], [4, 0, 5]])

try:
    sf.land_matrix("bad", 2, 2, [0, 1, 2], [0, 1], [1, 0], space=space)
    check("explicit zero value refused at landing", False)
except ValueError:
    check("explicit zero value refused at landing", True)
try:
    sf.land_matrix("bad2", 2, 2, [0, 1], [0], [1], space=space)
    check("malformed col_ptr refused", False)
except ValueError:
    check("malformed col_ptr refused", True)

# --- triplet -> CSC (UMFPACK documented semantics) -------------------------
T = sf.csc_from_triplets("T", 2, 2, [0, 0, 1, 0], [0, 0, 0, 1],
                         [1, 2, 4, 5], space=space)
t = sf.get_matrix(T, space)
check("triplet duplicates summed: A = [[3,5],[4,0]] in CSC",
      t["col_ptr"] == [0, 2, 3] and t["row_idx"] == [0, 1, 0]
      and t["values"] == [3, 4, 5])
C = sf.csc_from_triplets("C", 2, 2, [0, 0, 1], [0, 0, 1], [1, -1, 2], space=space)
check("cancelling triplets drop out (no zero carried)", sf.nnz(C, space) == 1)

# --- matvec ------------------------------------------------------------------
x = sf.land_vector("x", [1, 2, 3], space=space)
y = sf.sparse_matvec(M, x, space=space)
check("matvec M@[1,2,3] = [5,6,19] (hand)", sf.get_vector(y, space) == [5, 6, 19])
x0 = sf.land_vector("x0", [0, 0, 0], space=space)
y0 = sf.sparse_matvec(M, x0, space=space)
check("matvec by the zero vector gives the zero vector (computed, not stored in A)",
      sf.get_vector(y0, space) == [0, 0, 0])

# --- triangular solves ---------------------------------------------------------
L = sf.land_matrix("L", 3, 3, [0, 3, 5, 6], [0, 1, 2, 1, 2, 2],
                   [2, 1, 4, 3, 1, 5], space=space)
bL = sf.land_vector("bL", [2, 7, 20], space=space)
xL = sf.triangular_solve(L, bL, lower=True, space=space)
check("lower trisolve = [1, 2, 14/5] (hand)", close(sf.get_vector(xL, space), [1, 2, 14 / 5]))
U = sf.land_matrix("U", 2, 2, [0, 1, 3], [0, 0, 1], [2, 1, 3], space=space)
bU = sf.land_vector("bU", [4, 6], space=space)
xU = sf.triangular_solve(U, bU, lower=False, space=space)
check("upper trisolve = [1, 2] (hand)", close(sf.get_vector(xU, space), [1, 2]))

# --- LU (UMFPACK shape) ---------------------------------------------------------
A = sf.land_matrix("A", 3, 3, [0, 2, 5, 7], [0, 1, 0, 1, 2, 1, 2],
                   [2, 4, 1, 3, 1, 1, 2], space=space)
F = sf.lu_factor(A, space=space)
f = json.loads(space.resolve(F))
check("LU perm = [1,2,0] (hand pivoting)", f["perm"] == [1, 2, 0])
Ld = sf.to_dense(f["L"], space)
Ud = sf.to_dense(f["U"], space)
check("L = [[1,0,0],[0,1,0],[1/2,-1/2,1]] (hand)",
      all(close(r, e) for r, e in zip(Ld, [[1, 0, 0], [0, 1, 0], [0.5, -0.5, 1]])))
check("U = [[4,3,1],[0,1,2],[0,0,1/2]] (hand)",
      all(close(r, e) for r, e in zip(Ud, [[4, 3, 1], [0, 1, 2], [0, 0, 0.5]])))
check("factor nnz: L carries 5, U carries 6 (fill only where created)",
      sf.nnz(f["L"], space) == 5 and sf.nnz(f["U"], space) == 6)
# independent in-check multiplication L@U vs permuted A
LU = [[sum(Ld[i][k] * Ud[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
PA = [[[2, 1, 0], [4, 3, 1], [0, 1, 2]][f["perm"][i]] for i in range(3)]
check("L@U == P@A (multiplied independently in the check)",
      all(close(r, e) for r, e in zip(LU, PA)))
bA = sf.land_vector("bA", [4, 13, 8], space=space)
xA = sf.lu_solve(F, bA, space=space)
check("LU solve recovers x = [1,2,3] (hand: A@[1,2,3] = [4,13,8])",
      close(sf.get_vector(xA, space), [1, 2, 3]))
S = sf.csc_from_triplets("S", 2, 2, [0, 0, 1, 1], [0, 1, 0, 1],
                         [1, 1, 1, 1], space=space)
try:
    sf.lu_factor(S, space=space)
    check("singular matrix refused at LU (zero pivot)", False)
except ValueError:
    check("singular matrix refused at LU (zero pivot)", True)

# --- field layer behaviour -------------------------------------------------------
check("address is 256-bit hex", len(M) == 64 and all(c in "0123456789abcdef" for c in M))
check("live agreement verify_address", space.verify_address(M) and space.verify_address(F))
d = space.dispatch_unit(M)
check("dispatch inside the 356 units", 0 <= d["unit"] < 356 and d["of_total"] == 356)
check("coherence of intact matrix = 1.0, above the 0.5618 threshold",
      space.coherence(M) == 1.0 and space.is_coherent(M))
check("carrier shape recorded (one phase per block, no zero phase)",
      len(space.carrier_shape(M)) >= 1 and all(p != 0 for p in space.carrier_shape(M)))
try:
    fl.phase_at(0)
    check("phase_at(0) raises (steps start at 1)", False)
except ValueError:
    check("phase_at(0) raises (steps start at 1)", True)
M2 = sf.land_matrix("M", 3, 3, [0, 2, 3, 5], [0, 2, 1, 0, 2],
                    [2, 4, 3, 1, 5], space=space)
check("identical matrix lands at a NEW dynamic address, both resolve",
      M2 != M and sf.get_matrix(M2, space)["values"] == [2, 4, 3, 1, 5])

# --- cross-process persistence gate ----------------------------------------------
child = subprocess.run(
    [sys.executable, "-c", f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "suitesparse-field")!r})
import field_layer as fl, suitesparse_field as sf
sp = fl.FieldAddressSpace({store!r})
y = sf.sparse_matvec({M!r}, sf.land_vector("xc", [1, 2, 3], space=sp), space=sp)
print(sf.get_vector(y, sp), sp.verify_address({M!r}))
"""], capture_output=True, text=True)
check("persistence gate: child process resolves M and reproduces matvec [5,6,19]",
      "[5.0, 6.0, 19.0]" in child.stdout and "True" in child.stdout)

failed = [n for n, ok in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} PASS")
if failed:
    print("FAILED:", failed)
    sys.exit(1)
