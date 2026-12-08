# Teardown map — Eigen (pristine clone, read-only inventory)

Clone source: `https://gitlab.com/libeigen/eigen` (canonical GitLab,
shallow clone `--depth 1` — succeeded, no mirror needed).
Clone: `eigen/` — 26,598,136 bytes / 2,396 files (working tree excl. `.git`).
HEAD: `c1d8d51a7b302f20372894579f139d29bc869f73` (master), read from
`.git/HEAD` + ref file. Read-only only — never executed, imported, or built.

## What Eigen is made of

Header-only C++ template machinery: `Eigen/` is 9,733,504 B / 465 files
of headers (`Eigen/src/Core` alone 6,482,665 B / 238). Around it:
`contrib/` (the unsupported modules, 6,803,644 B / 545), `test/`
(5,481,672 B / 366), `blas/` (1,488,193 B), `benchmarks/` (754,906 B),
`doc/` (731,867 B), `lapack/` (247,019 B).

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `Eigen/src/Core/arch/` — packet math per ISA: AVX, AVX512, SSE, NEON, AltiVec, RVV10, SVE, SME, MSA, LSX, HVX, GPU, SYCL, ZVector subtrees | 3,256,955 B / 94 | P2, P9, P3 | Every core op exists once per instruction set; `ConfigureVectorization.h` probes compiler/host macros (`__AVX512F__`, `__SSE2__`, …) and binds the matching copy |
| `Eigen/src/Core/util/Memory.h` — `handmade_aligned_malloc`, aligned realloc, stack-vs-heap buffer macro keyed on `EIGEN_STACK_ALLOCATION_LIMIT` | 77,830 B | P6 | Payloads must sit in aligned host memory (stack or heap) before packet ops can touch them; alignment is over-allocated and pointer-adjusted (`GeneralProduct.h` does the same by hand) |
| Fixed-size storage: `DenseStorage.h` (27,961 B), `Matrix.h` — a fixed-size matrix's array is a member of the C++ object, sized by template parameters, living on the caller's stack; `Macros.h:56-58` sets the 131,072-byte stack-allocation limit | in Core | P6 (+ candidate below) | Size is a compile-time property of the *type*; where the data lives (stack vs heap) is decided by that type-level size |
| Expression templates: `CwiseBinaryOp.h` (7,971 B), `Product.h` (17,616 B), the `*Op.h` / `*Evaluator.h` / `AssignEvaluator.h` layer across Core | in Core | candidate P-new (below); P5 in part | An expression `a+b*c` is not data and not a result: it is a nested C++ *type* (`CwiseBinaryOp<…>`) encoding the operation tree, evaluated lazily only when assigned, with aliasing rules (`noalias()`, `eval()`) policing the evaluation |
| Vendor/backend specialisations: `Assign_AOCL.h`, `Assign_MKL.h`, `*_LAPACKE.h` variants in LU/QR/Cholesky/SVD/Eigenvalues | in modules | P9, P2 | Core ops swapped for AMD AOCL / Intel MKL / LAPACKE implementations at compile time |
| `NumTraits.h` + per-scalar specialisation web; `MathFunctions.h` per-type overloads | in Core | P5 | Behaviour selected from trait registries keyed by scalar type |
| `Eigen/src/ThreadPool` | 85,834 B / 11 | P10 | Parallel evaluation scheduled over a host thread pool |
| Sparse + external solvers (SparseCore/LU/Cholesky/QR, Cholmod/SuperLU/UmfPack/Pardiso/PaStiX/SPQR/KLU/Metis supports) | ≈1.28 MB in `Eigen/src` | P6, P5 | Compressed-column host arrays plus bindings to external Fortran/C solver libraries — omitted by name, not ported |
| `blas/` + `lapack/` | 1,735,212 B / 80 | P9 | Fortran-ABI re-implementations/wrappers of the same math for the BLAS/LAPACK silicon-era ABI |

P1/P4/P7 do not appear in the dense core (no device tiers or transfers
in a CPU header library; no type promotion — scalar types are exact
template parameters, arguably the opposite discipline).

## Candidate P-new — the type-encoded lazy expression tree

**Argument:** Eigen's central data model has no catalogue home. An
operation's structure — which operands, which op, in which nesting —
is encoded in the C++ *type system* as a lazily evaluated expression
object that carries no coefficient data at all; the "program" for an
evaluation is a type, materialised only at assignment, and whole
correctness rules (aliasing, temporary creation, evaluation order)
exist to manage that ghost layer. It is not P5 (no registry is
consulted — the type *is* the dispatch), not P26 (the blob there is
runtime data; here nothing exists at runtime until evaluation), and
not P2 (the copies differ by ISA; expression types differ by
*operation shape*). **Fallback filing if the coordinator disagrees:**
P5, as a compile-time, type-keyed dispatch registry.
**Field disposition:** no expression objects — an operation resolves
its operand payloads and lands its result; the result is the record.

Also examined, filed under existing patterns rather than proposed:
fixed-size stack allocation is **P6** in compile-time form (residency
decided by type-level size, stack below the 131,072-byte limit, heap
above it) with a **P27** flavour (the placement decision is fully
static, made at compile time) — reported as an instance, not a new
pattern, because P6's disposition already covers it.

## Disposition

Ported dense core, replaced pieces, and every omitted piece by name:
`eigen-field/README.md`. Sparse, unsupported/contrib, the full
Schur/QZ eigenvalue surface, full SVD, geometry, iterative solvers,
the BLAS/LAPACK ABI layers, and the test/benchmark corpus are omitted
by name there.
