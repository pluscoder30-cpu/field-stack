"""The LAPACK factorization core, ported for real on the field layer.

This closes the named omission of the OpenBLAS field conversion
(wave 1): there, all of LAPACK was omitted by name — "`lapack/` (its
own optimised pieces), the vendored `lapack-netlib/` (114,003,710 B —
two-thirds of the clone), `relapack/`, and `interface/lapack/`.
LAPACK is not BLAS." This package is that delta: the factorization
core, riding the BLAS layer the OpenBLAS conversion already ported.

What rides what: stock LAPACK computational routines are built out of
BLAS calls (DGETRF calls IDAMAX/DSCAL/DGER in its unblocked DGETF2
form and DTRSM/DGEMM in its blocked form; DGEQRF calls DLARFG/DLARFB;
the eigensolvers call DDOT/DGEMV over their working vectors). The
field build does the same: the factorizations below are written over
small BLAS-shaped helpers (`_idamax`, `_dscal_inplace`, `_dger_update`,
`_ddot`, `_dnrm2`, triangular-solve helpers in the DTRSM shape) that
are the OpenBLAS-field surface re-expressed on resolved payload rows —
the BLAS conversion itself is not redone here, and no BLAS routine is
re-ported as a deliverable of this package; the deliverable is the
LAPACK layer above it.

Ported surface (double precision, the `d` family):

- `dgetrf` / `dgetrs` — LU factorization with partial pivoting
  (unblocked DGETF2 algorithm shape: IDAMAX pivot search, DSCAL
  multiplier scaling, DGER rank-1 trailing update), then the solve:
  DLASWP row interchanges, unit-lower forward solve, upper back solve
  (the two DTRSM shapes). `info` follows LAPACK: 0, or the 1-based
  step whose pivot was exactly zero.
- `dgeqrf` + explicit Q (DORGQR shape) — Householder QR. DLARFG-shape
  reflector generation; reflectors applied to the trailing submatrix;
  Q then formed explicitly by applying the reflectors to the identity
  in reverse order, and landed as its own payload. NAMED DIVERGENCE:
  stock LAPACK packs the reflectors into A's strict lower triangle
  plus a TAU vector and never forms Q unless DORGQR is called; the
  field build lands the packed form too (reflectors + TAU, so nothing
  is lost) and additionally lands explicit Q and R payloads, because
  in one address space a factor is a payload, not a storage trick.
- `dsyev` — symmetric eigenproblem, all eigenvalues and eigenvectors.
  NAMED ALGORITHM SUBSTITUTION: stock DSYEV reduces to tridiagonal
  form (DSYTRD) and runs QL/QR iteration on it (DSTEQR). The field
  build runs the cyclic Jacobi method instead — the same mathematical
  surface (eigenvalues ascending, orthonormal eigenvector matrix),
  a different road: every off-diagonal annihilation is a rotation,
  and rotations are native to a waveform substrate. The substitution
  is stated here and in the README, never hidden.
- `dgesvd` — singular value decomposition of a small general matrix.
  NAMED ROUTE: stock DGESVD goes through bidiagonalization (DGEBRD)
  + implicit QR (DBDSQR); LAPACK also ships a Jacobi SVD driver
  (DGESVJ). The field build takes the Jacobi road: one-sided Jacobi
  orthogonalizes the columns of A directly (the DGESVJ shape), so
  U, S, VT land without a bidiagonal intermediate.

Everything operates on operands resolved from the field address
space and lands its results as new payloads at 256-bit dynamic
addresses. Indices in IPIV are 1-based, the LAPACK convention, and
steps/epochs in the layer start at 1 — no zero state anywhere.

PURE PYTHON STDLIB ONLY; no import of the pristine clone, no numpy.
The arithmetic is plain Python executed in this sandbox — the sandbox
stand-in for field execution, named as such in the README.
"""

from __future__ import annotations

import math

from .field_layer import default_space
from .operand import FieldOperand, ipiv_vector, resolve_matrix, resolve_vector


# ---------------------------------------------------------------------------
# BLAS-shaped helpers — the already-converted OpenBLAS-field surface,
# ridden here, not re-converted (see module docstring).
# ---------------------------------------------------------------------------

def _idamax(vals) -> int:
    """IDAMAX shape: 0-based index of the largest-magnitude entry."""
    best, bi = -1.0, 0
    for i, v in enumerate(vals):
        if abs(v) > best:
            best, bi = abs(v), i
    return bi


def _ddot(a, b) -> float:
    """DDOT shape."""
    return sum(x * y for x, y in zip(a, b))


def _dnrm2(a) -> float:
    """DNRM2 shape."""
    return math.sqrt(sum(x * x for x in a))


# ---------------------------------------------------------------------------
# LU — DGETRF / DGETRS
# ---------------------------------------------------------------------------

def dgetrf(a_addr, space=None):
    """LU factorization with partial pivoting (DGETRF, unblocked DGETF2 shape).

    Resolves A (m×n), lands the packed LU (multipliers below the
    diagonal, U on and above it — the stock storage, kept because it
    is the factorization's identity, not a memory trick), the IPIV
    pivot vector (1-based, int64 payload), and returns
    (lu_operand, ipiv_operand, info).
    """
    sp = space if space is not None else default_space()
    rows, (m, n) = resolve_matrix(a_addr, sp)
    a = [list(r) for r in rows]
    k = min(m, n)
    ipiv = []
    info = 0
    for j in range(k):
        # IDAMAX over the active column, rows j..m-1 (partial pivoting)
        p = j + _idamax([a[i][j] for i in range(j, m)])
        ipiv.append(p + 1)  # 1-based, the LAPACK convention
        if a[p][j] == 0.0:
            if info == 0:
                info = j + 1
            continue
        if p != j:
            a[j], a[p] = a[p], a[j]
        # DSCAL shape: multipliers below the pivot
        inv = 1.0 / a[j][j]
        for i in range(j + 1, m):
            a[i][j] *= inv
        # DGER shape: rank-1 trailing update
        for i in range(j + 1, m):
            lij = a[i][j]
            if lij != 0.0:
                for jj in range(j + 1, n):
                    a[i][jj] -= lij * a[j][jj]
    lu = FieldOperand([v for r in a for v in r], (m, n), "float64", sp)
    piv = ipiv_vector(ipiv, sp)
    return lu, piv, info


def dgetrs(lu_addr, ipiv_addr, b_addr, space=None):
    """Solve A·X = B from the DGETRF factors (DGETRS shape, TRANS='N').

    DLASWP row interchanges applied to B in factorization order, then
    the two triangular solves (DTRSM shapes): unit-lower forward,
    upper back. B may carry several right-hand sides (m×nrhs).
    """
    sp = space if space is not None else default_space()
    lu_rows, (m, n) = resolve_matrix(lu_addr, sp)
    if m != n:
        raise ValueError(f"DGETRS needs a square LU, got {(m, n)}")
    piv, piv_dtype = resolve_vector(ipiv_addr, sp)
    if piv_dtype != "int64":
        raise ValueError("IPIV operand must be an int64 pivot payload")
    b_rows, b_shape = resolve_matrix(b_addr, sp)
    b_was_vector = len(b_shape) == 1
    if b_was_vector:
        b_rows = [[v] for v in b_rows[0]]
        mb, nrhs = b_shape[0], 1
    else:
        mb, nrhs = b_shape
    if mb != m:
        raise ValueError(f"B has {mb} rows, LU is {m}x{n}")
    x = [list(r) for r in b_rows]
    # DLASWP shape: apply the interchanges in order
    for j, p in enumerate(piv):
        p0 = int(p) - 1
        if p0 != j:
            x[j], x[p0] = x[p0], x[j]
    # forward solve, unit lower L (DTRSM side=L, uplo=L, diag=U shape)
    for i in range(m):
        for jj in range(nrhs):
            s = x[i][jj]
            for t in range(i):
                s -= lu_rows[i][t] * x[t][jj]
            x[i][jj] = s
    # back solve, upper U (DTRSM side=L, uplo=U, diag=N shape)
    for i in range(m - 1, -1, -1):
        d = lu_rows[i][i]
        if d == 0.0:
            raise ValueError(f"singular U: zero diagonal at step {i + 1}")
        for jj in range(nrhs):
            s = x[i][jj]
            for t in range(i + 1, n):
                s -= lu_rows[i][t] * x[t][jj]
            x[i][jj] = s / d
    if b_was_vector:
        return FieldOperand([r[0] for r in x], (m,), "float64", sp)
    return FieldOperand([v for r in x for v in r], (m, nrhs), "float64", sp)


# ---------------------------------------------------------------------------
# QR — DGEQRF + DORGQR (explicit Q landed)
# ---------------------------------------------------------------------------

def _dlarfg(alpha, tail):
    """DLARFG shape: Householder reflector for [alpha; tail].

    Returns (beta, tau, v_tail) with v = (1, v_tail), so that
    H·[alpha; tail] = [beta; 0], H = I - tau·v·vᵀ.
    """
    norm_tail = _dnrm2(tail)
    if norm_tail == 0.0:
        return alpha, 0.0, [0.0] * len(tail)
    beta = -math.copysign(math.hypot(alpha, norm_tail), alpha if alpha != 0.0 else 1.0)
    tau = (beta - alpha) / beta
    denom = alpha - beta
    return beta, tau, [v / denom for v in tail]


def dgeqrf(a_addr, space=None):
    """Householder QR (DGEQRF) with Q formed explicitly (DORGQR shape).

    Lands four payloads and returns them in a dict:
      "packed" — the stock LAPACK storage: R on/above the diagonal,
                 reflector vectors in the strict lower triangle;
      "tau"    — the TAU vector (float64 payload);
      "q"      — the explicit m×m Q (the full DORGQR product);
      "r"      — the explicit m×n R, upper trapezoidal.
    """
    sp = space if space is not None else default_space()
    rows, (m, n) = resolve_matrix(a_addr, sp)
    a = [list(r) for r in rows]
    k = min(m, n)
    taus = []
    reflectors = []  # (j, v) with v of length m-j, v[0] == 1
    for j in range(k):
        alpha = a[j][j]
        tail = [a[i][j] for i in range(j + 1, m)]
        beta, tau, v_tail = _dlarfg(alpha, tail)
        v = [1.0] + v_tail
        reflectors.append((j, v))
        taus.append(tau)
        # apply H to the trailing submatrix (DLARF shape)
        if tau != 0.0:
            for jj in range(j + 1, n):
                w = tau * sum(v[i - j] * a[i][jj] for i in range(j, m))
                if w != 0.0:
                    for i in range(j, m):
                        a[i][jj] -= w * v[i - j]
        a[j][j] = beta
        for i in range(j + 1, m):
            a[i][j] = v_tail[i - j - 1]
    packed = FieldOperand([v for r in a for v in r], (m, n), "float64", sp)
    tau_op = FieldOperand(taus, (len(taus),), "float64", sp)
    # DORGQR shape: apply the reflectors to the identity, last first
    q = [[1.0 if i == jj else 0.0 for jj in range(m)] for i in range(m)]
    for j, v in reversed(reflectors):
        tau = taus[j]
        if tau == 0.0:
            continue
        for jj in range(m):
            w = tau * sum(v[i - j] * q[i][jj] for i in range(j, m))
            if w != 0.0:
                for i in range(j, m):
                    q[i][jj] -= w * v[i - j]
    q_op = FieldOperand([v for r in q for v in r], (m, m), "float64", sp)
    r_rows = [
        [a[i][jj] if jj >= i else 0.0 for jj in range(n)] for i in range(m)
    ]
    r_op = FieldOperand([v for r in r_rows for v in r], (m, n), "float64", sp)
    return {"packed": packed, "tau": tau_op, "q": q_op, "r": r_op}


# ---------------------------------------------------------------------------
# Symmetric eigenproblem — DSYEV (cyclic Jacobi road; see docstring)
# ---------------------------------------------------------------------------

def dsyev(a_addr, space=None, tol=1e-14, max_sweeps=100):
    """All eigenvalues/vectors of a symmetric matrix (DSYEV shape, JOBZ='V').

    Cyclic Jacobi: sweeps of (p, q) rotations annihilate each
    off-diagonal in turn until the off-diagonal mass is below `tol`
    relative to the diagonal mass. Returns (w_operand, z_operand)
    with eigenvalues ascending (the DSYEV order) and Z's columns the
    matching orthonormal eigenvectors.
    """
    sp = space if space is not None else default_space()
    rows, (m, n) = resolve_matrix(a_addr, sp)
    if m != n:
        raise ValueError(f"DSYEV needs a square matrix, got {(m, n)}")
    a = [list(r) for r in rows]
    for i in range(n):
        for j in range(i + 1, n):
            if abs(a[i][j] - a[j][i]) > 1e-10 * max(1.0, abs(a[i][j])):
                raise ValueError("DSYEV input is not symmetric")
            a[j][i] = a[i][j]
    z = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _sweep in range(1, max_sweeps + 1):
        off = math.sqrt(sum(a[i][j] ** 2 for i in range(n) for j in range(n) if i != j))
        scale = max(1.0, math.sqrt(sum(a[i][i] ** 2 for i in range(n))))
        if off <= tol * scale:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                apq = a[p][q]
                if apq == 0.0:
                    continue
                theta = (a[q][q] - a[p][p]) / (2.0 * apq)
                t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(theta * theta + 1.0)) \
                    if theta != 0.0 else 1.0
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                # rotate rows/cols p, q of A (DSYEV's working rotations)
                for i in range(n):
                    aip, aiq = a[i][p], a[i][q]
                    a[i][p] = c * aip - s * aiq
                    a[i][q] = s * aip + c * aiq
                for i in range(n):
                    api, aqi = a[p][i], a[q][i]
                    a[p][i] = c * api - s * aqi
                    a[q][i] = s * api + c * aqi
                a[p][q] = a[q][p] = 0.0
                # accumulate Z (eigenvectors are columns)
                for i in range(n):
                    zip_, ziq = z[i][p], z[i][q]
                    z[i][p] = c * zip_ - s * ziq
                    z[i][q] = s * zip_ + c * ziq
    else:
        raise ValueError("DSYEV (Jacobi) did not converge")
    order = sorted(range(n), key=lambda i: a[i][i])
    w = FieldOperand([a[i][i] for i in order], (n,), "float64", sp)
    z_sorted = [[z[i][j] for j in order] for i in range(n)]
    z_op = FieldOperand([v for r in z_sorted for v in r], (n, n), "float64", sp)
    return w, z_op


# ---------------------------------------------------------------------------
# SVD — DGESVD (one-sided Jacobi road, the DGESVJ shape; see docstring)
# ---------------------------------------------------------------------------

def dgesvd(a_addr, space=None, tol=1e-14, max_sweeps=100):
    """Singular value decomposition of a small general matrix.

    One-sided Jacobi: rotations orthogonalize A's columns directly.
    Returns (u_operand, s_operand, vt_operand) with singular values
    descending (the DGESVD order), U m×m... thin: U is m×k and VT is
    k×n with k = min(m, n) — the 'S' job shape of DGESVD.
    """
    sp = space if space is not None else default_space()
    rows, (m, n) = resolve_matrix(a_addr, sp)
    transposed = m < n
    # work on the taller orientation so columns carry the singular vectors
    w = [[rows[i][j] for i in range(m)] for j in range(n)] if transposed else [list(r) for r in rows]
    mw, nw = (n, m) if transposed else (m, n)
    v = [[1.0 if i == j else 0.0 for j in range(nw)] for i in range(nw)]
    for _sweep in range(1, max_sweeps + 1):
        converged = True
        for p in range(nw - 1):
            for q in range(p + 1, nw):
                cp = [w[i][p] for i in range(mw)]
                cq = [w[i][q] for i in range(mw)]
                alpha, beta, gamma = _ddot(cp, cp), _ddot(cq, cq), _ddot(cp, cq)
                if alpha == 0.0 or beta == 0.0:
                    continue
                if abs(gamma) > tol * math.sqrt(alpha * beta):
                    converged = False
                    zeta = (beta - alpha) / (2.0 * gamma)
                    t = math.copysign(1.0, zeta) / (abs(zeta) + math.sqrt(zeta * zeta + 1.0)) \
                        if zeta != 0.0 else 1.0
                    c = 1.0 / math.sqrt(t * t + 1.0)
                    s = t * c
                    for i in range(mw):
                        wp, wq = w[i][p], w[i][q]
                        w[i][p] = c * wp - s * wq
                        w[i][q] = s * wp + c * wq
                    for i in range(nw):
                        vp, vq = v[i][p], v[i][q]
                        v[i][p] = c * vp - s * vq
                        v[i][q] = s * vp + c * vq
        if converged:
            break
    else:
        raise ValueError("DGESVD (one-sided Jacobi) did not converge")
    sig = []
    for j in range(nw):
        col = [w[i][j] for i in range(mw)]
        sig.append(_dnrm2(col))
    order = sorted(range(nw), key=lambda j: -sig[j])
    k = min(m, n)
    order = order[:k]
    s_vals = [sig[j] for j in order]
    u_cols = []
    for j in order:
        col = [w[i][j] for i in range(mw)]
        nrm = sig[j]
        u_cols.append([x / nrm for x in col] if nrm != 0.0 else [0.0] * mw)
    # u_cols are vectors in the working orientation; map back
    if transposed:
        # working matrix was Aᵀ: its U is A's V, its V is A's U
        # A = U Σ VT: VT (k×n) rows are the u_cols (length n each)
        vt_rows = [u_cols[c] for c in range(k)]
        u_rows = [[v[i][j] for j in order] for i in range(m)]
        u_op = FieldOperand([x for r in u_rows for x in r], (m, k), "float64", sp)
        vt_op = FieldOperand([x for r in vt_rows for x in r], (k, n), "float64", sp)
    else:
        u_rows = [[u_cols[c][i] for c in range(k)] for i in range(m)]
        vt_rows = [[v[i][j] for i in range(n)] for j in order]
        u_op = FieldOperand([x for r in u_rows for x in r], (m, k), "float64", sp)
        vt_op = FieldOperand([x for r in vt_rows for x in r], (k, n), "float64", sp)
    s_op = FieldOperand(s_vals, (k,), "float64", sp)
    return u_op, s_op, vt_op
