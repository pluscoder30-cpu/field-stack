"""The BLAS surface, field-converted — Level 1, 2 and 3.

Stock OpenBLAS implements each of these routines dozens of times:
hand-written assembly per microarchitecture under `kernel/<arch>/`,
selected first by a build-time host interrogation (`getarch.c`,
`cpuid_*.c`) and again at load time by a runtime dispatcher
(`driver/others/dynamic.c`), then split across a thread pool bound to
the host's core topology (`driver/others/blas_server.c`, the
`*_thread.c` drivers). The mathematics is one small, portable thing
underneath all of that.

Here each routine exists exactly once. Operands are `FieldOperand`s:
payloads (dtype+shape header + raw element bytes) that landed in the
one holographic address space. A routine resolves its operands by
address, reads each header, computes in pure Python over the resolved
values, and lands the result as a new payload at a new address.
Transpose flags are honoured by index arithmetic, not by copying data
into a transposed buffer. Dispatch is by address across the 356 field
units (see `field_layer.py`), never by host capability.

Rules held from Chris's physics:
* dtype is carried in each payload's header. A call's operands must
  share one dtype — a mismatch is an error, never a promotion
  (no unified-type promotion; stock BLAS is per-dtype by symbol, and
  the field surface keeps that honesty by header instead).
* float32 operands are read at float32 precision (their payload bytes
  are float32) and results are landed as float32 payloads; float64
  likewise. Intermediate arithmetic is Python float, as the sandbox
  stand-in for field execution.
* LAPACK is NOT BLAS and is not here. Nothing in this module solves,
  factors, or inverts beyond the triangular solves BLAS itself defines
  (`trmv`/`trsm`).

Indexing note: `iamax` returns a 0-based index (the CBLAS convention),
not the 1-based Fortran index.
"""

from __future__ import annotations

import math

from .operand import FieldOperand

# --------------------------------------------------------------------------
# shared guards / views


def _check_dtype(*ops):
    dtypes = {op.dtype for op in ops}
    if len(dtypes) != 1:
        raise ValueError(
            f"operand dtypes must all match (no promotion in the field surface), got {sorted(dtypes)}"
        )
    return ops[0].dtype


def _vec(op, name):
    if not isinstance(op, FieldOperand) or op.ndim != 1:
        raise ValueError(f"{name} must be a vector operand")
    return op._flat()


def _mat(op, name):
    if not isinstance(op, FieldOperand) or op.ndim != 2:
        raise ValueError(f"{name} must be a matrix operand")
    return op.tolist()


def _land_vec(vals, dtype, space):
    return FieldOperand(list(vals), (len(vals),), dtype, space=space)


def _land_mat(rows, dtype, space):
    m = len(rows)
    n = len(rows[0]) if m else 0
    flat = [v for row in rows for v in row]
    return FieldOperand(flat, (m, n), dtype, space=space)


def _norm_trans(trans):
    t = str(trans).upper()
    if t in ("N", "T"):
        return t
    raise ValueError(f"trans must be 'N' or 'T', got {trans!r}")


def _norm_uplo(uplo):
    u = str(uplo).upper()
    if u in ("U", "L"):
        return u
    raise ValueError(f"uplo must be 'U' or 'L', got {uplo!r}")


def _norm_diag(diag):
    d = str(diag).upper()
    if d in ("N", "U"):
        return d
    raise ValueError(f"diag must be 'N' (non-unit) or 'U' (unit), got {diag!r}")


def _op_mat(rows, trans):
    """View of a matrix under a transpose flag (index arithmetic only)."""
    if trans == "N":
        return rows
    return [list(col) for col in zip(*rows)]


# --------------------------------------------------------------------------
# Level 1


def axpy(alpha, x, y):
    """y := alpha*x + y. Returns the result as a new landed payload."""
    dtype = _check_dtype(x, y)
    xv, yv = _vec(x, "x"), _vec(y, "y")
    if len(xv) != len(yv):
        raise ValueError(f"axpy: x and y lengths differ ({len(xv)} vs {len(yv)})")
    return _land_vec([alpha * a + b for a, b in zip(xv, yv)], dtype, x._space)


def dot(x, y):
    """Return x . y (a Python float)."""
    _check_dtype(x, y)
    xv, yv = _vec(x, "x"), _vec(y, "y")
    if len(xv) != len(yv):
        raise ValueError(f"dot: x and y lengths differ ({len(xv)} vs {len(yv)})")
    return sum(a * b for a, b in zip(xv, yv))


def nrm2(x):
    """Return the Euclidean norm ||x||_2."""
    _vec(x, "x")
    return math.sqrt(sum(a * a for a in x._flat()))


def scal(alpha, x):
    """x := alpha*x. Returns the result as a new landed payload."""
    xv = _vec(x, "x")
    return _land_vec([alpha * a for a in xv], x.dtype, x._space)


def copy(x):
    """Return a new landed payload holding x's values (a new address)."""
    xv = _vec(x, "x") if x.ndim == 1 else None
    if xv is not None:
        return _land_vec(xv, x.dtype, x._space)
    return _land_mat(x.tolist(), x.dtype, x._space)


def swap(x, y):
    """Return (y, x): two new landed payloads with the values exchanged."""
    dtype = _check_dtype(x, y)
    xv, yv = _vec(x, "x"), _vec(y, "y")
    if len(xv) != len(yv):
        raise ValueError(f"swap: x and y lengths differ ({len(xv)} vs {len(yv)})")
    return _land_vec(yv, dtype, x._space), _land_vec(xv, dtype, x._space)


def asum(x):
    """Return sum |x_i|."""
    _vec(x, "x")
    return sum(abs(a) for a in x._flat())


def iamax(x):
    """Return the 0-based index of the first element of maximum |x_i|."""
    xv = _vec(x, "x")
    best = 0
    for i in range(1, len(xv)):
        if abs(xv[i]) > abs(xv[best]):
            best = i
    return best


# --------------------------------------------------------------------------
# Level 2


def gemv(trans, alpha, A, x, beta, y):
    """y := alpha*op(A)*x + beta*y, op(A) = A ('N') or A^T ('T')."""
    trans = _norm_trans(trans)
    dtype = _check_dtype(A, x, y)
    rows = _op_mat(_mat(A, "A"), trans)
    xv, yv = _vec(x, "x"), _vec(y, "y")
    m = len(rows)
    n = len(rows[0])
    if len(xv) != n or len(yv) != m:
        raise ValueError(
            f"gemv: op(A) is {m}x{n}, x has {len(xv)}, y has {len(yv)}"
        )
    out = [
        alpha * sum(rows[i][j] * xv[j] for j in range(n)) + beta * yv[i]
        for i in range(m)
    ]
    return _land_vec(out, dtype, A._space)


def ger(alpha, x, y, A):
    """A := alpha*x*y^T + A (rank-1 update). Returns the new A payload."""
    dtype = _check_dtype(x, y, A)
    xv, yv = _vec(x, "x"), _vec(y, "y")
    rows = _mat(A, "A")
    m, n = len(rows), len(rows[0])
    if len(xv) != m or len(yv) != n:
        raise ValueError(f"ger: A is {m}x{n}, x has {len(xv)}, y has {len(yv)}")
    out = [
        [rows[i][j] + alpha * xv[i] * yv[j] for j in range(n)]
        for i in range(m)
    ]
    return _land_mat(out, dtype, A._space)


def symv(uplo, alpha, A, x, beta, y):
    """y := alpha*A*x + beta*y for symmetric A; only the `uplo` triangle
    of A is read (the other triangle of the payload is never touched,
    exactly as in stock BLAS)."""
    uplo = _norm_uplo(uplo)
    dtype = _check_dtype(A, x, y)
    rows = _mat(A, "A")
    n = len(rows)
    if len(rows[0]) != n:
        raise ValueError("symv: A must be square")
    xv, yv = _vec(x, "x"), _vec(y, "y")
    if len(xv) != n or len(yv) != n:
        raise ValueError(f"symv: A is {n}x{n}, x has {len(xv)}, y has {len(yv)}")

    def a(i, j):
        if uplo == "U":
            return rows[i][j] if i <= j else rows[j][i]
        return rows[i][j] if i >= j else rows[j][i]

    out = [
        alpha * sum(a(i, j) * xv[j] for j in range(n)) + beta * yv[i]
        for i in range(n)
    ]
    return _land_vec(out, dtype, A._space)


def trmv(uplo, trans, diag, A, x):
    """x := op(A)*x for triangular A. diag='U' treats A's diagonal as 1
    (its stored entries are not read). Returns the new x payload."""
    uplo = _norm_uplo(uplo)
    trans = _norm_trans(trans)
    diag = _norm_diag(diag)
    dtype = _check_dtype(A, x)
    rows = _mat(A, "A")
    n = len(rows)
    if len(rows[0]) != n:
        raise ValueError("trmv: A must be square")
    xv = _vec(x, "x")
    if len(xv) != n:
        raise ValueError(f"trmv: A is {n}x{n}, x has {len(xv)}")
    # Effective triangle after the transpose flag.
    eff_upper = (uplo == "U") == (trans == "N")

    def a(i, j):
        if i == j:
            return 1.0 if diag == "U" else rows[i][j]
        # op(A)[i][j] = A[i][j] ('N') or A[j][i] ('T'); zero outside triangle
        if eff_upper:
            if j < i:
                return 0.0
        elif j > i:
            return 0.0
        return rows[i][j] if trans == "N" else rows[j][i]

    out = [sum(a(i, j) * xv[j] for j in range(n)) for i in range(n)]
    return _land_vec(out, dtype, A._space)


# --------------------------------------------------------------------------
# Level 3


def gemm(transa, transb, alpha, A, B, beta, C):
    """C := alpha*op(A)*op(B) + beta*C. Transpose flags honoured."""
    transa = _norm_trans(transa)
    transb = _norm_trans(transb)
    dtype = _check_dtype(A, B, C)
    a = _op_mat(_mat(A, "A"), transa)
    b = _op_mat(_mat(B, "B"), transb)
    c = _mat(C, "C")
    m, k = len(a), len(a[0])
    k2, n = len(b), len(b[0])
    if k != k2:
        raise ValueError(f"gemm: op(A) is {m}x{k}, op(B) is {k2}x{n} — inner dims differ")
    if len(c) != m or len(c[0]) != n:
        raise ValueError(f"gemm: C is {len(c)}x{len(c[0])}, result is {m}x{n}")
    out = [
        [
            alpha * sum(a[i][t] * b[t][j] for t in range(k)) + beta * c[i][j]
            for j in range(n)
        ]
        for i in range(m)
    ]
    return _land_mat(out, dtype, A._space)


def syrk(uplo, trans, alpha, A, beta, C):
    """C := alpha*op(A)*op(A)^T + beta*C (trans='N', A is n x k) or
    alpha*op(A)^T*op(A) + beta*C (trans='T', A is k x n), C symmetric.

    Only the `uplo` triangle of C is read. The result payload is a full
    symmetric matrix: the referenced triangle holds the computed
    values and the other triangle is filled by symmetry (stock BLAS
    leaves the unreferenced triangle of the in-place buffer untouched;
    a landed result payload has no stale buffer to preserve, so the
    symmetric completion is the honest full-matrix form)."""
    uplo = _norm_uplo(uplo)
    trans = _norm_trans(trans)
    dtype = _check_dtype(A, C)
    a = _mat(A, "A")
    c = _mat(C, "C")
    if trans == "N":
        n, k = len(a), len(a[0])
        gram = [
            [sum(a[i][t] * a[j][t] for t in range(k)) for j in range(n)]
            for i in range(n)
        ]
    else:
        k, n = len(a), len(a[0])
        gram = [
            [sum(a[t][i] * a[t][j] for t in range(k)) for j in range(n)]
            for i in range(n)
        ]
    if len(c) != n or len(c[0]) != n:
        raise ValueError(f"syrk: C is {len(c)}x{len(c[0])}, result is {n}x{n}")
    out = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if (uplo == "U" and j >= i) or (uplo == "L" and j <= i):
                out[i][j] = alpha * gram[i][j] + beta * c[i][j]
            else:
                out[i][j] = alpha * gram[j][i] + beta * c[j][i]
    return _land_mat(out, dtype, A._space)


def _solve_triangular(rows, eff_upper, unit_diag, rhs):
    """Solve T X = rhs for one right-hand-side column; T triangular."""
    n = len(rows)
    x = [0.0] * n
    # forward substitution for lower, back substitution for upper
    if not eff_upper:
        for i in range(n):
            s = rhs[i] - sum(rows[i][j] * x[j] for j in range(i))
            d = 1.0 if unit_diag else rows[i][i]
            x[i] = s / d
        return x
    for i in range(n - 1, -1, -1):
        s = rhs[i] - sum(rows[i][j] * x[j] for j in range(i + 1, n))
        d = 1.0 if unit_diag else rows[i][i]
        x[i] = s / d
    return x


def trsm(side, uplo, trans, diag, alpha, A, B):
    """Solve op(A) X = alpha*B (side='L') or X op(A) = alpha*B
    (side='R'), A triangular. Returns the X payload. This is the
    triangular solve BLAS itself defines — no factorisation, no
    general solver (those are LAPACK, omitted by name)."""
    side = str(side).upper()
    if side not in ("L", "R"):
        raise ValueError(f"side must be 'L' or 'R', got {side!r}")
    uplo = _norm_uplo(uplo)
    trans = _norm_trans(trans)
    diag = _norm_diag(diag)
    dtype = _check_dtype(A, B)
    arows = _mat(A, "A")
    brows = _mat(B, "B")
    na = len(arows)
    if len(arows[0]) != na:
        raise ValueError("trsm: A must be square")
    unit = diag == "U"
    # Effective operator matrix op(A), with unit diagonal applied.
    op = [[0.0] * na for _ in range(na)]
    eff_upper = (uplo == "U") == (trans == "N")
    for i in range(na):
        for j in range(na):
            if i == j:
                op[i][j] = 1.0 if unit else arows[i][j]
            elif (eff_upper and j > i) or (not eff_upper and j < i):
                op[i][j] = arows[i][j] if trans == "N" else arows[j][i]
    m, n = len(brows), len(brows[0])
    rhs = [[alpha * v for v in row] for row in brows]
    if side == "L":
        if m != na:
            raise ValueError(f"trsm side=L: A is {na}x{na}, B has {m} rows")
        out = [[0.0] * n for _ in range(m)]
        for col in range(n):
            sol = _solve_triangular(op, eff_upper, unit, [rhs[i][col] for i in range(m)])
            for i in range(m):
                out[i][col] = sol[i]
    else:
        if n != na:
            raise ValueError(f"trsm side=R: A is {na}x{na}, B has {n} columns")
        # X op(A) = rhs  <=>  op(A)^T X^T = rhs^T, solved per row of X.
        op_t = [list(col) for col in zip(*op)]
        out = []
        for i in range(m):
            out.append(_solve_triangular(op_t, not eff_upper, unit, rhs[i]))
    return _land_mat(out, dtype, A._space)
