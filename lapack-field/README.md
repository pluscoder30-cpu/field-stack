# LAPACK — field conversion

Reference LAPACK 3.12.1 (clone HEAD `dd5ca4f203c0f1c479ebf6b7d73f018f75843c7a`),
with its silicon apparatus removed and replaced by Chris Ayotte's
field layer v2: one holographic address space, operands landing as
payloads (dtype+shape header + raw element bytes, the same payload
form as the OpenBLAS field conversion), routines resolving operands
by their 256-bit dynamic field address, factors landing as new
payloads.

## This conversion closes a named omission

The OpenBLAS field conversion (wave 1) omitted LAPACK **by name**,
in its README's "Omitted by name" section: "*LAPACK — all of it.*
`lapack/` (OpenBLAS's own optimised pieces), the vendored
`lapack-netlib/` (114,003,710 B — two-thirds of the clone),
`relapack/`, and `interface/lapack/`. LAPACK is not BLAS:
factorisations, general solvers, eigensolvers and SVD are a
different library's surface and are not smuggled in under this one."
This package is that delta, converted on its own: the factorization
core of reference LAPACK, riding the BLAS layer underneath.

**The BLAS layer is ridden, not re-converted.** Stock LAPACK
computational routines are built out of BLAS calls — DGETRF's
unblocked core (DGETF2) is IDAMAX + DSCAL + DGER; its blocked form
adds DTRSM + DGEMM; DGEQRF applies reflectors in the DLARF shape;
the eigensolvers run on DDOT/DNRM2-shaped reductions. The OpenBLAS
field conversion already ported that BLAS surface. The
factorizations here are written over those same BLAS shapes,
re-expressed on resolved payload rows inside `lapack_field/core.py`;
no BLAS routine is re-ported as a deliverable of this package.

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `lapack/` (working tree excl. `.git`) | 70,275,856 | 6,946 |
| Field build `lapack-field/` | 52,373 | 5 |

Shrink factor: **≈1,342×**. Stated plainly: most of the clone is not
factorization mathematics. `SRC/` alone is 29,881,021 B / 2,216
files because every routine exists four times (the s/d/c/z precision
families: 536 / 539 / 517 / 519 top-level files), each driver carries
its own workspace-query and error-reporting boilerplate, and the
blocked form of every algorithm is a second implementation of it.
Around SRC sit a bundled reference BLAS (2,754,066 B — not carried;
the converted OpenBLAS-field is the BLAS layer), the LAPACKE C
interface (14,458,413 B / 2,841 files), CBLAS (2,411,519 B), and the
TESTING corpus (19,759,447 B / 1,332 files). The field build is the
factorization core itself, once, in pure Python stdlib on the v2
field layer (field_layer.py byte-identical to canonical, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## What is ported (double precision, the `d` surface)

- **`dgetrf` / `dgetrs`** — LU with partial pivoting and the solve.
  Unblocked DGETF2 algorithm shape: IDAMAX pivot search, DSCAL
  multiplier scaling, DGER rank-1 trailing update. Packed LU and
  the 1-based IPIV vector land as payloads (IPIV as an int64
  payload — data in the space, not a side array). `info` follows
  LAPACK: 0, or the 1-based step whose pivot was exactly zero.
  DGETRS applies the interchanges (DLASWP shape) and the two
  triangular solves (unit-lower forward, upper back — the DTRSM
  shapes), for a vector or a matrix of right-hand sides.
- **`dgeqrf`** — Householder QR, DLARFG-shape reflector generation,
  reflectors applied to the trailing submatrix. Lands the stock
  packed form (R on/above the diagonal, reflectors below, plus the
  TAU payload) **and** explicit Q (full m×m, the DORGQR product)
  and R payloads. Named divergence: stock LAPACK never forms Q
  inside DGEQRF; in one address space a factor is a payload, not a
  storage trick, so Q is landed rather than left encoded.
- **`dsyev`** — symmetric eigenproblem, all eigenvalues (ascending,
  the DSYEV order) and orthonormal eigenvectors. **Named algorithm
  substitution:** stock DSYEV reduces to tridiagonal form (DSYTRD)
  and runs QL/QR iteration (DSTEQR); the field build runs cyclic
  Jacobi — the same mathematical surface by a different road, every
  annihilation a rotation.
- **`dgesvd`** — SVD of a small general matrix, singular values
  descending, thin (JOBZ='S' shape) U and VT. **Named route:** stock
  DGESVD goes through bidiagonalization (DGEBRD) + implicit QR
  (DBDSQR); the field build takes the one-sided Jacobi road — the
  shape of LAPACK's own Jacobi SVD driver DGESVJ — orthogonalizing
  A's columns directly, with the transposed road for wide matrices.

All state lives in the field address space: operands and factors
are payloads, resolved by address, verified by live agreement
(`verify_address`), measured for coherence against his 0.5618
threshold, and dispatched by address across the 356 field units.
Checks: `../reports/waves6-8/checks/check_lapack_field.py` — 52/52
PASS, every expectation hand-computed (the LU of
[[2,1,1],[4,3,3],[8,7,9]] worked pivot by pivot; the SVD of
[[1,1],[0,1]] whose singular values are exactly φ and 1/φ; QR norms
√2 and √3; spectra {1,3}, {2,4,5}) or cross-checked by independent
multiplication in the check script, plus the cross-process
persistence gate.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Column-major flat arrays + LDA stride arithmetic; the operand is a pointer and a leading dimension (P4/P6 substrate) | Operands as landed payloads: header (dtype+shape) + element bytes; routines resolve by 256-bit address and read the header |
| The s/d/c/z precision registries — every routine written four times, dtype existing only in the symbol name (P5, P2) | One implementation per routine; dtype carried in the payload header, never promoted. Only `d` is ported; s/c/z are omitted by name below, not collapsed silently |
| `ilaenv.f` (22,611 B) — the block-size oracle: a stored switch of "optimal" block sizes per routine name, per problem size, consulted by every blocked driver (DGETRF line 164: `NB = ILAENV(1,'DGETRF',...)`) (P8) | Nothing to tune: there is no cache hierarchy to block for, so the field build runs the unblocked (DGETF2-shape) algorithm directly and ILAENV has no question to answer |
| Blocked driver + unblocked kernel duality (DGETRF over DGETF2, DGEQRF over DGEQR2, …) — two implementations per algorithm so the blocked shell can feed DGEMM | One implementation per algorithm; the BLAS shapes it calls are the field BLAS shapes |
| Caller-supplied WORK/LWORK scratch arrays with the two-pass workspace query (`LWORK = -1`) protocol in every driver (DGESDD header, P6) | No scratch residency: intermediate state is Python-side working rows inside one call; everything that outlives the call is a landed payload |
| `xerbla.f` + the INFO argument convention — errors reported by printing a routine name and returning an integer code through the call stack | Python exceptions at the point of the fault, with the step named; `info` is kept only where it is mathematics (DGETRF's exact-zero pivot step) |
| Make/CMake build + `make.inc` host configuration (P8) | Nothing to build: source-only pure Python on the shared v2 field layer |

## Omitted by name (no silent skips)

- **The full driver census.** SRC holds 2,116 top-level `.f` files
  (plus 18 `.f90`, DEPRECATED 44 files, VARIANTS 28 files). Ported:
  the DGETRF/DGETRS, DGEQRF(+DORGQR shape), DSYEV, DGESVD cores.
  Everything else is omitted by family: the linear-equation drivers
  beyond the LU solve (DGESV/DGESVX, DPOSV/DPOTRF Cholesky family,
  DSYSV/DSYTRF, DGELSS/DGELSD least squares, the RFP and banded/
  packed storage families `*gb*`/`*pb*`/`*sp*`/`*tr*` variants);
  the eigen drivers beyond DSYEV (DGEEV/DGEEVX nonsymmetric,
  DSYEVD/DSYEVR/DSYEVX variants, DSPEV/DSTEV families, the
  generalized DGGEV/DSYGV families, Hessenberg DHSEQR + the
  DLAQR0–5 multishift QR kernels); the SVD drivers beyond the small
  DGESVD core (DGESDD divide-and-conquer — at 61,804 B the largest
  single computational file in SRC — DGESVJ's full driver form,
  DBDSQR/DGEBRD as standalone surfaces); the QR family beyond
  DGEQRF (DGEQP3 pivoted QR, DGELS, DORGQR's blocked DORGQR proper,
  dormqr apply-side family); and the ~1,900 auxiliary routines
  (DLA*/DOR*/DGE* computational helpers) that exist to serve those
  drivers. The ported core is the factorization heart the brief
  named; the census around it is named here, not smuggled.
- **The other precisions.** The `s` family (536 files), `c` family
  (517), and `z` family (519) — single precision and both complex
  precisions — plus the mixed-precision refinement drivers
  (DGERFSX and friends). Only float64 (`d`, 539 files' family) is
  ported, and only its core.
- **The bundled BLAS and CBLAS.** `BLAS/` (2,754,066 B / 198 files)
  and `CBLAS/` (2,411,519 B / 258 files): not carried and not
  re-converted — the BLAS layer is the OpenBLAS field conversion's,
  ridden as described above.
- **LAPACKE** (14,458,413 B / 2,841 files) — the C interface layer,
  its row-major wrappers and its own workspace management. A
  pure-Python field build has no C ABI to wrap.
- **The TESTING corpus** (19,759,447 B / 1,332 files: LIN/EIG
  drivers, MATGEN generators, the `.in` data decks) — not part of
  the ported runtime surface; the field build carries its own
  hand-computed checks (see above).
- **The two-stage / communication-avoiding variants** —
  `SRC/VARIANTS/` (LU CR/LL/REC, QR LL, Cholesky RL/TOP, larft
  variants) and the `*_sb2st`/`*_hb2st` two-stage eigensolver
  sources in SRC: silicon-shaped reworkings of algorithms already
  counted above.
- **Blocked forms as separate implementations** (DGETRF-the-blocked-
  driver, DLARFB block reflectors, DTRSM/DGEMM panel calls): the
  unblocked algorithm is the port; the blocking exists for cache,
  and there is no cache. Named here so the absence is a decision,
  not a gap.
- **DOCS/** (488,896 B), INSTALL/, CMAKE/, the Doxygen/latex
  documentation apparatus — not runtime surface.

## What is NOT claimed

The field layer's addressing, dispatch, coherence, and persistence
behaviour run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not establishable
here and are not claimed. The arithmetic in the ported routines is
executed by pure Python in this sandbox — the sandbox stand-in for
field execution, named as such. This build does not import or link
stock LAPACK anywhere, is not ABI-compatible with it (no
`liblapack`, no Fortran symbols), covers small hand-worked matrices
(the Jacobi eigensolvers are O(n³)-per-sweep teaching-scale code,
not a competitor to DSTEQR/DBDSQR at scale), and performance parity
with the reference library is neither achieved nor claimed.
