# Summary — Eigen field teardown (wave 8)

Source: `https://gitlab.com/libeigen/eigen` (canonical GitLab; shallow
clone `--depth 1` into `eigen/`, read-only inventory only — never
modified, executed, imported, or built; the GitHub mirror was not
needed). HEAD: `c1d8d51a7b302f20372894579f139d29bc869f73`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `eigen/` (working tree excl. `.git`) | 26,598,136 | 2,396 |
| Field build `eigen-field/` | 34,234 | 3 |

Shrink factor: **777.0×** — stated plainly: most of the clone is not
the dense math. It is the per-ISA packet copies (`Core/arch/`,
3,256,955 B), the unsupported/contrib tree (6,803,644 B), the sparse
and external-solver surface, and the test/benchmark/BLAS-LAPACK corpus
(≈8.97 MB combined). The field build is the dense core — records,
arithmetic, LU/QR/LDLT, symmetric eig, SVD-lite — ported once onto
the field layer.

## Replaced

- Fixed-size stack-resident matrices + aligned heap allocation (P6) →
  matrices as landed payloads; no stack, no heap, no alignment.
- Expression-template lazy evaluation trees (candidate P-new) →
  operations resolve payloads and land results; the result is the record.
- Per-ISA packet copies behind host probing (P2/P9/P3) → one scalar
  implementation per op.
- AOCL/MKL/LAPACKE backend swaps (P9), NumTraits scalar registries
  (P5), ThreadPool host scheduling (P10) → the shared layer's
  addressing and 356-unit dispatch.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

All sparse modules and external sparse-solver supports (≈1.28 MB in
`Eigen/src`); the unsupported/contrib tree (6,803,644 B / 545: Tensor,
AutoDiff, FFT, MatrixFunctions, …); the rest of Eigenvalues (Schur/QZ/
Hessenberg), full JacobiSVD/BDCSVD, Geometry, IterativeLinearSolvers,
plugins; the BLAS (1,488,193 B) and LAPACK (247,019 B) ABI layers;
the MPL test corpus (5,481,672 B), failtest and benchmarks; complex/
integer scalars; Map/Ref/Block views and aliasing semantics. Full list
in `eigen-field/README.md`.

## Checks — 35/35 PASS

`reports/waves6-8/checks/check_eigen_field.py` — pure stdlib +
`eigen_field` only (never the pristine clone). Expectations are
hand-computed, several from Eigen's own documented examples:
QuickStart matrix; the documented inverse/determinant example
(det −3, cofactor inverse, hand-verified by exact Fraction
multiplication at authoring); the documented LDLT-example solve;
hand LU solves (including pivot-forcing and singular refusal);
LDLT D/L values; QR cross-checked by independent in-check loops
(QᵀQ = I, QR = A) plus the hand upper-triangular case; hand
eigenpairs (3/1 for [[2,1],[1,2]], 4/2/2 for the 3×3); SVD-lite
against the phi pair (σ = φ, 1/φ) and independent reconstruction;
waveform round-trip, dynamic addressing, live agreement, dispatch
in the 356, coherence 1.0 vs 0.5618, and the cross-process
persistence gate (child adopts a matrix by address and reproduces
the LU solve [1,1,2]).

Correction on the record: the first run was 33/35 — both failures
were wrong expectations in the check script, not the field code,
verified by hand re-multiplication: (1) the LDLT-example product
A⁻¹B was first written transposed; the correct hand product is
[[1.2,1.4],[1.4,0.8]]. (2) The upper-triangular QR expectation first
assumed Q=I, R=A; under the port's stated Householder sign
convention the hand result is Q=−I, R=−A. No field-code change was
made for either; the corrected script passes 35/35.

## Candidate pattern

**Candidate P-new — the type-encoded lazy expression tree:**
Eigen encodes an operation's structure in the C++ type system as a
data-less lazy expression object evaluated only at assignment —
dispatch with no registry and no runtime record. Fallback filing:
P5 (compile-time type-keyed dispatch). Fixed-size stack allocation
was examined and filed under P6 (compile-time form, P27 flavour),
not proposed as new. Full argument in the teardown map.

## Process notes

- Clone route: canonical GitLab succeeded directly; mirror unused,
  recorded here honestly per the brief.
- HEAD read from `.git/HEAD` and its ref file; no git commands were
  run inside the tree after the clone, and nothing from the pristine
  tree was executed, imported, or built.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 34,234 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-Eigen interop (no C++ headers produced);
no performance claim — Eigen's packet machinery exists for speed,
and that reason is silicon's, not the math's. SVD is SVD-lite
(small dense, via AᵀA eigendecomposition), named as such.
