"""Wave 8 runnable checks — sympy-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + sympy_field only.

Expectations are hand-computed or taken from the upstream's own
documentation (read read-only in the pristine clone):

* Tutorial (doc/src/tutorials/intro-tutorial/calculus.rst):
  diff(cos(x), x) = -sin(x);  diff(exp(x**2), x) = 2*x*exp(x**2);
  diff(x**4, x, 3) = 24*x;  integrate(cos(x), x) = sin(x);
  integrate(x*y, x) = x**2*y/2;  integrate(log(x), x) = x*log(x) - x;
  integrate(sqrt(1 + x), x) = 2*(x + 1)**(3/2)/3;
  series of exp(sin(x)) to O(x**4): 1 + x + x**2/2.
* Sorting docstrings (sympy/core/basic.py Basic.sort_key;
  sympy/core/sorting.py default_sort_key):
  sorted([x, x**2, sqrt(x), x**3]) == [sqrt(x), x, x**2, x**3];
  sorted([sin(x)*cos(x), sin(x)]) == [sin(x)*cos(x), sin(x)];
  sorted((x + 1/x).args) == [1/x, x].
* Hand-derived (worked in the comments at each check):
  d/dx [x**3*sin(x) + cos(2*x)] = 3*x**2*sin(x) + x**3*cos(x) - 2*sin(2*x);
  Taylor coefficients of exp(sin(x)): [1, 1, 1/2, 0] for k = 0..3
  (sin = x - x**3/6 + ...; exp(s) = 1 + s + s**2/2 + s**3/6;
   x**3 coefficient: -1/6 from s, +1/6 from s**3/6 — total 0);
  Taylor coefficients of sin(x): [0, 1, 0, -1/6, 0, 1/120];
  exact rationals: 1/2 + 1/3 = 5/6, (2/3)*(9/4) = 3/2,
  (3/4)**2 = 9/16, sqrt(4) = 2, 8**(1/3) = 2, (2/3)**(-1) = 3/2;
  sin**2(x) + cos**2(x) = 1 (Pythagoras);
  expand((x + 1)**2) = x**2 + 2*x + 1 (binomial, by hand);
  integral cross-check by the independent route: differentiating an
  antiderivative returns the integrand.

Corrections record: the first full run crashed in `expand` —
mul((x+1), (x+1)) re-canonicalises to the Pow (x+1)**2, so the
Pow-of-Add branch looped on its own output (RecursionError). The
bug was in the field build, not in any expectation: expand now
distributes term-by-term. No expectation was changed. The summary
line's draft total was also corrected to the true count of 50.
"""
import json
import os
import subprocess
import sys
import tempfile
from fractions import Fraction

_TD = tempfile.mkdtemp(prefix="sympy-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sympy-field"))

import sympy_field as sf
from sympy_field import (
    FieldKernel, Num, add, clear_cache, coeff_of, cos, diff, exp, expand,
    integrate, log, mul, pow_, series, series_coeffs, simplify, sin, sort_key,
    structural_hash, subs, symbol, tan,
)
from field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at,
    waveform_bits, waveform_phases,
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


x, y = symbol("x"), symbol("y")
F = Fraction

# --- exact rational arithmetic underneath (hand) ----------------------------
check("rational: 1/2 + 1/3 == 5/6 (hand)", add(Num(F(1, 2)), Num(F(1, 3))) == Num(F(5, 6)))
check("rational: (2/3)*(9/4) == 3/2 (hand)", mul(Num(F(2, 3)), Num(F(9, 4))) == Num(F(3, 2)))
check("rational: (3/4)**2 == 9/16 (hand)", pow_(Num(F(3, 4)), Num(2)) == Num(F(9, 16)))
check("rational: (2/3)**(-1) == 3/2 (hand)", pow_(Num(F(2, 3)), Num(-1)) == Num(F(3, 2)))
check("rational: sqrt(4) == 2 exactly (hand)", pow_(Num(4), Num(F(1, 2))) == Num(2))
check("rational: 8**(1/3) == 2 exactly (hand)", pow_(Num(8), Num(F(1, 3))) == Num(2))
check("rational: sqrt(2) stays symbolic (no float rounding)",
      isinstance(pow_(Num(2), Num(F(1, 2))), sf.Pow))

# --- construction + canonical ordering ---------------------------------------
check("canonical: x + 1 == 1 + x, and x*y == y*x (commutativity by structure)",
      add(x, Num(1)) == add(Num(1), x) and mul(x, y) == mul(y, x))
check("canonical: like terms collect: x + x == 2*x; 2*x + 3*x == 5*x",
      add(x, x) == mul(Num(2), x) and add(mul(Num(2), x), mul(Num(3), x)) == mul(Num(5), x))
check("canonical: exponents collect: x*x == x**2; x**2 * x**3 == x**5",
      mul(x, x) == pow_(x, Num(2)) and mul(pow_(x, Num(2)), pow_(x, Num(3))) == pow_(x, Num(5)))
poly = add(pow_(x, Num(2)), mul(Num(2), x), Num(1))
check("canonical: Add args of x**2 + 2*x + 1 are (1, 2*x, x**2) (stock order)",
      poly.args() == (Num(1), mul(Num(2), x), pow_(x, Num(2))), repr(poly.args()))
check("sort_key: sorted([x, x**2, sqrt(x), x**3]) == [sqrt(x), x, x**2, x**3] (documented)",
      sorted([x, pow_(x, Num(2)), pow_(x, Num(F(1, 2))), pow_(x, Num(3))], key=sort_key)
      == [pow_(x, Num(F(1, 2))), x, pow_(x, Num(2)), pow_(x, Num(3))])
check("sort_key: sorted([sin(x)*cos(x), sin(x)]) == [sin(x)*cos(x), sin(x)] (documented)",
      sorted([mul(sin(x), cos(x)), sin(x)], key=sort_key) == [mul(sin(x), cos(x)), sin(x)])
check("sort_key: sorted((x + 1/x).args) == [1/x, x] (documented)",
      sorted(add(x, pow_(x, Num(-1))).args(), key=sort_key) == [pow_(x, Num(-1)), x])

# --- identity is structure, not cache residence / memory address -------------
a1 = add(x, Num(1))
a2 = add(Num(1), x)
check("identity: two constructions are interned to one object (cacheit analogue)",
      a1 is a2)
h_before = structural_hash(a1)
clear_cache()
a3 = add(x, Num(1))
check("identity: after clear_cache the rebuilt object is a NEW object",
      a3 is not a1)
check("identity: ...but still the same expression (eq, hash, structural hash)",
      a3 == a1 and hash(a3) == hash(a1) and structural_hash(a3) == h_before)
check("identity: different structure, different hash",
      structural_hash(add(x, Num(2))) != h_before)

# --- differentiation ----------------------------------------------------------
check("diff: diff(cos(x), x) == -sin(x) (documented)",
      diff(cos(x), x) == mul(Num(-1), sin(x)))
check("diff: diff(exp(x**2), x) == 2*x*exp(x**2) (documented)",
      diff(exp(pow_(x, Num(2))), x) == mul(Num(2), x, exp(pow_(x, Num(2)))))
check("diff: third derivative of x**4 == 24*x (documented)",
      diff(diff(diff(pow_(x, Num(4)), x), x), x) == mul(Num(24), x))
# hand: d/dx[x^3 sin x] = 3x^2 sin x + x^3 cos x (product rule);
#       d/dx[cos 2x] = -2 sin 2x (chain rule)
hand = add(mul(Num(3), pow_(x, Num(2)), sin(x)), mul(pow_(x, Num(3)), cos(x)),
           mul(Num(-2), sin(mul(Num(2), x))))
check("diff: d/dx[x**3*sin(x) + cos(2*x)] == hand-derived product/chain result",
      diff(add(mul(pow_(x, Num(3)), sin(x)), cos(mul(Num(2), x))), x) == hand)
check("diff: d/dx[log(x)] == 1/x; d/dx[tan(x)] == 1 + tan(x)**2 (hand)",
      diff(log(x), x) == pow_(x, Num(-1))
      and diff(tan(x), x) == add(Num(1), pow_(tan(x), Num(2))))
check("diff: constant and other-symbol derivatives are 0",
      diff(Num(7), x) == Num(0) and diff(y, x) == Num(0))

# --- integration (documented values) ------------------------------------------
check("integrate: cos(x) -> sin(x) (documented)", integrate(cos(x), x) == sin(x))
check("integrate: x*y w.r.t. x -> x**2*y/2 (documented)",
      integrate(mul(x, y), x) == mul(Num(F(1, 2)), pow_(x, Num(2)), y))
check("integrate: log(x) -> x*log(x) - x (documented)",
      integrate(log(x), x) == add(mul(x, log(x)), mul(Num(-1), x)))
check("integrate: sqrt(1 + x) -> 2*(x + 1)**(3/2)/3 (documented)",
      integrate(pow_(add(Num(1), x), Num(F(1, 2))), x)
      == mul(Num(F(2, 3)), pow_(add(Num(1), x), Num(F(3, 2)))))
check("integrate: cross-check by differentiation (independent route)",
      diff(integrate(add(pow_(x, Num(3)), sin(x)), x), x) == add(pow_(x, Num(3)), sin(x))
      and diff(integrate(log(x), x), x) == log(x))
check("integrate: outside the slice raises, by name (exp(x**2))",
      raises(lambda: integrate(exp(pow_(x, Num(2))), x), ValueError))

# --- series (documented + hand-derived coefficients) ---------------------------
check("series: exp(sin(x)) coeffs k=0..3 == [1, 1, 1/2, 0] (hand-derived above)",
      series_coeffs(exp(sin(x)), x, 4) == [F(1), F(1), F(1, 2), F(0)])
check("series: exp(sin(x)) to O(x**4) == 1 + x + x**2/2 (documented)",
      series(exp(sin(x)), x, 4) == add(Num(1), x, mul(Num(F(1, 2)), pow_(x, Num(2)))))
check("series: sin(x) coeffs k=0..5 == [0, 1, 0, -1/6, 0, 1/120] (hand)",
      series_coeffs(sin(x), x, 6) == [F(0), F(1), F(0), F(-1, 6), F(0), F(1, 120)])
check("series: coeff_of extracts x**2 coefficient of the exp(sin(x)) series",
      coeff_of(series(exp(sin(x)), x, 4), x, 2) == F(1, 2))

# --- expand / simplify (hand-worked cases) --------------------------------------
check("expand: (x + 1)**2 == x**2 + 2*x + 1 (binomial, by hand)",
      expand(pow_(add(x, Num(1)), Num(2))) == poly)
check("simplify: sin**2(x) + cos**2(x) == 1 (Pythagoras, by hand)",
      simplify(add(pow_(sin(x), Num(2)), pow_(cos(x), Num(2)))) == Num(1))
check("simplify: (x + 1)**2 - x**2 - 2*x == 1 (hand-worked)",
      simplify(add(pow_(add(x, Num(1)), Num(2)), mul(Num(-1), pow_(x, Num(2))),
                   mul(Num(-2), x))) == Num(1))
check("subs: (x**2 + 1) at x=3 == 10 (hand)",
      subs(add(pow_(x, Num(2)), Num(1)), x, Num(3)) == Num(10))

# --- the field kernel: expressions as phase-space records -----------------------
kernel = FieldKernel()
space = default_space()
expr = add(mul(pow_(x, Num(3)), sin(x)), cos(mul(Num(2), x)))
addr = kernel.land_expr(expr, "handexpr")
check("field: record address is 256-bit hex", len(addr) == 64
      and all(c in "0123456789abcdef" for c in addr))
check("field: resolve reconstructs the identical structure",
      kernel.resolve_expr(addr) == expr
      and structural_hash(kernel.resolve_expr(addr)) == structural_hash(expr))
addr2 = kernel.land_expr(expr, "handexpr")
check("field: same expression landed twice -> two addresses, one identity",
      addr2 != addr and kernel.resolve_expr(addr2) == kernel.resolve_expr(addr))
check("field: live agreement verify_address on the record",
      space.verify_address(addr) and space.verify_address(kernel.trace_address(addr)))
check("field: waveform trace round-trips through the record",
      waveform_bits(json.loads(space.resolve(kernel.trace_address(addr)).decode()))
      == sf.trace_bits(expr))
check("field: dispatch inside the 356", 0 <= space.dispatch_unit(addr)["unit"] < FIELD_UNITS_TOTAL == 356)
check("field: coherence 1.0 and coherent vs the 0.5618 threshold",
      space.coherence(addr) == 1.0 and space.is_coherent(addr)
      and COHERENCE_THRESHOLD == 0.5618)
phases = waveform_phases([0, 0, 1])
check("field: waveform round-trip, no zero phase, identical bits advance",
      waveform_bits(phases) == [0, 0, 1]
      and all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases) and phases[0] != phases[1])
check("field: phase_at(0) raises (zero does not exist)",
      raises(lambda: phase_at(0), ValueError))

# --- cross-process persistence gate ----------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["SYMPY_FIELD_PKG"])
from sympy_field import FieldKernel, diff, structural_hash, symbol, cos
from field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
k = FieldKernel(space)
e = k.resolve_expr(os.environ["SYMPY_ADDR"])
out = {"hash": structural_hash(e),
       "verified": space.verify_address(os.environ["SYMPY_ADDR"]),
       "diff_ok": diff(e, symbol("x")) is not None and len(str(diff(e, symbol("x")))) > 0}
print(json.dumps(out))
'''
env = dict(os.environ)
env["SYMPY_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sympy-field")
env["SYMPY_ADDR"] = addr
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: child resolves the same structural identity",
      got.get("hash") == structural_hash(expr), proc.stderr.strip()[:200])
check("cross-process: live agreement holds in the child", got.get("verified") is True)
check("cross-process: child can differentiate the resolved expression",
      got.get("diff_ok") is True)

total = 50
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
