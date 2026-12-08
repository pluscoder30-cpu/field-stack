"""Eigen — field conversion (dense core).

Ports Eigen's core dense linear algebra for real, once, in pure
Python stdlib on the v2 field layer: matrices/vectors are landed
payloads (JSON records carrying shape + entries), resolved by their
dynamic 256-bit address for every operation. No expression templates,
no fixed-size stack storage, no aligned heap allocation, no per-ISA
packet copies — the silicon apparatus named in the README is gone;
the portable math (LU with partial pivoting as in PartialPivLU,
Householder QR, LDLT, Jacobi symmetric eigendecomposition, and an
SVD-lite via the symmetric eigendecomposition of A^T A) is ported.

All state lives in the field address space (see field_layer.py).
Operations never mutate a landed matrix: a result is a new landing.
"""
from __future__ import annotations

import json
import math

from field_layer import default_space, waveform_phases, waveform_bits


def _land(name, rows):
    payload = json.dumps({"rows": len(rows), "cols": len(rows[0]), "data": rows}).encode()
    return default_space().land(name, payload)


def _resolve(address):
    rec = json.loads(default_space().resolve(address))
    return rec["data"]


class FieldMatrix:
    """A dense matrix record landed in the field address space."""

    def __init__(self, address):
        self.address = address
        rec = json.loads(default_space().resolve(address))
        self.rows, self.cols = rec["rows"], rec["cols"]

    @classmethod
    def land(cls, name, rows):
        rows = [[float(v) for v in r] for r in rows]
        if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError("matrix must be non-empty and rectangular")
        return cls(_land(name, rows))

    @classmethod
    def adopt(cls, address):
        return cls(address)

    def data(self):
        return _resolve(self.address)

    # -- basic ops (Eigen: cwise / arithmetic on DenseBase) ----------------
    def _bin(self, other, op, name):
        a, b = self.data(), other.data()
        if (self.rows, self.cols) != (other.rows, other.cols):
            raise ValueError("dimension mismatch")
        return FieldMatrix.land(name, [[op(x, y) for x, y in zip(ra, rb)] for ra, rb in zip(a, b)])

    def add(self, o): return self._bin(o, lambda x, y: x + y, "matrix-add")
    def sub(self, o): return self._bin(o, lambda x, y: x - y, "matrix-sub")

    def scale(self, s):
        return FieldMatrix.land("matrix-scale", [[s * x for x in r] for r in self.data()])

    def transpose(self):
        a = self.data()
        return FieldMatrix.land("matrix-transpose", [[a[i][j] for i in range(self.rows)] for j in range(self.cols)])

    def matmul(self, o):
        if self.cols != o.rows:
            raise ValueError("dimension mismatch for product")
        a, b = self.data(), o.data()
        return FieldMatrix.land("matrix-product", [
            [sum(a[i][k] * b[k][j] for k in range(self.cols)) for j in range(o.cols)]
            for i in range(self.rows)])

    def trace(self):
        if self.rows != self.cols: raise ValueError("trace needs a square matrix")
        a = self.data(); return sum(a[i][i] for i in range(self.rows))

    def norm(self):
        return math.sqrt(sum(x * x for r in self.data() for x in r))

    def sign_waveform(self):
        """The entry sign pattern carried on the dynamic binary waveform."""
        bits = [1 if x > 0 else 0 for r in self.data() for x in r]
        addr = default_space().land_waveform("matrix-sign-waveform", bits)
        return addr, bits


# --- LU with partial pivoting (Eigen: PartialPivLU) ---------------------------
def lu_partial_pivot(rows):
    """Return (LU combined, perm, sign) — Gaussian elimination with
    partial pivoting, the PartialPivLU factorisation shape."""
    n = len(rows)
    if any(len(r) != n for r in rows): raise ValueError("LU needs a square matrix")
    a = [list(map(float, r)) for r in rows]
    perm = list(range(n)); sign = 1
    for k in range(n):
        piv = max(range(k, n), key=lambda i: abs(a[i][k]))
        if abs(a[piv][k]) == 0.0: raise ValueError("singular matrix")
        if piv != k:
            a[k], a[piv] = a[piv], a[k]; perm[k], perm[piv] = perm[piv], perm[k]; sign = -sign
        for i in range(k + 1, n):
            a[i][k] /= a[k][k]
            f = a[i][k]
            for j in range(k + 1, n): a[i][j] -= f * a[k][j]
    return a, perm, sign


def _lu_solve(lu, perm, b):
    n = len(lu)
    y = [float(b[perm[i]]) for i in range(n)]
    for i in range(n):
        for j in range(i): y[i] -= lu[i][j] * y[j]
    x = list(y)
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, n): x[i] -= lu[i][j] * x[j]
        x[i] /= lu[i][i]
    return x


def solve(matrix: FieldMatrix, rhs) -> list:
    """Solve A x = b (b a vector) or A X = B (B a FieldMatrix)."""
    lu, perm, _ = lu_partial_pivot(matrix.data())
    if isinstance(rhs, FieldMatrix):
        cols = [[rhs.data()[i][j] for i in range(rhs.rows)] for j in range(rhs.cols)]
        sol = [_lu_solve(lu, perm, c) for c in cols]
        return FieldMatrix.land("lu-solve", [[sol[j][i] for j in range(rhs.cols)] for i in range(matrix.rows)])
    return _lu_solve(lu, perm, list(rhs))


def determinant(matrix: FieldMatrix) -> float:
    lu, _, sign = lu_partial_pivot(matrix.data())
    d = float(sign)
    for i in range(len(lu)): d *= lu[i][i]
    return d


def inverse(matrix: FieldMatrix) -> FieldMatrix:
    n = matrix.rows
    ident = FieldMatrix.land("identity", [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)])
    return solve(matrix, ident)


# --- Householder QR (Eigen: HouseholderQR) ------------------------------------
def householder_qr(matrix: FieldMatrix):
    """Return (Q, R) as FieldMatrices with A = Q R, R upper triangular."""
    a = [list(r) for r in matrix.data()]; m, n = matrix.rows, matrix.cols
    q = [[1.0 if i == j else 0.0 for j in range(m)] for i in range(m)]
    for k in range(min(m, n)):
        x = [a[i][k] for i in range(k, m)]
        normx = math.sqrt(sum(v * v for v in x))
        if normx == 0.0: continue
        alpha = -math.copysign(normx, x[0]) if x[0] != 0 else -normx
        v = list(x); v[0] -= alpha
        nv = math.sqrt(sum(t * t for t in v))
        if nv == 0.0: continue
        v = [t / nv for t in v]
        for j in range(k, n):
            s = sum(v[i - k] * a[i][j] for i in range(k, m))
            for i in range(k, m): a[i][j] -= 2.0 * v[i - k] * s
        for i in range(m):
            s = sum(q[i][j] * v[j - k] for j in range(k, m))
            for j in range(k, m): q[i][j] -= 2.0 * s * v[j - k]
    r = [[a[i][j] if j >= i else 0.0 for j in range(n)] for i in range(m)]
    return (FieldMatrix.land("qr-q", q), FieldMatrix.land("qr-r", r))


# --- LDLT (Eigen: LDLT, symmetric positive-definite) ---------------------------
def ldlt(matrix: FieldMatrix):
    """Return (L unit-lower, D diagonal list) with A = L D L^T."""
    a = matrix.data(); n = matrix.rows
    if (n, n) != (matrix.rows, matrix.cols): raise ValueError("LDLT needs square")
    L = [[0.0] * n for _ in range(n)]; D = [0.0] * n
    for j in range(n):
        D[j] = a[j][j] - sum(L[j][k] ** 2 * D[k] for k in range(j))
        if D[j] <= 0.0: raise ValueError("matrix is not positive definite")
        L[j][j] = 1.0
        for i in range(j + 1, n):
            L[i][j] = (a[i][j] - sum(L[i][k] * L[j][k] * D[k] for k in range(j))) / D[j]
    return FieldMatrix.land("ldlt-l", L), D


def ldlt_solve(matrix: FieldMatrix, b) -> list:
    L, D = ldlt(matrix); n = matrix.rows; Lm = L.data()
    y = list(map(float, b))
    for i in range(n):
        for j in range(i): y[i] -= Lm[i][j] * y[j]
    z = [y[i] / D[i] for i in range(n)]
    x = list(z)
    for i in range(n - 1, -1, -1):
        for j in range(i + 1, n): x[i] -= Lm[j][i] * x[j]
    return x


# --- Symmetric eigendecomposition (Eigen: SelfAdjointEigenSolver) -------------
def self_adjoint_eig(matrix: FieldMatrix):
    """Jacobi rotations. Returns (eigenvalues descending, V FieldMatrix
    whose columns are the eigenvectors)."""
    a = [list(r) for r in matrix.data()]; n = matrix.rows
    if matrix.rows != matrix.cols: raise ValueError("eig needs square")
    for i in range(n):
        for j in range(n):
            if abs(a[i][j] - a[j][i]) > 1e-9: raise ValueError("matrix is not symmetric")
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(100):
        off = math.sqrt(sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j))
        if off < 1e-12: break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-14: continue
                theta = 0.5 * math.atan2(2 * a[p][q], a[q][q] - a[p][p]) if a[p][p] != a[q][q] else math.pi / 4
                c, s = math.cos(theta), math.sin(theta)
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq; a[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk; a[q][k] = s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp - s * vkq; v[k][q] = s * vkp + c * vkq
    order = sorted(range(n), key=lambda i: -a[i][i])
    vals = [a[i][i] for i in order]
    V = [[v[r][i] for i in order] for r in range(n)]
    return vals, FieldMatrix.land("eig-vectors", V)


# --- SVD-lite (via SelfAdjointEigenSolver on A^T A, as JacobiSVD reduces to) ---
def svd_lite(matrix: FieldMatrix):
    """Return (singular values descending, U, V) for a small dense matrix.
    Zero singular values (rank deficiency) are reported as values but
    their U columns are left as the zero column of the *host* result —
    never landed as a state; see README scope note."""
    a = matrix.data(); m, n = matrix.rows, matrix.cols
    ata = matrix.transpose().matmul(matrix)
    vals, V = self_adjoint_eig(ata)
    sig = [math.sqrt(max(vv, 0.0)) for vv in vals]
    Vm = V.data()
    U = [[0.0] * n for _ in range(m)]
    for j in range(n):
        if sig[j] > 1e-12:
            for i in range(m):
                U[i][j] = sum(a[i][k] * Vm[k][j] for k in range(n)) / sig[j]
    return sig, FieldMatrix.land("svd-u", U), V
