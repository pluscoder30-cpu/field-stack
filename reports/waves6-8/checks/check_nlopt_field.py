"""Wave 8 runnable checks — nlopt-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + nlopt_field only.

Expectations are hand-computed or taken from NLopt's own documented
values — never self-consistency only:

* Dispatch table: the 44-entry `nlopt_algorithm` enum in
  src/api/nlopt.h (NLOPT_GN_DIRECT = 0 ... NLOPT_GN_AGS = 43, so
  NLOPT_NUM_ALGORITHMS = 44). Hand-counted from the enum: LD_MMA is
  entry 24 (0-based), LN_NELDERMEAD entry 28; by the naming
  convention in the header comment (G/L = global/local, D/N =
  derivative/no-derivative): 15 gradient-based, 21 derivative-free,
  8 meta (AUGLAG/MLSL variants needing a sub-algorithm).
* Quadratic bowl f(x,y) = (x-1)^2 + 2(y+2)^2: minimum 0 at (1,-2) by
  inspection (sum of squares). From (0,0) with step (1,1), the stock
  initial simplex is hand-computed from nldrmd.c: f(0,0) = 1+8 = 9;
  the i=0 point is (1,0) with f = 0+8 = 8; stock's CHECK_EVAL then
  updates the incumbent x to that better point (1,0) *during* simplex
  construction, so the i=1 point is built from (1,0), not (0,0):
  (1,1) with f = 0 + 2*9 = 18. The first three landed iterate
  records must carry exactly these (see corrections record).
* Bounded 1-D: f(x) = (x-3)^2 on [0,2] is decreasing throughout, so
  the minimum is at the bound x=2 with f=1 (hand).
* MMA dual unit check (hand algebra, in the check): n=1, m=0,
  x=0, sigma=1, dfdx=2, rho=2 gives u=2, v=3, and
  dx = (2/3)/(-1 - sqrt(1 - 4/9)) = -2/(3+sqrt(5)) = -0.3819660113,
  gval = (2*dx + 3*dx^2)/(1 - dx^2) = dx exactly (shown in check).
* The tutorial problem (doc/docs/NLopt_Tutorial.md and
  test/t_tutorial.cxx): minimize sqrt(x2) s.t. (2x1)^3 <= x2 and
  (1-x1)^3 <= x2. Documented optimum at the intersection
  (1/3, 8/27) with value sqrt(8/27) = 0.5443310539518174...; the
  documented Python run (LD_MMA, xtol_rel=1e-4, start (1.234,5.678))
  prints optimum (0.333333331366, 0.296296292697), minimum
  0.544331050646, result 4 (XTOL_REACHED). The doc also records MMA
  reaching stopval sqrt(8/27)+1e-3 in 10 evaluations; the field
  port's dual solver is a named substitution (projected gradient
  ascent for stock's pluggable dual optimizer), so the check asserts
  the documented *value* is reached under that stopval, and reports
  the field eval count rather than asserting stock's count.

Corrections record: one, in the CHECK script (not the port). The
first run failed check 16: the check expected the third simplex
point to be (0,1) with f=19, from a hand derivation that missed
CHECK_EVAL updating the incumbent x mid-construction in nldrmd.c.
Re-deriving from the C source gives (1,1) with f=18 — which is what
the port produced. The expectation was corrected to the properly
hand-derived value; no port code changed and no other expectation
moved.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="nlopt-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "nlopt-field"))

from nlopt_field import algorithm_table, mma, nelder_mead
from nlopt_field.core import _Dual
from nlopt_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
)

failures = []
count = 0


def _raises(fn):
    try:
        fn()
        return False
    except ValueError:
        return True


def check(name, cond, detail=""):
    global count
    count += 1
    if cond:
        print(f"PASS {count:2d}  {name}")
    else:
        failures.append(name)
        print(f"FAIL {count:2d}  {name}  {detail}")


space = default_space()

# --- 1. Dispatch table (hand-counted from src/api/nlopt.h) -------------------
table = algorithm_table()
check("dispatch table has 44 entries (NLOPT_NUM_ALGORITHMS)", len(table) == 44, str(len(table)))
check("first entry is GN_DIRECT", table[0]["enum"] == "GN_DIRECT")
check("last entry is GN_AGS", table[-1]["enum"] == "GN_AGS")
check("LD_MMA at 0-based index 24", table[24]["enum"] == "LD_MMA")
check("LN_NELDERMEAD at 0-based index 28", table[28]["enum"] == "LN_NELDERMEAD")
check("15 gradient-based entries (hand count)",
      sum(1 for t in table if t["gradient_based"] is True) == 15)
check("21 derivative-free entries (hand count)",
      sum(1 for t in table if t["gradient_based"] is False) == 21)
check("8 meta entries needing a sub-algorithm (hand count)",
      sum(1 for t in table if t["gradient_based"] is None) == 8)
check("exactly the two ported algorithms are marked ported",
      [t["enum"] for t in table if t["ported"]] == ["LD_MMA", "LN_NELDERMEAD"])
check("table indices start at 1 (no zero state)", table[0]["index"] == 1 and table[-1]["index"] == 44)

# --- 2. Nelder-Mead on the quadratic bowl ------------------------------------
bowl = lambda x: (x[0] - 1) ** 2 + 2 * (x[1] + 2) ** 2
r = nelder_mead(bowl, [0.0, 0.0], xstep=[1.0, 1.0], xtol_rel=1e-10,
                ftol_rel=1e-12, maxeval=2000, space=space, problem="bowl")
check("NM bowl: x within 1e-5 of hand minimum (1,-2)",
      abs(r["x"][0] - 1) < 1e-5 and abs(r["x"][1] + 2) < 1e-5, str(r["x"]))
check("NM bowl: minf < 1e-9 (hand minimum value 0)", r["minf"] < 1e-9, str(r["minf"]))
check("NM bowl: result is XTOL or FTOL", r["result_code"] in (3, 4), r["result"])
first3 = [json.loads(space.resolve(a)) for a in r["iterate_addresses"][:3]]
check("NM bowl: first landed iterate is (0,0) with f=9 (hand)",
      first3[0]["x"] == [0.0, 0.0] and first3[0]["f"] == 9.0, str(first3[0]))
check("NM bowl: second simplex point (1,0) with f=8 (hand)",
      first3[1]["x"] == [1.0, 0.0] and first3[1]["f"] == 8.0, str(first3[1]))
check("NM bowl: third simplex point (1,1) with f=18 (hand, via stock's mid-construction incumbent update)",
      first3[2]["x"] == [1.0, 1.0] and first3[2]["f"] == 18.0, str(first3[2]))
check("NM bowl: eval records are numbered from 1 (no zero state)",
      [rec["eval"] for rec in first3] == [1, 2, 3])
check("NM bowl: one landed iterate per evaluation",
      len(r["iterate_addresses"]) == r["nevals"])

# bounded 1-D, hand answer at the bound
rb = nelder_mead(lambda x: (x[0] - 3) ** 2, [0.5], lb=[0.0], ub=[2.0],
                 xstep=[0.5], xtol_rel=1e-10, ftol_rel=1e-12,
                 maxeval=500, space=space, problem="bounded1d")
check("NM bounded: minimum at bound x=2 (hand)", abs(rb["x"][0] - 2.0) < 1e-6, str(rb["x"]))
check("NM bounded: minf = 1 (hand)", abs(rb["minf"] - 1.0) < 1e-9, str(rb["minf"]))

# maxeval is honoured
rm = nelder_mead(bowl, [5.0, 5.0], xstep=[1.0, 1.0], maxeval=10,
                 space=space, problem="maxeval")
check("NM maxeval=10 stops at 10 evals with MAXEVAL_REACHED",
      rm["nevals"] == 10 and rm["result_code"] == 5, f"{rm['nevals']} {rm['result']}")

# --- 3. MMA dual unit check (hand algebra) ------------------------------------
# u = dfdx*sigma^2 = 2; v = |dfdx|*sigma + rho/2 = 2 + 1 = 3
# dx = (u/v)/(-1 - sqrt(1-(u/(v*sigma))^2)) = (2/3)/(-1 - sqrt(5)/3) = -2/(3+sqrt5)
dual = _Dual([0.0], [-math.inf], [math.inf], [1.0], [2.0], [], 0.0, 2.0, [], [])
negval, grad, xcur, gval, wval, gcval = dual([])
dx_hand = -2.0 / (3.0 + math.sqrt(5.0))
check("MMA dual: xcur matches hand dx -2/(3+sqrt(5))",
      abs(xcur[0] - dx_hand) < 1e-12, f"{xcur[0]} vs {dx_hand}")
# gval = (2*dx + 3*dx^2)/(1-dx^2); with dx^2 = (2-sqrt5)... verify numerically
# from the hand dx only (independent arithmetic, not the port's):
gval_hand = (2 * dx_hand + 3 * dx_hand ** 2) / (1 - dx_hand ** 2)
check("MMA dual: gval matches hand approximant value",
      abs(gval - gval_hand) < 1e-12, f"{gval} vs {gval_hand}")
check("MMA dual: gval equals dx for this fixture (hand identity)",
      abs(gval_hand - dx_hand) < 1e-12, str(gval_hand))
check("MMA dual: wval = 0.5*dx^2/(1-dx^2) (hand)",
      abs(wval - 0.5 * dx_hand ** 2 / (1 - dx_hand ** 2)) < 1e-12, str(wval))

# --- 4. MMA unconstrained quadratic (hand minimum) -----------------------------
def quad(x):
    return (x[0] - 1) ** 2 + 2 * (x[1] + 2) ** 2, [2 * (x[0] - 1), 4 * (x[1] + 2)]

rq = mma(quad, [], [5.0, 5.0], xtol_rel=1e-8, maxeval=500, space=space, problem="quad")
check("MMA quad: x within 1e-4 of hand minimum (1,-2)",
      abs(rq["x"][0] - 1) < 1e-4 and abs(rq["x"][1] + 2) < 1e-4, str(rq["x"]))
check("MMA quad: minf < 1e-7 (hand minimum value 0)", rq["minf"] < 1e-7, str(rq["minf"]))

# --- 5. The documented tutorial problem ---------------------------------------
EXACT = math.sqrt(8.0 / 27.0)  # 0.5443310539518174...


def tf(x):
    return math.sqrt(x[1]), [0.0, 0.5 / math.sqrt(x[1])]


def mkc(a, b):
    def c(x):
        return (a * x[0] + b) ** 3 - x[1], [3 * a * (a * x[0] + b) ** 2, -1.0]
    return c


cons = [mkc(2.0, 0.0), mkc(-1.0, 1.0)]
check("tutorial: hand optimum (1/3, 8/27) makes both constraints exactly 0",
      abs(mkc(2.0, 0.0)([1 / 3, 8 / 27])[0]) < 1e-15
      and abs(mkc(-1.0, 1.0)([1 / 3, 8 / 27])[0]) < 1e-15)
rt = mma(tf, cons, [1.234, 5.678], lb=[-math.inf, 0.0], xtol_rel=1e-4,
         maxeval=1000, space=space, problem="tutorial")
check("tutorial: minf within 2e-6 of documented sqrt(8/27)",
      abs(rt["minf"] - EXACT) < 2e-6, f"{rt['minf']} vs {EXACT}")
check("tutorial: x within 1e-5 of documented (1/3, 8/27)",
      abs(rt["x"][0] - 1 / 3) < 1e-5 and abs(rt["x"][1] - 8 / 27) < 1e-5, str(rt["x"]))
check("tutorial: constraints satisfied to 1e-5 at the answer",
      all(c(rt["x"])[0] <= 1e-5 for c in cons),
      str([c(rt["x"])[0] for c in cons]))
check("tutorial: converged (FTOL or XTOL)", rt["result_code"] in (3, 4), rt["result"])

rs = mma(tf, cons, [1.234, 5.678], lb=[-math.inf, 0.0],
         stopval=EXACT + 1e-3, maxeval=1000, space=space, problem="tutorial-stopval")
check("tutorial stopval: documented threshold sqrt(8/27)+1e-3 reached",
      rs["minf"] < EXACT + 1e-3 and rs["result_code"] == 2,
      f"{rs['minf']} {rs['result']} (field evals: {rs['nevals']}; stock doc: 10)")

# --- 6. Field-layer behaviour --------------------------------------------------
res_addr = rt["result_address"]
check("result address verifies by live agreement", space.verify_address(res_addr))
check("result payload coherence is 1.0 (intact)", space.coherence(res_addr) == 1.0)
check("result is coherent vs the 0.5618 threshold",
      space.is_coherent(res_addr) and COHERENCE_THRESHOLD == 0.5618)
unit = space.dispatch_unit(res_addr)
check("dispatch lands inside the 356 units",
      0 <= unit["unit"] < FIELD_UNITS_TOTAL == 356 and unit["kind"] in
      ("field_gpu", "field_core", "field_aux"), str(unit))
# dynamic addressing: the identical run lands at a different address
rt2 = mma(tf, cons, [1.234, 5.678], lb=[-math.inf, 0.0], xtol_rel=1e-4,
          maxeval=1000, space=space, problem="tutorial")
check("identical problem lands at a new dynamic address",
      rt2["result_address"] != res_addr and space.verify_address(rt2["result_address"]))
# waveform trace: first eval always improves on an empty best (bit 1);
# phases are never zero and identical bits still advance in phase.
trace_payload = json.loads(space.resolve(rt["trace_address"]))
bits = waveform_bits(trace_payload)
check("waveform trace: first bit is 1 (first eval improves)",
      bits[0] == 1, str(bits[:5]))
check("waveform trace: one bit per evaluation", len(bits) == rt["nevals"])
check("waveform trace: no zero phase anywhere",
      all(p != 0.0 for p in trace_payload))
check("waveform trace: phase_at(0) refuses (zero does not exist)",
      _raises(lambda: phase_at(0)))


# --- 7. Cross-process persistence gate -----------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, os.path.join(%r, "nlopt-field"))
os.environ["FIELD_STORE_DIR"] = %r
from nlopt_field.field_layer import FieldAddressSpace
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
rec = json.loads(sp.resolve(%r))
print(json.dumps({"minf": rec["minf"], "x": rec["x"],
                  "verified": sp.verify_address(%r),
                  "coherence": sp.coherence(%r)}))
""" % (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."),
       os.environ["FIELD_STORE_DIR"], res_addr, res_addr, res_addr)
out = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True)
got = json.loads(out.stdout.strip().splitlines()[-1]) if out.returncode == 0 else {}
check("persistence gate: child process resolves the tutorial result",
      got.get("minf") is not None and abs(got["minf"] - EXACT) < 2e-6,
      out.stderr[-300:] if out.returncode else str(got))
check("persistence gate: child re-derives live agreement + coherence 1.0",
      got.get("verified") is True and got.get("coherence") == 1.0, str(got))

print(f"\n{count - len(failures)}/{count} PASS")
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
