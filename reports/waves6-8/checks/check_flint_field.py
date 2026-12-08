"""Wave 8 runnable checks — flint-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + flint_field only.

Expectations are hand-computed or known values, stated here:

Polynomials over Z (coefficients low -> high):
  (1 + 2x + x^2) + (-1 + x^2) = 2x + 2x^2            -> [0, 2, 2]
  (1 + 2x + x^2)(-1 + x^2): convolution by hand:
      c0=-1, c1=-2, c2=-1+1=0, c3=2, c4=1            -> [-1, -2, 0, 2, 1]
  (3 + 2x)(-1 + 4x) = -3 + 10x + 8x^2               -> [-3, 10, 8]

Polynomials over Z/nZ:
  mod 5: (3 + 4x) + (2 + x) = 5 + 5x = 0            -> () (zero poly)
  mod 5: (3 + 4x)(2 + x) = 6 + 11x + 4x^2           -> [1, 1, 4]
  mod 7: (5 + 6x)(3 + 2x) = 15 + 28x + 12x^2        -> [1, 0, 5]

GCD (monic, over Q):
  gcd(x^2 - 1, x^2 - 2x + 1) = gcd((x-1)(x+1), (x-1)^2) = x - 1
  gcd(x^2 + 5x + 6, x^2 - 2x - 8) = gcd((x+2)(x+3), (x+2)(x-4)) = x + 2

Factorisation (known values):
  360 = 2^3 * 3^2 * 5
  4294967295 = 2^32 - 1 = 3 * 5 * 17 * 257 * 65537 (Fermat factors)
  -12 = -1 * 2^2 * 3 ; 97 is prime ; 1 has the empty factorisation

Number theory (known tables):
  primes <= 30: 2 3 5 7 11 13 17 19 23 29
  pi(10) = 4, pi(100) = 25, pi(200) = 46, pi(1000) = 168
  phi(1..20) = 1,1,2,2,4,2,6,4,6,4,10,4,12,6,8,8,16,6,18,8
  phi(36) = 12, phi(100) = 40
  561 = 3 * 11 * 17 is composite (the first Carmichael number)

The totient and pi checks are ALSO cross-checked against independent
routes computed in this script (coprime counting with math.gcd;
trial-division prime counting) — not against the field code's own
factorisation/sieve paths.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="flint-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "flint-field"))

import flint_field as ff
from field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)

failures = []
_total = [0]


def check(name, ok, detail=""):
    _total[0] += 1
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


# --- pure polynomial arithmetic over Z ---------------------------------------
check("fmpz_poly add: [1,2,1]+[-1,0,1] == [0,2,2] (hand)",
      ff.poly_add_z((1, 2, 1), (-1, 0, 1)) == (0, 2, 2))
check("fmpz_poly mul: [1,2,1]*[-1,0,1] == [-1,-2,0,2,1] (hand convolution)",
      ff.poly_mul_z((1, 2, 1), (-1, 0, 1)) == (-1, -2, 0, 2, 1))
check("fmpz_poly mul: [3,2]*[-1,4] == [-3,10,8] (hand)",
      ff.poly_mul_z((3, 2), (-1, 4)) == (-3, 10, 8))
check("fmpz_poly mul by zero polynomial == () (length-0, FLINT's form)",
      ff.poly_mul_z((1, 2, 1), ()) == ())

# --- polynomial arithmetic over Z/nZ ------------------------------------------
check("nmod_poly add mod 5: [3,4]+[2,1] == () (5+5x reduces to zero poly)",
      ff.poly_add_mod((3, 4), (2, 1), 5) == ())
check("nmod_poly mul mod 5: [3,4]*[2,1] == [1,1,4] (hand: 6+11x+4x^2)",
      ff.poly_mul_mod((3, 4), (2, 1), 5) == (1, 1, 4))
check("nmod_poly mul mod 7: [5,6]*[3,2] == [1,0,5] (hand: 15+28x+12x^2)",
      ff.poly_mul_mod((5, 6), (3, 2), 7) == (1, 0, 5))
check("nmod_poly refuses modulus < 2",
      raises(lambda: ff.poly_mul_mod((1,), (1,), 1), ValueError))

# --- polynomial gcd -------------------------------------------------------------
check("gcd(x^2-1, x^2-2x+1) == x-1 == [-1,1] (hand factorisations)",
      ff.poly_gcd_z((-1, 0, 1), (1, -2, 1)) == (-1, 1))
check("gcd(x^2+5x+6, x^2-2x-8) == x+2 == [2,1] (hand factorisations)",
      ff.poly_gcd_z((6, 5, 1), (-8, -2, 1)) == (2, 1))
check("gcd(0, x^2-2x+1) == monic x^2-2x+1",
      ff.poly_gcd_z((), (1, -2, 1)) == (1, -2, 1))
check("gcd(0,0) raises",
      raises(lambda: ff.poly_gcd_z((), ()), ValueError))

# --- integer factorisation -------------------------------------------------------
check("factor(360) == 2^3*3^2*5 (known)",
      ff.factor_integer(360) == (1, {2: 3, 3: 2, 5: 1}))
check("factor(2^32-1) == 3*5*17*257*65537 (Fermat factors, known)",
      ff.factor_integer(4294967295) == (1, {3: 1, 5: 1, 17: 1, 257: 1, 65537: 1}))
check("factor(-12) == -1 * 2^2*3 ; factor(97) prime ; factor(1) empty",
      ff.factor_integer(-12) == (-1, {2: 2, 3: 1})
      and ff.factor_integer(97) == (1, {97: 1})
      and ff.factor_integer(1) == (1, {}))
check("factor(0) raises (no prime factorisation exists)",
      raises(lambda: ff.factor_integer(0), ValueError))
# Independent reconstruction: multiply the factorisation back out.
def _reconstruct(n):
    unit, fac = ff.factor_integer(n)
    out = unit
    for p, e in fac.items():
        out *= p ** e
    return out
check("factorisations of 360 / -12 / 2^32-1 reconstruct the input",
      all(_reconstruct(n) == n for n in (360, -12, 4294967295)))

# --- primality / prime enumeration / totient -------------------------------------
check("is_prime: 2,3,97 prime; 1,561 composite-or-less (561=3*11*17)",
      ff.is_prime(2) and ff.is_prime(3) and ff.is_prime(97)
      and not ff.is_prime(1) and not ff.is_prime(561))
check("primes <= 30 == the known list of 10",
      ff.primes_upto(30) == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29])
check("pi(10)=4, pi(100)=25, pi(1000)=168 (known values)",
      ff.prime_pi(10) == 4 and ff.prime_pi(100) == 25 and ff.prime_pi(1000) == 168)
def _brute_pi(x):
    cnt = 0
    for n in range(2, x + 1):
        if all(n % d for d in range(2, int(n ** 0.5) + 1)):
            cnt += 1
    return cnt
check("pi(200) == 46 (known) and == independent trial-division count in-check",
      ff.prime_pi(200) == 46 == _brute_pi(200))
check("phi(1..20) == the known totient table",
      ff.totient_table(20) == [1, 1, 2, 2, 4, 2, 6, 4, 6, 4,
                               10, 4, 12, 6, 8, 8, 16, 6, 18, 8])
check("phi(36)=12, phi(100)=40 (known)",
      ff.euler_phi(36) == 12 and ff.euler_phi(100) == 40)
def _brute_phi(n):
    return sum(1 for k in range(1, n + 1) if math.gcd(k, n) == 1)
check("phi(n) == independent coprime count (math.gcd) for all n in 1..50",
      all(ff.euler_phi(n) == _brute_phi(n) for n in range(1, 51)))

# --- field wrapper: payloads, operations over addresses ---------------------------
space = default_space()
fx = ff.FieldFlint(space)
big = 10 ** 30 + 7
pa = fx.land_poly([big, -3, 2], ring="Z", name="polyA")
pb = fx.land_poly([5, 3], ring="Z", name="polyB")
check("poly address is 256-bit hex", len(pa) == 64
      and all(c in "0123456789abcdef" for c in pa))
check("poly round-trip: big coefficients survive exactly (string-carried)",
      fx.resolve_poly(pa) == ((big, -3, 2), "Z", None))
pa2 = fx.land_poly([big, -3, 2], ring="Z", name="polyA")
check("dynamic: identical poly lands at a NEW address, both resolve the same",
      pa2 != pa and fx.resolve_poly(pa2)[0] == (big, -3, 2))

res_addr, res = fx.add(pa, pb)
check("field add over addresses: [big,-3,2]+[5,3] == [big+5,0,2]",
      res == (big + 5, 0, 2) and fx.resolve_poly(res_addr)[0] == res)
res_addr, res = fx.mul(pa, pb)
# (big - 3x + 2x^2)(5 + 3x) = 5big + (3big-15)x + (-9+10)x^2 + 6x^3
check("field mul over addresses == hand convolution with big coefficients",
      res == (5 * big, 3 * big - 15, 1, 6))
ma = fx.land_poly([3, 4], ring="Zmod", modulus=5, name="modA")
mb = fx.land_poly([2, 1], ring="Zmod", modulus=5, name="modB")
_, resm = fx.mul(ma, mb)
check("field nmod mul over addresses mod 5 == [1,1,4]", resm == (1, 1, 4))
check("ring mismatch raises (Z poly + Zmod poly)",
      raises(lambda: fx.add(pa, ma), ValueError))
ga = fx.land_poly([-1, 0, 1], ring="Z", name="gcdA")
gb = fx.land_poly([1, -2, 1], ring="Z", name="gcdB")
_, resg = fx.gcd(ga, gb)
check("field gcd over addresses == [-1,1] (x-1)", resg == (-1, 1))
ia = fx.land_integer(360)
faddr, (unit, fac) = fx.factor(ia)
rec = json.loads(space.resolve(faddr).decode("utf-8"))
check("field factor over address: payload carries 2^3*3^2*5, unit +1",
      unit == 1 and fac == {2: 3, 3: 2, 5: 1}
      and rec["factors"] == {"2": 3, "3": 2, "5": 1} and rec["of"] == "360")
_, piv = fx.prime_pi_of(100)
_, tots = fx.totients(10)
check("field prime_pi_of(100)==25 and totients(10) == table head",
      piv == 25 and tots == [1, 1, 2, 2, 4, 2, 6, 4, 6, 4])

# --- op-log waveform: bits are zero-result flags, in op order ---------------------
fx2 = ff.FieldFlint(space)
za = fx2.land_poly([3, 4], ring="Zmod", modulus=5, name="zA")
zb = fx2.land_poly([2, 1], ring="Zmod", modulus=5, name="zB")
fx2.add(za, zb)            # zero polynomial result -> bit 1
fx2.add(pa, pb)            # nonzero result         -> bit 0
one = fx2.land_integer(1)
fx2.factor(one)            # empty factorisation    -> bit 1
fx2.prime_pi_of(10)        # ordinary result        -> bit 0
check("op-log waveform bits == [1,0,1,0] (zero-result flags in op order)",
      fx2.log_bits() == [1, 0, 1, 0], str(fx2.log_bits()))
check("op log names all 4 result addresses in order", len(fx2.results()) == 4)

# --- waveform / addressing / coherence at the layer level -------------------------
phases = waveform_phases([0, 0, 1])
check("waveform round-trip: bits [0,0,1] decode back",
      waveform_bits(phases) == [0, 0, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * math.pi for p in phases) and phases[0] != phases[1])
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))
check("live agreement: verify_address on poly, factorisation and op log",
      space.verify_address(pa) and space.verify_address(faddr)
      and space.verify_address(fx.log_address()))
check("dispatch inside the 356", 0 <= space.dispatch_unit(pa)["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact poly payload measures coherence 1.0 and is coherent",
      space.coherence(pa) == 1.0 and space.is_coherent(pa))

# --- cross-process persistence gate --------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["FLINT_FIELD_PKG"])
import flint_field as ff
from field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
fx = ff.FieldFlint.adopt(space, os.environ["FLINT_LOG"])
a = fx.resolve_poly(os.environ["FLINT_PA"])[0]
addr, res = fx.add(os.environ["FLINT_PA"], os.environ["FLINT_PB"])
out = {"a": list(a), "sum": list(res),
       "verified": space.verify_address(os.environ["FLINT_PA"]),
       "log_results": len(fx.results())}
print(json.dumps(out))
'''
env = dict(os.environ)
env["FLINT_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "flint-field")
env["FLINT_LOG"] = fx.log_address()
env["FLINT_PA"] = pa
env["FLINT_PB"] = pb
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted log resolves poly A exactly (big coefficients)",
      got.get("a") == [big, -3, 2], proc.stderr.strip()[:200])
check("cross-process: child recomputes the add over addresses",
      got.get("sum") == [big + 5, 0, 2])
check("cross-process: live agreement holds; child's log = parent's history + its own op",
      got.get("verified") is True and got.get("log_results") == len(fx.results()) + 1)

total = _total[0]
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
