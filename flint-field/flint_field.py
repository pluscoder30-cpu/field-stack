"""FLINT, field-converted — fast number theory, the portable core.

Stock FLINT (flintlib/flint) is a C library for number theory built
directly on GMP/MPFR limb arithmetic: integers are arrays of machine
limbs (`fmpz` small values inline, large values as limb vectors),
polynomials are coefficient vectors with an explicit alloc/length
header mutated in place, arithmetic dispatches among algorithm
variants (classical / Karatsuba / FFT multiplication, trial /
Lehman / Pollard-rho / ECM / MPQS factorisation) chosen by limb-size
thresholds probed from the build, and the ball-arithmetic bulk
(arb/acb) carries MPFR precision state through every operation.
See the package README for the replaced/omitted tables.

This field version ports the portable mathematics — the part that
can be stated and checked without limbs — once, in pure Python
stdlib (Python ints are the sandbox stand-in for GMP's bignums;
FLINT itself rides GMP/MPFR, converted in this same wave as the
precision item and referenced, not re-converted), over payloads
landed in Chris Ayotte's field layer v2:

* A **polynomial** is a landed payload (JSON: ring, modulus,
  coefficients low-to-high as decimal strings so big integers
  survive exactly). Its identity is the dynamic 256-bit field
  address assigned as it lands — not its storage, not a pointer.
* **Polynomial arithmetic over Z** (`fmpz_poly` surface): add, mul
  (schoolbook convolution — the classical algorithm FLINT falls
  back to below its thresholds; the Karatsuba/FFT variants are
  omitted by name, see README).
* **Polynomial arithmetic over Z/nZ** (`nmod_poly` surface): add,
  mul with every coefficient reduced mod n.
* **Factorisation / gcd** (`fmpz_factor` / `fmpz_poly` gcd surface):
  integer factorisation by trial division (deterministic, exact at
  the checked scale), and monic polynomial gcd over Q by the
  Euclidean algorithm with exact rational arithmetic.
* **Number-theoretic functions**: primality by deterministic trial
  division, prime enumeration (sieve) and pi(x), and Euler's
  totient from the factorisation.

Every operation resolves its operands by address, computes over the
resolved payloads, and lands its result as a NEW payload — nothing
is mutated in place (stock FLINT mutates coefficient vectors in
place; that is P23, filed in the teardown map). The operation log's
binary state (one bit per landed result: did the operation produce
the zero polynomial / the empty factorisation?) rides the dynamic
binary waveform as a phase track.

THE ZERO POLYNOMIAL, handled honestly: mathematics has a zero
polynomial and this port returns it (as the empty coefficient list
at the API edge, FLINT's length-0 representation). That is a
mathematical value, not a field state: no payload is ever landed
*as* zero — a zero-polynomial result is recorded inside a result
payload that names the operation and its operands, and the field
layer itself keeps no zero phase, zero epoch, or null record.
"""

from __future__ import annotations

import json
import math
from fractions import Fraction

from field_layer import default_space, waveform_bits

# ---------------------------------------------------------------------------
# Polynomial core (pure functions over coefficient sequences, low -> high).
# The zero polynomial is the empty tuple. Trailing zero coefficients are
# always trimmed (FLINT's _fmpz_poly_normalise does the same).
# ---------------------------------------------------------------------------


def _trim(coeffs):
    coeffs = list(coeffs)
    while coeffs and coeffs[-1] == 0:
        coeffs.pop()
    return tuple(coeffs)


def poly_add_z(a, b):
    """fmpz_poly_add: coefficientwise addition over Z."""
    n = max(len(a), len(b))
    out = [(a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0)
           for i in range(n)]
    return _trim(out)


def poly_mul_z(a, b):
    """fmpz_poly_mul (classical): convolution over Z."""
    if not a or not b:
        return ()
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0:
            continue
        for j, y in enumerate(b):
            out[i + j] += x * y
    return _trim(out)


def poly_add_mod(a, b, n):
    """nmod_poly_add: coefficientwise addition mod n."""
    if n < 2:
        raise ValueError("modulus must be >= 2")
    m = max(len(a), len(b))
    out = [((a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0)) % n
           for i in range(m)]
    return _trim(out)


def poly_mul_mod(a, b, n):
    """nmod_poly_mul (classical): convolution with reduction mod n."""
    if n < 2:
        raise ValueError("modulus must be >= 2")
    if not a or not b:
        return ()
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i + j] = (out[i + j] + x * y) % n
    return _trim(out)


def _poly_divmod_q(a, b):
    """Polynomial division over Q (exact Fractions). Returns (q, r)."""
    if not b:
        raise ValueError("division by the zero polynomial")
    a = [Fraction(x) for x in a]
    b = [Fraction(x) for x in b]
    if len(a) < len(b):
        return (), tuple(a)
    q = [Fraction(0)] * (len(a) - len(b) + 1)
    r = a[:]
    lead = b[-1]
    for k in range(len(a) - len(b), -1, -1):
        coeff = r[len(b) - 1 + k] / lead
        q[k] = coeff
        for j in range(len(b)):
            r[j + k] -= coeff * b[j]
    return _trim(q), _trim(r[:len(b) - 1] if len(b) > 1 else r[:0])


def poly_gcd_z(a, b):
    """Monic gcd of two integer polynomials, computed over Q.

    fmpz_poly_gcd returns the gcd over Z (up to unit/content
    conventions); the monic representative over Q is the same
    polynomial whenever the gcd is monic — as in every checked case —
    and is the hand-checkable form. Exact rational arithmetic
    throughout; a non-integral intermediate would be a bug, and the
    final result is required to be integral.
    """
    a = _trim(a)
    b = _trim(b)
    if not a and not b:
        raise ValueError("gcd(0, 0) is undefined")
    if not a:
        a, b = b, a
    while b:
        _, r = _poly_divmod_q(a, b)
        a, b = b, r
    lead = a[-1]
    monic = []
    for x in a:
        v = Fraction(x) / Fraction(lead)
        if v.denominator != 1:
            raise ValueError("monic gcd is not integral for these inputs")
        monic.append(int(v))
    return _trim(monic)


# ---------------------------------------------------------------------------
# Integer factorisation and number-theoretic functions.
# ---------------------------------------------------------------------------


def factor_integer(n):
    """fmpz_factor surface: exact factorisation by trial division.

    Returns (unit, {prime: exponent}) with unit in {+1, -1}.
    Deterministic and exact; at the checked scale trial division is
    the honest algorithm (FLINT's Lehman / Pollard-rho / ECM / MPQS
    machinery for hard composites is omitted by name, see README).
    """
    if n == 0:
        raise ValueError("0 has no prime factorisation")
    unit = 1
    m = n
    if m < 0:
        unit, m = -1, -m
    factors = {}
    d = 2
    while d * d <= m:
        while m % d == 0:
            factors[d] = factors.get(d, 0) + 1
            m //= d
        d += 1 if d == 2 else 2
    if m > 1:
        factors[m] = factors.get(m, 0) + 1
    return unit, factors


def is_prime(n):
    """Deterministic primality by trial division (exact, small scale)."""
    if n < 2:
        return False
    if n in (2, 3):
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    d = 5
    while d * d <= n:
        if n % d == 0 or n % (d + 2) == 0:
            return False
        d += 6
    return True


def primes_upto(n):
    """All primes <= n, by sieve (the prime enumeration surface)."""
    if n < 2:
        return []
    sieve = bytearray([1]) * (n + 1)
    sieve[0] = sieve[1] = 0
    for i in range(2, int(n ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(sieve[i * i::i]))
    return [i for i, v in enumerate(sieve) if v]


def prime_pi(x):
    """pi(x): the number of primes <= x."""
    if x < 2:
        return 0
    return len(primes_upto(int(x)))


def euler_phi(n):
    """Euler's totient from the factorisation: n * prod(1 - 1/p)."""
    if n < 1:
        raise ValueError("totient is defined for n >= 1")
    if n == 1:
        return 1
    _, factors = factor_integer(n)
    result = n
    for p in factors:
        result = result // p * (p - 1)
    return result


def totient_table(limit):
    """[phi(1), phi(2), ..., phi(limit)]."""
    return [euler_phi(n) for n in range(1, limit + 1)]


# ---------------------------------------------------------------------------
# Field wrapper: every value is a landed payload; every operation resolves
# its operands by address and lands a new result payload.
# ---------------------------------------------------------------------------


def _land_json(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldFlint:
    """FLINT's ported surface over the field address space.

    The object holds no arithmetic state — only the address of the
    current operation-log payload. Operands and results are payloads;
    the log payload (re-landed on every operation) names every result
    address in order and carries the op-log waveform address.
    """

    def __init__(self, space_obj=None):
        self.space = space_obj if space_obj is not None else default_space()
        self._log_addr = None

    @classmethod
    def adopt(cls, space_obj, log_address):
        obj = cls(space_obj)
        rec = _resolve_json(space_obj, log_address)
        if rec.get("type") != "op_log":
            raise ValueError("address does not resolve to an op log")
        obj._log_addr = log_address
        return obj

    # -- payload access ------------------------------------------------------

    def land_poly(self, coeffs, ring="Z", modulus=None, name="poly"):
        coeffs = _trim(int(c) for c in coeffs)
        if ring == "Z":
            modulus = None
        elif ring == "Zmod":
            if modulus is None or modulus < 2:
                raise ValueError("Zmod ring needs a modulus >= 2")
            coeffs = _trim(c % modulus for c in coeffs)
        else:
            raise ValueError(f"unknown ring {ring!r}")
        return _land_json(self.space, name, {
            "type": "poly", "ring": ring, "modulus": modulus,
            "coeffs": [str(c) for c in coeffs]})

    def resolve_poly(self, address):
        rec = _resolve_json(self.space, address)
        if rec.get("type") != "poly":
            raise ValueError("address does not resolve to a polynomial")
        return tuple(int(c) for c in rec["coeffs"]), rec["ring"], rec["modulus"]

    def land_integer(self, n, name="integer"):
        return _land_json(self.space, name, {"type": "integer", "value": str(int(n))})

    def resolve_integer(self, address):
        rec = _resolve_json(self.space, address)
        if rec.get("type") != "integer":
            raise ValueError("address does not resolve to an integer")
        return int(rec["value"])

    # -- operation log ---------------------------------------------------------

    def _record(self, result_addr, is_zero_result):
        entries, bits = [], []
        if self._log_addr is not None:
            rec = _resolve_json(self.space, self._log_addr)
            entries = rec["results"]
            phases = json.loads(self.space.resolve(rec["waveform"]).decode("utf-8"))
            bits = waveform_bits(phases)
        entries = entries + [result_addr]
        bits = bits + [1 if is_zero_result else 0]
        wave = self.space.land_waveform("flint_oplog", bits)
        self._log_addr = _land_json(self.space, "op_log", {
            "type": "op_log", "results": entries, "waveform": wave})
        return result_addr

    def log_address(self):
        return self._log_addr

    def log_bits(self):
        if self._log_addr is None:
            return []
        rec = _resolve_json(self.space, self._log_addr)
        phases = json.loads(self.space.resolve(rec["waveform"]).decode("utf-8"))
        return waveform_bits(phases)

    def results(self):
        if self._log_addr is None:
            return []
        return list(_resolve_json(self.space, self._log_addr)["results"])

    # -- polynomial operations (operands and results are addresses) -----------

    def _binary_poly(self, addr_a, addr_b, op):
        a, ring_a, mod_a = self.resolve_poly(addr_a)
        b, ring_b, mod_b = self.resolve_poly(addr_b)
        if ring_a != ring_b or mod_a != mod_b:
            raise ValueError("operands must live in the same ring")
        if ring_a == "Z":
            result = poly_add_z(a, b) if op == "add" else poly_mul_z(a, b)
        else:
            result = (poly_add_mod(a, b, mod_a) if op == "add"
                      else poly_mul_mod(a, b, mod_a))
        out = self.land_poly(result, ring=ring_a, modulus=mod_a,
                             name=f"poly_{op}")
        return self._record(out, len(result) == 0), result

    def add(self, addr_a, addr_b):
        return self._binary_poly(addr_a, addr_b, "add")

    def mul(self, addr_a, addr_b):
        return self._binary_poly(addr_a, addr_b, "mul")

    def gcd(self, addr_a, addr_b):
        a, ring_a, _ = self.resolve_poly(addr_a)
        b, ring_b, _ = self.resolve_poly(addr_b)
        if ring_a != "Z" or ring_b != "Z":
            raise ValueError("ported gcd is over Z")
        result = poly_gcd_z(a, b)
        out = self.land_poly(result, ring="Z", name="poly_gcd")
        return self._record(out, False), result

    # -- integer / number-theoretic operations ---------------------------------

    def factor(self, addr):
        n = self.resolve_integer(addr)
        unit, factors = factor_integer(n)
        out = _land_json(self.space, "factorisation", {
            "type": "factorisation", "of": str(n), "unit": unit,
            "factors": {str(p): e for p, e in sorted(factors.items())}})
        return self._record(out, len(factors) == 0), (unit, factors)

    def prime_pi_of(self, x):
        value = prime_pi(x)
        out = _land_json(self.space, "prime_pi",
                         {"type": "prime_pi", "x": int(x), "value": value})
        return self._record(out, False), value

    def totients(self, limit):
        table = totient_table(limit)
        out = _land_json(self.space, "totient_table",
                         {"type": "totient_table", "limit": int(limit),
                          "values": table})
        return self._record(out, False), table
