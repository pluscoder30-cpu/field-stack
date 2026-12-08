# ceres — field conversion

Ceres Solver (nonlinear least squares — fitting, calibration), with
its silicon apparatus removed and replaced by Chris Ayotte's field
layer: one holographic address space, residual blocks and iteration
records assigned dynamic 256-bit addresses as they land, trust =
live agreement recomputed from the landing phase (see
`ceres_field/field_layer.py` — v2: phi phase walk, dynamic binary
waveform, dynamic epoch-keyed addressing, coherence vs 0.5618).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `ceres/` (working tree excl. `.git`) | 12,047,187 | 795 |
| Field build `ceres-field/` | 41,413 | 4 |

Shrink factor: **290.9×**.

HEAD: `63e4aa11b6e716b75e546d9fed543ff239c8e87f` (master, shallow clone).

## Honest starting point

Ceres's core idea is portable math: a problem is a sum of squared
residuals, ½Σ ρᵢ(‖rᵢ(x)‖²); the Levenberg-Marquardt strategy
linearizes the residuals, forms the normal equations, solves the
damped system, and keeps the step only if the cost actually falls.
What makes the stock clone 12 MB is everything around that math that
exists because of silicon and scale: the linear algebra delegated to
Eigen / SuiteSparse / CUDA solver backends selected from enum
registries, parameter blocks identified by their raw host-memory
pointers (`double*`), the Jacobian assembled into preallocated
block-sparse matrices in host RAM, autodiff over templated Jet types,
manifolds for constrained parameterizations, and a solver census
(trust-region, line-search, dogleg, CGNR, coordinate descent, …)
sharing one Minimizer framework.

**The Eigen/sparse note, stated plainly.** Ceres rides Eigen and
sparse linear algebra conceptually — its Jacobian is a block-sparse
matrix and its normal equations are solved by sparse Cholesky / QR /
Schur-complement factorizations. That substrate was converted
separately this wave (the Eigen and SuiteSparse field builds); this
slice does NOT re-port it. The field build here solves its (tiny,
dense) systems with one scalar Gaussian elimination, and names that
as the stand-in it is.

**The Schur-complement structure is carried for real.**
`schur_solve` partitions the (damped) normal equations into an
eliminated block and a kept block, forms
S = H_bb − H_ba·H_aa⁻¹·H_ab, solves the reduced system, and
back-substitutes — the exact structure of Ceres's
SCHUR_COMPLEMENT / schur_eliminator machinery, where bundle
adjustment eliminates the point block and solves only for cameras.
It is checked against an exact rational solve, and the LM solver
itself can run a fit through the Schur path (checked).

So this conversion ports, in **pure Python stdlib**:

- **Residual blocks as landed records** — one payload per
  observation (model, x, y); a problem record payload naming the
  block addresses and parameter names.
- **Residuals + analytic Jacobians** for three models, one of them
  the upstream example's own (`exp_mc`: r = y − exp(m·x + c),
  `examples/curve_fitting.cc`), plus a line (`line_ab`) and
  y = a·exp(b·x) (`exp_ab`).
- **The Levenberg-Marquardt core** — normal equations from the
  landed blocks, damped solve (H + λ·diag H)δ = −g, accept only on
  actual cost decrease, λ ← λ/3 on success, λ ← 2λ on rejection;
  every iteration landed as a phase-space record (steps start at 1),
  the accept/reject history landed on the dynamic binary waveform,
  the solution landed as a payload.
- **The upstream's robust losses, formulas verbatim**
  (`loss_function.h` / `loss_function.cc`): Trivial, Huber, Cauchy,
  each returning the (ρ, ρ′, ρ″) triple in s = ‖r‖², entering the
  normal equations as IRLS weights w = ρ′(s).
- **The Schur complement** as above.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `Problem`'s in-memory object graph: residual blocks held as C++ objects, parameter blocks identified by their raw `double*` host pointers (P18, pointer form) | Residual blocks and the problem record as landed payloads; identity is the dynamic 256-bit address assigned at landing; parameters are values inside the iteration/solution records |
| Eigen / SuiteSparse / CUDA linear-solver backends selected by the `LinearSolverType` enum registry — DENSE_QR, SPARSE_NORMAL_CHOLESKY, CGNR, … (P5, P1, P2) | One scalar dense solve (`solve_dense`) plus the Schur path, over resolved payloads. The Eigen/sparse substrate itself is the separate Eigen / SuiteSparse field builds of this wave, not re-ported here |
| Block-sparse Jacobian assembled into preallocated host-RAM matrices (`block_sparse_matrix.cc`, `compressed_row_sparse_matrix.cc`, block evaluate preparers) (P6) | Jacobians are computed per iteration from the resolved block records and folded straight into the normal equations; nothing is resident, nothing is preallocated |
| Trust-region minimizer framework state mutated in place across iterations (`trust_region_minimizer.cc`, 32,949 B) (P23) | Each iteration is a NEW landed record; the history is the address chain plus the waveform accept track; nothing is mutated in place |
| Parallel evaluation / thread pools over the host topology (`parallel/` + evaluation machinery, num_threads options) (P10) | Nothing to schedule: work is dispatched by address across the 356 field units |
| CMake dependency probing (Eigen3 REQUIRED, SuiteSparse, CUDA toolkit, Threads) and per-host build (P3, P8) | No build step: pure Python, loads identically everywhere; nothing to probe — the constitution is declared (356 units) |

## Omitted by name (no silent skips)

- **The full solver census** — everything except the LM slice:
  the line-search minimizer and its strategies, Dogleg, CGNR,
  coordinate descent, the gradient-problem (first-order) solvers,
  L-BFGS and the other first-order methods, and the trust-region
  framework generality around LM (`*minimizer*` ≈ 122,979 B,
  `*solver*` ≈ 309,053 B in `internal/ceres/`).
- **Manifold / autodiff machinery beyond the slice** — the
  Manifold interface and its concrete manifolds (sphere, product,
  line; `include/ceres/*manifold*` 74,602 B, `internal/ceres/*manifold*`
  65,441 B), the Jet autodiff type (`jet.h` 59,104 B, internal jet
  ≈ 93,196 B), AutoDiffCostFunction / DynamicAutoDiff, and numeric
  differentiation. This slice uses hand-written analytic Jacobians
  for its three models only.
- **The sparse / CUDA linear algebra** — the block-sparse and
  compressed-row matrix machinery, sparse Cholesky/QR backends and
  their SuiteSparse/Eigen bindings (`*sparse*` ≈ 426,418 B across
  `internal/ceres/`), and the whole CUDA solver stack (`cuda*`
  ≈ 222,521 B). Named as Ceres's conceptual substrate; converted
  separately this wave where it is Eigen/SuiteSparse proper.
- **The Schur machinery beyond the core structure** — the templated
  schur eliminator family, iterative / implicit Schur solvers, and
  Schur preconditioners (`*schur*` ≈ 190,075 B). The complement
  structure itself is ported; its sparse templated apparatus is not.
- **Covariance estimation** (`*covariance*` ≈ 87,425 B + header).
- **The remaining loss functions** — SoftLOne, Arctan, Tolerant,
  Tukey, Composed/Scaled loss wrappers. Huber and Cauchy are
  ported; the rest are named here, not carried.
- **Problem generality** — multiple parameter blocks per residual
  block with mixed sizes, parameter-block constraints / subsets,
  constant blocks, residual-block loss composition per block beyond
  one problem-wide loss, the C API (`c_api`), callbacks, gradient
  checker, and the evaluation/preordering/visibility machinery.
- **Examples, docs, tests, and data** — `examples/` (413,037 B,
  bundle adjuster / BAL / NIST suites among them), `docs/`
  (1,045,606 B), `data/` (5,552,460 B — BAL problem data), and the
  117 `*_test.cc` files in `internal/ceres/`. The field build
  carries its own checks (see
  `../reports/waves6-8/checks/check_ceres_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. No
stock-Ceres interop (no C++ ABI, no problem-file compatibility). No
performance or scale claim: checks run at toy scale (2-parameter
fits, ≤11 observations) and say so — Ceres's reason for the omitted
apparatus is speed at bundle-adjustment scale, and that reason is
the substrate's, not the LM core's.
