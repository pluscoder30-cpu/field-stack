"""GSL — field build core.

Ports a real cross-section of the GNU Scientific Library onto the
v2 field layer (see field_layer.py in this package, byte-identical
to field-layer-v2/field_layer.py, md5 29458ebe5af20dee81f8d09396ff1ad3):

* Special functions: Bessel J0/J1 (gsl_sf_bessel_J0/J1) by their
  defining power series, and the error function (gsl_sf_erf) by its
  defining series / a Simpson evaluation of its defining integral.
* RNG: gsl_rng_minstd — Park & Miller's MINSTD, x_{n+1} = 16807 x_n
  mod (2^31 - 1), exactly as documented in doc/rng.rst of the
  pristine tree ("a = 16807, m = 2^31 - 1 = 2147483647; the seed
  specifies the initial value x_1").
* Least squares: gsl_fit_linear and gsl_fit_mul (fit/linear.c),
  GSL's centred-sum formulas and covariance conventions.
* The error model, re-expressed: GSL's process-global mutable
  handler pointer whose default prints and abort()s (err/error.c)
  becomes landed error records plus a Python exception carrying the
  record's address. Nothing is process-global; nothing aborts.

Every result is landed in the field address space as a JSON payload
(kind-tagged); functions return the record's 256-bit address along
with the values. State (the RNG's) is a landed payload: advancing
the generator lands a NEW state payload — no in-place mutation
(catalogue P23), no stored-static tables (P15).
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space

# ---------------------------------------------------------------------------
# Error model — GSL's codes (err/gsl_errno.h) carried as data, and the
# handler pattern re-expressed (see teardown map).
# ---------------------------------------------------------------------------

GSL_SUCCESS = 0
GSL_EDOM = 1        # input domain error
GSL_ERANGE = 2      # output range error
GSL_EINVAL = 4      # invalid argument supplied by user
GSL_EFAILED = 5     # generic failure
GSL_ESING = 21      # apparent singularity detected
GSL_EDIVERGE = 22   # integral or series is divergent

_STRERROR = {
    GSL_EDOM: "input domain error",
    GSL_ERANGE: "output range error",
    GSL_EINVAL: "invalid argument supplied by user",
    GSL_EFAILED: "generic failure",
    GSL_ESING: "apparent singularity detected",
    GSL_EDIVERGE: "integral or series is divergent",
}


def gsl_strerror(code: int) -> str:
    """gsl_strerror for the codes this build can raise (err/strerror.c)."""
    return _STRERROR.get(code, "unknown error")


class GslError(Exception):
    """A GSL error as a landed record, not an abort.

    Stock GSL: gsl_error() calls the process-global handler; the
    default handler prints to stderr and calls abort() (err/error.c).
    Field build: the error is landed as a payload (reason, code,
    origin) and this exception carries the payload's address, so the
    error is a record in the space — resolvable, verifiable, and
    still there in the next process — instead of a killed process.
    """

    def __init__(self, reason: str, code: int, origin: str):
        self.reason = reason
        self.code = code
        self.origin = origin
        payload = json.dumps(
            {"kind": "gsl_error", "reason": reason, "code": code,
             "strerror": gsl_strerror(code), "origin": origin}
        ).encode("utf-8")
        self.address = default_space().land("gsl_error", payload)
        super().__init__(f"{reason} ({gsl_strerror(code)}, code {code}) "
                         f"[error record {self.address[:12]}...]")


def _land(kind: str, record: dict) -> str:
    record = {"kind": kind, **record}
    return default_space().land(kind, json.dumps(record).encode("utf-8"))


def resolve_record(address: str) -> dict:
    return json.loads(default_space().resolve(address).decode("utf-8"))


# ---------------------------------------------------------------------------
# Special functions (specfunc/)
# ---------------------------------------------------------------------------

def _bessel_j_series(n: int, x: float) -> float:
    """J_n(x) by its defining power series (doc/specfunc-bessel.rst's
    functions; series definition as in Abramowitz & Stegun 9.1.10):

        J_n(x) = sum_k (-1)^k (x/2)^(2k+n) / (k! (k+n)!)

    Terms by recurrence from the k=0 term; summed until the terms no
    longer move the total at double precision. Honest range: the
    checks exercise |x| <= 10, where the series is well-behaved with
    the iteration cap below; beyond the cap the build raises
    GSL_EDIVERGE rather than returning a wrong number.
    """
    term = (x / 2.0) ** n / math.factorial(n)
    total = term
    for k in range(1, 1000):
        term *= -(x * x / 4.0) / (k * (k + n))
        total += term
        if abs(term) < 1e-18 * max(1.0, abs(total)):
            return total
    raise GslError("Bessel series did not converge", GSL_EDIVERGE,
                   "gsl_sf_bessel_Jn")


def bessel_j0(x: float) -> tuple[str, float]:
    """gsl_sf_bessel_J0. Returns (record address, value)."""
    value = _bessel_j_series(0, float(x))
    addr = _land("sf_bessel_j0", {"x": float(x), "value": value})
    return addr, value


def bessel_j1(x: float) -> tuple[str, float]:
    """gsl_sf_bessel_J1. Returns (record address, value)."""
    value = _bessel_j_series(1, float(x))
    addr = _land("sf_bessel_j1", {"x": float(x), "value": value})
    return addr, value


def _erf_series(x: float) -> float:
    """erf(x) = (2/sqrt(pi)) sum_n (-1)^n x^(2n+1) / (n! (2n+1))."""
    term = x
    total = x
    for n in range(1, 1000):
        term *= -x * x / n
        add = term / (2 * n + 1)
        total += add
        if abs(add) < 1e-18 * max(1.0, abs(total)):
            return (2.0 / math.sqrt(math.pi)) * total
    raise GslError("erf series did not converge", GSL_EDIVERGE, "gsl_sf_erf")


def _erf_integral(x: float) -> float:
    """erf(x) by Simpson's rule on its defining integral
    (2/sqrt(pi)) int_0^x exp(-t^2) dt — used for |x| > 2.5, where the
    power series converges slowly. Step 1/4096 per unit interval."""
    sign = 1.0 if x >= 0 else -1.0
    a = abs(x)
    n = max(2, int(a * 4096))
    if n % 2:
        n += 1
    h = a / n
    s = 1.0 + math.exp(-a * a)
    for i in range(1, n):
        t = i * h
        s += (4.0 if i % 2 else 2.0) * math.exp(-t * t)
    return sign * (2.0 / math.sqrt(math.pi)) * s * h / 3.0


def erf(x: float) -> tuple[str, float]:
    """gsl_sf_erf. Returns (record address, value)."""
    x = float(x)
    value = _erf_series(x) if abs(x) <= 2.5 else _erf_integral(x)
    addr = _land("sf_erf", {"x": x, "value": value})
    return addr, value


# ---------------------------------------------------------------------------
# RNG — gsl_rng_minstd (rng/, doc/rng.rst)
# ---------------------------------------------------------------------------

MINSTD_A = 16807
MINSTD_M = 2147483647          # 2^31 - 1


class MinstdRng:
    """Park & Miller MINSTD as GSL documents it: x_{n+1} = (a x_n) mod m,
    a = 16807, m = 2^31 - 1; the seed is the initial value x_1.

    The state is a landed payload. Each draw lands a NEW state
    payload (the previous state remains resolvable at its own
    address — the generator's history is its address chain).
    Seed 0 is refused with GSL_EINVAL: zero does not exist in the
    field model, and 0 is a fixed point of the recurrence anyway
    (stock GSL silently remaps it; the field build says so instead —
    see README).
    """

    def __init__(self, seed: int):
        if not isinstance(seed, int) or not (1 <= seed <= MINSTD_M - 1):
            raise GslError("MINSTD seed must be an integer in [1, 2^31 - 2]",
                           GSL_EINVAL, "gsl_rng_minstd set")
        self._state = seed
        self._draws = 0
        self.state_address = self._land_state()

    def _land_state(self) -> str:
        return _land("rng_minstd_state",
                     {"state": self._state, "draws": self._draws,
                      "a": MINSTD_A, "m": MINSTD_M})

    @classmethod
    def adopt(cls, state_address: str) -> "MinstdRng":
        """Resume a generator from a landed state payload (any process)."""
        rec = resolve_record(state_address)
        if rec.get("kind") != "rng_minstd_state":
            raise GslError("address does not hold an rng_minstd_state record",
                           GSL_EINVAL, "MinstdRng.adopt")
        obj = cls.__new__(cls)
        obj._state = rec["state"]
        obj._draws = rec["draws"]
        obj.state_address = state_address
        return obj

    @property
    def state(self) -> int:
        return self._state

    def get(self) -> int:
        """gsl_rng_get: advance and return the new state."""
        self._state = (MINSTD_A * self._state) % MINSTD_M
        self._draws += 1
        self.state_address = self._land_state()
        return self._state

    def uniform(self) -> float:
        """A draw scaled into (0, 1): state / m, per the recurrence's
        own modulus (the value never sits at either endpoint, because
        the state is never 0 and never m)."""
        return self.get() / MINSTD_M


# ---------------------------------------------------------------------------
# Least squares — gsl_fit_linear / gsl_fit_mul (fit/linear.c)
# ---------------------------------------------------------------------------

def fit_linear(xs, ys) -> tuple[str, dict]:
    """gsl_fit_linear: fit y = c0 + c1 x by GSL's centred-sum formulas.

    Returns (record address, {c0, c1, cov00, cov01, cov11, sumsq}).
    Covariance convention as in fit/linear.c: the covariance matrix
    is scaled by sumsq / (n - 2), the observed variance of the
    residuals.
    """
    xs = [float(v) for v in xs]
    ys = [float(v) for v in ys]
    n = len(xs)
    if n != len(ys) or n < 3:
        raise GslError("fit_linear needs >= 3 paired points",
                       GSL_EINVAL, "gsl_fit_linear")
    m_x = sum(xs) / n
    m_y = sum(ys) / n
    m_dx2 = sum((x - m_x) ** 2 for x in xs)
    m_dxdy = sum((x - m_x) * (y - m_y) for x, y in zip(xs, ys))
    if m_dx2 == 0.0:
        raise GslError("all x values are equal; slope is singular",
                       GSL_ESING, "gsl_fit_linear")
    c1 = m_dxdy / m_dx2
    c0 = m_y - c1 * m_x
    sumsq = sum((y - (c0 + c1 * x)) ** 2 for x, y in zip(xs, ys))
    var = sumsq / (n - 2)
    cov11 = var / m_dx2
    cov01 = -var * m_x / m_dx2
    cov00 = var * (1.0 / n + m_x * m_x / m_dx2)
    result = {"c0": c0, "c1": c1, "cov00": cov00, "cov01": cov01,
              "cov11": cov11, "sumsq": sumsq, "n": n}
    addr = _land("fit_linear", result)
    return addr, result


def fit_mul(xs, ys) -> tuple[str, dict]:
    """gsl_fit_mul: fit y = c1 x (through the origin).

    c1 = sum(xy)/sum(x^2); cov11 scaled by sumsq/(n-1) per
    fit/linear.c's convention for the no-intercept fit.
    Returns (record address, {c1, cov11, sumsq}).
    """
    xs = [float(v) for v in xs]
    ys = [float(v) for v in ys]
    n = len(xs)
    if n != len(ys) or n < 2:
        raise GslError("fit_mul needs >= 2 paired points",
                       GSL_EINVAL, "gsl_fit_mul")
    sxx = sum(x * x for x in xs)
    if sxx == 0.0:
        raise GslError("all x values are zero; fit is singular",
                       GSL_ESING, "gsl_fit_mul")
    c1 = sum(x * y for x, y in zip(xs, ys)) / sxx
    sumsq = sum((y - c1 * x) ** 2 for x, y in zip(xs, ys))
    cov11 = (sumsq / (n - 1)) / sxx
    result = {"c1": c1, "cov11": cov11, "sumsq": sumsq, "n": n}
    addr = _land("fit_mul", result)
    return addr, result
