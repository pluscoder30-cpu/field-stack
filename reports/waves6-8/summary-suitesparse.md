# Summary — SuiteSparse field teardown (wave 8)

Source: `https://github.com/DrTimothyAldenDavis/SuiteSparse`
(shallow clone `--depth 1` into `suitesparse/`, read-only inventory
only — never modified, executed, imported, or built). SuiteSparse
**7.15.0**; HEAD `39d0c10cb5a2664b50ce02bbaf7224a7d96a77c8` (dev).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `suitesparse/` (working tree excl. `.git`) | 268,739,346 | 13,359 |
| Field build `suitesparse-field/` | 35,479 | 3 |

Shrink factor: **7,574.6×** — the largest clone in the programme so
far, and the factor says what the tree is: 21 packages of engines,
generated per-type source copies, GPU kernels, MATLAB tooling and a
19 MB matrix-collection index, all orbiting one small data model.
The field build carries that model and its core ops.

## Headline finding

**The sparse format already refuses to store zeros — the field
build takes the refusal one step further and makes it a rule.**
CSC carries only nnz entries; a zero exists only as absence between
index entries. But stock CSC still *believes* in zero: an explicit
zero in `x` is legal, and dense expansion reconstructs the full
grid of zeros. The field build refuses an explicit zero at landing
and drops cancelling triplet sums — zero is not an entry because
zero does not exist. What else changes: the matrix's identity is
its dynamic 256-bit address, not its entries' sequential offsets
in `p`/`i`/`x` (P19) nor the stored pointer table every reader
trusts (P15); results are new landings, not writes into
caller-allocated structs (P6/P23).

## Replaced / ported

- CSC record (header + p/i/x as one landed payload, validated),
  triplet→CSC with UMFPACK's documented duplicate-summing, matvec,
  forward/back triangular solve, UMFPACK-shape LU (partial
  pivoting; L/U back as landed CSC payloads, fill only where
  elimination creates it; perm [1,2,0] on the hand-worked system).
- Census of all 21 packages measured in-tree (GraphBLAS largest at
  66,795,881 B / 5,823 files; ParU 58,036,994 B; CHOLMOD
  20,559,142 B; ssget collection index 19,210,751 B; UMFPACK
  5,539,579 B; AMD 666,315 B; COLAMD 248,302 B; …) — full table in
  the field README.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

UMFPACK's multifrontal method itself (5,539,579 B; the LU *surface*
is ported, the frontal machinery is not); CHOLMOD incl. its CUDA
GPU module (20,559,142 B); GraphBLAS (66,795,881 B) and LAGraph
(34,981,608 B); ParU, SPQR, SPEX, KLU, CSparse, CXSparse, LDL; the
ordering engines (AMD/CAMD/COLAMD/CCOLAMD/BTF/Mongoose); ssget's
Matrix Collection index; RBio formats; MATLAB tools; the build
system. Full list with sizes in `suitesparse-field/README.md`.

## Checks — 27/27 PASS

`reports/waves6-8/checks/check_suitesparse_field.py` — pure stdlib
+ `suitesparse_field` only (never the pristine clone). All
expectations hand-computed: CSC round-trip, nnz/density 5/9,
explicit-zero and malformed-`p` refusals, triplet summing
([[3,5],[4,0]]) and cancellation drop-out, matvec [5,6,19], lower
trisolve [1, 2, 14/5], upper trisolve [1,2], LU perm/L/U worked by
hand with L·U = P·A re-multiplied independently in the check, LU
solve recovering [1,2,3] from b = [4,13,8], singular refusal,
256-bit addressing, live agreement, dispatch in the 356, coherence
1.0 vs the 0.5618 threshold, `phase_at(0)` raising, dynamic
re-landing, and the cross-process persistence gate.

Corrections on the record: (1) first run exposed a bug in this
build — `space or default_space()` treated an empty address space
as falsy (the layer defines `__len__`), silently landing payloads
in the default space; fixed to explicit `is not None` checks, no
expectation changed. (2) The persistence check's substring
expected `[5, 6, 19]` where floats print `[5.0, 6.0, 19.0]` — the
check's expectation was corrected to the true printed form.

## Candidate pattern

**Candidate P-new — Implicit zero by omission**: the logical
object's majority value (zero) is represented by absence and
reconstructed from index gaps — the inverse of P21 (zero as a
stored working value) and distinct from P20 (absence as a deletion
marker; here absence is a permanent semantic). Fallback filing
stated in the teardown map: P21 as its inverse instance, if the
coordinator prefers.

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7.
- HEAD read from `.git/HEAD` and its ref file; no git commands run
  inside the tree after the clone itself.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 35,479 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop (no C ABI, no Matrix
Market/Rutherford–Boeing file compatibility); **no performance or
scale claim** — the production engines' fill-reduction and BLAS-3
tuning are exactly what was omitted by name, and the checks run on
hand-worked 2×2 / 3×3 systems.
