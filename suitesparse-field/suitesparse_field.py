"""SuiteSparse, field build — the sparse representation itself, ported.

Stock SuiteSparse (7.15.0) is a suite of C packages built around one
data model: the compressed-column (CSC) sparse matrix —
`cholmod_sparse` in CHOLMOD/Include/cholmod.h: `p` (column pointers,
ncol+1 entries), `i` (row indices, one per nonzero), `x` (values, one
per nonzero). Zeros are not stored: the arrays carry exactly nnz
entries, however large nrow*ncol is. UMFPACK factorises such a matrix
(multifrontal LU), CHOLMOD factorises symmetric ones (supernodal
Cholesky), AMD/COLAMD order it to reduce fill.

This build ports that core surface for real onto the v2 field layer:

* a sparse matrix is ONE landed payload: its header (nrow, ncol) and
  its three CSC arrays. Only nonzeros are carried — the sparse format
  already refuses to store zeros. What the field build does
  differently: (1) an explicit zero value is REFUSED at landing (stock
  CSC will happily store one; here a stored zero is a contradiction —
  zero does not exist, so it cannot be an entry); (2) the matrix's
  identity is its dynamic 256-bit field address, not a pointer to a
  malloc'd struct whose `p`/`i`/`x` arrays live in host RAM; the
  index arrays are payload content, resolved by address, not the
  addressing itself (cf. catalogue P19/P15: stock code identifies
  entries by their sequential position in the arrays); (3) results
  (products, factors, solutions) are new landings, never in-place
  writes into the input's arrays.
* `sparse_matvec` — y = A*x over the CSC arrays (the kernel every
  iterative method and GraphBLAS-style product reduces to).
* `triangular_solve` — forward/back substitution on a triangular CSC
  matrix (UMFPACK's umf_lsolve / CHOLMOD's solve core in miniature).
* `lu_factor` / `lu_solve` — a UMFPACK-shape LU: partial-pivoting
  Gaussian elimination over the sparse matrix, with L and U returned
  as landed CSC payloads and the row permutation as a landed record.
  It is the UMFPACK *surface* (factor once, solve many, factors in
  CSC) at hand-worked scale — NOT the multifrontal method itself;
  the omission is named in the README.
* `csc_from_triplets` — UMFPACK's documented triplet→CSC conversion
  (umfpack_*_triplet_to_col: duplicate entries are summed).

All state lives in the field address space; ops work on resolved
payloads only. Pure stdlib. NOT ESTABLISHABLE here and never claimed:
residence in Chris's actual field, Field OS, stock interop,
performance at SuiteSparse scale.
"""

from __future__ import annotations

import json

from field_layer import default_space


# ---------------------------------------------------------------- matrices

def _validate_csc(nrow, ncol, col_ptr, row_idx, values):
    if nrow < 1 or ncol < 1:
        raise ValueError("matrix dimensions start at 1 (zero does not exist)")
    if len(col_ptr) != ncol + 1:
        raise ValueError("col_ptr must have ncol+1 entries")
    if col_ptr[0] != 0 or col_ptr[-1] != len(values):
        raise ValueError("col_ptr must run from 0 (the count before column 0) to nnz")
    if any(col_ptr[j] > col_ptr[j + 1] for j in range(ncol)):
        raise ValueError("col_ptr must be non-decreasing")
    if len(row_idx) != len(values):
        raise ValueError("row_idx and values must both have nnz entries")
    for r in row_idx:
        if not (0 <= r < nrow):
            raise ValueError("row index out of range")
    for v in values:
        if v == 0:
            raise ValueError(
                "explicit zero refused: the sparse format carries only "
                "nonzeros, and zero does not exist as a stored entry"
            )


def land_matrix(name, nrow, ncol, col_ptr, row_idx, values, space=None):
    """Land a CSC sparse matrix as one payload; returns its address."""
    _validate_csc(nrow, ncol, list(col_ptr), list(row_idx), list(values))
    payload = json.dumps({
        "kind": "csc_matrix", "nrow": nrow, "ncol": ncol,
        "col_ptr": list(col_ptr), "row_idx": list(row_idx),
        "values": list(values),
    }).encode("utf-8")
    return (space if space is not None else default_space()).land(name, payload)


def get_matrix(address, space=None):
    m = json.loads((space if space is not None else default_space()).resolve(address))
    if m.get("kind") != "csc_matrix":
        raise ValueError("payload is not a CSC matrix")
    return m


def nnz(address, space=None):
    return len(get_matrix(address, space)["values"])


def density(address, space=None):
    m = get_matrix(address, space)
    return len(m["values"]) / (m["nrow"] * m["ncol"])


def csc_from_triplets(name, nrow, ncol, rows, cols, values, space=None):
    """Triplet form -> CSC, UMFPACK's documented conversion.

    Duplicate (row, col) entries are summed (umfpack triplet_to_col
    semantics); a sum that cancels to exactly zero is dropped — the
    format carries no zeros. Columns are emitted with row indices in
    increasing order.
    """
    if not (len(rows) == len(cols) == len(values)):
        raise ValueError("triplet arrays must have equal length")
    acc = {}
    for r, c, v in zip(rows, cols, values):
        if not (0 <= r < nrow and 0 <= c < ncol):
            raise ValueError("triplet index out of range")
        acc[(r, c)] = acc.get((r, c), 0) + v
    col_ptr = [0] * (ncol + 1)
    for (r, c) in acc:
        if acc[(r, c)] != 0:
            col_ptr[c + 1] += 1
    for j in range(ncol):
        col_ptr[j + 1] += col_ptr[j]
    entries = sorted(
        ((c, r, v) for (r, c), v in acc.items() if v != 0),
        key=lambda t: (t[0], t[1]),
    )
    return land_matrix(name, nrow, ncol, col_ptr,
                       [r for _, r, _ in entries],
                       [v for _, _, v in entries], space=space)


def to_dense(address, space=None):
    m = get_matrix(address, space)
    dense = [[0.0] * m["ncol"] for _ in range(m["nrow"])]
    for j in range(m["ncol"]):
        for k in range(m["col_ptr"][j], m["col_ptr"][j + 1]):
            dense[m["row_idx"][k]][j] = m["values"][k]
    return dense


def from_dense(name, dense, space=None):
    nrow, ncol = len(dense), len(dense[0])
    rows, cols, vals = [], [], []
    for i, row in enumerate(dense):
        for j, v in enumerate(row):
            if v != 0:
                rows.append(i); cols.append(j); vals.append(v)
    return csc_from_triplets(name, nrow, ncol, rows, cols, vals, space=space)


# ---------------------------------------------------------------- vectors

def land_vector(name, values, space=None):
    payload = json.dumps({"kind": "vector", "values": list(values)}).encode("utf-8")
    return (space if space is not None else default_space()).land(name, payload)


def get_vector(address, space=None):
    v = json.loads((space if space is not None else default_space()).resolve(address))
    if v.get("kind") != "vector":
        raise ValueError("payload is not a vector")
    return list(v["values"])


# ---------------------------------------------------------------- ops

def sparse_matvec(a_addr, x_addr, name="matvec-result", space=None):
    """y = A x over the CSC arrays; the result is a new landing."""
    sp = space if space is not None else default_space()
    m = get_matrix(a_addr, sp)
    x = get_vector(x_addr, sp)
    if len(x) != m["ncol"]:
        raise ValueError("vector length must equal ncol")
    y = [0.0] * m["nrow"]
    for j in range(m["ncol"]):
        xj = x[j]
        if xj == 0:
            continue  # a zero multiplier contributes nothing; it is not stored either
        for k in range(m["col_ptr"][j], m["col_ptr"][j + 1]):
            y[m["row_idx"][k]] += m["values"][k] * xj
    return land_vector(name, y, space=sp)


def triangular_solve(a_addr, b_addr, lower=True, name="trisolve-result", space=None):
    """Solve T x = b for a triangular CSC matrix T (forward/back substitution)."""
    sp = space if space is not None else default_space()
    m = get_matrix(a_addr, sp)
    if m["nrow"] != m["ncol"]:
        raise ValueError("triangular solve needs a square matrix")
    b = get_vector(b_addr, sp)
    n = m["nrow"]
    dense = to_dense(a_addr, sp)
    x = [0.0] * n
    order = range(n) if lower else range(n - 1, -1, -1)
    for i in order:
        diag = dense[i][i]
        if diag == 0:
            raise ValueError("singular triangular matrix: missing diagonal entry")
        s = b[i]
        rng = range(i) if lower else range(i + 1, n)
        for j in rng:
            s -= dense[i][j] * x[j]
        x[i] = s / diag
    return land_vector(name, x, space=sp)


def lu_factor(a_addr, name="lu-factors", space=None):
    """UMFPACK-shape LU with partial pivoting, at hand-worked scale.

    Returns the address of a landed factor record holding the
    addresses of L (unit lower, CSC), U (upper, CSC) and the row
    permutation (perm[i] = row of A that became row i of PA).
    Elimination runs over the dense expansion of the resolved sparse
    payload; the factors come back sparse — fill is carried only
    where elimination actually creates it.
    """
    sp = space if space is not None else default_space()
    m = get_matrix(a_addr, sp)
    if m["nrow"] != m["ncol"]:
        raise ValueError("LU needs a square matrix")
    n = m["nrow"]
    a = [[float(v) for v in row] for row in to_dense(a_addr, sp)]
    perm = list(range(n))
    for k in range(n):
        piv = max(range(k, n), key=lambda i: abs(a[i][k]))
        if a[piv][k] == 0:
            raise ValueError("singular matrix: zero pivot column")
        if piv != k:
            a[k], a[piv] = a[piv], a[k]
            perm[k], perm[piv] = perm[piv], perm[k]
        for i in range(k + 1, n):
            a[i][k] /= a[k][k]
            f = a[i][k]
            if f != 0:
                for j in range(k + 1, n):
                    a[i][j] -= f * a[k][j]
    L = [[0.0] * n for _ in range(n)]
    U = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i > j:
                L[i][j] = a[i][j]
            elif i == j:
                L[i][j] = 1.0
                U[i][j] = a[i][j]
            else:
                U[i][j] = a[i][j]
    l_addr = from_dense(name + ":L", L, space=sp)
    u_addr = from_dense(name + ":U", U, space=sp)
    payload = json.dumps({
        "kind": "lu_factors", "n": n, "perm": perm,
        "L": l_addr, "U": u_addr, "source": a_addr,
    }).encode("utf-8")
    return sp.land(name, payload)


def lu_solve(factors_addr, b_addr, name="lu-solution", space=None):
    """Solve A x = b from landed LU factors: Ly = Pb, then Ux = y."""
    sp = space if space is not None else default_space()
    f = json.loads(sp.resolve(factors_addr))
    if f.get("kind") != "lu_factors":
        raise ValueError("payload is not an LU factor record")
    b = get_vector(b_addr, sp)
    if len(b) != f["n"]:
        raise ValueError("rhs length must equal factor size")
    pb = land_vector(name + ":Pb", [b[f["perm"][i]] for i in range(f["n"])], space=sp)
    y = triangular_solve(f["L"], pb, lower=True, name=name + ":y", space=sp)
    return triangular_solve(f["U"], y, lower=False, name=name, space=sp)
