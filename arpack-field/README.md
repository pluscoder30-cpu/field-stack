# arpack — field conversion

ARPACK (arpack-ng), the implicitly restarted Arnoldi eigenvalue
library, with its silicon-era apparatus removed and replaced by
Chris Ayotte's field layer: one holographic address space, payloads
assigned dynamic 256-bit addresses as they land, iteration state
held as phase-space records (see `arpack_field/field_layer.py` for
the pattern sources in his own documents: the stock-engine
conversion brief and the combined discipline, 2026-12-02/03, and the
holographic VRAM stick table, 2026-11-18; the layer here is v2 —
phi phase walk, dynamic binary waveform, dynamic epoch-keyed
addressing, coherence vs 0.5618).

## Honest starting point

ARPACK is a Fortran77 library (pristine clone: 6,036,386 bytes /
492 files) that computes a few eigenpairs of a large sparse
operator **it never sees**. The operator lives in the caller's code;
the library reaches it only through the **reverse communication
interface (RCI)**: the driver routines (`dsaupd`, `dnaupd`, and
their s/c/z precision copies — SRC alone is 79 files, 1,176,132 B)
are caller-driven state machines that return with an integer flag,
IDO, set to a request code; the caller performs the requested
operation on vectors addressed by integer pointers (IPNTR) into its
own flat WORKD/WORKL arrays and calls the driver again. All
iteration state lives between calls in those caller arrays — the
library owns no state. Underneath, the iteration is BLAS/LAPACK
work: `dsaitr` calls dgemv/daxpy/dcopy/dscal/dnrm2/ddot for the
Arnoldi extension and LAPACK's dlamch for machine constants; the
small tridiagonal eigenproblem is LAPACK's dstqrb/dseigt. **ARPACK
rides BLAS/LAPACK** — the layers converted in this programme's BLAS
and LAPACK waves — and contains almost no linear algebra of its own
below the Arnoldi recurrence.

So this conversion ports the idea, for real, at small
hand-checkable scale, in **pure Python stdlib**:

- **The Arnoldi factorization** — `arnoldi(A, b, m)` builds
  A V = V H + f e_mᵀ step by step (modified Gram–Schmidt plus one
  full reorthogonalization pass, dsaitr's "twice is enough"
  discipline): each Krylov vector, the Hessenberg matrix, and the
  factorization state are landed payloads, and one waveform bit per
  step (high: the basis extended; low: breakdown — an exact
  invariant subspace) rides the dynamic binary waveform.
- **The small symmetric eigenproblem** — `symmetric_eig`, cyclic
  Jacobi rotations (stock solves it with LAPACK dstqrb/dseigt;
  the scalar replacement is in this file, not borrowed).
- **Ritz extraction (symmetric case)** — Ritz values are the
  eigenvalues of the tridiagonal T, Ritz vectors are V times the
  eigenvectors of T, each pair carrying ARPACK's own residual
  bound beta_m · |last component of the Ritz eigenvector|.
- **The reverse-communication driver** — `FieldDsaupd` ports
  dsaupd mode 1 as the caller-driven state machine it is: the
  caller's loop calls `step()`, the driver sets `.ido` to **-1**
  (the documented initial request: compute Y = OP·X, forcing the
  starting vector into the range of OP), **1** (compute Y = OP·X
  for the current Lanczos vector, exposed as `.x`), or **99**
  (done), and the caller — who owns the operator — performs the
  matvec and hands the result back with `supply(y)`. The IDO trace
  of a run lands as a payload. Between requests the iteration
  state is a landed state payload, re-landed on every consumed
  matvec — not a flat caller array mutated in place.

Checked against hand computation throughout (see
`../reports/waves6-8/checks/check_arpack_field.py`): on
A = [[2,1,0],[1,2,1],[0,1,2]] from e₁, Lanczos produces the basis
e₁, e₂, e₃ and H = A exactly, and the Ritz values are the
closed-form eigenvalues 2+√2, 2, 2−√2; the m=2 truncation's bound
beta·|s_last| and its true residual are both exactly 1/√2; the
RCI run's trace is the documented [-1, 1, 1, 1, 99] with
alpha₁ = 2.8 and beta₁ = √0.56 computed by hand from
v₁ = (2,1,0)/√5.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Caller-owned flat work arrays WORKD (3·N) and WORKL (NCV² + 8·NCV), pre-sized by formula, with IPNTR integer offsets addressing vectors inside them; all iteration state lives there between driver calls (P6, offset-identity in P18's form) | Iteration state is a landed state payload (basis addresses, alphas, betas, IDO trace), re-landed on every consumed matvec; vectors are payloads resolved by their 256-bit addresses, never offsets into a flat array |
| The four precision/type copies of every routine — s/d/c/z name-mangled duplicates across SRC (23 + 23 + 11 + 11 .f files, ~1.14 MB of the SRC tree) (P2's per-target copying with dtype as the target; P5-family) | One implementation in `core.py`; Python floats/complex-free scalar math, once |
| BLAS/LAPACK calls inside the iteration (dgemv, daxpy, dcopy, dscal, dnrm2, ddot; LAPACK dlamch, dstqrb, dseigt) | Scalar stdlib equivalents in this file (`dot`, `norm`, `matvec`, cyclic-Jacobi `symmetric_eig`); the dependency is stated, not hidden — ARPACK rides BLAS/LAPACK, converted in their own waves of this programme |
| `dlamch` machine-constant probing — the iteration's tolerances are read off the host silicon's arithmetic at runtime (P3) | No host probing: breakdown and Jacobi tolerances are named constants of the port (1e-12 / 1e-14), stated in the code |
| MPI apparatus of PARPACK (P10) | Nothing to bind: work is dispatched by address across the 356 field units |
| Sequential build state carried in COMMON blocks (`stat.h`, `debug.h`, the `staini.f`/`dbgini.f` initializers) | No global state: the driver object holds only its current state payload's address; trust is live agreement (`verify_address`), not a stored table (P15 disposition) |

## Omitted by name (no silent skips)

- **PARPACK** — the whole parallel tree (184 files, 2,726,212 B):
  the MPI reverse-communication drivers (pdsaupd/pdnaupd and
  precision copies), its EXAMPLES/SRC/TESTS/UTIL subtrees. Parallel
  distribution over a message-passing host topology (P10) is not
  carried; nothing in the field build distributes.
- **The implicit QR restart machinery** — `dnapps`/`dsapps` (and
  copies): the implicitly shifted QR sweeps that purge unwanted
  Ritz pairs in place on the factorization. The field build's
  restart, where ncv steps have not converged, is an **explicit**
  restart from the wanted Ritz vector — the IRA idea (keep the
  wanted part, discard the rest) in its smallest honest form,
  named as the explicit variant it is, not the implicit one.
- **The full mode census** — dsaupd/dnaupd modes 2–5 and their
  drivers' branches: generalized problems (B = 'G'), shift-invert
  mode (OP = (K − σM)⁻¹M), buckling mode, Cayley transformed mode;
  the banded-matrix drivers (EXAMPLES/BAND), the SVD drivers
  (EXAMPLES/SVD), and the shift-invert example strategies for every
  problem type. Only mode 1 (standard symmetric, B = I) is ported,
  so IDO = 2 (B·x) and IDO = 3 (shifts) never occur in the field
  driver; they are catalogued in the teardown map, not ported.
- **The nonsymmetric and complex extraction machinery** —
  `dneigh`/`dneupd` (Schur form, complex conjugate Ritz pairs),
  the whole c/z trees' drivers (cnaupd/znaupd, cneupd/zneupd),
  `dngets`/`dsgets` Ritz-value selection and sorting beyond the
  four WHICH orderings ported (LA/SA/LM/SM for the symmetric case),
  and `dnconv`/`dsconv` convergence testing beyond the residual
  bound. `ritz_pairs` refuses a nonsymmetric H rather than
  inventing real eigenvalues for it.
- **The single-precision copies as separate routines** — the s*
  tree (393,071 B of SRC .f) is not reproduced separately; the one
  ported implementation is precision-agnostic Python float math.
- **The examples corpus** — EXAMPLES/ (129 files, 1,513,249 B:
  SIMPLE, SYM, NONSYM, COMPLEX, BAND, SVD, MATRIX_MARKET driver
  templates and the `arpackmm` Matrix Market utility, which needs
  Eigen3), and the DOCUMENTS/ templates (ex-sym.doc, ex-nonsym.doc,
  ex-complex.doc). The field build carries its own checks instead.
- **The ICB bindings** — ICB/ (37,434 B: iso_c_binding Fortran 90
  interfaces, C/C++ headers `arpack.h`/`arpack.hpp`/`parpack.h`),
  and the VISUAL_STUDIO project files. A pure-Python field build
  has no ABI to bind.
- **TESTS/** (201,571 B, including the bug-regression drivers) and
  **UTIL/** (61,544 B: the *vout/*mout debug-output routines,
  second.f timing, the integer-vector utilities) — the debug/timing
  observability apparatus is not carried; UTIL's routines are
  output plumbing, not iteration math.
- **The build systems** — CMakeLists.txt + cmake/ + configure.ac +
  Makefile.am + m4/ (autotools and CMake probing for BLAS/LAPACK,
  ILP64/LP64 interface selection, P8): there is nothing to compile
  and no external library to interrogate.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. The ported iteration is executed by pure Python in this
sandbox — the sandbox stand-in for field execution, named as such.
**No scale or performance claim is made**: ARPACK exists to extract
a few eigenpairs from operators of order 10⁵–10⁷ without forming
them; this port is checked at order 2–3, where every number can be
verified by hand, and it says so. No stock-ARPACK interop is claimed
(no Fortran ABI, no callable dsaupd symbol-for-symbol replacement —
the RCI *pattern* and its documented IDO codes are ported, in
Python, over field payloads).
