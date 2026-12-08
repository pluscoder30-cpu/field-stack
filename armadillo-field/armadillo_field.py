"""Armadillo, field-converted — the MATLAB-style matrix API as field records.

Stock Armadillo (15.8.0) is a header-only C++ template skin: `Mat<eT>`
holds a raw column-major buffer in host RAM (its allocator / advanced
constructor can also wrap foreign memory), expression templates
(`Op`/`Glue`/`Proxy`, 362 fn_/op_/glue_ headers) rewrite an expression
tree at compile time, and the leaves of that tree call BLAS/LAPACK
through `wrapper1.cpp`/`wrapper2.cpp` (or a vendored OpenBLAS on
Windows — examples/lib_win64 carries its own libopenblas.dll).

This field version ports the API SURFACE itself — the part that is
Armadillo — for real, in pure Python stdlib, over the field layer v2:

* A `Mat` is a landed field record: header (dtype name, n_rows, n_cols)
  + elements in Armadillo's own COLUMN-MAJOR order, landed at a
  dynamic 256-bit address as it is constructed. There is no buffer to
  own, wrap, or free; resolution by address is the access.
* The MATLAB-style semantics are preserved exactly where they differ
  from naive array code: `*` is MATRIX multiplication, `%` is
  elementwise (Schur) multiplication, `.t()`/trans() transposes,
  `vectorise` walks column-by-column, indexing is (row, col).
* `submat` is a VIEW record: it carries the parent's address plus its
  span; reads resolve the parent, and assignment through the view
  re-lands the parent (a change is a new landing — nothing is mutated
  in place, P23).
* The linear-algebra entry points — solve / inv / det / trace / norm —
  dispatch CONCEPTUALLY to the already-converted BLAS/LAPACK layer
  (the OpenBLAS wave-1 conversion): solve is the gesv-shaped entry
  (LU with partial pivoting), det reads the LU pivots, inv solves
  against the identity. The arithmetic here is the sandbox stand-in
  for that layer's field execution, named as such in the README.
  No numpy, no stock BLAS/LAPACK is imported.

Dtype: float64 only in the ported subset (stock's eT registry — P5 —
spans double/float/int/uint/complex/...; a mismatch or a non-float64
request is an error, never a promotion, P7).

Omitted by name (see README): the full method census beyond this
subset, Cube, SpMat/sparse, field<>, HDF5 and all ARMA file IO,
expression-template machinery as a mechanism, the wrapper/BLAS-LAPACK
link layer, RNG generators, eig/svd/qr/chol and the rest of the
LAPACK-shaped fn_* surface beyond solve/inv/det.
"""

from __future__ import annotations

import json
import math
import struct
from array import array as _py_array

from field_layer import default_space

_DTYPE = "float64"


def _encode(n_rows, n_cols, colmajor_flat) -> bytes:
    header = json.dumps({"dtype": _DTYPE, "n_rows": n_rows, "n_cols": n_cols}).encode("utf-8")
    body = _py_array("d", [float(v) for v in colmajor_flat]).tobytes()
    return struct.pack("<Q", len(header)) + header + body


def _decode(payload: bytes):
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8:8 + hlen].decode("utf-8"))
    vals = _py_array("d")
    vals.frombytes(payload[8 + hlen:])
    return header["n_rows"], header["n_cols"], list(vals)


class Mat:
    """A dense matrix as a field record (Armadillo `mat`)."""

    def __init__(self, rows, space=None):
        rows = [list(r) for r in rows]
        if not rows or not rows[0]:
            raise ValueError("Mat needs at least one non-empty row")
        n = len(rows[0])
        if any(len(r) != n for r in rows):
            raise ValueError("Mat rows must all have the same length")
        self._init_from_rows(rows, space)

    def _init_from_rows(self, rows, space=None):
        self._space = space if space is not None else default_space()
        self.n_rows = len(rows)
        self.n_cols = len(rows[0])
        # Armadillo storage order: column-by-column.
        colmajor = [rows[i][j] for j in range(self.n_cols) for i in range(self.n_rows)]
        self.address = self._space.land(
            f"Mat{self.n_rows}x{self.n_cols}", _encode(self.n_rows, self.n_cols, colmajor)
        )

    @classmethod
    def _from_colmajor(cls, n_rows, n_cols, colmajor, space=None):
        obj = cls.__new__(cls)
        obj._space = space if space is not None else default_space()
        obj.n_rows, obj.n_cols = n_rows, n_cols
        obj.address = obj._space.land(f"Mat{n_rows}x{n_cols}", _encode(n_rows, n_cols, colmajor))
        return obj

    @classmethod
    def from_address(cls, address, space=None):
        sp = space if space is not None else default_space()
        nr, nc, _ = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space, obj.n_rows, obj.n_cols, obj.address = sp, nr, nc, address
        return obj

    # -- element access ---------------------------------------------------
    def _colmajor(self):
        nr, nc, flat = _decode(self._space.resolve(self.address))
        if (nr, nc) != (self.n_rows, self.n_cols):
            raise ValueError("field payload does not match this Mat's header")
        return flat

    def __call__(self, i, j):
        """Armadillo operator(): element (i, j), 0-based."""
        if not (0 <= i < self.n_rows and 0 <= j < self.n_cols):
            raise IndexError(f"({i},{j}) out of bounds for {self.n_rows}x{self.n_cols}")
        return self._colmajor()[j * self.n_rows + i]

    def tolist(self):
        flat = self._colmajor()
        return [[flat[j * self.n_rows + i] for j in range(self.n_cols)] for i in range(self.n_rows)]

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)

    def __repr__(self):
        return f"Mat({self.tolist()!r}, address={self.address[:12]}…)"

    # -- shape ops ----------------------------------------------------------
    def t(self):
        """Armadillo .t(): transpose (a new landed record)."""
        rows = self.tolist()
        return Mat([[rows[i][j] for i in range(self.n_rows)] for j in range(self.n_cols)], space=self._space)

    def row(self, i):
        if not 0 <= i < self.n_rows:
            raise IndexError("row index out of bounds")
        return RowVec([self(i, j) for j in range(self.n_cols)], space=self._space)

    def col(self, j):
        if not 0 <= j < self.n_cols:
            raise IndexError("col index out of bounds")
        return Vec([self(i, j) for i in range(self.n_rows)], space=self._space)

    def submat(self, r1, c1, r2, c2):
        """Armadillo submat: an inclusive-span VIEW record over this Mat."""
        if not (0 <= r1 <= r2 < self.n_rows and 0 <= c1 <= c2 < self.n_cols):
            raise IndexError("submat span out of bounds")
        return SubMat(self, r1, c1, r2, c2)

    def diag(self):
        k = min(self.n_rows, self.n_cols)
        return Vec([self(i, i) for i in range(k)], space=self._space)

    # -- arithmetic: matrix vs elementwise, kept distinct -------------------
    def _same_shape(self, other, op):
        if not isinstance(other, Mat) or (other.n_rows, other.n_cols) != (self.n_rows, self.n_cols):
            raise ValueError(f"{op}: shape mismatch {self.n_rows}x{self.n_cols} vs "
                             f"{getattr(other, 'n_rows', '?')}x{getattr(other, 'n_cols', '?')}")

    def __add__(self, other):
        if isinstance(other, (int, float)):
            return Mat([[v + other for v in r] for r in self.tolist()], space=self._space)
        self._same_shape(other, "+")
        a, b = self.tolist(), other.tolist()
        return Mat([[a[i][j] + b[i][j] for j in range(self.n_cols)] for i in range(self.n_rows)], space=self._space)

    def __sub__(self, other):
        if isinstance(other, (int, float)):
            return Mat([[v - other for v in r] for r in self.tolist()], space=self._space)
        self._same_shape(other, "-")
        a, b = self.tolist(), other.tolist()
        return Mat([[a[i][j] - b[i][j] for j in range(self.n_cols)] for i in range(self.n_rows)], space=self._space)

    def __mul__(self, other):
        """Armadillo *: MATRIX multiplication (or scalar scaling)."""
        if isinstance(other, (int, float)):
            return Mat([[v * other for v in r] for r in self.tolist()], space=self._space)
        if not isinstance(other, Mat) or self.n_cols != other.n_rows:
            raise ValueError(f"*: inner dimensions must agree ({self.n_cols} vs {getattr(other, 'n_rows', '?')})")
        a, b = self.tolist(), other.tolist()
        return Mat([[sum(a[i][k] * b[k][j] for k in range(self.n_cols))
                     for j in range(other.n_cols)] for i in range(self.n_rows)], space=self._space)

    __rmul__ = __mul__

    def schur(self, other):
        """Armadillo % operator: ELEMENTWISE (Schur) multiplication."""
        self._same_shape(other, "%")
        a, b = self.tolist(), other.tolist()
        return Mat([[a[i][j] * b[i][j] for j in range(self.n_cols)] for i in range(self.n_rows)], space=self._space)

    def elem_div(self, other):
        """Armadillo / between matrices: elementwise division."""
        self._same_shape(other, "/")
        a, b = self.tolist(), other.tolist()
        return Mat([[a[i][j] / b[i][j] for j in range(self.n_cols)] for i in range(self.n_rows)], space=self._space)


class Vec(Mat):
    """Armadillo `vec`: a matrix with one column."""

    def __init__(self, values, space=None):
        vals = list(values)
        if not vals:
            raise ValueError("Vec needs at least one element")
        self._init_from_rows([[v] for v in vals], space)

    def to_flat(self):
        return [self(i, 0) for i in range(self.n_rows)]


class RowVec(Mat):
    """Armadillo `rowvec`: a matrix with one row."""

    def __init__(self, values, space=None):
        vals = list(values)
        if not vals:
            raise ValueError("RowVec needs at least one element")
        self._init_from_rows([vals], space)

    def to_flat(self):
        return [self(0, j) for j in range(self.n_cols)]


class SubMat:
    """A submat view: parent address + span. Reads resolve the parent;
    assignment re-lands the parent (no in-place mutation)."""

    def __init__(self, parent: Mat, r1, c1, r2, c2):
        self._parent, self.r1, self.c1, self.r2, self.c2 = parent, r1, c1, r2, c2
        self.n_rows, self.n_cols = r2 - r1 + 1, c2 - c1 + 1

    @property
    def parent_address(self):
        return self._parent.address

    def tolist(self):
        p = self._parent.tolist()
        return [[p[i][j] for j in range(self.c1, self.c2 + 1)] for i in range(self.r1, self.r2 + 1)]

    def to_mat(self):
        return Mat(self.tolist(), space=self._parent._space)

    def assign(self, other: Mat):
        if (other.n_rows, other.n_cols) != (self.n_rows, self.n_cols):
            raise ValueError("submat assignment: shape mismatch")
        rows = self._parent.tolist()
        o = other.tolist()
        for i in range(self.n_rows):
            for j in range(self.n_cols):
                rows[self.r1 + i][self.c1 + j] = o[i][j]
        # The parent becomes a NEW landing; this view follows it.
        new = Mat(rows, space=self._parent._space)
        self._parent.address, self._parent.n_rows, self._parent.n_cols = new.address, new.n_rows, new.n_cols
        return self._parent


# --- constructors in Armadillo's spellings -------------------------------------

def eye(n_rows, n_cols=None, space=None):
    n_cols = n_rows if n_cols is None else n_cols
    return Mat([[1.0 if i == j else 0.0 for j in range(n_cols)] for i in range(n_rows)], space=space)


def zeros(n_rows, n_cols=None, space=None):
    n_cols = n_rows if n_cols is None else n_cols
    return Mat([[0.0] * n_cols for _ in range(n_rows)], space=space)


def ones(n_rows, n_cols=None, space=None):
    n_cols = n_rows if n_cols is None else n_cols
    return Mat([[1.0] * n_cols for _ in range(n_rows)], space=space)


# --- free functions: the fn_* entry points ported ------------------------------

def trans(a: Mat):
    return a.t()


def vectorise(a: Mat):
    """Column-by-column flattening (Armadillo's documented order)."""
    return Vec(a._colmajor(), space=a._space)


def accu(a: Mat):
    return sum(a._colmajor())


def trace(a: Mat):
    if a.n_rows != a.n_cols:
        raise ValueError("trace: matrix must be square")
    return sum(a(i, i) for i in range(a.n_rows))


def sum_(a: Mat, dim=0):
    """Armadillo sum(X): column sums (dim 0); sum(X,1): row sums."""
    rows = a.tolist()
    if dim == 0:
        return RowVec([sum(rows[i][j] for i in range(a.n_rows)) for j in range(a.n_cols)], space=a._space)
    if dim == 1:
        return Vec([sum(r) for r in rows], space=a._space)
    raise ValueError("sum: dim must be 0 or 1")


def max_(a: Mat, dim=0):
    rows = a.tolist()
    if dim == 0:
        return RowVec([max(rows[i][j] for i in range(a.n_rows)) for j in range(a.n_cols)], space=a._space)
    if dim == 1:
        return Vec([max(r) for r in rows], space=a._space)
    raise ValueError("max: dim must be 0 or 1")


def dot(a: Mat, b: Mat):
    fa, fb = a._colmajor(), b._colmajor()
    if len(fa) != len(fb):
        raise ValueError("dot: lengths must agree")
    return sum(x * y for x, y in zip(fa, fb))


def norm(a: Mat, kind="fro"):
    flat = a._colmajor()
    if kind == "fro":
        return math.sqrt(sum(v * v for v in flat))
    if kind == 2:  # vector 2-norm; for a Mat, Armadillo's norm(X,2) is spectral — omitted, see README
        if min(a.n_rows, a.n_cols) != 1:
            raise ValueError("norm(.,2) ported for vectors only; spectral norm omitted by name")
        return math.sqrt(sum(v * v for v in flat))
    raise ValueError(f"norm kind {kind!r} not ported")


def _lu(a: Mat):
    """LU with partial pivoting — the gesv-shaped core (LAPACK layer)."""
    if a.n_rows != a.n_cols:
        raise ValueError("LU: matrix must be square")
    n = a.n_rows
    m = [row[:] for row in a.tolist()]
    perm = list(range(n))
    sign = 1.0
    for k in range(n):
        piv = max(range(k, n), key=lambda i: abs(m[i][k]))
        if m[piv][k] == 0.0:
            raise ValueError("LU: matrix is singular")
        if piv != k:
            m[k], m[piv] = m[piv], m[k]
            perm[k], perm[piv] = perm[piv], perm[k]
            sign = -sign
        for i in range(k + 1, n):
            m[i][k] /= m[k][k]
            f = m[i][k]
            for j in range(k + 1, n):
                m[i][j] -= f * m[k][j]
    return m, perm, sign


def det(a: Mat):
    lu, _perm, sign = _lu(a)
    d = sign
    for i in range(a.n_rows):
        d *= lu[i][i]
    return d


def solve(a: Mat, b: Mat):
    """Armadillo solve(A,B): the gesv entry point over the LU core."""
    lu, perm, _sign = _lu(a)
    n = a.n_rows
    if b.n_rows != n:
        raise ValueError("solve: B must have as many rows as A")
    # Apply the recorded permutation to B, forward-substitute (unit L), back-substitute (U).
    pb = [b.tolist()[perm[i]] for i in range(n)]
    x = [row[:] for row in pb]
    for i in range(n):
        for k in range(i):
            f = lu[i][k]
            for j in range(b.n_cols):
                x[i][j] -= f * x[k][j]
    for i in range(n - 1, -1, -1):
        for k in range(i + 1, n):
            f = lu[i][k]
            for j in range(b.n_cols):
                x[i][j] -= f * x[k][j]
        for j in range(b.n_cols):
            x[i][j] /= lu[i][i]
    return Mat(x, space=a._space)


def inv(a: Mat):
    return solve(a, eye(a.n_rows, space=a._space))


def diagmat(v: Vec):
    n = v.n_rows
    rows = [[0.0] * n for _ in range(n)]
    for i in range(n):
        rows[i][i] = v(i, 0)
    return Mat(rows, space=v._space)
