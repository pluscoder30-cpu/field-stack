# Teardown map — LAPACK (pristine clone, read-only inventory)

Clone source: `https://github.com/Reference-LAPACK/lapack` (shallow
clone, `--depth 1`). Clone: `lapack/` — 70,275,856 bytes / 6,946
files (working tree excl. `.git`). HEAD:
`dd5ca4f203c0f1c479ebf6b7d73f018f75843c7a` (read from
`.git/refs/heads/master`, no git commands run inside the tree).
Upstream version: LAPACK 3.12.1 (CMakeLists.txt). Read-only only —
never executed, imported, or built. (An execution-risk notice fired
on the clone result; work proceeded read-only on Chris's recorded
authorization, as in waves 1–7.)

This item is a **delta**: the OpenBLAS field conversion (wave 1)
omitted LAPACK by name — all of it, including the 114,003,710 B
vendored lapack-netlib inside that clone. This map covers the
reference LAPACK tree itself, and the field build closes the
omission for the factorization core, riding the already-converted
OpenBLAS-field BLAS layer (never re-converted here).

## The tree, inventoried

| Part | Bytes | Files | What it is |
|---|---|---|---|
| `SRC/` | 29,881,021 | 2,216 | The library: 2,116 top-level `.f` + 18 `.f90`, plus `DEPRECATED/` (44 files) and `VARIANTS/` (28 `.f`) |
| `TESTING/` | 19,759,447 | 1,332 | LIN/EIG test drivers, MATGEN matrix generators, `.in` data decks |
| `LAPACKE/` | 14,458,413 | 2,841 | The C interface (2,557 files in `src/` alone): per-routine C wrappers, row-major adapters, its own workspace handling |
| `BLAS/` | 2,754,066 | 198 | Bundled reference BLAS (172 files in `BLAS/SRC`) — a second, unoptimized BLAS shipped so LAPACK can build standalone |
| `CBLAS/` | 2,411,519 | 258 | The C BLAS interface |
| `DOCS/` | 488,896 | 8 | Documentation sources |
| `INSTALL/`, `CMAKE/`, root build files | ~522,529 | ~70 | make.inc machinery, CMake modules, second-precision / timing probes |

## Silicon/host-bound parts inside SRC

| Part | Evidence | Patterns | What binds it |
|---|---|---|---|
| Precision quadruplication: top-level SRC files by first letter — s 536, d 539, c 517, z 519 (plus 23 i/l/x auxiliaries) | `ls SRC` census | P5, P2 | Every algorithm is written four times, once per precision; dtype exists only in the symbol name (`dgetrf_` vs `sgetrf_` vs `zgetrf_`), so the "registry" is the file tree itself |
| `ilaenv.f` (22,611 B) — ILAENV, the block-size oracle: a stored switch returning "optimal" block sizes / crossover points per routine name and problem size; DGETRF consults it at line 164 (`NB = ILAENV(1,'DGETRF',' ',M,N,-1,-1)`) and branches blocked vs unblocked on the answer | `SRC/ilaenv.f`, `SRC/dgetrf.f:164` | P8 (fallback filing for the candidate below) | Algorithm *structure* — not just constants — is chosen from a stored tuning table whose values encode cache hierarchies of machines the code will never meet at compile time |
| Blocked/unblocked duality: DGETRF (6,316 B) is a blocked shell over DGETF2; DGEQRF over DGEQR2; DLARFB applies reflectors in blocks so the trailing update becomes a DGEMM | `SRC/dgetrf.f` CALL census (DGEMM, DTRSM, DGETRF-recursion into panels, DLASWP) | P8, P4 | Two implementations per algorithm, the seam placed where the cache is: panels factored scalar-wise, trailing matrices updated in Level-3 blocks |
| WORK/LWORK caller-scratch protocol: every driver takes a caller-allocated WORK array and supports the `LWORK=-1` workspace-query pass (DGESDD, 61,804 B — the largest computational file in SRC — header lines 20–156 document WORK/IWORK at length) | `SRC/dgesdd.f` | P6 | Scratch residency is the caller's problem, sized by a query protocol, in flat host memory the library does not own |
| Column-major flat storage + LDA: an operand is a pointer plus a leading dimension; submatrices are address arithmetic, and transpose/uplo are reinterpretations of the same bytes | throughout SRC | P4, P6 | The data model is Fortran host RAM layout; nothing exists except as an offset in a resident array |
| `xerbla.f` (2,544 B) + INFO codes: errors are printed routine names and integer returns threaded through every call | `SRC/xerbla.f` | — | Error handling shaped by the Fortran ABI: no exceptions exist, so the call stack is the error channel |
| LAPACKE's row-major adapters (in `LAPACKE/`, 14,458,413 B): C row-major calls are served by transposing/copying into column-major buffers, or by mathematically transposing the problem | `LAPACKE/src` census | P24 (twin ABI surfaces), P4 | The same library maintained twice at the ABI seam, with data shuffled between layouts at every crossing |

## Patterns carried (catalogue numbers)

- **P5 — dtype and kernel registries.** The registry here is the
  filename space itself: 2,111 of SRC's files are the s/d/c/z
  copies of one routine census. There is no dispatch table to
  point at because the symbol name *is* the dispatch.
- **P2 — the same op compiled once per silicon target**, in its
  precision form: the quadruplication above is P2 with the axis
  rotated from ISA to precision — one algorithm, four bodies,
  selected by name at link time.
- **P8 — build-time silicon interrogation and per-arch packaging.**
  ILAENV's stored block sizes and the make.inc/CMake host
  configuration are the tuning-constant half of P8 (the OpenBLAS
  map filed `param.h`'s cache-blocking constants here too).
- **P6 — local-memory allocators and residency.** The WORK/LWORK
  protocol is P6 pushed across the API boundary: the library
  allocates nothing; the caller must pre-resident every scratch
  byte, sized by the query pass.
- **P4 — host↔device transfer engines and memory hierarchies**, in
  layout form: column-major + LDA means every operand's meaning is
  its stride pattern in one flat memory; LAPACKE's adapters pay a
  copy whenever the caller's layout differs.
- **P24 — twin ABI surfaces.** LAPACKE is the second surface over
  the same mathematics, maintained file by file (2,557 wrapper
  sources).

## Candidate pattern (for the coordinator to number)

**Candidate P-new — the block-size oracle.** ILAENV is not a
constant table in a header (P8's usual shape) and not a runtime
probe (P3): it is a *function* whose body is a stored switch over
routine names returning the block sizes and algorithm crossover
points that decide which of two implementations of an algorithm
runs, and in what panel widths. The tuning knowledge lives as
executable code, addressed by the caller's own name. Distinct from
P8 because nothing is interrogated and nothing is packaged per
arch — the oracle ships identical everywhere and its answers are
believed identically everywhere; distinct from P15 (stored-static
trust tables) because what is stored is not data believed at
lookup but control flow that selects the algorithm itself.
**Fallback filing:** P8 (per-target tuning constants), where the
OpenBLAS conversion's `param.h` blocking constants already sit —
if the coordinator judges the oracle a table by other means, it
belongs beside them.

## What the field build does instead

`lapack-field/` ports the factorization core once, for real, on the
v2 field layer: `dgetrf`/`dgetrs` (LU with partial pivoting,
unblocked DGETF2 shape), `dgeqrf` (Householder QR, packed form +
explicit Q and R landed), `dsyev` (symmetric eigenproblem, cyclic
Jacobi road — named substitution for DSYTRD+DSTEQR), `dgesvd`
(small general SVD, one-sided Jacobi road — the DGESVJ shape, named
against DGESVD's DGEBRD+DBDSQR). Operands and factors are payloads
in one holographic address space (dtype+shape header + element
bytes, the OpenBLAS-field payload form); IPIV lands as an int64
payload; there is no ILAENV because there is no cache to block for,
no WORK array because nothing needs caller-managed residency, and
no precision copies because dtype rides in the header. The BLAS
shapes the factorizations call (IDAMAX/DSCAL/DGER, DLARF-shaped
application, DDOT/DNRM2) are the already-converted OpenBLAS-field
surface, ridden — this package's deliverable is the LAPACK layer
above them, and it closes the OpenBLAS conversion's named LAPACK
omission. Full ported/omitted lists in `lapack-field/README.md`;
checks (52/52, hand-computed expectations) in
`reports/waves6-8/checks/check_lapack_field.py`.
