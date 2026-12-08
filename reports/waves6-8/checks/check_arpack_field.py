"""Wave 8 runnable checks — arpack-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + arpack_field only.

Expectations are hand-computed or closed-form, never self-consistency:

* A3 = [[2,1,0],[1,2,1],[0,1,2]] (tridiagonal Toeplitz) has closed-form
  eigenvalues 2 + 2cos(k*pi/4), k=1,2,3 = 2+sqrt(2), 2, 2-sqrt(2), and
  the eigenvector for 2+sqrt(2) is (1, sqrt(2), 1)/2.
* Lanczos from e1 on A3, by hand: w = A e1 = (2,1,0), alpha1 = 2,
  residual (0,1,0), beta1 = 1, v2 = e2; then alpha2 = 2, beta2 = 1,
  v3 = e3; then alpha3 = 2, residual 0 (breakdown). So the basis is
  e1,e2,e3 and H = A3 exactly; build bits [1,1,0].
* The m=2 truncation has T = [[2,1],[1,2]] with Ritz values 3 and 1;
  for Ritz value 3 the Ritz vector is (1,1,0)/sqrt(2), the true
  residual is A y - 3y = (0,0,1)/sqrt(2) with norm 1/sqrt(2), and
  ARPACK's bound beta_2 * |s_last| = 1 * 1/sqrt(2) — the same number.
* Nonsymmetric hand case: A = [[1,2],[0,3]], b = (0,1): v1 = (0,1),
  w = (2,3), h11 = 3, residual (2,0), h21 = 2, v2 = (1,0); then
  w = A v2 = (1,0), h12 = 0, h22 = 1, residual 0. H = [[3,0],[2,1]].
* RCI driver on A3 from e1: IDO = -1 forces the start into the range
  of OP, so v1 = A e1/||A e1|| = (2,1,0)/sqrt(5); alpha1 =
  (2*5 + 1*4 + 0*1)/5 = 14/5 = 2.8; the orthogonalized residual is
  (-0.6, 1.2, 1)/sqrt(5) with norm sqrt(0.56). The documented IDO
  trace for ncv = 3 is [-1, 1, 1, 1, 99] (4 matvecs), and the Ritz
  values must still be the closed-form eigenvalues.
* RCI from the eigenvector (1, sqrt(2), 1): one Lanczos step, exact
  breakdown, trace [-1, 1, 99], Ritz value 2+sqrt(2).
* symmetric_eig on [[2,1],[1,2]]: eigenvalues 3 and 1 by hand.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="arpack-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "arpack-field"))

from arpack_field import FieldDsaupd, arnoldi, symmetric_eig
from arpack_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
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


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def vec_close(a, b, tol=1e-9):
    return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))


def mat_close(A, B, tol=1e-9):
    return len(A) == len(B) and all(vec_close(r, s, tol) for r, s in zip(A, B))


def mv(A, x):
    """The check's own matvec — independent of the field code's."""
    return [sum(A[i][j] * x[j] for j in range(len(x))) for i in range(len(A))]


SQ2 = math.sqrt(2.0)
A3 = [[2.0, 1.0, 0.0], [1.0, 2.0, 1.0], [0.0, 1.0, 2.0]]
EIGS_A3 = [2.0 + SQ2, 2.0, 2.0 - SQ2]

# --- the small symmetric eigenproblem, hand values ---------------------------
vals, vecs = symmetric_eig([[2.0, 1.0], [1.0, 2.0]])
check("symmetric_eig [[2,1],[1,2]]: values {3, 1} (hand)",
      vec_close(sorted(vals), [1.0, 3.0]))
v3 = vecs[vals.index(max(vals))]
check("symmetric_eig: eigenvector for 3 is (1,1)/sqrt(2) up to sign",
      close(abs(v3[0] * (1 / SQ2) + v3[1] * (1 / SQ2)), 1.0))

# --- Arnoldi, nonsymmetric hand case ------------------------------------------
ANS = [[1.0, 2.0], [0.0, 3.0]]
rns = arnoldi(ANS, (0.0, 1.0), 2)
check("nonsym Arnoldi: basis == [(0,1), (1,0)] (hand)",
      rns.basis() == [[0.0, 1.0], [1.0, 0.0]])
check("nonsym Arnoldi: H == [[3,0],[2,1]] (hand)",
      mat_close(rns.hessenberg(), [[3.0, 0.0], [2.0, 1.0]]))
Vns = rns.basis()
gram = [[sum(Vns[k][i] * Vns[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
check("nonsym Arnoldi: basis orthonormal (V^T V = I, own loops)",
      mat_close(gram, [[1.0, 0.0], [0.0, 1.0]]))
check("nonsym Arnoldi: bits [1,0], breakdown, 2 steps",
      rns.build_bits() == [1, 0] and rns.state()["breakdown"] is True
      and rns.state()["steps"] == 2)
Hns = rns.hessenberg()
av_minus_vh = [[mv(ANS, [Vns[0][i], Vns[1][i]])[r] if False else 0.0 for i in range(2)] for r in range(2)]
# A V - V H with the check's own arithmetic: columns of V are the basis vectors.
AV = [[sum(ANS[r][k] * Vns[c][k] for k in range(2)) for c in range(2)] for r in range(2)]
VH = [[sum(Vns[c][r] * Hns[c][cc] for c in range(2)) for cc in range(2)] for r in range(2)]
check("nonsym Arnoldi: A V - V H == 0 (exact factorization, own loops)",
      mat_close([[AV[r][c] - VH[r][c] for c in range(2)] for r in range(2)],
                [[0.0, 0.0], [0.0, 0.0]]))
check("nonsym Arnoldi: residual_norm == 0 at breakdown",
      rns.state()["residual_norm"] == 0.0)

# --- Lanczos on A3 from e1: the basis is e1, e2, e3 and H = A3 ------------------
r3 = arnoldi(A3, (1.0, 0.0, 0.0), 3)
check("Lanczos A3: basis == [e1, e2, e3] (hand)",
      r3.basis() == [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
check("Lanczos A3: H == A3 exactly (hand: alphas 2, betas 1)",
      mat_close(r3.hessenberg(), A3))
check("Lanczos A3: build bits [1, 1, 0]", r3.build_bits() == [1, 1, 0])
pairs3 = r3.ritz_pairs("LA")
check("Lanczos A3: Ritz values == closed form [2+sqrt2, 2, 2-sqrt2]",
      vec_close([p["value"] for p in pairs3], EIGS_A3))
top = pairs3[0]["vector"]
check("Lanczos A3: top Ritz vector == (1, sqrt2, 1)/2 up to sign",
      vec_close([abs(x) for x in top], [0.5, SQ2 / 2.0, 0.5]))
res_ok = True
for p in pairs3:
    Ay = mv(A3, p["vector"])
    res = math.sqrt(sum((Ay[i] - p["value"] * p["vector"][i]) ** 2 for i in range(3)))
    res_ok = res_ok and res < 1e-9 and p["residual_bound"] == 0.0
check("Lanczos A3: true residuals < 1e-9 (own loops), bounds == 0", res_ok)

# --- the m=2 truncation: Ritz 3 and 1, bound == true residual == 1/sqrt(2) -----
r2 = arnoldi(A3, (1.0, 0.0, 0.0), 2)
pairs2 = r2.ritz_pairs("LA")
check("Lanczos A3 m=2: Ritz values == [3, 1] (hand, T = [[2,1],[1,2]])",
      vec_close([p["value"] for p in pairs2], [3.0, 1.0]))
p3 = pairs2[0]
Ay = mv(A3, p3["vector"])
true_res = math.sqrt(sum((Ay[i] - 3.0 * p3["vector"][i]) ** 2 for i in range(3)))
check("Lanczos A3 m=2: bound == true residual == 1/sqrt(2) (hand)",
      close(p3["residual_bound"], 1.0 / SQ2) and close(true_res, 1.0 / SQ2))

# --- the reverse-communication driver -------------------------------------------
matvec_count = [0]


def caller_matvec(x):
    matvec_count[0] += 1
    return mv(A3, x)


drv = FieldDsaupd(3, nev=2, ncv=3, start=(1.0, 0.0, 0.0), which="LA")
while True:
    drv.step()
    if drv.ido == 99:
        break
    drv.supply(caller_matvec(drv.x))
check("RCI: IDO trace == [-1, 1, 1, 1, 99] (documented protocol), 4 matvecs",
      drv.trace() == [-1, 1, 1, 1, 99] and matvec_count[0] == 4,
      str(drv.trace()))
V, T, beta_m = drv.factorization()
check("RCI: T[0][0] == 2.8 and T[0][1] == sqrt(0.56) (hand)",
      close(T[0][0], 2.8) and close(T[0][1], math.sqrt(0.56)),
      f"T00={T[0][0]:.6f} T01={T[0][1]:.6f}")
gram = [[sum(V[k][i] * V[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
check("RCI: Lanczos basis orthonormal (own loops)",
      mat_close(gram, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]))
AV = [[sum(A3[r][k] * V[c][k] for k in range(3)) for c in range(3)] for r in range(3)]
VT = [[sum(V[c][r] * T[c][cc] for c in range(3)) for cc in range(3)] for r in range(3)]
maxdiff = max(abs(AV[r][c] - VT[r][c]) for r in range(3) for c in range(3))
check("RCI: A V == V T to < 1e-9 with beta_m < 1e-9 (breakdown)",
      maxdiff < 1e-9 and beta_m < 1e-9, f"maxdiff={maxdiff:.2e} beta={beta_m:.2e}")
rpairs = drv.ritz_pairs()
check("RCI: NEV=2 Ritz values == [2+sqrt2, 2] (closed form), bounds < 1e-9",
      vec_close([p["value"] for p in rpairs], EIGS_A3[:2])
      and all(p["residual_bound"] < 1e-9 for p in rpairs))

# RCI from an eigenvector: one step, exact breakdown.
drv2 = FieldDsaupd(3, nev=1, ncv=2, start=(1.0, SQ2, 1.0), which="LA")
while True:
    drv2.step()
    if drv2.ido == 99:
        break
    drv2.supply(mv(A3, drv2.x))
check("RCI eigenvector start: trace == [-1, 1, 99]", drv2.trace() == [-1, 1, 99])
ep = drv2.ritz_pairs()[0]
check("RCI eigenvector start: Ritz value 2+sqrt2, vector (1,sqrt2,1)/2 up to sign",
      close(ep["value"], 2.0 + SQ2)
      and vec_close([abs(x) for x in ep["vector"]], [0.5, SQ2 / 2.0, 0.5]))

# --- waveform / addressing / coherence -------------------------------------------
space = default_space()
phases = waveform_phases([1, 1, 0])
check("waveform round-trip: bits [1,1,0] decode back", waveform_bits(phases) == [1, 1, 0])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * math.pi for p in phases) and phases[0] != phases[1])
check("phase_at(0) raises: zero does not exist", raises(lambda: phase_at(0), ValueError))
r3b = arnoldi(A3, (1.0, 0.0, 0.0), 3)
check("dynamic: identical run lands at a new state address, same H",
      r3b.state_address() != r3.state_address()
      and mat_close(r3b.hessenberg(), A3))
check("live agreement: verify_address on state and a basis payload",
      space.verify_address(r3.state_address())
      and space.verify_address(r3.state()["basis"][0]))
check("dispatch inside the 356",
      0 <= space.dispatch_unit(r3.state_address())["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence threshold 0.5618; intact state measures 1.0 and is coherent",
      COHERENCE_THRESHOLD == 0.5618
      and space.coherence(r3.state_address()) == 1.0
      and space.is_coherent(r3.state_address()))

# --- error paths -------------------------------------------------------------------
check("zero starting vector raises (arnoldi)",
      raises(lambda: arnoldi(A3, (0.0, 0.0, 0.0), 2), ValueError))
check("ritz_pairs on a nonsymmetric H raises (Schur extraction omitted by name)",
      raises(lambda: rns.ritz_pairs(), ValueError))
check("driver refuses NEV >= NCV (dsaupd's documented bounds)",
      raises(lambda: FieldDsaupd(3, nev=3, ncv=3, start=(1.0, 0.0, 0.0)), ValueError))
check("driver: no Ritz pairs before IDO = 99",
      raises(lambda: FieldDsaupd(3, nev=1, ncv=2, start=(1.0, 0.0, 0.0)).ritz_pairs(),
             ValueError))
check("arnoldi refuses m = 0 (steps start at 1)",
      raises(lambda: arnoldi(A3, (1.0, 0.0, 0.0), 0), ValueError))

# --- cross-process persistence gate --------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["ARPACK_FIELD_PKG"])
from arpack_field import ArnoldiResult
from arpack_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
res = ArnoldiResult.adopt(space, os.environ["ARPACK_STATE"])
pairs = res.ritz_pairs("LA")
out = {
    "H": res.hessenberg(),
    "values": [p["value"] for p in pairs],
    "bits": res.build_bits(),
    "verified": space.verify_address(os.environ["ARPACK_STATE"]),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["ARPACK_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "arpack-field")
env["ARPACK_STATE"] = r3.state_address()
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted factorization reproduces H == A3",
      mat_close(got.get("H", []), A3), proc.stderr.strip()[:200])
check("cross-process: Ritz values == closed form, build bits [1,1,0]",
      vec_close(got.get("values", []), EIGS_A3) and got.get("bits") == [1, 1, 0])
check("cross-process: live agreement holds in the child",
      got.get("verified") is True)

total = 38
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
