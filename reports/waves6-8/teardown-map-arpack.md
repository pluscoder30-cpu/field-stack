# Teardown map — arpack (arpack-ng, pristine clone, read-only inventory)

Clone source: `https://github.com/opencollab/arpack-ng` (shallow
clone, `--depth 1`) — Clone: `arpack/` — 6,036,386 bytes / 492 files
(working tree excl. `.git`). HEAD: `315a4ac48aa8cc775548358776bd3fd87f73fb75`.
Read-only only — never executed, imported, or built. (An
execution-risk notice fired on the clone result; work proceeded
read-only on Chris's recorded authorization, as in waves 1–7.)

## What the upstream is made of

| Part | Size | What it is |
|---|---|---|
| `PARPACK/` | 2,726,212 B / 184 files | The MPI parallel version: pdsaupd/pdnaupd drivers and precision copies, its own EXAMPLES/SRC/TESTS/UTIL subtrees. The same RCI pattern, distributed over a message-passing host topology. |
| `EXAMPLES/` | 1,513,249 B / 129 files | Driver templates by problem class (SIMPLE, SYM, NONSYM, COMPLEX, BAND, SVD, MATRIX_MARKET), the shift-invert strategy examples, and `arpackmm` (Matrix Market tester, needs Eigen3). |
| `SRC/` | 1,176,132 B / 79 files | The sequential library. Every routine exists in precision/type copies: s* 23 .f (393,071 B), d* 23 .f (395,691 B), c* 11 .f (176,592 B), z* 11 .f (177,489 B), plus debug/stat headers and the F90 ICB shims. The symmetric double path: `dsaupd.f` (28,856 B, the RCI driver), `dsaup2.f` (32,249 B, driver core), `dsaitr.f` (30,679 B, the Lanczos iteration), `dsapps.f` (implicit restart), `dseupd.f` (34,747 B, Ritz extraction), `dstqrb.f`/`dseigt.f` (tridiagonal eigenproblem). Nonsymmetric mirrors: `dnaupd.f` (29,723 B), `dnaitr.f`, `dnapps.f`, `dneupd.f` (44,212 B). |
| `TESTS/` | 201,571 B / 17 files | Test and bug-regression drivers (bug_58, bug_79, bug_142, bug_499, bug_1315, bug_1323, …). |
| `UTIL/` | 61,544 B / 17 files | Debug output (*vout/*mout per precision), `second.f` CPU timing, integer-vector utilities. Output plumbing, not iteration math. |
| `ICB/` | 37,434 B / 11 files | iso_c_binding F90 interfaces and C/C++ headers (arpack.h/.hpp, parpack.h) — the second ABI surface over the Fortran77 core. |
| `DOCUMENTS/` | 44,935 B / 6 files | ex-sym.doc / ex-nonsym.doc / ex-complex.doc invocation templates. |
| Build + root | remainder | CMakeLists.txt + cmake/, configure.ac + Makefile.am + m4/ (autotools), VISUAL_STUDIO/, .github/ — two build systems probing for BLAS/LAPACK and selecting ILP64/LP64. |

## Where the silicon assumptions live

- **The operator is the caller's, reached only by control inversion
  (the RCI).** `dsaupd`'s own header documents it: IDO is set
  internally "to indicate the type of operation to be performed.
  Control is then given back to the calling routine which has the
  responsibility to carry out the requested operation and call
  dsaupd with the result." IDO codes: 0 first call, -1 initial
  OP·x, 1 OP·x, 2 B·x, 3 supply shifts, 99 done. The library is a
  coroutine written by hand in Fortran77 — a language with no
  coroutines — with its continuation stored in the caller's arrays.
  See the candidate pattern below.
- **All state lives in preallocated flat caller arrays (P6).**
  WORKD is declared `workd(3*n)` and WORKL `workl(lworkl)` with
  `LWORKL >= NCV**2 + 8*NCV` enforced in dsaupd (ierr = -7); IPNTR
  is a table of integer offsets into those arrays — a vector *is*
  its offset (offset-identity, P18's form applied to a workspace
  rather than physical memory). V is a pre-sized (LDV × NCV) dense
  array: the Krylov basis exists only as columns of a declared
  rectangle.
- **The same algorithm compiled once per dtype target.** Every
  routine is copied four ways by name-mangling (s/d/c/z prefixes —
  Fortran77 has no generics, so the dtype registry is a file
  census). Filed under P2's per-target copying with the target
  being the precision, with P5 (dtype registries) as the fallback
  filing — the mechanism is a registry resolved at file-naming
  time, not a runtime probe.
- **Runtime host probing (P3).** Tolerances come from LAPACK's
  `dlamch` — machine epsilon and safe minimum read off the host
  arithmetic at runtime (`dsaitr.f`: `safmin = dlamch('safmin')`).
  The iteration's stopping behaviour is a property of the silicon
  it runs on.
- **It rides BLAS/LAPACK.** `dsaitr.f` declares `external daxpy,
  dcopy, dscal, dgemv, ddot, dnrm2, dlamch` and calls LAPACK's
  dlascl/dstqrb/dseigt: ARPACK contains almost no linear algebra
  below the Arnoldi recurrence — the dense/vector kernels are the
  BLAS/LAPACK substrate converted in this programme's earlier
  waves, linked, not carried.
- **Thread/process topology binding (P10)** in PARPACK: the same
  drivers re-implemented over MPI ranks, with the RCI loop
  replicated per rank.
- **Twin ABI surfaces (P24)** in miniature: the Fortran77 entry
  points plus the ICB C/C++ header surface describing the same
  drivers a second time.
- **Build-time silicon interrogation (P8):** both build systems
  probe for a BLAS/LAPACK to link and for the ILP64/LP64 integer
  interface; the README warns the choice "can not be automated" and
  must match the linked libraries' exported symbols.

P1/P4/P7 do not appear (no device tiers or transfers; no type
promotion — precision is chosen by which copy you call, which is
exactly the per-dtype copying above).

## Candidate pattern (for the coordinator to number)

**Candidate P-new — Control inverted through a status code
(reverse communication / coroutine-by-hand).** The library never
calls the user's operator; it *returns* to the caller with an
integer flag naming the operation it needs (IDO = -1/1: OP·x,
2: B·x, 3: shifts, 99: done), the caller performs it and re-enters,
and the iteration's continuation — everything a coroutine's stack
frame would hold — is serialized into caller-owned flat arrays
(WORKD/WORKL, addressed by the IPNTR offset table) between returns.
Argument: this is genuinely distinct from every catalogued pattern.
P1–P27 are all about where data lives, how it is compiled, or how
it is identified; this one is about *who holds control* — the
library's algorithm is split across re-entries, and the seam is a
status integer, not a callback registration (no function pointer is
ever passed: Fortran77 portable code could not rely on one). It is
also the reason ARPACK could be used from any language and with any
operator representation for three decades: the pattern is the
portability mechanism. **Fallback filing if the coordinator judges
it an instance rather than a pattern:** the state-residency half of
the mechanism files cleanly under **P6** (preallocated flat arrays
as the only place state may live) — the field disposition is the
same either way: the driver here is a state machine whose state is
a landed payload, and the caller still owns the operator.

## What the field build does instead

`arpack-field/` ports the Arnoldi/Lanczos core and the RCI pattern
at hand-checkable scale: `arnoldi()` builds the factorization step
by step with each Krylov vector and H as landed payloads;
`symmetric_eig` (cyclic Jacobi) replaces the LAPACK tridiagonal
solvers; Ritz pairs carry ARPACK's residual bound; `FieldDsaupd`
is the caller-driven IDO state machine for mode 1 (codes -1, 1, 99
occur; 2 and 3 belong to the omitted modes/restart), with the IDO
trace landed as a payload and the iteration state re-landed as a
state payload on every consumed matvec — no flat WORKD, no offsets,
no COMMON blocks. One waveform bit per Arnoldi step (extended /
breakdown) rides the dynamic binary waveform. Scope boundary,
plainly: toy scale (order 2–3, hand-verified), symmetric mode 1
plus the generic Arnoldi factorization; PARPACK, modes 2–5, the
implicit QR restart (an explicit Ritz-vector restart stands in its
place, named as such), nonsymmetric/complex extraction, the
examples corpus, and the ICB surface are omitted BY NAME in
`arpack-field/README.md`.
