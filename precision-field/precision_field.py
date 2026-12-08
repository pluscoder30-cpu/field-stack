"""precision, field-converted — GMP + MPFR + MPC's arithmetic model.

The precision floor of the whole stack: arbitrary-precision integers
(GMP mpz/mpn), correctly rounded arbitrary-precision binary floats
(MPFR), and correctly rounded complex arithmetic on top of them
(MPC), ported for real in pure Python (int / fractions.Fraction
underneath) over the field layer v2: payloads land at dynamic 256-bit
addresses, no zero state, dynamic binary waveform, phase-space
records, wave-carrier shapes, coherence vs 0.5618, 356-unit dispatch.

THE NO-ZERO COLLISION (the headline). Stock, zero is a working state
in all three libraries, in three different costumes:

* GMP mpz: zero is `_mp_size == 0` — the *limb count itself* is zero
  (gmp-h.in, __mpz_struct: "abs(_mp_size) is the number of limbs";
  sign rides in the sign of that same count).
* GMP mpf / MPFR: zero is a magic exponent. MPFR's __mpfr_struct
  holds `_mpfr_exp == __MPFR_EXP_ZERO` (= 0 - __MPFR_EXP_MAX), with
  `_mpfr_sign` = +/-1 giving the *signed* zeros +0 / -0; NaN and Inf
  are the neighbouring sentinels 1-MAX and 2-MAX.
* MPC: a complex zero is two MPFR signed zeros paired.

In the field build none of those encodings exists. There is no zero
limb count field, no zero exponent sentinel, and no limb holding 0
as a value's identity. Zero is represented as a NAMED FORM in the
record's header — form "zero" — together with the sign carried as a
phase of the dynamic binary waveform (low phase = positive,
antiphase = negative). A zero record lands NO magnitude limbs at
all: the magnitude is absent (an empty limb list in the header JSON,
i.e. no magnitude payload), and what makes +0 and -0 different
records is the sign phase, exactly as what makes MPFR's +0/-0
different is its sign field — except here the sign is a waveform
phase, not an integer +/-1 sitting beside a zero count. NaN and Inf
are likewise named forms ("nan", "inf"), not exponent arithmetic.
Regular numbers carry sign phase, precision, exponent (a genuine
exponent of a nonzero value, never a sentinel) and limbs.

Limb layout (cf. catalogue P15's stored-static layout, here the mpz
struct itself): stock mpz is a stored-static record — _mp_alloc,
_mp_size, and a pointer _mp_d to a separately allocated limb array,
believed because it is stored. The field record keeps the portable
content (sign, limbs, little-endian, base 2**64 as on 64-bit GMP)
inside ONE landed payload whose identity is its dynamic address;
trust is recomputed live agreement (verify_address), not the stored
pointer. LIMB_BITS = 64 matches mp_limb_t on the 64-bit hosts GMP's
assembly trees target.

Ported surface (and only this — README names the rest):
* mpz: construction from int / from limbs, limbs_of, add, sub, mul
  (schoolbook, limb by limb), divmod (truncated, GMP's mpz_tdiv
  shape: q truncates toward zero, r takes the dividend's sign),
  neg, abs, cmp.
* mpfr: construction from a Fraction at a precision with a rounding
  mode, add, mul — exact result computed as a Fraction, then rounded
  ONCE to the target precision (correct rounding, MPFR's contract),
  with MPFR's ternary return (0 exact, +1/-1: the rounded value is
  above/below the exact value). Modes: RNDN (nearest, ties to even),
  RNDZ, RNDU, RNDD. Signed zeros, Inf, NaN as named forms.
* mpc: construction from two Fractions, add, mul — each component
  computed exactly, then rounded once per component (MPC's paired
  rounding modes), ternary pair returned.

NOT stock interop: no libgmp/libmpfr/libmpc ABI, no C structs, no
mpz_t/mpfr_t/mpc_t binary layout. The Python int/Fraction arithmetic
underneath is the sandbox stand-in for field execution.
"""

from __future__ import annotations

import json
from fractions import Fraction

from field_layer import default_space, waveform_bits, waveform_phases

LIMB_BITS = 64
LIMB_BASE = 1 << LIMB_BITS
LIMB_MASK = LIMB_BASE - 1

RNDN, RNDZ, RNDU, RNDD = "RNDN", "RNDZ", "RNDU", "RNDD"
_MODES = (RNDN, RNDZ, RNDU, RNDD)


# --------------------------------------------------------------------------
# record plumbing
# --------------------------------------------------------------------------

def _land(name: str, record: dict) -> str:
    payload = json.dumps(record, sort_keys=True).encode("utf-8")
    return default_space().land(name, payload)


def _resolve(address: str) -> dict:
    return json.loads(default_space().resolve(address).decode("utf-8"))


def _sign_phases(sign: int) -> list[float]:
    """Sign as the dynamic binary waveform: +1 low phase, -1 antiphase."""
    return [round(p, 12) for p in waveform_phases([0 if sign > 0 else 1])]


def _sign_of(record: dict) -> int:
    bits = waveform_bits(record["sign_phases"])
    return 1 if bits[0] == 0 else -1


def _int_to_limbs(n: int) -> list[int]:
    """Little-endian base-2**64 limbs of a non-negative int; [] iff n==0
    (no magnitude — the caller represents zero by form, never by a
    zero limb or a zero count stored as data)."""
    limbs = []
    while n > 0:
        limbs.append(n & LIMB_MASK)
        n >>= LIMB_BITS
    return limbs


def _limbs_to_int(limbs) -> int:
    n = 0
    for limb in reversed(limbs):
        n = (n << LIMB_BITS) | limb
    return n


# --------------------------------------------------------------------------
# GMP mpz — multi-precision integers on limbs
# --------------------------------------------------------------------------

def land_mpz(name: str, value: int) -> str:
    if value == 0:
        # No _mp_size==0: zero is the named form + sign phase (+0 only;
        # GMP mpz has no negative zero — that asymmetry is GMP's own).
        rec = {"kind": "mpz", "form": "zero", "sign_phases": _sign_phases(1),
               "limbs": []}
    else:
        rec = {"kind": "mpz", "form": "regular",
               "sign_phases": _sign_phases(1 if value > 0 else -1),
               "limbs": _int_to_limbs(abs(value))}
    return _land(name, rec)


def land_mpz_limbs(name: str, sign: int, limbs) -> str:
    limbs = list(limbs)
    while limbs and limbs[-1] == 0:
        limbs.pop()  # trailing zero limbs are padding, not data (GMP trims too)
    if not limbs:
        return land_mpz(name, 0)
    rec = {"kind": "mpz", "form": "regular",
           "sign_phases": _sign_phases(sign), "limbs": limbs}
    return _land(name, rec)


def mpz_record(address: str) -> dict:
    rec = _resolve(address)
    assert rec["kind"] == "mpz", rec
    return rec


def limbs_of(address: str) -> list[int]:
    return list(mpz_record(address)["limbs"])


def mpz_to_int(address: str) -> int:
    rec = mpz_record(address)
    if rec["form"] == "zero":
        return 0
    return _sign_of(rec) * _limbs_to_int(rec["limbs"])


def _limbs_add(a, b):
    out, carry = [], 0
    for i in range(max(len(a), len(b))):
        s = carry + (a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0)
        out.append(s & LIMB_MASK)
        carry = s >> LIMB_BITS
    if carry:
        out.append(carry)
    return out


def _limbs_sub(a, b):
    """a - b for a >= b (magnitudes), limb by limb with borrow."""
    out, borrow = [], 0
    for i in range(len(a)):
        d = a[i] - (b[i] if i < len(b) else 0) - borrow
        if d < 0:
            d += LIMB_BASE
            borrow = 1
        else:
            borrow = 0
        out.append(d)
    while out and out[-1] == 0:
        out.pop()
    return out


def _limbs_cmp(a, b):
    if len(a) != len(b):
        return 1 if len(a) > len(b) else -1
    for x, y in zip(reversed(a), reversed(b)):
        if x != y:
            return 1 if x > y else -1
    return 0


def mpz_add(name, a_addr, b_addr):
    a, b = mpz_record(a_addr), mpz_record(b_addr)
    if a["form"] == "zero":
        return land_mpz(name, mpz_to_int(b_addr))
    if b["form"] == "zero":
        return land_mpz(name, mpz_to_int(a_addr))
    sa, sb = _sign_of(a), _sign_of(b)
    if sa == sb:
        return land_mpz_limbs(name, sa, _limbs_add(a["limbs"], b["limbs"]))
    c = _limbs_cmp(a["limbs"], b["limbs"])
    if c == 0:
        return land_mpz(name, 0)
    if c > 0:
        return land_mpz_limbs(name, sa, _limbs_sub(a["limbs"], b["limbs"]))
    return land_mpz_limbs(name, sb, _limbs_sub(b["limbs"], a["limbs"]))


def mpz_neg(name, a_addr):
    v = mpz_to_int(a_addr)
    return land_mpz(name, -v)


def mpz_sub(name, a_addr, b_addr):
    return mpz_add(name, a_addr, mpz_neg(name + ":neg", b_addr))


def mpz_mul(name, a_addr, b_addr):
    """Schoolbook limb multiplication, carry propagated per limb —
    the portable model of mpn_mul_1 / mpn_mul_n's arithmetic (the 908
    per-arch assembly files that implement it are omitted by name)."""
    a, b = mpz_record(a_addr), mpz_record(b_addr)
    if a["form"] == "zero" or b["form"] == "zero":
        return land_mpz(name, 0)
    out = [0] * (len(a["limbs"]) + len(b["limbs"]))
    for i, x in enumerate(a["limbs"]):
        carry = 0
        for j, y in enumerate(b["limbs"]):
            t = out[i + j] + x * y + carry
            out[i + j] = t & LIMB_MASK
            carry = t >> LIMB_BITS
        k = i + len(b["limbs"])
        while carry:
            t = out[k] + carry
            out[k] = t & LIMB_MASK
            carry = t >> LIMB_BITS
            k += 1
    return land_mpz_limbs(name, _sign_of(a) * _sign_of(b), out)


def mpz_divmod(name, a_addr, b_addr):
    """Truncated division (mpz_tdiv_qr shape): q toward zero, r with
    the dividend's sign. Underneath: Python ints (the field stand-in);
    the hand-worked check cases are limb-level in the check script."""
    x, y = mpz_to_int(a_addr), mpz_to_int(b_addr)
    if y == 0:
        raise ZeroDivisionError("mpz division by zero (GMP raises SIGFPE; "
                                "the field build raises, it does not land a value)")
    q = abs(x) // abs(y)
    if (x < 0) != (y < 0):
        q = -q
    r = x - q * y
    return land_mpz(name + ":q", q), land_mpz(name + ":r", r)


def mpz_cmp(a_addr, b_addr) -> int:
    x, y = mpz_to_int(a_addr), mpz_to_int(b_addr)
    return (x > y) - (x < y)


# --------------------------------------------------------------------------
# MPFR — correctly rounded binary floats at a precision
# --------------------------------------------------------------------------
# A regular value is  sign * sig * 2**(exp - prec + 1)  with sig an
# integer of exactly `prec` bits, 2**(prec-1) <= sig < 2**prec
# (normalized, MPFR-style). sig is carried as limbs (base 2**64).

def _round_fraction(fr: Fraction, prec: int, mode: str, sign_hint: int = 1):
    """Round an exact Fraction once to `prec` significand bits.

    Returns (form, sign, sig, exp, ternary): ternary 0 iff exact,
    else +1 if the rounded magnitude-times-sign value is greater
    than the exact value, -1 if less (MPFR's ternary convention,
    applied to the signed result). Digit reasoning: the exact value
    is scaled so its significand is an integer plus a remainder —
    kept bits, then the guard bit, then the sticky OR of the rest;
    RNDN decides by guard/sticky, ties (guard 1, sticky 0) to even.
    """
    if fr == 0:
        return ("zero", sign_hint, 0, 0, 0)
    sign = 1 if fr > 0 else -1
    a = abs(fr)
    # exponent: a = m * 2**exp with 1 <= m < 2  ->  m's top bit at exp
    exp = a.numerator.bit_length() - a.denominator.bit_length()
    # adjust: scale so that floor check holds
    def scaled(e):
        return a / Fraction(2) ** e  # in [1,2) iff e correct
    while scaled(exp) >= 2:
        exp += 1
    while scaled(exp) < 1:
        exp -= 1
    m = scaled(exp)  # [1, 2)
    # significand at prec bits: value = sig_exact * 2**(exp-prec+1)
    sig_exact = m * (1 << (prec - 1))  # Fraction in [2**(prec-1), 2**prec)
    kept = sig_exact.numerator // sig_exact.denominator
    rem = sig_exact - kept  # in [0,1): guard+sticky live here
    if rem == 0:
        sig, tern_mag = kept, 0
    else:
        guard = rem >= Fraction(1, 2)
        sticky = rem > Fraction(1, 2)
        if mode == RNDN:
            up = sticky or (guard and (kept % 2 == 1))
        elif mode == RNDZ:
            up = False
        elif mode == RNDU:
            up = sign > 0
        elif mode == RNDD:
            up = sign < 0
        else:
            raise ValueError(f"unknown rounding mode {mode!r}")
        sig = kept + 1 if up else kept
        tern_mag = 1 if up else -1  # relative to magnitude
    if sig == (1 << prec):  # rounding carried out of the top bit
        sig >>= 1
        exp += 1
    ternary = 0 if tern_mag == 0 else (tern_mag if sign > 0 else -tern_mag)
    return ("regular", sign, sig, exp, ternary)


def _mpfr_record(name, prec, form, sign, sig=0, exp=0):
    rec = {"kind": "mpfr", "form": form, "prec": prec,
           "sign_phases": _sign_phases(sign),
           "limbs": _int_to_limbs(sig) if form == "regular" else [],
           "exp": exp if form == "regular" else None}
    return _land(name, rec)


def land_mpfr(name: str, value: Fraction, prec: int, mode: str = RNDN):
    form, sign, sig, exp, tern = _round_fraction(Fraction(value), prec, mode)
    return _mpfr_record(name, prec, form, sign, sig, exp), tern


def land_mpfr_zero(name: str, sign: int, prec: int):
    """A signed zero: named form + sign phase, no limbs, no exponent.
    This is the field replacement for MPFR's _mpfr_exp==__MPFR_EXP_ZERO
    with _mpfr_sign=+/-1."""
    return _mpfr_record(name, prec, "zero", sign)


def land_mpfr_inf(name: str, sign: int, prec: int):
    return _mpfr_record(name, prec, "inf", sign)


def land_mpfr_nan(name: str, prec: int):
    return _mpfr_record(name, prec, "nan", 1)


def mpfr_record(address):
    rec = _resolve(address)
    assert rec["kind"] == "mpfr", rec
    return rec


def mpfr_to_fraction(address) -> Fraction:
    rec = mpfr_record(address)
    if rec["form"] == "zero":
        return Fraction(0)
    if rec["form"] != "regular":
        raise ValueError(f"mpfr {rec['form']} has no Fraction value")
    sig = _limbs_to_int(rec["limbs"])
    prec = rec["prec"]
    v = Fraction(sig) * Fraction(2) ** (rec["exp"] - prec + 1)
    return v if _sign_of(rec) > 0 else -v


def mpfr_sign(address) -> int:
    return _sign_of(mpfr_record(address))


def _mpfr_op(name, a_addr, b_addr, prec, mode, op):
    a, b = mpfr_record(a_addr), mpfr_record(b_addr)
    if a["form"] == "nan" or b["form"] == "nan":
        return land_mpfr_nan(name, prec), 0
    if a["form"] == "inf" or b["form"] == "inf":
        # only the cases with an unambiguous sign are modelled here;
        # inf + -inf and inf * 0 are NaN, as in MPFR
        if op == "add" and a["form"] == "inf" and b["form"] == "inf" \
                and _sign_of(a) != _sign_of(b):
            return land_mpfr_nan(name, prec), 0
        if op == "mul" and (a["form"] == "zero" or b["form"] == "zero"):
            return land_mpfr_nan(name, prec), 0
        s = _sign_of(a if a["form"] == "inf" else b)
        if op == "mul":
            s = _sign_of(a) * _sign_of(b)
        return land_mpfr_inf(name, s, prec), 0
    fa = mpfr_to_fraction(a_addr) if a["form"] != "zero" else Fraction(0)
    fb = mpfr_to_fraction(b_addr) if b["form"] != "zero" else Fraction(0)
    exact = fa + fb if op == "add" else fa * fb
    if exact == 0:
        # MPFR: x + (-x) = +0 in RNDN; -0 + -0 = -0. Modelled: sum of
        # two signed zeros keeps the common sign; cancellation gives +0
        # under RNDN/RNDU, -0 under RNDD.
        if a["form"] == "zero" and b["form"] == "zero" \
                and _sign_of(a) == _sign_of(b):
            s = _sign_of(a)
        else:
            s = -1 if mode == RNDD else 1
        return land_mpfr_zero(name, s, prec), 0
    form, sign, sig, exp, tern = _round_fraction(exact, prec, mode)
    return _mpfr_record(name, prec, form, sign, sig, exp), tern


def mpfr_add(name, a_addr, b_addr, prec, mode=RNDN):
    return _mpfr_op(name, a_addr, b_addr, prec, mode, "add")


def mpfr_mul(name, a_addr, b_addr, prec, mode=RNDN):
    return _mpfr_op(name, a_addr, b_addr, prec, mode, "mul")


# --------------------------------------------------------------------------
# MPC — complex on two MPFR components
# --------------------------------------------------------------------------

def land_mpc(name, re: Fraction, im: Fraction, prec_re: int, prec_im: int,
             mode_re=RNDN, mode_im=RNDN):
    re_addr, t_re = land_mpfr(name + ":re", re, prec_re, mode_re)
    im_addr, t_im = land_mpfr(name + ":im", im, prec_im, mode_im)
    rec = {"kind": "mpc", "re": re_addr, "im": im_addr,
           "prec_re": prec_re, "prec_im": prec_im}
    return _land(name, rec), (t_re, t_im)


def mpc_record(address):
    rec = _resolve(address)
    assert rec["kind"] == "mpc", rec
    return rec


def mpc_to_pair(address):
    rec = mpc_record(address)
    return mpfr_to_fraction(rec["re"]), mpfr_to_fraction(rec["im"])


def mpc_add(name, a_addr, b_addr, prec_re, prec_im, mode_re=RNDN, mode_im=RNDN):
    a, b = mpc_record(a_addr), mpc_record(b_addr)
    re_addr, t_re = mpfr_add(name + ":re", a["re"], b["re"], prec_re, mode_re)
    im_addr, t_im = mpfr_add(name + ":im", a["im"], b["im"], prec_im, mode_im)
    rec = {"kind": "mpc", "re": re_addr, "im": im_addr,
           "prec_re": prec_re, "prec_im": prec_im}
    return _land(name, rec), (t_re, t_im)


def mpc_mul(name, a_addr, b_addr, prec_re, prec_im, mode_re=RNDN, mode_im=RNDN):
    """(a+bi)(c+di) = (ac-bd) + (ad+bc)i, each product/sum exact as
    Fractions, each component rounded ONCE at the end (MPC's contract
    for its basic ops, modulo its internal higher-precision path —
    exact-then-round-once is the correctly rounded ideal it targets)."""
    a, b = mpc_record(a_addr), mpc_record(b_addr)
    ar, ai = mpfr_to_fraction(a["re"]), mpfr_to_fraction(a["im"])
    br, bi = mpfr_to_fraction(b["re"]), mpfr_to_fraction(b["im"])
    exact_re = ar * br - ai * bi
    exact_im = ar * bi + ai * br
    re_addr, t_re = land_mpfr(name + ":re", exact_re, prec_re, mode_re)
    im_addr, t_im = land_mpfr(name + ":im", exact_im, prec_im, mode_im)
    rec = {"kind": "mpc", "re": re_addr, "im": im_addr,
           "prec_re": prec_re, "prec_im": prec_im}
    return _land(name, rec), (t_re, t_im)
