"""Wave 8 runnable checks — ceres-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + ceres_field only.

Expectations are hand-computed or independent, never self-consistency:

* Loss triples are the upstream formulas worked by hand
  (include/ceres/loss_function.h, internal/ceres/loss_function.cc):
    Huber a=1, s=4:  rho = 2*sqrt(4)-1 = 3, rho' = 1/2,
    rho'' = -rho'/(2s) = -0.5/8 = -0.0625 = -1/16.
    Huber a=2, s=9:  rho = 2*2*3-4 = 8, rho' = 2/3, rho'' = -(2/3)/18 = -1/27.
    Cauchy a=1, s=3: rho = log(4), rho' = 1/4, rho'' = -1/16.
    Cauchy a=2, s=4: rho = 4*log(2), rho' = 1/2, rho'' = -(1/4)(1/2)^2 = -1/16.
* The exponential fit uses the upstream example's own documented
  generating parameters (examples/curve_fitting.cc: m = 0.3, c = 0.1,
  y = exp(m*x + c)) on EXACT synthetic data (no noise), so the solver
  must recover m and c themselves, from the example's own start (0, 0).
* The plain-LSQ outlier expectation is closed-form by hand:
  points (x, 2x+3), x=0..9, with y(9) replaced by 100 (delta +79):
    Sx=45, Sxx=285, Sy=199, Sxy=1416
    slope = (10*1416 - 45*199)/(10*285 - 45^2) = 5205/825 = 6.309090...
    intercept = (199 - slope*45)/10 = -8.490909...
  The Huber/Cauchy fits must land far from that and near (2, 3).
* The Schur-complement solve is checked against an exact rational
  (fractions.Fraction) Gaussian elimination done independently here.
* The persistence gate is cross-process: a child process resolves the
  solution payload by address and reproduces the fitted parameters.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from fractions import Fraction

_TD = tempfile.mkdtemp(prefix="ceres-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ceres-field"))

from ceres_field import (
    FieldProblem,
    cost_of,
    decode_history,
    loss_evaluate,
    residual_and_jacobian,
    schur_solve,
    solve_dense,
    solve_lm,
)
from ceres_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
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


def close3(t, e, tol=1e-12):
    return all(abs(a - b) <= tol for a, b in zip(t, e))


# --- loss functions, hand-computed from the upstream formulas ------------------
check("trivial loss s=5 -> (5,1,0)", close3(loss_evaluate(None, 5.0), (5.0, 1.0, 0.0)))
check("huber a=1 inlier s=0.25 -> (0.25,1,0)",
      close3(loss_evaluate(("huber", 1.0), 0.25), (0.25, 1.0, 0.0)))
check("huber a=1 s=4 -> (3, 1/2, -1/16) (hand)",
      close3(loss_evaluate(("huber", 1.0), 4.0), (3.0, 0.5, -0.0625)))
check("huber a=2 s=9 -> (8, 2/3, -1/27) (hand)",
      close3(loss_evaluate(("huber", 2.0), 9.0), (8.0, 2.0 / 3.0, -1.0 / 27.0)))
check("cauchy a=1 s=3 -> (log4, 1/4, -1/16) (hand)",
      close3(loss_evaluate(("cauchy", 1.0), 3.0), (math.log(4.0), 0.25, -0.0625)))
check("cauchy a=2 s=4 -> (4log2, 1/2, -1/16) (hand)",
      close3(loss_evaluate(("cauchy", 2.0), 4.0), (4.0 * math.log(2.0), 0.5, -0.0625)))
check("loss scale a=0 raises (zero does not exist)",
      raises(lambda: loss_evaluate(("huber", 0.0), 1.0), ValueError))
check("cost_of trivial on residuals [3,4] == 0.5*(9+16) == 12.5",
      close(cost_of(None, [3.0, 4.0]), 12.5))
check("cost_of huber a=1 on residual [2] == 0.5*rho(4) == 1.5",
      close(cost_of(("huber", 1.0), [2.0]), 1.5))

# --- residuals + Jacobians, hand-computed ---------------------------------------
e07 = math.exp(0.7)
r, J = residual_and_jacobian("exp_mc", [0.3, 0.1], 2.0, e07)
check("exp_mc residual at the true params == 0", close(r, 0.0))
check("exp_mc jacobian at x=2 == [-2e^0.7, -e^0.7]",
      close(J[0], -2.0 * e07) and close(J[1], -e07))
r, J = residual_and_jacobian("line_ab", [2.0, 3.0], 4.0, 10.0)
check("line_ab residual (a=2,b=3,x=4,y=10) == -1, jac [-4,-1]",
      r == -1.0 and J == [-4.0, -1.0])
r, J = residual_and_jacobian("exp_ab", [2.0, 0.5], 2.0, 0.0)
check("exp_ab jacobian == [-e^1, -4e^1] (hand: -a*x*e^(bx) = -2*2*e)",
      close(J[0], -math.e) and close(J[1], -4.0 * math.e))
check("unknown model raises", raises(lambda: residual_and_jacobian("nope", [0, 0], 1, 1), ValueError))

# --- dense solve + Schur complement vs exact rational arithmetic -----------------
H = [[4.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 2.0]]
g = [1.0, 2.0, 3.0]
# independent exact solve with fractions
Hf = [[Fraction(v) for v in row] for row in H]
gf = [Fraction(v) for v in g]
for col in range(3):
    piv = next(r for r in range(col, 3) if Hf[r][col] != 0)
    Hf[col], Hf[piv] = Hf[piv], Hf[col]
    gf[col], gf[piv] = gf[piv], gf[col]
    for rr in range(col + 1, 3):
        f = Hf[rr][col] / Hf[col][col]
        for cc in range(3):
            Hf[rr][cc] -= f * Hf[col][cc]
        gf[rr] -= f * gf[col]
xf = [Fraction(0)] * 3
for i in (2, 1, 0):
    xf[i] = (gf[i] - sum(Hf[i][j] * xf[j] for j in range(i + 1, 3))) / Hf[i][i]
exact = [float(v) for v in xf]
xd = solve_dense(H, g)
check("solve_dense matches exact rational solve",
      all(close(a, b) for a, b in zip(xd, exact)), f"{xd} vs {exact}")
xs = schur_solve(H, g, elim=[0])
check("schur_solve (eliminate idx 0) matches exact rational solve",
      all(close(a, b) for a, b in zip(xs, exact)), f"{xs}")
xs2 = schur_solve(H, g, elim=[1, 2])
check("schur_solve (eliminate idx 1,2) matches exact rational solve",
      all(close(a, b) for a, b in zip(xs2, exact)), f"{xs2}")

# --- the upstream curve fit, exact data: recover m=0.3, c=0.1 ---------------------
prob = FieldProblem()
for i in range(11):
    x = i * 0.5
    prob.add_residual_block("exp_mc", x, math.exp(0.3 * x + 0.1))
prob_addr = prob.land_problem_record(["m", "c"])
res = solve_lm(prob, [0.0, 0.0])
check("exp_mc fit recovers m=0.3 to 1e-9 (upstream documented value)",
      close(res["params"][0], 0.3, 1e-9), f"m={res['params'][0]}")
check("exp_mc fit recovers c=0.1 to 1e-9 (upstream documented value)",
      close(res["params"][1], 0.1, 1e-9), f"c={res['params'][1]}")
check("exp_mc fit converged with ~zero cost", res["converged"] and res["cost"] < 1e-20,
      f"cost={res['cost']:.3e} iters={res['iterations']}")
check("every residual block landed as its own record (11 blocks)",
      len(prob.block_addresses) == 11 and len(set(prob.block_addresses)) == 11)
space = default_space()
check("problem record resolves and names all 11 block addresses",
      json.loads(space.resolve(prob_addr))["block_addresses"] == prob.block_addresses)
check("iteration records landed, steps start at 1",
      json.loads(space.resolve(res["record_addresses"][0]))["step"] == 1
      and len(res["record_addresses"]) == res["iterations"])
check("accept history waveform round-trips to the accept bits",
      decode_history(space, res["history_address"]) == res["accept_bits"])
check("solution payload is coherent vs the 0.5618 threshold",
      space.coherence(res["solution_address"]) == 1.0
      and space.is_coherent(res["solution_address"])
      and COHERENCE_THRESHOLD == 0.5618)
check("live agreement on the solution address", space.verify_address(res["solution_address"]))
d = space.dispatch_unit(res["solution_address"])
check("dispatch inside the 356 units", 0 <= d["unit"] < FIELD_UNITS_TOTAL == 356)

# --- exact line fit ----------------------------------------------------------------
prob2 = FieldProblem()
for x in range(6):
    prob2.add_residual_block("line_ab", float(x), 2.0 * x + 3.0)
res2 = solve_lm(prob2, [0.0, 0.0])
check("exact line fit recovers (2, 3) to 1e-9",
      close(res2["params"][0], 2.0, 1e-9) and close(res2["params"][1], 3.0, 1e-9),
      f"{res2['params']}")

# --- Schur path inside the solver ---------------------------------------------------
prob2b = FieldProblem()
for x in range(6):
    prob2b.add_residual_block("line_ab", float(x), 2.0 * x + 3.0)
res2b = solve_lm(prob2b, [0.0, 0.0], schur_elim=[1])
check("LM with Schur elimination of b still recovers (2, 3) to 1e-9",
      close(res2b["params"][0], 2.0, 1e-9) and close(res2b["params"][1], 3.0, 1e-9),
      f"{res2b['params']}")

# --- robust loss on the outlier case: hand closed form for plain LSQ ------------------
xs = list(range(10))
ys = [2.0 * x + 3.0 for x in xs]
ys[9] = 100.0
PLAIN_A, PLAIN_B = 5205.0 / 825.0, (199.0 - (5205.0 / 825.0) * 45.0) / 10.0

def fit(loss):
    p = FieldProblem()
    for x, y in zip(xs, ys):
        p.add_residual_block("line_ab", float(x), y)
    return solve_lm(p, [0.0, 0.0], loss=loss)

rp = fit(None)
check("plain LSQ on outlier data == hand closed form (6.309090..., -8.490909...)",
      close(rp["params"][0], PLAIN_A, 1e-6) and close(rp["params"][1], PLAIN_B, 1e-6),
      f"{rp['params']}")
rh = fit(("huber", 1.0))
check("huber fit differs from plain LSQ by > 3 in slope (hand result differs)",
      abs(rh["params"][0] - PLAIN_A) > 3.0, f"huber={rh['params']}")
check("huber fit is near the true (2, 3): |a-2|<0.15, |b-3|<0.3",
      abs(rh["params"][0] - 2.0) < 0.15 and abs(rh["params"][1] - 3.0) < 0.3,
      f"huber={rh['params']}")
rc = fit(("cauchy", 1.0))
check("cauchy fit is nearer still: |a-2|<0.01, |b-3|<0.01",
      abs(rc["params"][0] - 2.0) < 0.01 and abs(rc["params"][1] - 3.0) < 0.01,
      f"cauchy={rc['params']}")

# --- waveform / no-zero ----------------------------------------------------------------
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
check("phase_at(1) is in (0, 2pi]", 0.0 < phase_at(1) <= 2.0 * math.pi)

# --- cross-process persistence gate ------------------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from ceres_field.field_layer import FieldAddressSpace
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
sol = json.loads(sp.resolve(sys.argv[2]))
assert sp.verify_address(sys.argv[2]), "live agreement failed in child"
print(json.dumps(sol["params"]))
"""
env = dict(os.environ)
proc = subprocess.run(
    [sys.executable, "-c", child,
     os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ceres-field"),
     res["solution_address"]],
    capture_output=True, text=True, env=env)
child_params = json.loads(proc.stdout.strip()) if proc.returncode == 0 else None
check("cross-process gate: child resolves solution, params match, live agreement holds",
      child_params is not None and all(close(a, b, 1e-12) for a, b in zip(child_params, res["params"])),
      proc.stderr.strip()[:200] if proc.returncode else "")

print(f"\n{'ALL PASS' if not failures else 'FAILURES: ' + ', '.join(failures)}")
sys.exit(1 if failures else 0)
