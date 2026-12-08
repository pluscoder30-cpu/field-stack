"""Wave 8 runnable checks — eigen-field.

Runs the FIELD package only (never imports/executes the pristine clone):
pure stdlib + eigen_field only.

Hand-computed expectations (from Eigen's own documented examples and
textbook values, worked by hand here):
  QuickStart_example.cpp: m = [[3,-1],[2.5, 1.5]] (m(1,1)=2.5+(-1))
  Product: [[1,2],[3,4]] @ [[5,6],[7,8]] = [[19,22],[43,50]]
  TutorialLinAlgInverseDeterminant.cpp: A=[[1,2,1],[2,1,0],[-1,1,2]],
    det = 1*(2-0) - 2*(4-0) + 1*(2+1) = -3; inverse (cofactors, verified
    by exact Fraction multiplication when this script was authored) =
    [[-2/3,1,1/3],[4/3,-1,-2/3],[-1,1,1]]
  LU solve: A=[[2,1,1],[4,-6,0],[-2,7,2]], b=[5,-2,9] -> x=[1,1,2]
    (2+1+2=5; 4-6+0=-2; -2+7+4=9). Pivot-forcing: [[0,2],[1,0]] x=[4,3]
    -> x=[3,2].
  TutorialLinAlgExSolveLDLT.cpp: A=[[2,-1],[-1,3]], b (as Matrix2f)
    [[1,2],[3,1]] -> X = A^-1 B, A^-1 = (1/5)[[3,1],[1,2]], so
    X = (1/5)[[3*1+1*3, 3*2+1*1],[1*1+2*3, 1*2+2*1]]
      = [[1.2,1.4],[1.4,0.8]].
  LDLT of [[4,2],[2,3]]: D=[4, 3-0.5^2*4]=[4,2], L21=2/4=0.5.
  Symmetric eig: [[2,1],[1,2]] -> eigenvalues 3,1, eigenvector for 3 is
    (1,1)/sqrt(2). [[2,0,0],[0,3,1],[0,1,3]] -> eigenvalues 4,2,2.
  SVD-lite: [[1,1],[0,1]]: A^T A=[[1,1],[1,2]], eigenvalues
    (3+-sqrt5)/2 = phi^2, 1/phi^2, so singular values are phi and 1/phi.
    [[3,0,0],[0,2,0]] (2x3) -> singular values 3,2.
  QR expectations are cross-checked independently in this script
  (its own loops verify Q^T Q = I and Q R = A), plus the upper-
  triangular case worked by hand under this port's Householder sign
  convention (alpha = -sign(x0)||x||, so each reflector is -I on an
  already-triangular column): Q = -I, R = -A, and Q R = A still.

Corrections record: first run 33/35 — two expectations in THIS
script were wrong, the field code was right in both cases, verified
by hand re-multiplication: (1) the LDLT-example product A^-1 B was
first written transposed ([[1.2,1.0],[1.4,0.8]]); the correct hand
product is [[1.2,1.4],[1.4,0.8]] (worked in full above). (2) The
upper-triangular QR expectation first assumed Q=I, R=A; under the
stated Householder sign convention the hand result is Q=-I, R=-A.
No field-code change was made for either.
"""
import json, math, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="eigen-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "eigen-field"))
from eigen_field import FieldMatrix, determinant, householder_qr, inverse, ldlt, ldlt_solve, self_adjoint_eig, solve, svd_lite
from field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at, waveform_bits, waveform_phases

failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False
def close(a, b, tol=1e-9): return abs(a - b) <= tol
def mat_close(A, B, tol=1e-9):
    return len(A) == len(B) and all(len(x) == len(y) and all(close(u, v, tol) for u, v in zip(x, y)) for x, y in zip(A, B))

space = default_space()
# --- basic ops / documented QuickStart ---------------------------------------
m = FieldMatrix.land("quickstart", [[3, -1], [2.5, 1.5]])
check("QuickStart matrix round-trips [[3,-1],[2.5,1.5]]", m.data() == [[3.0, -1.0], [2.5, 1.5]])
check("address is 256-bit hex", len(m.address) == 64 and all(c in "0123456789abcdef" for c in m.address))
A = FieldMatrix.land("a", [[1, 2], [3, 4]]); B = FieldMatrix.land("b", [[5, 6], [7, 8]])
check("product [[1,2],[3,4]]@[[5,6],[7,8]] == [[19,22],[43,50]] (hand)", A.matmul(B).data() == [[19.0, 22.0], [43.0, 50.0]])
check("add/sub/scale hand values", A.add(B).data() == [[6.0, 8.0], [10.0, 12.0]] and B.sub(A).data() == [[4.0, 4.0], [4.0, 4.0]] and A.scale(2).data() == [[2.0, 4.0], [6.0, 8.0]])
check("transpose and trace (hand: tr=5)", A.transpose().data() == [[1.0, 3.0], [2.0, 4.0]] and A.trace() == 5.0)
check("Frobenius norm of [[3,4],[0,0]] == 5 (hand: 3-4-5)", close(FieldMatrix.land("n", [[3, 4], [0, 0]]).norm(), 5.0))
check("dimension mismatch raises", raises(lambda: A.matmul(FieldMatrix.land("bad", [[1, 2, 3]])), ValueError))
# --- LU solve / determinant / inverse -----------------------------------------
S = FieldMatrix.land("solve-a", [[2, 1, 1], [4, -6, 0], [-2, 7, 2]])
x = solve(S, [5, -2, 9])
check("LU solve -> [1,1,2] (hand)", all(close(v, h) for v, h in zip(x, [1, 1, 2])), str(x))
P = FieldMatrix.land("pivot-a", [[0, 2], [1, 0]])
xp = solve(P, [4, 3])
check("LU solve with forced pivot -> [3,2] (hand)", all(close(v, h) for v, h in zip(xp, [3, 2])))
check("determinant of pivot matrix == -2 (hand)", close(determinant(P), -2.0))
check("singular matrix solve raises", raises(lambda: solve(FieldMatrix.land("sing", [[1, 2], [2, 4]]), [1, 2]), ValueError))
D = FieldMatrix.land("det-a", [[1, 2, 1], [2, 1, 0], [-1, 1, 2]])
check("documented determinant == -3 (hand)", close(determinant(D), -3.0))
inv = inverse(D)
check("documented inverse == [[-2/3,1,1/3],[4/3,-1,-2/3],[-1,1,1]] (hand cofactors)",
      mat_close(inv.data(), [[-2/3, 1, 1/3], [4/3, -1, -2/3], [-1, 1, 1]]))
# --- LDLT ----------------------------------------------------------------------
LA = FieldMatrix.land("ldlt-a", [[2, -1], [-1, 3]])
LB = FieldMatrix.land("ldlt-b", [[1, 2], [3, 1]])
X = solve(LA, LB)
check("documented LDLT-example solve X == [[1.2,1.4],[1.4,0.8]] (hand)", mat_close(X.data(), [[1.2, 1.4], [1.4, 0.8]]))
L, Dd = ldlt(FieldMatrix.land("ldlt2", [[4, 2], [2, 3]]))
check("LDLT of [[4,2],[2,3]]: D==[4,2], L21==0.5 (hand)", close(Dd[0], 4) and close(Dd[1], 2) and close(L.data()[1][0], 0.5))
xs = ldlt_solve(LA, [1, 3])
check("LDLT solve [[2,-1],[-1,3]] x=[1,3] -> [1.2,1.4] (hand, col 1 above)", all(close(v, h) for v, h in zip(xs, [1.2, 1.4])))
check("LDLT of non-PD matrix raises", raises(lambda: ldlt(FieldMatrix.land("npd", [[1, 2], [2, 1]])), ValueError))
# --- QR ------------------------------------------------------------------------
U = FieldMatrix.land("tri", [[2, 1, 3], [0, 4, 5], [0, 0, 6]])
Q, R = householder_qr(U)
check("QR of upper-triangular: Q==-I, R==-A (hand, stated sign convention)",
      mat_close(Q.data(), [[-1, 0, 0], [0, -1, 0], [0, 0, -1]]) and mat_close(R.data(), [[-2, -1, -3], [0, -4, -5], [0, 0, -6]]))
QA = FieldMatrix.land("qr-a", [[12, -51, 4], [6, 167, -68], [-4, 24, -41]])
Q2, R2 = householder_qr(QA)
# Independent verification loops in this script (not the field code's):
qd, rd, ad = Q2.data(), R2.data(), QA.data()
qtq = [[sum(qd[k][i] * qd[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
qr_prod = [[sum(qd[i][k] * rd[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
check("QR (classic 3x3): Q^T Q == I (independent loops)", mat_close(qtq, [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 1e-8))
check("QR (classic 3x3): Q R == A (independent loops)", mat_close(qr_prod, ad, 1e-8))
check("QR: R is upper triangular", all(abs(rd[i][j]) < 1e-9 for i in range(3) for j in range(i)))
# --- symmetric eig -------------------------------------------------------------
E = FieldMatrix.land("eig-a", [[2, 1], [1, 2]])
vals, V = self_adjoint_eig(E)
check("eig [[2,1],[1,2]] eigenvalues == [3,1] (hand)", close(vals[0], 3) and close(vals[1], 1))
vd = V.data()
check("eigvec for 3 is +-(1,1)/sqrt(2) (hand)", close(abs(vd[0][0]), 1/math.sqrt(2)) and close(abs(vd[1][0]), 1/math.sqrt(2)) and close(vd[0][0] * vd[1][0], 0.5))
E3 = FieldMatrix.land("eig-b", [[2, 0, 0], [0, 3, 1], [0, 1, 3]])
vals3, _ = self_adjoint_eig(E3)
check("eig 3x3 eigenvalues == [4,2,2] (hand)", all(close(v, h) for v, h in zip(vals3, [4, 2, 2])), str(vals3))
check("non-symmetric eig raises", raises(lambda: self_adjoint_eig(FieldMatrix.land("ns", [[1, 2], [0, 1]])), ValueError))
# --- SVD-lite ------------------------------------------------------------------
PHI = (1 + math.sqrt(5)) / 2
sig, Uu, Vv = svd_lite(FieldMatrix.land("svd-a", [[1, 1], [0, 1]]))
check("SVD-lite [[1,1],[0,1]] singular values == [phi, 1/phi] (hand)", close(sig[0], PHI, 1e-9) and close(sig[1], 1/PHI, 1e-9), str(sig))
sig2, _, _ = svd_lite(FieldMatrix.land("svd-b", [[3, 0, 0], [0, 2, 0]]))
check("SVD-lite diag(3,2) (2x3) singular values == [3,2] (hand)", close(sig2[0], 3) and close(sig2[1], 2))
# Independent reconstruction for svd-a: A == U diag(sig) V^T via own loops
ud, vvd, ad2 = Uu.data(), Vv.data(), [[1.0, 1.0], [0.0, 1.0]]
rec = [[sum(ud[i][k] * sig[k] * vvd[j][k] for k in range(2)) for j in range(2)] for i in range(2)]
check("SVD-lite reconstruction U S V^T == A (independent loops)", mat_close(rec, ad2, 1e-8))
# --- waveform / field layer ------------------------------------------------------
addr_w, bits = m.sign_waveform()
phases = waveform_phases([0, 0, 1])
check("sign waveform bits for [[3,-1],[2.5,1.5]] == [1,0,1,1]", bits == [1, 0, 1, 1])
check("waveform round-trip [0,0,1] and no zero phase", waveform_bits(phases) == [0, 0, 1] and all(0 < p <= 2 * math.pi for p in phases) and phases[0] != phases[1])
check("phase_at(0) raises: zero does not exist", raises(lambda: phase_at(0), ValueError))
dup = FieldMatrix.land("quickstart", [[3, -1], [2.5, 1.5]])
check("dynamic: identical matrix lands at a new address, both resolve", dup.address != m.address and dup.data() == m.data())
check("live agreement verify_address on matrix + waveform", space.verify_address(m.address) and space.verify_address(addr_w))
check("dispatch inside the 356", 0 <= space.dispatch_unit(m.address)["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence: intact matrix == 1.0, coherent vs 0.5618", space.coherence(m.address) == 1.0 and space.is_coherent(m.address) and COHERENCE_THRESHOLD == 0.5618)
# --- cross-process persistence gate ----------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["EIGEN_FIELD_PKG"])
from eigen_field import FieldMatrix, solve
from field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
mat = FieldMatrix.adopt(os.environ["EIGEN_ADDR"])
out = {"data": mat.data(), "x": solve(mat, [5, -2, 9]), "verified": space.verify_address(os.environ["EIGEN_ADDR"])}
print(json.dumps(out))
'''
env = dict(os.environ); env["EIGEN_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "eigen-field"); env["EIGEN_ADDR"] = S.address
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try: got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception: got = {}
check("cross-process: adopted matrix reproduces its entries", got.get("data") == S.data(), proc.stderr.strip()[:200])
check("cross-process: child LU solve == [1,1,2]", bool(got.get("x")) and all(close(v, h) for v, h in zip(got["x"], [1, 1, 2])))
check("cross-process: live agreement holds in child", got.get("verified") is True)

total = 35
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
