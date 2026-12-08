"""Wave 8 runnable checks — precision-field (GMP + MPFR + MPC).

Runs the FIELD package only (never imports, executes or builds the
pristine GMP/MPFR/MPC trees; pure Python stdlib + precision_field).
Every expected value is hand-computed in the comments from the
libraries' own documented models (GMP mpz limb model in gmp-h.in,
MPFR correct rounding / ternary / signed zeros, MPC componentwise
rounding), and the limb ops are additionally cross-checked against
Python's independent bigint arithmetic.

Corrections record: none — first run 32/32 PASS, no expectation moved.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
from fractions import Fraction

_TD = tempfile.mkdtemp(prefix="precision-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "precision-field"))

import precision_field as pf
from field_layer import (COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL,
                         default_space, waveform_bits)

B = 1 << 64  # mp_limb_t on 64-bit GMP: LIMB_BITS == 64
failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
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


sp = default_space()

# --- GMP mpz: limb model, hand-worked -------------------------------------
# 2**64 - 1 is one full limb.
a = pf.land_mpz("z:full-limb", B - 1)
check("mpz 2^64-1 is one limb [B-1]", pf.limbs_of(a) == [B - 1])
one = pf.land_mpz("z:one", 1)
s = pf.mpz_add("z:carry", a, one)
# Hand: (B-1) + 1 carries out of limb 0 -> limbs [0, 1], value 2^64.
# (The 0 here is a limb DIGIT inside a two-limb magnitude, as the 0
# digits in decimal 100 — not the zero value.)
check("mpz add carries into a new limb", pf.limbs_of(s) == [0, 1]
      and pf.mpz_to_int(s) == B)
back = pf.mpz_sub("z:borrow", s, one)
check("mpz sub borrows back", pf.limbs_of(back) == [B - 1])
sq = pf.mpz_mul("z:square", a, a)
# Hand: (B-1)^2 = B^2 - 2B + 1 = 1 + (B-2)*B -> limbs [1, B-2].
check("mpz mul (B-1)^2 limbs [1, B-2]",
      pf.limbs_of(sq) == [1, B - 2] and pf.mpz_to_int(sq) == (B - 1) ** 2)
neg = pf.mpz_mul("z:neg-square", pf.land_mpz("z:neg-full", -(B - 1)), a)
check("mpz mul sign", pf.mpz_to_int(neg) == -((B - 1) ** 2)
      and pf.limbs_of(neg) == [1, B - 2])
# Independent cross-check of the schoolbook limb ops against Python ints.
x = pf.land_mpz("z:x", 123456789012345678901234567890)
y = pf.land_mpz("z:y", 98765432109876543210)
check("mpz add/mul cross-check vs Python bigint",
      pf.mpz_to_int(pf.mpz_add("z:xy-add", x, y))
      == 123456789012345678901234567890 + 98765432109876543210
      and pf.mpz_to_int(pf.mpz_mul("z:xy-mul", x, y))
      == 123456789012345678901234567890 * 98765432109876543210)
# divmod, hand: dividend (B-1)^2 + 12345, divisor (B-1):
# (B-1)^2 = (B-1)*(B-1) exactly, and 12345 < B-1, so q = B-1, r = 12345.
d = pf.mpz_add("z:dividend", sq, pf.land_mpz("z:12345", 12345))
q_addr, r_addr = pf.mpz_divmod("z:div", d, a)
check("mpz divmod hand case q=B-1 r=12345",
      pf.mpz_to_int(q_addr) == B - 1 and pf.mpz_to_int(r_addr) == 12345)
# Truncated (GMP mpz_tdiv) vs Python floor: -7 / 2 -> q=-3, r=-1 in GMP;
# Python // would give q=-4, r=+1. This case separates the two.
q2, r2 = pf.mpz_divmod("z:tdiv", pf.land_mpz("z:-7", -7),
                       pf.land_mpz("z:2", 2))
check("mpz tdiv truncates toward zero (-7/2: q=-3 r=-1)",
      pf.mpz_to_int(q2) == -3 and pf.mpz_to_int(r2) == -1)
check("mpz div by zero raises (no value landed)",
      raises(lambda: pf.mpz_divmod("z:bad", a, pf.land_mpz("z:zero2", 0)),
             ZeroDivisionError))
check("mpz cmp", pf.mpz_cmp(x, y) == 1 and pf.mpz_cmp(y, x) == -1
      and pf.mpz_cmp(x, x) == 0)

# --- the no-zero collision: GMP form ---------------------------------------
z = pf.land_mpz("z:zero", 0)
zrec = pf.mpz_record(z)
# Stock mpz zero is _mp_size == 0 (a zero limb COUNT as the value).
# Here: form is the named string "zero", NO limbs are landed, and the
# record carries no size/count field at all.
check("mpz zero: named form, no limbs, no count field",
      zrec["form"] == "zero" and zrec["limbs"] == []
      and not any("size" in k or "count" in k or "alloc" in k
                  for k in zrec)
      and pf.mpz_to_int(z) == 0)
check("mpz zero is add-identity", pf.mpz_to_int(pf.mpz_add("z:zid", z, a)) == B - 1)

# --- MPFR: correct rounding, digit by digit --------------------------------
# Precision 4. Operands, exact at prec 4 (ternary 0 on landing):
#   A = 9/8  = binary 1.001  (sig 1001, exp 0)
#   B = 1/16 = binary 1.000 x 2^-4 (sig 1000, exp -4)
A, tA = pf.land_mpfr("f:A", Fraction(9, 8), 4)
Bv, tB = pf.land_mpfr("f:B", Fraction(1, 16), 4)
check("mpfr operands exact at prec 4", tA == 0 and tB == 0
      and pf.mpfr_to_fraction(A) == Fraction(9, 8))
# TIE case: A + B = 19/16 = binary 1.0011. Aligning at exp 0, the exact
# significand is 10011 (5 bits): kept 1001, guard bit 1, sticky 0 ->
# EXACT TIE between 1.001 (odd last bit) and 1.010 (even last bit).
# Round-to-nearest-EVEN picks 1.010 = 5/4; ternary +1 (rounded > exact).
tie, t_tie = pf.mpfr_add("f:tie", A, Bv, 4, pf.RNDN)
check("mpfr RNDN tie-to-even: 19/16 -> 5/4, ternary +1",
      pf.mpfr_to_fraction(tie) == Fraction(5, 4) and t_tie == 1)
# STICKY case: C = 5/64 = 1.010 x 2^-4 (exact at prec 4).
# A + C = 77/64, significand 1001 with guard 1 AND sticky 1 (77/64 in
# binary is 1.001101: bits below the kept 1001 are 101, not 100) ->
# strictly above the tie -> rounds up to 5/4, ternary +1.
C, _ = pf.land_mpfr("f:C", Fraction(5, 64), 4)
stk, t_stk = pf.mpfr_add("f:sticky", A, C, 4, pf.RNDN)
check("mpfr RNDN sticky (guard+sticky) rounds up: 77/64 -> 5/4",
      pf.mpfr_to_fraction(stk) == Fraction(5, 4) and t_stk == 1)
# ROUND-DOWN case: D = 3/64 = 1.100 x 2^-5 (exact at prec 4).
# A + D = 75/64 = binary 1.001011: guard bit 0 -> rounds down to
# 1001 = 9/8, ternary -1.
D, _ = pf.land_mpfr("f:D", Fraction(3, 64), 4)
dn, t_dn = pf.mpfr_add("f:down", A, D, 4, pf.RNDN)
check("mpfr RNDN guard 0 rounds down: 75/64 -> 9/8, ternary -1",
      pf.mpfr_to_fraction(dn) == Fraction(9, 8) and t_dn == -1)
# Directed modes on the tie case separate from RNDN:
tz, t_tz = pf.mpfr_add("f:tie-rz", A, Bv, 4, pf.RNDZ)
tu, t_tu = pf.mpfr_add("f:tie-ru", A, Bv, 4, pf.RNDU)
td, t_td = pf.mpfr_add("f:tie-rd", A, Bv, 4, pf.RNDD)
check("mpfr RNDZ/RNDD on +tie -> 9/8; RNDU -> 5/4",
      pf.mpfr_to_fraction(tz) == Fraction(9, 8) and t_tz == -1
      and pf.mpfr_to_fraction(td) == Fraction(9, 8)
      and pf.mpfr_to_fraction(tu) == Fraction(5, 4) and t_tu == 1)
# Negative tie under RNDD: exact -19/16 -> -5/4 (away from zero is
# "down" for negatives), ternary -1 (rounded value < exact value).
nA, _ = pf.land_mpfr("f:-A", Fraction(-9, 8), 4)
nB, _ = pf.land_mpfr("f:-B", Fraction(-1, 16), 4)
nd, t_nd = pf.mpfr_add("f:negtie-rd", nA, nB, 4, pf.RNDD)
check("mpfr RNDD negative tie -> -5/4, ternary -1",
      pf.mpfr_to_fraction(nd) == Fraction(-5, 4) and t_nd == -1)
# Carry out of the significand: 31/16 at prec 4: sig_exact 1111.1 ->
# tie, kept 1111 odd -> up to 10000, which carries: sig 1000, exp 1 -> 2.
carry, t_carry = pf.land_mpfr("f:carry", Fraction(31, 16), 4)
check("mpfr rounding carries out: 31/16 -> 2, ternary +1",
      pf.mpfr_to_fraction(carry) == Fraction(2) and t_carry == 1)
# Exact product: (3/2)*(5/4) = 15/8 = 1.111 at prec 4, ternary 0.
p, t_p = pf.mpfr_mul("f:prod",
                     pf.land_mpfr("f:3/2", Fraction(3, 2), 4)[0],
                     pf.land_mpfr("f:5/4", Fraction(5, 4), 4)[0], 4)
check("mpfr mul exact: 3/2 * 5/4 = 15/8, ternary 0",
      pf.mpfr_to_fraction(p) == Fraction(15, 8) and t_p == 0)

# --- MPFR signed zeros / Inf / NaN: named forms, not exponent sentinels ----
zp = pf.land_mpfr_zero("f:+0", 1, 8)
zm = pf.land_mpfr_zero("f:-0", -1, 8)
rp, rm = pf.mpfr_record(zp), pf.mpfr_record(zm)
# Stock: _mpfr_exp == __MPFR_EXP_ZERO (0 - MAX) and _mpfr_sign = +/-1.
# Here: form "zero", exp is None (NO exponent field value at all),
# no limbs, and +0/-0 differ ONLY in the sign waveform phase.
check("mpfr signed zeros: form zero, exp None, no limbs, sign phase differs",
      rp["form"] == rm["form"] == "zero" and rp["exp"] is None
      and rm["exp"] is None and rp["limbs"] == [] and rm["limbs"] == []
      and rp["sign_phases"] != rm["sign_phases"]
      and pf.mpfr_sign(zp) == 1 and pf.mpfr_sign(zm) == -1)
both_neg, _ = pf.mpfr_add("f:-0+-0", zm, zm, 8, pf.RNDN)
mixed, _ = pf.mpfr_add("f:-0++0", zm, zp, 8, pf.RNDN)
check("mpfr -0 + -0 = -0; -0 + +0 = +0 (RNDN)",
      pf.mpfr_sign(both_neg) == -1 and pf.mpfr_record(both_neg)["form"] == "zero"
      and pf.mpfr_sign(mixed) == 1)
inf = pf.land_mpfr_inf("f:+inf", 1, 8)
nan_addr, _ = pf.mpfr_add("f:inf-inf", inf,
                            pf.land_mpfr_inf("f:-inf", -1, 8), 8)
check("mpfr +inf + -inf = nan (named form)",
      pf.mpfr_record(nan_addr)["form"] == "nan"
      and pf.mpfr_record(inf)["exp"] is None)

# --- MPC: complex ops, componentwise correct rounding -----------------------
# Hand: (3 + 2i)(1 - 4i) = 3 - 12i + 2i - 8i^2 = 11 - 10i, exact.
u, _ = pf.land_mpc("c:u", Fraction(3), Fraction(2), 16, 16)
v, _ = pf.land_mpc("c:v", Fraction(1), Fraction(-4), 16, 16)
w, t_w = pf.mpc_mul("c:w", u, v, 16, 16)
check("mpc mul hand case (3+2i)(1-4i) = 11-10i exact",
      pf.mpc_to_pair(w) == (Fraction(11), Fraction(-10)) and t_w == (0, 0))
# Add with the MPFR tie living in the real part, exact imaginary part:
# (9/8 + 1i) + (1/16 - 1i): re -> 5/4 (tie-to-even, ternary +1),
# im -> 0 exactly, landed as the zero FORM (sign + under RNDN).
u2, _ = pf.land_mpc("c:u2", Fraction(9, 8), Fraction(1), 4, 8)
v2, _ = pf.land_mpc("c:v2", Fraction(1, 16), Fraction(-1), 4, 8)
w2, t_w2 = pf.mpc_add("c:w2", u2, v2, 4, 8)
w2rec = pf.mpc_record(w2)
check("mpc add: re tie-to-even 5/4 (ternary +1), im cancels to +0 form",
      pf.mpc_to_pair(w2) == (Fraction(5, 4), Fraction(0))
      and t_w2 == (1, 0)
      and pf.mpfr_record(w2rec["im"])["form"] == "zero"
      and pf.mpfr_sign(w2rec["im"]) == 1)
# Independent cross-check of mpc_mul against Python complex/Fraction:
u3, _ = pf.land_mpc("c:u3", Fraction(7, 8), Fraction(-3, 4), 32, 32)
v3, _ = pf.land_mpc("c:v3", Fraction(5, 16), Fraction(9, 8), 32, 32)
w3, _ = pf.mpc_mul("c:w3", u3, v3, 32, 32)
er = Fraction(7, 8) * Fraction(5, 16) - Fraction(-3, 4) * Fraction(9, 8)
ei = Fraction(7, 8) * Fraction(9, 8) + Fraction(-3, 4) * Fraction(5, 16)
check("mpc mul cross-check vs exact Fraction arithmetic",
      pf.mpc_to_pair(w3) == (er, ei))

# --- field layer gates --------------------------------------------------------
check("address is 256-bit hex", len(a) == 64
      and all(c in "0123456789abcdef" for c in a))
check("dynamic addressing: verify_address recomputes live",
      sp.verify_address(a) and sp.verify_address(tie)
      and sp.verify_address(w))
check("dispatch inside the 356", 0 <= sp.dispatch_unit(a)["unit"]
      < FIELD_UNITS_TOTAL == 356)
# sign carried on the waveform: decode the mpz record's sign phases
bits = waveform_bits(pf.mpz_record(pf.land_mpz("z:negsign", -5))["sign_phases"])
check("sign is a waveform phase (neg = antiphase bit 1)", bits == [1])
check("coherence intact == 1.0 and above threshold",
      sp.coherence(a) == 1.0 and sp.is_coherent(a)
      and COHERENCE_THRESHOLD == 0.5618)

# cross-process persistence gate: values landed here resolve, with the
# same arithmetic meaning, in a fresh process.
child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import precision_field as pf;"
     "print(pf.mpz_to_int(%r)); print(pf.mpfr_to_fraction(%r));"
     "print(pf.mpc_to_pair(%r))" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "..", "..", "..", "precision-field"),
         sq, tie, w)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0
      and child.stdout.splitlines() == [str((B - 1) ** 2), "5/4",
                                        "(Fraction(11, 1), Fraction(-10, 1))"],
      child.stderr.strip()[:160])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
