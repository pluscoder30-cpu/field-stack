# Summary — ceres field teardown (wave 8)

Source: `https://github.com/ceres-solver/ceres-solver` (shallow clone
`--depth 1` into `ceres/`, read-only inventory only — never modified,
executed, imported, or built). HEAD:
`63e4aa11b6e716b75e546d9fed543ff239c8e87f` (refs/heads/master, read
from `.git/HEAD` and its ref file; no git commands run inside the
tree beyond the clone itself).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `ceres/` (working tree excl. `.git`) | 12,047,187 | 795 |
| Field build `ceres-field/` | 41,413 | 4 |

Shrink factor: **290.9×** — stated plainly: nearly half the clone
(5,552,460 B) is BAL bundle-adjustment test data in `data/`, and most
of the rest is the solver census, the sparse/CUDA substrate, and the
autodiff/manifold machinery named as omitted below. The field build
is the LM core itself — residual blocks, Jacobians, robust losses,
the damped step, the Schur complement — ported once onto the field
layer.

## Replaced

- `Problem`'s object graph, parameter blocks identified by raw
  `double*` host pointers (P18, pointer form) → residual blocks and
  the problem record as landed payloads; identity is the dynamic
  256-bit address assigned at landing.
- Eigen / SuiteSparse / CUDA solver backends behind the
  `LinearSolverType` registry (P5, P1, P2) → one scalar dense solve
  plus the Schur path over resolved payloads. **Ceres rides
  Eigen/sparse linear algebra conceptually — converted separately
  this wave (Eigen, SuiteSparse field builds); not re-ported here,
  and the dense solve is named as this slice's stand-in.**
- Preallocated block-sparse Jacobian matrices in host RAM (P6) →
  Jacobians computed per iteration from resolved block records,
  folded straight into the normal equations.
- In-place minimizer state (P23) → every LM iteration is a new
  landed phase-space record; the accept/reject history rides the
  dynamic binary waveform; the solution is a landed payload.
- Thread-pool evaluation (P10) → dispatch by address across the
  356 units.
- **The Schur-complement structure is ported for real:**
  `schur_solve` eliminates a named parameter block
  (S = H_bb − H_ba·H_aa⁻¹·H_ab), solves the reduced system, and
  back-substitutes — checked against an exact rational solve, and
  exercised inside the LM solver itself.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The full solver census beyond LM (line search, Dogleg, CGNR,
coordinate descent, first-order/L-BFGS solvers); the manifold and
autodiff machinery beyond the slice (Jet, AutoDiff/DynamicAutoDiff,
numeric diff, sphere/product/line manifolds); the sparse and CUDA
linear algebra (`*sparse*` ≈ 426,418 B, `cuda*` ≈ 222,521 B in
internal/); the Schur apparatus beyond the core structure (templated
eliminators, iterative/implicit Schur, preconditioners); covariance
estimation; the remaining loss functions (SoftLOne, Arctan,
Tolerant, Tukey, composed/scaled); general problem composition
(multiple mixed-size parameter blocks, constraints, C API,
callbacks); and examples/docs/tests/data (incl. the 5,552,460 B
`data/` tree). Full list with sizes in `ceres-field/README.md`.

## Checks — 36/36 PASS

`reports/waves6-8/checks/check_ceres_field.py` — pure stdlib +
`ceres_field` only (never the pristine clone). Covers: the upstream
Huber/Cauchy/Trivial loss triples against hand-computed values
(Huber a=1 s=4 → (3, ½, −1/16); Cauchy a=1 s=3 → (log 4, ¼, −1/16);
etc.); analytic residuals/Jacobians against hand values; the dense
solve and both Schur eliminations against an **exact rational
(fractions) solve computed independently in the check**; the
**upstream curve fit on exact synthetic data** — the example's own
documented generating parameters (m = 0.3, c = 0.1,
`examples/curve_fitting.cc`) recovered from the example's start
(0, 0) to 1e-9, cost < 1e-20; an exact line fit recovering (2, 3),
including through the Schur path; the **robust-loss outlier case**
— plain LSQ equals the hand closed form (5205/825, −8.4909…) while
Huber lands at (2.083, 2.778) and Cauchy at (2.001, 2.997), i.e. the
robust hand result differs from plain LSQ as required; landed-record
structure (11 block records, problem record, iteration steps from
1), waveform accept-history round-trip, coherence = 1.0 vs the
0.5618 threshold, live agreement, dispatch inside the 356, and the
**cross-process persistence gate** (child process resolves the
solution by address, reproduces the parameters, live agreement
holds).

Correction on the record: none needed — the first full run passed
36/36. (A leftover drafting fragment in the check docstring was
cleaned after the run; no expectation or field code changed, and the
suite was re-run to the recorded output afterwards.)

## Headline finding

Ceres's LM core is small, documented, portable math; its 12 MB is
scale-and-substrate: enum-registered solver backends riding Eigen /
SuiteSparse / CUDA, a block-sparse Jacobian preallocated in host
RAM, and parameter identity by raw host pointer. The one piece of
the sparse world's structure that belongs to the core — the Schur
complement — ports cleanly and is exact against rational arithmetic
at this scale.

## Process notes

- Clone proceeded normally; no execution-risk notice was observed
  on the clone result in this session. Work proceeded read-only per
  the recorded authorization (Chris's direct go, 2026-12-07 18:23
  MST, plus prior tree-wide approvals): metadata inventory and
  plain text reading only; the clone was never executed, imported,
  built, or checked out further.
- No candidate P-new: parameter-block identity by raw `double*`
  pointer is filed as an instance of existing **P18**
  (physical-address identity — identity as location in host-owned
  memory), with the fallback filing stated in the teardown map.
  The solver-backend registries are P5 at library scale.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 41,413 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-Ceres interop (no C++ ABI, no
problem-file compatibility); **no performance or scale claim** —
checks run at toy scale (2-parameter fits, ≤11 observations);
Ceres's omitted apparatus exists for sparse problems at
bundle-adjustment scale, and that reason is the substrate's, not
the LM core's.
