"""SciPy's scientific layer, re-expressed over the field layer.

Stock SciPy is a Python surface over a mountain of compiled and
vendored substrate: Fortran/C libraries carried in-tree (SuperLU,
ARPACK, PROPACK, QUADPACK, FITPACK, MINPACK, ODEPACK/vode/lsoda,
L-BFGS-B, SLSQP, TNC, COBYLA), compiled Cython/C++ extension modules
per subpackage, and — underneath everything — NumPy arrays, which it
consumes the way LAPACK consumes BLAS: as the layer below, never
reimplemented.

Field version: this build rides the numpy-field conversion exactly
the same way. It does NOT re-convert NumPy. It reuses the numpy-field
payload convention conceptually — a payload is a small header
(encoding name + shape) followed by the values, landed in the one
holographic address space and resolved by its 256-bit address — and
ports a small, honest slice of SciPy's surface on top of it, in pure
Python stdlib:

  optimize  golden-section minimization (scipy.optimize's 'golden'
            method for minimize_scalar): one algorithm, and the
            search interval shrinks by the golden-ratio conjugate —
            phi is native to this routine in the stock library too.
  signal    direct convolution (scipy.signal.convolve, 'full') and
            FIR filtering (scipy.signal.lfilter with a = [1]).
  stats     the normal distribution's pdf/cdf (scipy.stats.norm,
            computed from math.erf — the same error function the
            stock CDF routes to through its special-function layer)
            and descriptive mean/variance/std.
  sparse    a CSR matrix in the shape SuiteSparse made canonical
            (data / indices / indptr as three separate payloads),
            with dense conversion and sparse matrix-vector product
            (scipy.sparse.csr_matrix and its matvec).

Every input and result is landed as a field payload; routines
operate on resolved payloads only. The `*_address` variants return
the result payload's field address; `fetch` resolves any landed
payload back to Python values. Encodings are never promoted (P7):
float64 payloads stay float64 end to end.
"""

from __future__ import annotations

import json
import math

from .field_layer import PHI, default_space

# ---------------------------------------------------------------------------
# Payload convention — the numpy-field shape, reused conceptually.
# A payload is a JSON record: {"record": "payload", "encoding": ...,
# "shape": [...], "data": [...]}. For CSR the three arrays land as
# three payloads under one matrix record (see land_csr).
# ---------------------------------------------------------------------------


def _land(name: str, record: dict) -> str:
    return default_space().land(name, json.dumps(record).encode("utf-8"))


def _resolve(address: str) -> dict:
    return json.loads(default_space().resolve(address).decode("utf-8"))


def _land_values(name: str, flat, shape, encoding: str = "float64") -> str:
    return _land(name, {
        "record": "payload",
        "encoding": encoding,
        "shape": list(shape),
        "data": [float(v) for v in flat] if encoding == "float64" else [int(v) for v in flat],
    })


def fetch(address: str):
    """Resolve a landed values payload back to Python values (nested per shape)."""
    record = _resolve(address)
    if record.get("record") != "payload":
        raise ValueError(f"address {address} is not a values payload")
    flat = record["data"]
    return _nest(list(flat), record["shape"])


def _nest(flat, shape):
    if len(shape) == 1:
        return list(flat)
    n0 = shape[0]
    step = len(flat) // n0
    return [_nest(flat[i * step:(i + 1) * step], shape[1:]) for i in range(n0)]


def _flatten(values):
    if isinstance(values, (list, tuple)) and values and isinstance(values[0], (list, tuple)):
        flat = []
        for row in values:
            flat.extend(row)
        return flat
    return list(values)


# ---------------------------------------------------------------------------
# optimize — golden-section minimization (scipy.optimize.minimize_scalar,
# method='golden'). The stock implementation (_optimize.py) shrinks the
# bracket by invphi = (sqrt(5)-1)/2 — the golden-ratio conjugate. The
# field version keeps that exact iteration; the function itself is a
# Python callable at the API edge (stock SciPy also takes callables),
# while the bracket state and the result land as payloads.
# ---------------------------------------------------------------------------

_INVPHI = (math.sqrt(5.0) - 1.0) / 2.0    # 1/phi — scipy's _golden section ratio
_INVPHI2 = (3.0 - math.sqrt(5.0)) / 2.0   # 1 - 1/phi


def minimize_scalar_golden(fun, bracket, tol: float = 1e-10, maxiter: int = 500):
    """Golden-section minimization over bracket (a, b). Returns (x, f(x)).

    The bracket and the result land as field payloads; the result
    payload's address is on minimize_scalar_golden.last_result_address.
    """
    a, b = float(bracket[0]), float(bracket[1])
    if not a < b:
        raise ValueError("bracket must satisfy a < b")
    _land_values("optimize:bracket", [a, b], (2,))
    h = b - a
    c = a + _INVPHI2 * h
    d = a + _INVPHI * h
    yc = fun(c)
    yd = fun(d)
    for _ in range(maxiter):
        if h <= tol:
            break
        if yc < yd:
            b, d, yd = d, c, yc
            h = _INVPHI * h
            c = a + _INVPHI2 * h
            yc = fun(c)
        else:
            a, c, yc = c, d, yd
            h = _INVPHI * h
            d = a + _INVPHI * h
            yd = fun(d)
    x = (a + b) / 2.0
    fx = fun(x)
    addr = _land_values("optimize:result", [x, fx], (2,))
    minimize_scalar_golden.last_result_address = addr
    return x, fx


minimize_scalar_golden.last_result_address = None


# ---------------------------------------------------------------------------
# signal — direct convolution and FIR filtering.
# Stock: scipy.signal.convolve routes to compiled correlate machinery
# (_sigtoolsmodule.cc) or FFT; lfilter routes to _lfilter.cc over the
# vendored lattice. Field: the defining sums, over resolved payloads.
# ---------------------------------------------------------------------------


def convolve_address(a, b) -> str:
    """Full direct convolution of two 1-D sequences; returns result address.

    out[k] = sum_j a[j] * b[k - j]  — the definition scipy.signal.convolve
    'full' computes.
    """
    fa = [float(v) for v in _flatten(a)]
    fb = [float(v) for v in _flatten(b)]
    if not fa or not fb:
        raise ValueError("convolution inputs must be non-empty")
    _land_values("signal:convolve:in1", fa, (len(fa),))
    _land_values("signal:convolve:in2", fb, (len(fb),))
    out = [0.0] * (len(fa) + len(fb) - 1)
    for j, av in enumerate(fa):
        for k, bv in enumerate(fb):
            out[j + k] += av * bv
    return _land_values("signal:convolve:out", out, (len(out),))


def convolve(a, b):
    return fetch(convolve_address(a, b))


def lfilter_fir_address(b, x) -> str:
    """FIR filtering: y[n] = sum_k b[k] * x[n-k] (scipy.signal.lfilter, a=[1])."""
    fb = [float(v) for v in _flatten(b)]
    fx = [float(v) for v in _flatten(x)]
    if not fb or not fx:
        raise ValueError("filter and signal must be non-empty")
    _land_values("signal:lfilter:b", fb, (len(fb),))
    _land_values("signal:lfilter:x", fx, (len(fx),))
    out = []
    for n in range(len(fx)):
        total = 0.0
        for k in range(min(len(fb), n + 1)):
            total += fb[k] * fx[n - k]
        out.append(total)
    return _land_values("signal:lfilter:out", out, (len(out),))


def lfilter_fir(b, x):
    return fetch(lfilter_fir_address(b, x))


# ---------------------------------------------------------------------------
# stats — normal pdf/cdf and descriptive statistics.
# Stock: scipy.stats.norm.cdf routes through the special-function
# layer (Cephes ndtr, now xsf) — an erf evaluation. Field: math.erf,
# the same mathematics, over landed payloads.
# ---------------------------------------------------------------------------

_SQRT2 = math.sqrt(2.0)
_SQRT2PI = math.sqrt(2.0 * math.pi)


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / _SQRT2PI


def norm_cdf(x: float) -> float:
    """Standard normal CDF: 0.5 * (1 + erf(x / sqrt(2)))."""
    return 0.5 * (1.0 + math.erf(x / _SQRT2))


def norm_cdf_address(values) -> str:
    flat = [float(v) for v in _flatten(values)]
    _land_values("stats:norm_cdf:in", flat, (len(flat),))
    return _land_values("stats:norm_cdf:out", [norm_cdf(v) for v in flat], (len(flat),))


def describe_address(values) -> str:
    """Land a descriptive-stats record: mean, population/sample var, std.

    Population variance divides by n (scipy.stats' ddof=0 default for
    np-style describe here); the record carries both ddof=0 and ddof=1
    variances, named, so nothing is silently unified.
    """
    flat = [float(v) for v in _flatten(values)]
    if not flat:
        raise ValueError("describe needs at least one value")
    _land_values("stats:describe:in", flat, (len(flat),))
    n = len(flat)
    mean = sum(flat) / n
    ss = sum((v - mean) ** 2 for v in flat)
    record = {
        "record": "describe",
        "n": n,
        "mean": mean,
        "var_population_ddof0": ss / n,
        "var_sample_ddof1": (ss / (n - 1)) if n > 1 else None,
        "std_population_ddof0": math.sqrt(ss / n),
    }
    return _land("stats:describe:out", record)


def describe(values) -> dict:
    return _resolve(describe_address(values))


# ---------------------------------------------------------------------------
# sparse — CSR in the SuiteSparse shape.
# A CSR matrix is three arrays — data, indices, indptr — the layout
# SuiteSparse canonicalised and scipy.sparse.csr_matrix carries. In
# the field build the three arrays land as three separate payloads
# and a matrix record holds their addresses: the matrix *is* the
# record, resolved whole by address.
# ---------------------------------------------------------------------------


class CSRMatrix:
    """A landed CSR matrix record. The matrix is its field address."""

    def __init__(self, address: str):
        self.address = address
        record = _resolve(address)
        if record.get("record") != "csr_matrix":
            raise ValueError(f"address {address} is not a csr_matrix record")
        self.shape = tuple(record["shape"])
        self.nnz = record["nnz"]
        self._data_addr = record["data_address"]
        self._indices_addr = record["indices_address"]
        self._indptr_addr = record["indptr_address"]

    @classmethod
    def from_dense(cls, dense) -> "CSRMatrix":
        rows = [list(r) for r in dense]
        if not rows or not rows[0]:
            raise ValueError("dense matrix must be non-empty")
        ncols = len(rows[0])
        if any(len(r) != ncols for r in rows):
            raise ValueError("dense matrix rows must all have the same length")
        data, indices, indptr = [], [], [0]
        for row in rows:
            for j, v in enumerate(row):
                if v != 0:
                    data.append(float(v))
                    indices.append(j)
            indptr.append(len(data))
        rec = {
            "record": "csr_matrix",
            "shape": [len(rows), ncols],
            "nnz": len(data),
            "data_address": _land_values("sparse:csr:data", data, (len(data),)),
            "indices_address": _land_values("sparse:csr:indices", indices,
                                            (len(indices),), encoding="int64"),
            "indptr_address": _land_values("sparse:csr:indptr", indptr,
                                           (len(indptr),), encoding="int64"),
        }
        return cls(_land("sparse:csr:matrix", rec))

    def arrays(self):
        """(data, indices, indptr) resolved from their own payloads."""
        return (fetch(self._data_addr),
                [int(v) for v in fetch(self._indices_addr)],
                [int(v) for v in fetch(self._indptr_addr)])

    def todense(self):
        data, indices, indptr = self.arrays()
        nrows, ncols = self.shape
        dense = [[0.0] * ncols for _ in range(nrows)]
        for i in range(nrows):
            for p in range(indptr[i], indptr[i + 1]):
                dense[i][indices[p]] = data[p]
        return dense

    def matvec_address(self, x) -> str:
        """Sparse matrix-vector product; returns the result payload address."""
        fx = [float(v) for v in _flatten(x)]
        if len(fx) != self.shape[1]:
            raise ValueError(
                f"matvec needs {self.shape[1]} values, got {len(fx)}")
        _land_values("sparse:csr:matvec:in", fx, (len(fx),))
        data, indices, indptr = self.arrays()
        out = []
        for i in range(self.shape[0]):
            total = 0.0
            for p in range(indptr[i], indptr[i + 1]):
                total += data[p] * fx[indices[p]]
            out.append(total)
        return _land_values("sparse:csr:matvec:out", out, (len(out),))

    def matvec(self, x):
        return fetch(self.matvec_address(x))

    def dispatch_unit(self) -> dict:
        return default_space().dispatch_unit(self.address)

    def __repr__(self) -> str:
        return (f"CSRMatrix(shape={self.shape}, nnz={self.nnz}, "
                f"address={self.address[:16]}…)")


# The phi foundation is part of the layer this build rides on; re-export
# the constant so callers can see the ratio the golden section walks by.
GOLDEN_RATIO = PHI
