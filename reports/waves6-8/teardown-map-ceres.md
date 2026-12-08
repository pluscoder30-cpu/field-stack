# Teardown map — ceres-solver (pristine clone, read-only inventory)

Clone source: `https://github.com/ceres-solver/ceres-solver` (shallow
clone, `--depth 1`)
Clone: `ceres/` — 12,047,187 bytes / 795 files (working tree excl. `.git`).
HEAD: `63e4aa11b6e716b75e546d9fed543ff239c8e87f` (refs/heads/master).
Read-only only — never executed, imported, or built.

## What the upstream is made of

A C++ nonlinear least-squares library: `include/ceres/` (648,986 B /
60 files) is the public surface (Problem, Solver, CostFunction,
LossFunction, Manifold, autodiff headers, Jet); `internal/ceres/`
(4,149,352 B / 548 files, 117 of them `*_test.cc`) is the engine —
minimizers, linear solvers, sparse matrices, Schur machinery, CUDA
solvers; `examples/` 413,037 B; `docs/` 1,045,606 B; `data/`
5,552,460 B of BAL (bundle adjustment) problem data — 46% of the
clone is test data for a problem class the slice does not port.

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| Linear-solver backends: Eigen dense/sparse, SuiteSparse CHOLMOD/SPQR bindings, CUDA dense/sparse solvers (`cuda*` files), selected by the `LinearSolverType` enum in `solver.h` (49,888 B) | `*sparse*` ≈ 426,418 B; `cuda*` ≈ 222,521 B in internal/ | P5, P1, P2 | The step equation has no single implementation — it is a registry of compiled backends per substrate (host sparse libs, GPU), chosen by enum + build flags |
| Block-sparse Jacobian substrate: `block_sparse_matrix.cc`, `compressed_row_sparse_matrix.cc`, `block_evaluate_preparer.*`, `block_jacobian_writer.*` (`block*` ≈ 172,882 B, `compressed*` ≈ 87,686 B) | ≈ 260,568 B | P6 | The Jacobian exists only as preallocated sparse arrays in host RAM, sized from the problem's block structure before evaluation |
| Parameter-block identity by raw pointer: `Problem::AddResidualBlock(..., double* x, ...)` — a parameter block IS its host memory address; residual blocks store those pointers | throughout `problem.h` (25,602 B) / `problem_impl` | P18 (pointer form) | Identity = where the doubles sit in host RAM; move the array and the problem loses its parameters |
| Trust-region minimizer framework: `trust_region_minimizer.cc` (32,949 B), strategies (LM 7,040 B + dogleg etc.), step evaluator, preprocessor — solver state mutated in place iteration over iteration | `*minimizer*` ≈ 122,979 B; `trust*` ≈ 106,346 B | P23 | One long-lived solver object whose fields are the iteration state; history exists only as the current field values |
| Autodiff substrate: `jet.h` (59,104 B) + internal jet (≈ 93,196 B), `autodiff_cost_function.h` and dynamic variants | ≈ 210,000 B | P2 (type-level) | Differentiation is compiled per (residual-size × parameter-size) template instantiation — the same derivative code generated once per shape |
| Manifolds: `include/ceres/*manifold*` (74,602 B) + internal (65,441 B) | 140,043 B | — | Constrained parameterizations (sphere/product/line) as C++ class machinery over the pointer blocks |
| Schur machinery: `schur_complement_solver.cc` (14,862 B), `schur_eliminator*`, iterative/implicit Schur solvers, Schur preconditioners | `*schur*` ≈ 190,075 B | P6 | The complement itself is portable math (ported); its stock form is templated over block sizes and fused to the sparse substrate above |
| Parallel evaluation: thread pools, `num_threads` options, concurrent queues (`parallel*` ≈ 70,166 B, `concurrent_queue.h`) | ≈ 70,166 B+ | P10 | Evaluation is scheduled across the host's thread topology |
| Build: CMake probes Eigen3 (REQUIRED, 3.4.0…5), SuiteSparse ≥ 7.6.1, CUDAToolkit, Threads; options WITH_CUDA / WITH_SUITESPARSE / EIGENSPARSE switch backends | `CMakeLists.txt` + `cmake/` (92,898 B) | P3, P8 | The artifact that builds is a function of what the host offers |

## Patterns carried (catalogue numbers)

- **P5 — dtype/kernel registries, solver form.** `LinearSolverType`,
  `TrustRegionStrategyType`, `DoglegType`, `PreconditionerType`:
  behaviour selected from enum registries whose entries are the
  compiled backends. The registry is the architecture.
- **P1 — device dispatch.** CUDA solver types route the step
  equation to a named GPU substrate; dense/sparse/CUDA is a
  placement decision the user must make per problem.
- **P2 — the same op compiled once per target.** Per-backend copies
  of the linear solve, and per-shape template instantiations of the
  autodiff evaluation.
- **P6 — local-memory allocators and residency.** The block-sparse
  Jacobian and the normal-equation matrices are preallocated host-RAM
  structures; nothing computes until the problem is resident in them.
- **P18 — physical-address identity, pointer form.** A parameter
  block is identified by its `double*` — identity is a host memory
  address. Filed as an instance of P18 (Limine's physical addresses),
  not a new pattern: the mechanism differs (virtual pointer vs
  physical address), the assumption — identity is location in a
  memory the host owns — is the same. Fallback if the coordinator
  disagrees: it stands next to P16/P19 as an identity-by-location
  instance either way.
- **P23 — in-place state mutation.** The minimizer's iteration state
  lives in fields of a long-lived object, overwritten each step.
- **P10 — thread/process topology binding.** Parallel evaluation and
  preconditioner construction sized to host threads.
- **P3 / P8 — host probing at configure/build time.** CMake's
  find_package interrogation decides which solvers exist at all.

P4 does not appear as transfer engines (no host↔device copies are
user-visible; CUDA solvers imply them but the clone's surface is the
solver registry, filed under P1/P5). P7 does not appear.

## No new pattern

Nothing here needs a candidate P-new. The one arguable case —
parameter identity by raw pointer — is filed under existing **P18**
with the argument above and its fallback stated. The solver census
is P5 at library scale, not a new mechanism.

## The Eigen/sparse relationship, and the Schur note

Ceres does not contain its linear algebra; it *rides* it — Eigen is
a hard requirement, SuiteSparse and CUDA are build-time options, and
the Jacobian's block sparsity is the interface between the LM core
and that substrate. In this wave Eigen and SuiteSparse are converted
as items in their own right; this map records the dependency rather
than re-tearing it down. What this slice takes from the sparse
world is the one piece of structure that belongs to the LM core
itself: the **Schur complement** — eliminate a parameter block from
the normal equations, solve the reduced system, back-substitute.
In stock Ceres that structure exists because bundle adjustment's
point block is huge and sparse; the structure is portable math and
is ported (dense, scalar) and checked against exact rational
arithmetic.

## Honest thickness note

The LM core is genuinely separable — it is documented (the docs'
modelling/tutorial material and the example programs state the
model, the loss formulas, and the generating parameters the checks
use) and small. The honest limit is the same as hnswlib's, inverted
in scale: Ceres's reason for most of its 12 MB is *scale and
generality* — sparse problems with millions of parameters, manifold
constraints, autodiff for arbitrary functors. The port claims the
core at toy scale only, and names everything else above.

## Disposition

Ported core, replaced pieces, and every omitted piece by name: the
tables in `ceres-field/README.md`. The full solver census, the
manifold/autodiff machinery beyond the slice, the sparse/CUDA linear
solvers, and covariance are omitted by name — stated plainly there.
