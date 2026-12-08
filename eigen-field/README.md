# Eigen — field conversion

Eigen (C++ header-only dense/sparse linear algebra), with its silicon
apparatus removed and replaced by Chris Ayotte's field layer v2: one
holographic address space, payloads assigned a dynamic 256-bit hash
address as they land, phi phase walk, no-zero dynamic binary waveform,
wave-carrier shapes, coherence vs the 0.5618 threshold, dispatch across
the 356 units (see `field_layer.py`, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `../eigen/` (working tree excl. `.git`) | 26,598,136 | 2,396 |
| Field build `eigen-field/` | 34,234 | 3 |

Shrink factor: **777.0×**. Eigen starts as 9,733,504 B of headers in
`Eigen/` alone (465 files) plus tests, BLAS/LAPACK layers and the
contrib (unsupported) tree — the factor is mostly the per-ISA packet
copies, the sparse/external-solver surface, and the test/benchmark
corpus, none of which is the dense math itself.

## Ported for real (`eigen_field.py`, pure Python stdlib)

- **Matrix/vector records as landed payloads** — shape + entries in
  the payload; identity is the landing address, not a C++ object
  address or a compile-time type. Add/sub/scale/transpose/product,
  trace, Frobenius norm — checked against hand values, including
  Eigen's own `doc/examples/QuickStart_example.cpp` matrix.
- **Solve via LU with partial pivoting** (`PartialPivLU` shape),
  determinant and inverse on top of it — checked against the
  documented `TutorialLinAlgInverseDeterminant.cpp` matrix
  (det −3, cofactor inverse) and hand solves, including a
  pivot-forcing system.
- **Householder QR** (`HouseholderQR` shape; sign convention
  alpha = −sign(x₀)‖x‖ stated in the checks) — Q/R as landed
  matrices, verified by independent in-check loops (QᵀQ = I, QR = A).
- **LDLT** factorisation and solve for SPD matrices — checked
  against the documented `TutorialLinAlgExSolveLDLT.cpp` system.
- **Symmetric eigendecomposition** (`SelfAdjointEigenSolver`'s
  surface, via Jacobi rotations) — hand eigenpairs of 2×2 and 3×3.
- **SVD-lite** — singular values/vectors via the symmetric
  eigendecomposition of AᵀA, small matrices only; checked against
  the phi pair (σ = φ, 1/φ for [[1,1],[0,1]]) and reconstruction.
  Rank-deficient U columns beyond the rank are host-side zeros in
  the returned record, never a landed state — named, not hidden.
- **Sign waveform** — a matrix's entry sign pattern lands on the
  dynamic binary waveform (`land_waveform`) as a phase track.

Results are new landings; nothing is mutated in place (no Eigen
in-place `lu().solveInPlace`-style aliasing semantics).

## Replaced

| Stock piece | Field replacement |
|---|---|
| Fixed-size matrices as compile-time-sized stack arrays (`DenseStorage.h`, 27,961 B; `EIGEN_STACK_ALLOCATION_LIMIT` 131072 in `Macros.h`, stack-vs-heap chosen per size in `Memory.h`) (P6, candidate P-new fallback) | One landed payload per matrix, any size; no stack, no heap, no size threshold |
| Expression templates: operations build type-encoded lazy expression trees (`CwiseBinaryOp.h`, `Product.h`, the whole `*Op.h`/`*Evaluator.h` layer) that carry no data and evaluate only on assignment | Operations resolve payloads and land results; there is no expression object — the result *is* the record (candidate P-new, see teardown map) |
| Per-ISA packet math: `Eigen/src/Core/arch/` — 3,256,955 B / 94 files of AVX/AVX512/SSE/NEON/AltiVec/RVV/SVE/MSA/LSX/HVX packet copies behind `ConfigureVectorization.h` host probing (P2, P9, P3) | One scalar implementation per operation |
| Aligned allocation machinery (`util/Memory.h`, 77,830 B: `handmade_aligned_malloc`, alignment over-allocation in `GeneralProduct.h`) (P6) | No alignment: an address resolves or it does not |
| Vendor/backend swaps: `Assign_AOCL.h`, `Assign_MKL.h`, LAPACKE variants of LU/QR/SVD/Cholesky/Eigenvalues headers (P9) | One implementation; no backend to swap |
| Scalar/dtype trait registries (`NumTraits.h` and the per-type specialisation web) (P5) | Entries are Python floats in the payload; the encoding is the payload's own record |
| `ThreadPool` module (85,834 B / 11 files) scheduling work over host threads (P10) | Dispatch by address across the 356 units |

## Omitted by name (no silent skips)

- **All sparse modules** — `SparseCore` (707,242 B / 34), `SparseLU`
  (130,029 / 17), `SparseCholesky` (138,951 / 4), `SparseQR`
  (37,472 / 2), and the external sparse-solver supports: CholmodSupport
  (29,898), SuperLUSupport (42,551), UmfPackSupport (26,682),
  PardisoSupport (20,116), PaStiXSupport (17,281), SPQRSupport (17,878),
  KLUSupport (10,105), MetisSupport (5,030), plus `OrderingMethods`
  (88,202). Sparse data models are a separate conversion.
- **The unsupported/contrib tree** — `contrib/` in this clone
  (6,803,644 B / 545 files: Tensor, AutoDiff, FFT, MatrixFunctions,
  Polynomials, Splines, LevenbergMarquardt, KroneckerProduct, BVH,
  MPRealSupport, etc.) behind the thin `unsupported/` shim (19,503 B).
- **The rest of Eigenvalues** (463,794 B / 19: RealSchur, ComplexSchur,
  QZ, Hessenberg, Tridiagonalisation beyond the symmetric-Jacobi port),
  **full SVD** (`SVD/` 189,659 B: JacobiSVD, BDCSVD — only SVD-lite is
  ported), **Geometry** (262,599 B), **IterativeLinearSolvers**
  (227,955 B), **plugins** (155,924 B), AccelerateSupport and the
  LAPACKE support headers.
- **The BLAS/LAPACK interface layers** — `blas/` (1,488,193 B / 50)
  and `lapack/` (247,019 B / 30): Fortran-ABI wrappers over the same
  math, meaningless without the silicon ABI they wrap.
- **The test/failtest/benchmark corpus** — `test/` (5,481,672 B / 366,
  the MPL-licensed test corpus), `failtest/` (45,415 B / 110),
  `benchmarks/` (754,906 B / 161), `doc/` (731,867 B / 459). The field
  build carries its own checks
  (`../reports/waves6-8/checks/check_eigen_field.py`).
- **Complex, integer, and arbitrary-precision scalar types**; the port
  is real-float only. **Map/Ref/Block views and aliasing semantics**
  (`Map.h`, `Ref.h`, `Block.h`, `noalias()`) — views are host-memory
  windows; a field build resolves whole payloads.
- **Build system** (`CMakeLists.txt`, `cmake/`, `ci/`): header-only
  C++ has no field build step; the field build is source-only Python.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no fidelity
to his loader code; no stock-Eigen interop (no C++ headers are
produced); no performance claim — Eigen's reason for the packet
copies is speed, and that reason is silicon's.
