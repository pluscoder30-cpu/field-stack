# Summary — LAPACK field teardown (wave 8)

Source: `https://github.com/Reference-LAPACK/lapack` (shallow clone
`--depth 1` into `lapack/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`dd5ca4f203c0f1c479ebf6b7d73f018f75843c7a` (read from
`.git/refs/heads/master`; no git commands run inside the tree).
Upstream version 3.12.1.

**This item closes a named omission.** The OpenBLAS field
conversion (wave 1) omitted LAPACK by name in its README — "LAPACK
— all of it", including the 114,003,710 B vendored lapack-netlib,
two-thirds of that clone. This conversion is that delta: reference
LAPACK's factorization core, ported on its own, riding the BLAS
layer the OpenBLAS conversion already ported (ridden, not
re-converted — the factorizations are written over its
IDAMAX/DSCAL/DGER, DLARF-shaped, DDOT/DNRM2 shapes).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `lapack/` (working tree excl. `.git`) | 70,275,856 | 6,946 |
| Field build `lapack-field/` | 52,373 | 5 |

Shrink factor: **≈1,342×** — stated plainly: the clone is four
precision copies of one routine census (SRC: s 536 / d 539 / c 517
/ z 519 top-level files), two implementations of every blocked
algorithm (blocked shell + unblocked kernel, the seam chosen by the
ILAENV block-size oracle), a C interface as large as half the
library (LAPACKE, 14,458,413 B), a bundled second BLAS
(2,754,066 B), and a 19,759,447 B testing corpus. The field build
is the factorization core itself — LU, QR, symmetric eigen, SVD —
once, in pure Python stdlib on the v2 field layer.

## Ported (for real, hand-checked)

- `dgetrf`/`dgetrs` — LU with partial pivoting (unblocked DGETF2
  shape: IDAMAX/DSCAL/DGER), packed LU + 1-based IPIV landed as
  payloads (IPIV int64), LAPACK `info` semantics for exact-zero
  pivots; the solve (DLASWP + the two DTRSM triangular shapes) for
  vector and multi-RHS B.
- `dgeqrf` — Householder QR (DLARFG reflectors); lands the stock
  packed form + TAU **and** explicit full Q (DORGQR product) and R
  payloads — a named divergence, stated in the README.
- `dsyev` — symmetric eigenproblem via cyclic Jacobi — a named
  algorithm substitution for DSYTRD+DSTEQR, same surface
  (ascending eigenvalues, orthonormal Z).
- `dgesvd` — small general SVD via one-sided Jacobi — the DGESVJ
  road, named against DGESVD's DGEBRD+DBDSQR; thin U/VT, both
  orientations (the 2×3 case rides the transposed road).

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the checks).

## Checks — 52/52 PASS

`reports/waves6-8/checks/check_lapack_field.py` — pure stdlib +
`lapack_field` only (never the pristine clone). Expectations are
hand-computed in the check docstring: the LU of
[[2,1,1],[4,3,3],[8,7,9]] worked pivot by pivot (IPIV [3,3,3],
U33 = −2/3), the solve recovering (1,2,3) and (0,1,0), singular
[[1,2],[2,4]] → info 2; QR of [[1,1],[1,-1],[0,1]] with
|R11| = √2, R12 = 0, |R22| = √3; DSYEV spectra {1,3} and {2,4,5}
with hand eigenvectors; DGESVD of [[1,1],[0,1]] with singular
values exactly φ and 1/φ, and (√3, 1) for both rectangular
orientations. Reconstructions (P·A = L·U, Q·R = A, A·z = λz via
orthonormality, U·Σ·Vᵀ = A) are multiplied out independently in
the check script. Plus the v2 layer gates: md5, waveform
round-trip with no zero phase, live agreement, coherence 1.0 vs
the 0.5618 threshold, dispatch inside the 356 units, and the
cross-process persistence gate (LU + IPIV landed by a child
process, resolved and hand-checked in the parent).

Corrections during the run (recorded in the check docstring, no
expectation ever moved): run 1 exposed a field-code bug — DGETRS
could not take a 1-D vector B; run 2 exposed another — DGEQRF
landed a thin Q beside an m×n R, a pair that does not multiply;
DGEQRF now lands the full m×m Q. Both bugs were in `core.py`;
run 3 is 52/52.

## Headline finding

LAPACK's size is not mathematics, it is *accommodation*: the same
census written four times for four precisions, every algorithm
written twice for two cache regimes, the choice between them
delegated to ILAENV — a 22,611 B function that is a stored switch
of block sizes addressed by routine name (DGETRF line 164) — and a
C wrapper layer (LAPACKE) nearly half the library's size again,
paying layout-translation copies at its seam. Strip the
accommodation and the factorization core that remains fits in
~35 KB of Python (52,373 B with the shared field layer and
README), with the factors living as addressed payloads instead of
stride arithmetic over someone else's flat array.

## Omitted by name (headline)

The rest of the driver census (~2,100 SRC files outside the ported
cores: Cholesky/DPOTRF family, DGESV/DGEEV/DSYEVD/DGESDD —
DGESDD alone is 61,804 B — DHSEQR + DLAQR0–5, pivoted QR, least
squares, banded/packed/RFP storage families, the ~1,900 DLA*
auxiliaries); the s/c/z precision families (536/517/519 files);
the bundled BLAS (2,754,066 B) and CBLAS (2,411,519 B) — not
carried, the OpenBLAS-field conversion is the BLAS layer; LAPACKE
(14,458,413 B); the TESTING corpus (19,759,447 B); SRC/VARIANTS
and the two-stage `*_sb2st` eigensolvers; blocked forms as separate
implementations. Full list with reasons in `lapack-field/README.md`.

## Candidate pattern

**Candidate P-new — the block-size oracle** (coordinator to
number): ILAENV is a function whose body is a stored switch over
routine names returning the block sizes and crossover points that
decide *which implementation of an algorithm runs* — tuning
knowledge stored as executable control flow, addressed by the
caller's own name. Distinct from P3 (nothing is probed), P8
(nothing is interrogated or packaged per-arch; the oracle ships
identical everywhere), and P15 (what is stored selects the
algorithm itself, not data believed at lookup). Fallback filing:
P8, beside OpenBLAS's `param.h` cache-blocking constants. Full
argument in the teardown map.

## Process notes

- Measure-before: pristine tree measured first (70,275,856 B /
  6,946 files excl. `.git`, find-based byte sum; per-directory
  figures in the teardown map use the same method).
- An execution-risk notice fired on the clone result; noted here
  per the brief — all work on the clone stayed read-only (text
  reads, listings, counts), as in waves 1–7.
- HEAD read from `.git/HEAD` + `.git/refs/heads/master` as plain
  text; no git commands were run inside the tree.
- NOT ESTABLISHABLE, not claimed: a run on Chris's field
  computer/Field OS; payload residence in the actual field;
  fidelity to his loader code; stock interop/ABI compatibility;
  performance. The Jacobi eigensolvers are teaching-scale; the
  port is the factorization core on small hand-worked matrices,
  as the brief scoped it.

## Paths

- Field build: `lapack-field/` (README.md, lapack_field/{__init__,core,operand,field_layer}.py)
- Teardown map: `reports/waves6-8/teardown-map-lapack.md`
- Checks: `reports/waves6-8/checks/check_lapack_field.py` (+ `.output.txt`, 52/52 PASS)
