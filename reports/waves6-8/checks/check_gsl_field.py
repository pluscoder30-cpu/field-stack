"""Wave 8 runnable checks — gsl-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + gsl_field only.

Expectations — none are self-consistency:

* Bessel J0/J1 and erf: tabulated values (Abramowitz & Stegun,
  Table 9.1 / Ch. 7 values, as carried in every standard table).
  erf is additionally cross-checked against math.erf, an independent
  stdlib route.
* MINSTD: the recurrence is GSL's own documentation (pristine
  doc/rng.rst: x_{n+1} = 16807 x_n mod (2^31 - 1), seed = x_1).
  Expected outputs are the published Park & Miller sequence from
  seed 1 (first value hand-verified: 16807^2 = 282,475,249), the
  published 10,001st-value check 1043618065 (Park & Miller 1988:
  x_1 = 1 implies x_10001 = 1043618065, i.e. after 10000 draws), and
  an independent in-check replication via Schrage's algorithm
  (q = 127773, r = 2836) — a different computation route than the
  field build's direct modular multiplication.
* Least squares: the NIST Norris dataset and its expected results
  are copied from the pristine tree's own fit/test.c (expected
  c0 = -0.262323073774029, c1 = 1.00211681802045, cov00/cov01/cov11
  as in that file, upstream tolerance 1e-10 rel; 1e-9 used here for
  summation order). fit_mul is checked on the upstream test's
  hand-sized dataset x={4,5,6}, y={3,4,4} (expected c1 =
  0.727272727272727 = 8/11 by hand: sum(xy)=56, sum(x^2)=77) and on a
  fully hand-worked 4-point line fit (arithmetic in comments below).

Hand-worked fit_linear fixture, points (1,1),(2,2),(3,2),(4,3):
  xbar = 2.5, ybar = 2, Sxx = 2.25+0.25+0.25+2.25 = 5
  Sxy = (-1.5)(-1) + 0 + 0 + (1.5)(1) = 3  ->  c1 = 3/5 = 0.6
  c0 = 2 - 0.6*2.5 = 0.5
  residuals: -0.1, 0.3, -0.3, 0.1  ->  sumsq = 0.01+0.09+0.09+0.01 = 0.2
  var = 0.2/(4-2) = 0.1; cov11 = 0.1/5 = 0.02
  cov01 = -0.1*2.5/5 = -0.05; cov00 = 0.1*(1/4 + 6.25/5) = 0.15

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="gsl-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "gsl-field"))

from gsl_field import (
    GslError,
    MinstdRng,
    bessel_j0,
    bessel_j1,
    erf,
    fit_linear,
    fit_mul,
    gsl_strerror,
    resolve_record,
)
from gsl_field.field_layer import (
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


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


def relclose(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(b))


space = default_space()

# --- Bessel, tabulated (A&S Table 9.1) --------------------------------------
J0_TAB = {0.0: 1.0, 1.0: 0.7651976865579666, 2.0: 0.22389077914123562,
          5.0: -0.17759677131433826, 10.0: -0.24593576445134832}
for x, exp in J0_TAB.items():
    _, v = bessel_j0(x)
    check(f"J0({x}) == tabulated {exp}", close(v, exp, 5e-13), f"got {v!r}")
J1_TAB = {1.0: 0.4400505857449335, 2.0: 0.5767248077568734,
          5.0: -0.3275791375914652, 10.0: 0.043472746168861436}
for x, exp in J1_TAB.items():
    _, v = bessel_j1(x)
    check(f"J1({x}) == tabulated {exp}", close(v, exp, 5e-13), f"got {v!r}")
addr_j0, _ = bessel_j0(1.0)
rec = resolve_record(addr_j0)
check("J0 result is a landed record resolving to its value",
      rec["kind"] == "sf_bessel_j0" and close(rec["value"], J0_TAB[1.0], 5e-13))

# --- erf, tabulated + independent stdlib route -------------------------------
ERF_TAB = {0.5: 0.5204998778130465, 1.0: 0.8427007929497149,
           1.5: 0.9661051464753108, 2.0: 0.9953222650189527}
for x, exp in ERF_TAB.items():
    _, v = erf(x)
    check(f"erf({x}) == tabulated {exp}", close(v, exp, 5e-13), f"got {v!r}")
_, vneg = erf(-1.0)
check("erf(-1) == -erf(1) tabulated", close(vneg, -ERF_TAB[1.0], 5e-13))
for x in (0.25, 0.75, 3.0):
    _, v = erf(x)
    check(f"erf({x}) cross-check vs math.erf (independent route)",
          close(v, math.erf(x), 1e-9), f"field {v!r} vs stdlib {math.erf(x)!r}")

# --- MINSTD RNG ---------------------------------------------------------------
PUBLISHED_10 = [16807, 282475249, 1622650073, 984943658, 1144108930,
                470211272, 101027544, 1457850878, 1458777923, 2007237709]


def schrage_next(x):
    """Independent route: Schrage's algorithm, q=127773, r=2836."""
    hi, lo = divmod(x, 127773)
    t = 16807 * lo - 2836 * hi
    return t if t > 0 else t + 2147483647


rng = MinstdRng(1)
got10 = [rng.get() for _ in range(10)]
check("MINSTD seed 1: first 10 == published Park & Miller sequence",
      got10 == PUBLISHED_10, str(got10))
x, schrage10 = 1, []
for _ in range(10):
    x = schrage_next(x)
    schrage10.append(x)
check("MINSTD first 10 == independent Schrage replication", got10 == schrage10)
rng_pm = MinstdRng(1)
last = None
for _ in range(10000):
    last = rng_pm.get()
check("MINSTD x_10001 == 1043618065 (Park & Miller's published check)",
      last == 1043618065, f"got {last}")
check("MINSTD state never hits 0 or m over 10000 draws (no zero state)",
      1 <= last <= 2147483646)
rng_u = MinstdRng(1)
u1 = rng_u.uniform()
check("MINSTD uniform() first draw == 16807/2147483647",
      close(u1, 16807 / 2147483647, 1e-18) and 0.0 < u1 < 1.0)

def raises_gsl(fn, code):
    try:
        fn()
    except GslError as e:
        return e.code == code
    except Exception:
        return False
    return False


check("MINSTD seed 0 refused with GSL_EINVAL (zero does not exist)",
      raises_gsl(lambda: MinstdRng(0), 4))
rng_a = MinstdRng(7)
first_state_addr = rng_a.state_address
rng_a.get()
check("RNG state advance lands a NEW state payload (no in-place mutation)",
      rng_a.state_address != first_state_addr
      and resolve_record(first_state_addr)["state"] == 7)

# --- least squares -------------------------------------------------------------
NORRIS_X = [0.2, 337.4, 118.2, 884.6, 10.1, 226.5, 666.3, 996.3,
            448.6, 777.0, 558.2, 0.4, 0.6, 775.5, 666.9, 338.0,
            447.5, 11.6, 556.0, 228.1, 995.8, 887.6, 120.2, 0.3,
            0.3, 556.8, 339.1, 887.2, 999.0, 779.0, 11.1, 118.3,
            229.2, 669.1, 448.9, 0.5]
NORRIS_Y = [0.1, 338.8, 118.1, 888.0, 9.2, 228.1, 668.5, 998.5,
            449.1, 778.9, 559.2, 0.3, 0.1, 778.1, 668.8, 339.3,
            448.9, 10.8, 557.7, 228.3, 998.0, 888.8, 119.6, 0.3,
            0.6, 557.6, 339.3, 888.0, 998.5, 778.9, 10.2, 117.6,
            228.9, 668.4, 449.2, 0.2]
fit_addr, fit = fit_linear(NORRIS_X, NORRIS_Y)
check("Norris fit_linear c0 == upstream fit/test.c expected",
      relclose(fit["c0"], -0.262323073774029), f"got {fit['c0']!r}")
check("Norris fit_linear c1 == upstream fit/test.c expected",
      relclose(fit["c1"], 1.00211681802045), f"got {fit['c1']!r}")
check("Norris cov00 == (0.232818234301152)^2 (upstream test)",
      relclose(fit["cov00"], 0.232818234301152 ** 2), f"got {fit['cov00']!r}")
check("Norris cov01 == -7.74327536339570e-05 (upstream test)",
      relclose(fit["cov01"], -7.74327536339570e-05), f"got {fit['cov01']!r}")
check("Norris cov11 == (0.429796848199937e-03)^2 (upstream test)",
      relclose(fit["cov11"], (0.429796848199937e-03) ** 2), f"got {fit['cov11']!r}")

_, hand = fit_linear([1, 2, 3, 4], [1, 2, 2, 3])
check("hand-worked fit: c0=0.5, c1=0.6, sumsq=0.2",
      close(hand["c0"], 0.5) and close(hand["c1"], 0.6) and close(hand["sumsq"], 0.2))
check("hand-worked fit: cov00=0.15, cov01=-0.05, cov11=0.02",
      close(hand["cov00"], 0.15) and close(hand["cov01"], -0.05)
      and close(hand["cov11"], 0.02))

_, mul = fit_mul([4, 5, 6], [3, 4, 4])
check("fit_mul upstream-test dataset: c1 == 8/11 == 0.727272727272727",
      close(mul["c1"], 8.0 / 11.0, 1e-15), f"got {mul['c1']!r}")
check("fit_mul cov11 == (0.420827318078432e-01)^2 (upstream test)",
      relclose(mul["cov11"], (0.420827318078432e-01) ** 2), f"got {mul['cov11']!r}")
check("fit_linear with constant x raises GSL_ESING (21)",
      raises_gsl(lambda: fit_linear([2, 2, 2], [1, 2, 3]), 21))

# --- error model ---------------------------------------------------------------
check("gsl_strerror(1) == 'input domain error' (err/strerror.c)",
      gsl_strerror(1) == "input domain error")
check("gsl_strerror(21) == 'apparent singularity detected'",
      gsl_strerror(21) == "apparent singularity detected")
try:
    MinstdRng(0)
    err_addr, err_code = None, None
except GslError as e:
    err_addr, err_code = e.address, e.code
erec = resolve_record(err_addr) if err_addr else {}
check("an error is a landed record: resolves with reason/code/strerror",
      erec.get("kind") == "gsl_error" and erec.get("code") == 4
      and erec.get("strerror") == "invalid argument supplied by user")
check("error record passes live agreement (verify_address)",
      bool(err_addr) and space.verify_address(err_addr))

# --- field layer behaviour -------------------------------------------------------
phases = waveform_phases([0, 0, 1])
check("waveform round-trip: bits [0,0,1] decode back",
      waveform_bits(phases) == [0, 0, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * math.pi for p in phases) and phases[0] != phases[1])
try:
    phase_at(0)
    p0 = False
except ValueError:
    p0 = True
check("phase_at(0) raises: zero does not exist", p0)
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact fit record measures coherence 1.0 and is coherent",
      space.coherence(fit_addr) == 1.0 and space.is_coherent(fit_addr))
check("dispatch inside the 356",
      0 <= space.dispatch_unit(fit_addr)["unit"] < FIELD_UNITS_TOTAL == 356)
dup = space.land("sf_bessel_j0", space.resolve(addr_j0))
check("dynamic: identical payload lands at a new address, both resolve",
      dup != addr_j0 and space.resolve(dup) == space.resolve(addr_j0))

# --- cross-process persistence gate ----------------------------------------------
rng_p = MinstdRng(1)
for _ in range(5):
    rng_p.get()
state_addr = rng_p.state_address
expected_next = schrage_next(rng_p.state)
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["GSL_FIELD_PKG"])
from gsl_field import MinstdRng, resolve_record
from gsl_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
rng = MinstdRng.adopt(os.environ["GSL_RNG_STATE"])
nxt = rng.get()
fit = resolve_record(os.environ["GSL_FIT_ADDR"])
out = {"next": nxt, "c1": fit["c1"],
       "verified": space.verify_address(os.environ["GSL_RNG_STATE"])}
print(json.dumps(out))
'''
env = dict(os.environ)
env["GSL_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "gsl-field")
env["GSL_RNG_STATE"] = state_addr
env["GSL_FIT_ADDR"] = fit_addr
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted RNG continues the sequence (Schrage-expected next)",
      got.get("next") == expected_next,
      f"got {got.get('next')} want {expected_next}; {proc.stderr.strip()[:200]}")
check("cross-process: fit record resolves in the child (Norris c1)",
      relclose(got.get("c1", 0.0), 1.00211681802045))
check("cross-process: live agreement holds in the child",
      got.get("verified") is True)

total = 43
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
