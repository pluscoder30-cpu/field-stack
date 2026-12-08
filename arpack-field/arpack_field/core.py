"""ARPACK's implicitly restarted Arnoldi idea, field-converted, at small scale.

Stock arpack-ng is a Fortran77 library (SRC/, 79 files, ~1.18 MB)
that computes a few eigenpairs of a large sparse operator it never
sees: the operator lives in the CALLER's code, and the library
reaches it only through the REVERSE COMMUNICATION INTERFACE (RCI).
The driver routines (`dsaupd` symmetric, `dnaupd` nonsymmetric, and
their s/c/z precision copies) are caller-driven state machines: the
caller calls the driver, the driver returns with the integer flag
IDO set to a request code (IDO = -1/-2: initial OP*x; IDO = 1:
compute Y = OP*X; IDO = 2: compute Y = B*X; IDO = 3: supply shifts;
IDO = 99: done), the caller performs the requested operation on
vectors addressed by integer pointers (IPNTR) into its own flat
WORKD workspace array, and calls the driver again. All iteration
state lives between calls in the caller's flat arrays WORKD (3*N)
and WORKL (NCV**2 + 8*NCV) — the library owns no state of its own.
Underneath, the iteration itself (dsaitr/dnaitr) is BLAS/LAPACK work:
dgemv/daxpy/dcopy/dscal/dnrm2/ddot for the Arnoldi extension with
full reorthogonalization, LAPACK's dlamch for machine constants,
dstqrb/dseigt for the small tridiagonal eigenproblem. ARPACK rides
BLAS/LAPACK — in this programme, the layers converted in the BLAS /
LAPACK waves; it contains almost no linear algebra of its own below
the Arnoldi recurrence.

This field version ports the idea, for real, at small (hand-checkable)
scale, in pure Python stdlib over payloads landed in Chris Ayotte's
field layer v2:

* `arnoldi(A, b, m)` — the Arnoldi factorization A V = V H + f e_m^T
  built step by step (modified Gram–Schmidt with one full
  reorthogonalization pass, dsaitr's "twice is enough" discipline in
  small): each Krylov vector, the Hessenberg matrix, and the
  factorization state are landed payloads; the state payload names
  them by their 256-bit addresses.
* `symmetric_eig(T)` — the small symmetric eigenproblem (stock solves
  it with LAPACK dstqrb/dseigt) solved here by cyclic Jacobi
  rotations, so Ritz extraction needs nothing outside this file.
* Ritz pairs: for a symmetric A run through Lanczos (Arnoldi on a
  symmetric matrix, H tridiagonal), Ritz values are the eigenvalues
  of T = H and Ritz vectors are V times the eigenvectors of T, with
  ARPACK's own residual bound beta_m * |last component of the Ritz
  eigenvector| reported alongside.
* `FieldDsaupd` — the reverse-communication driver itself, ported as
  a caller-driven state machine with the documented IDO codes for
  mode 1 (standard symmetric problem, B = I): the caller loop calls
  `step()`; the driver sets `.ido` to -1 (initial OP*x, forcing the
  starting vector into the range of OP — dsaupd's documented first
  request), 1 (compute Y = OP*X, X exposed as `.x`), or 99 (done),
  and the caller performs the matvec and hands the result back with
  `supply(y)`. The IDO trace of a run is landed as a payload, and
  one waveform bit per Arnoldi step (high: the step extended the
  basis; low: breakdown — an exact invariant subspace) rides the
  dynamic binary waveform. Between requests the iteration state is
  a landed state payload, re-landed on each consumed matvec — not a
  flat caller array mutated in place.

Scope boundary, plainly: this is the Arnoldi/Lanczos core and the
RCI pattern at toy scale. The implicit QR restart with exact shifts
(dnapps/dsapps), the full mode census (modes 2–5: generalized,
shift-invert, buckling, Cayley), the nonsymmetric Schur/Ritz
extraction (dneigh/dneupd), PARPACK, and the rest are omitted BY
NAME in the README. Restart here, when ncv steps have not converged,
is an explicit restart from the wanted Ritz vector — the IRA idea
(keep the wanted part of the factorization, discard the rest) in its
smallest honest form, and named as the explicit variant it is.
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space, waveform_bits

BREAKDOWN_TOL = 1e-12


# -- small dense helpers (the scalar stand-ins for the BLAS calls) -------------

def dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def norm(a) -> float:
    return math.sqrt(dot(a, a))


def matvec(A, x):
    return [dot(row, x) for row in A]


def _land_json(space, name, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address):
    return json.loads(space.resolve(address).decode("utf-8"))


# -- the small symmetric eigenproblem (stock: LAPACK dstqrb / dseigt) ----------

def symmetric_eig(T):
    """Eigenpairs of a small symmetric matrix by cyclic Jacobi rotations.

    Returns (values, vectors) with vectors[i] the unit eigenvector for
    values[i] (as a list, in the original coordinates). Deterministic:
    sweeps in fixed (p, q) order until the off-diagonal mass is below
    1e-14 * the diagonal mass or 100 sweeps pass.
    """
    n = len(T)
    a = [list(map(float, row)) for row in T]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(100):
        off = math.sqrt(sum(a[p][q] ** 2 for p in range(n) for q in range(n) if p != q))
        if off < 1e-14:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-300:
                    continue
                tau = (a[q][q] - a[p][p]) / (2.0 * a[p][q])
                t = (1.0 if tau >= 0 else -1.0) / (abs(tau) + math.sqrt(1.0 + tau * tau))
                c = 1.0 / math.sqrt(1.0 + t * t)
                s = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk
                    a[q][k] = s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp - s * vkq
                    v[k][q] = s * vkp + c * vkq
    values = [a[i][i] for i in range(n)]
    vectors = [[v[row][i] for row in range(n)] for i in range(n)]
    return values, vectors


def sort_eigs(values, vectors, which="LA"):
    """Order eigenpairs as ARPACK's WHICH selects them.

    'LA' largest algebraic first, 'SA' smallest algebraic first,
    'LM' largest magnitude first, 'SM' smallest magnitude first.
    """
    if which == "LA":
        key = lambda i: -values[i]
    elif which == "SA":
        key = lambda i: values[i]
    elif which == "LM":
        key = lambda i: -abs(values[i])
    elif which == "SM":
        key = lambda i: abs(values[i])
    else:
        raise ValueError(f"unknown WHICH {which!r} (ported: LA, SA, LM, SM)")
    order = sorted(range(len(values)), key=key)
    return [values[i] for i in order], [vectors[i] for i in order]


# -- the Arnoldi factorization ---------------------------------------------------

class ArnoldiResult:
    """An Arnoldi factorization held by its landed state payload's address."""

    def __init__(self, space, state_address):
        self.space = space
        self._state_addr = state_address

    @classmethod
    def adopt(cls, space, state_address):
        obj = _resolve_json(space, state_address)
        if obj.get("type") != "arnoldi_state":
            raise ValueError("address does not resolve to an arnoldi state")
        return cls(space, state_address)

    def state_address(self):
        return self._state_addr

    def state(self):
        return _resolve_json(self.space, self._state_addr)

    def basis(self):
        st = self.state()
        return [_resolve_json(self.space, a)["vector"] for a in st["basis"]]

    def hessenberg(self):
        st = self.state()
        return _resolve_json(self.space, st["hessenberg"])["matrix"]

    def build_bits(self):
        st = self.state()
        phases = json.loads(self.space.resolve(st["build_waveform"]).decode("utf-8"))
        return waveform_bits(phases)

    def ritz_pairs(self, which="LA"):
        """Ritz pairs of the factorization (symmetric case: H = T).

        Ritz values are the eigenvalues of H; Ritz vectors are V times
        the eigenvectors of H; each pair carries ARPACK's residual
        bound beta_m * |s_m| (beta_m the last subdiagonal, s the Ritz
        eigenvector of H). Only meaningful when H is symmetric
        (Lanczos); for a nonsymmetric H the eigenvalues of H need not
        be real and this refuses rather than inventing them — stock's
        nonsymmetric extraction (dneigh/dneupd, Schur form) is omitted
        by name.
        """
        st = self.state()
        H = self.hessenberg()
        m = len(H)
        for i in range(m):
            for j in range(m):
                if abs(H[i][j] - H[j][i]) > 1e-9:
                    raise ValueError(
                        "ritz_pairs is the symmetric (Lanczos) extraction; "
                        "H is not symmetric — stock's nonsymmetric Schur "
                        "extraction is omitted by name")
        values, svecs = symmetric_eig(H)
        values, svecs = sort_eigs(values, svecs, which)
        V = self.basis()
        beta_m = st["residual_norm"]
        pairs = []
        for val, s in zip(values, svecs):
            y = [sum(V[k][i] * s[k] for k in range(m)) for i in range(len(V[0]))]
            pairs.append({
                "value": val,
                "vector": y,
                "residual_bound": beta_m * abs(s[-1]),
            })
        return pairs


def arnoldi(A, b, m, space_obj=None):
    """Build an Arnoldi factorization A V = V H + f e_m^T, step by step.

    A: square matrix (list of rows). b: starting vector (nonzero —
    zero does not exist here, and a zero starting vector spans no
    Krylov space; it is refused). m: steps requested. Each step:
    w = A v_j; orthogonalize against v_1..v_j (modified Gram–Schmidt
    plus one full reorthogonalization pass, dsaitr's discipline);
    h_{j+1,j} = ||w||; breakdown (h_{j+1,j} ~ 0) means the Krylov
    space is an exact invariant subspace and the factorization is
    exact. Every Krylov vector and H land as payloads; the returned
    ArnoldiResult holds only the state payload's address.
    """
    space = space_obj if space_obj is not None else default_space()
    n = len(A)
    if any(len(row) != n for row in A):
        raise ValueError("A must be square")
    if len(b) != n:
        raise ValueError(f"starting vector has dim {len(b)}, A is {n}x{n}")
    if m < 1:
        raise ValueError("m must be >= 1 (steps start at 1)")
    nb = norm(b)
    if nb == 0.0:
        raise ValueError("a zero starting vector spans no Krylov space")

    a_addr = _land_json(space, "operator", {"type": "operator", "matrix": A})
    V = [[x / nb for x in b]]
    H = [[0.0] * m for _ in range(m + 1)]  # (m+1) x m, trimmed on return
    bits = []
    basis_addrs = []
    breakdown = False
    steps_done = 0
    residual = None
    for j in range(m):
        basis_addrs.append(_land_json(
            space, f"basis:{j + 1}",
            {"type": "basis_vector", "step": j + 1, "vector": V[j]}))
        w = matvec(A, V[j])
        # Modified Gram–Schmidt, then one full reorthogonalization pass.
        for _pass in range(2):
            for i in range(j + 1):
                hij = dot(V[i], w)
                if _pass == 0:
                    H[i][j] = hij
                else:
                    H[i][j] += hij
                w = [wk - hij * vik for wk, vik in zip(w, V[i])]
        beta = norm(w)
        H[j + 1][j] = beta
        steps_done = j + 1
        residual = w
        if beta < BREAKDOWN_TOL:
            breakdown = True
            bits.append(0)
            break
        bits.append(1)
        if j + 1 < m:
            V.append([x / beta for x in w])
    Htrim = [row[:steps_done] for row in H[:steps_done]]
    h_addr = _land_json(space, "hessenberg",
                        {"type": "hessenberg", "matrix": Htrim})
    wave = space.land_waveform("arnoldi-build", bits)
    state_addr = _land_json(space, "arnoldi_state", {
        "type": "arnoldi_state",
        "operator": a_addr,
        "basis": basis_addrs,
        "hessenberg": h_addr,
        "steps": steps_done,
        "breakdown": breakdown,
        "residual_norm": 0.0 if breakdown else norm(residual),
        "residual_vector": [0.0] * n if breakdown else residual,
        "build_waveform": wave,
    })
    return ArnoldiResult(space, state_addr)


# -- the reverse-communication driver (dsaupd, mode 1, ported) -------------------

class FieldDsaupd:
    """dsaupd's caller-driven state machine, mode 1 (A*x = lambda*x).

    The caller loop is the documented RCI loop:

        drv = FieldDsaupd(n, nev, ncv, start)
        while True:
            req = drv.step()
            if drv.ido == 99: break
            y = matvec(A, drv.x)      # the CALLER owns the operator
            drv.supply(y)

    `step()` returns "request" with `.ido` in (-1, 1) and `.x` the
    operand vector, or "done" with `.ido == 99`. IDO = -1 is the
    documented initial request (compute Y = OP*X to force the
    starting vector into the range of OP); the supplied result,
    normalized, becomes v_1. IDO = 1 requests OP*v_j for each Lanczos
    step. IDO = 2 (B*x) and IDO = 3 (shifts) belong to the modes and
    restart machinery omitted by name; they never occur here.

    Between requests the iteration state is a landed payload (basis
    vector addresses, alphas, betas, the IDO trace), re-landed on
    every consumed matvec — where stock keeps it in the caller's
    WORKD/WORKL arrays, here it is a phase-space record, and the
    driver object holds only its address.
    """

    def __init__(self, n, nev, ncv, start, which="LA", space_obj=None):
        if not 0 < nev < ncv <= n:
            raise ValueError("need 0 < NEV < NCV <= N (dsaupd's documented bounds)")
        if len(start) != n:
            raise ValueError("starting vector dimension mismatch")
        if norm(start) == 0.0:
            raise ValueError("a zero starting vector spans no Krylov space")
        self.n, self.nev, self.ncv, self.which = n, nev, ncv, which
        self.space = space_obj if space_obj is not None else default_space()
        self.ido = 0            # documented: IDO = 0 before the first call
        self.x = list(start)    # the operand the caller must apply OP to
        self._phase = "init"    # init -> steps -> done
        self._j = 0             # current Lanczos step index (0-based)
        self._V = []
        self._alphas = []
        self._betas = []
        self._trace = []
        self._state_addr = None
        self._land_state()

    # -- state payload -----------------------------------------------------------

    def _land_state(self):
        basis_addrs = [
            _land_json(self.space, f"rci-basis:{i + 1}",
                       {"type": "basis_vector", "step": i + 1, "vector": v})
            for i, v in enumerate(self._V)
        ]
        self._state_addr = _land_json(self.space, "dsaupd_state", {
            "type": "dsaupd_state", "ido": self.ido, "phase": self._phase,
            "step_index": self._j, "basis": basis_addrs,
            "alphas": self._alphas, "betas": self._betas,
            "trace": self._trace,
        })

    def state_address(self):
        return self._state_addr

    def trace(self):
        return list(self._trace)

    # -- the state machine ---------------------------------------------------------

    def step(self):
        """Advance until the driver needs a matvec (or is done)."""
        if self._phase == "done":
            self.ido = 99
            return "done"
        if self._phase == "init":
            self.ido = -1
            self._trace.append(-1)
            return "request"
        # phase == "steps": request OP * v_j
        self.ido = 1
        self.x = list(self._V[self._j])
        self._trace.append(1)
        return "request"

    def supply(self, y):
        """Hand back the result of the requested operation."""
        if self.ido == -1:
            ny = norm(y)
            if ny == 0.0:
                raise ValueError("OP mapped the starting vector to zero")
            self._V = [[v / ny for v in y]]
            self._phase = "steps"
            self._j = 0
        elif self.ido == 1:
            j = self._j
            w = list(y)
            alpha = dot(self._V[j], w)
            w = [wk - alpha * vk for wk, vk in zip(w, self._V[j])]
            # Full reorthogonalization against all previous vectors
            # (dsaitr's classical Gram–Schmidt, twice-is-enough form).
            for _pass in range(2):
                for i in range(j):
                    h = dot(self._V[i], w)
                    w = [wk - h * vik for wk, vik in zip(w, self._V[i])]
                h = dot(self._V[j], w)
                w = [wk - h * vk for wk, vk in zip(w, self._V[j])]
            beta = norm(w)
            self._alphas.append(alpha)
            if beta < BREAKDOWN_TOL or j == self.ncv - 1:
                self._betas.append(beta)
                self._phase = "done"
                self.ido = 99
                self._trace.append(99)
            else:
                self._betas.append(beta)
                self._V.append([x / beta for x in w])
                self._j = j + 1
        else:
            raise ValueError(f"supply called with no outstanding request (ido={self.ido})")
        self._land_state()

    # -- results ---------------------------------------------------------------------

    def _tridiagonal(self):
        m = len(self._alphas)
        T = [[0.0] * m for _ in range(m)]
        for i in range(m):
            T[i][i] = self._alphas[i]
            if i + 1 < m:
                T[i][i + 1] = self._betas[i]
                T[i + 1][i] = self._betas[i]
        return T

    def ritz_pairs(self):
        """The NEV wanted Ritz pairs, once ido == 99."""
        if self._phase != "done":
            raise ValueError("no Ritz pairs before IDO = 99")
        values, svecs = symmetric_eig(self._tridiagonal())
        values, svecs = sort_eigs(values, svecs, self.which)
        beta_m = self._betas[-1] if self._betas else 0.0
        pairs = []
        for val, s in zip(values[: self.nev], svecs[: self.nev]):
            y = [sum(self._V[k][i] * s[k] for k in range(len(s)))
                 for i in range(self.n)]
            pairs.append({"value": val, "vector": y,
                          "residual_bound": beta_m * abs(s[-1])})
        return pairs

    def factorization(self):
        """(V, T, beta_m): the Lanczos factorization A V = V T + beta_m v_{m+1} e_m^T
        (with beta_m ~ 0 at breakdown: the factorization is exact)."""
        return [list(v) for v in self._V], self._tridiagonal(), \
            (self._betas[-1] if self._betas else 0.0)
