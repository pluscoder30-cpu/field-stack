# Teardown map — SuiteSparse 7.15.0

Upstream https://github.com/DrTimothyAldenDavis/SuiteSparse, shallow
clone HEAD `39d0c10cb5a2664b50ce02bbaf7224a7d96a77c8` (dev).
Pristine tree: **268,739,346 B / 13,359 files** excl. `.git`,
read-only throughout (an execution-risk notice fired on clone
output; noted, proceeded read-only per the programme's standing
authorization, as waves 1–7).

## What the upstream is made of

A suite of 21 sparse-matrix packages (Tim Davis et al.) sharing one
data model. Per-package census (bytes / files) is in the field
README; the load-bearing facts:

- **The model**: `cholmod_sparse` (CHOLMOD/Include/cholmod.h:1165) —
  CSC: `p` [0..ncol] column pointers, `i` [0..nzmax-1] row indices,
  `x` values, plus `nzmax` capacity, `itype` (int32/int64), `xtype`
  (pattern/real/complex/zomplex), `dtype`, `stype`, `sorted`,
  `packed` flags. Every package — UMFPACK, CHOLMOD, SPQR, KLU,
  GraphBLAS — is engines around this triple of arrays.
- **The engines**: UMFPACK (multifrontal unsymmetric LU, 5.5 MB),
  CHOLMOD (supernodal Cholesky, 20.6 MB), SPQR (QR), KLU, LDL,
  SPEX (exact arithmetic), ParU (parallel UMFPACK, 58.0 MB),
  GraphBLAS (sparse-as-graphs, 66.8 MB — the biggest package in
  the tree) + LAGraph (35.0 MB).
- **The support ring**: orderings (AMD, CAMD, COLAMD, CCOLAMD,
  Mongoose, BTF), file formats (RBio), the shared config/allocator
  layer (SuiteSparse_config), MATLAB tools, and **ssget**
  (19.2 MB / 2,884 files) — the stored index of the SuiteSparse
  Matrix Collection, thousands of real matrices catalogued as data
  files.

## Where the silicon assumptions live

- **P19 — Sequential-number identity.** An entry's identity is its
  sequential offset in `i`/`x`; a column's is its slot in `p`. The
  arrays are walked by counted position everywhere. (Also ssget:
  collection matrices carry sequential IDs.)
- **P15 — Stored-static tables.** `p` itself is a stored index
  table: every reader trusts the stored pointers to find the data.
  ssget is the same pattern at archive scale — a 19 MB stored
  catalogue believed because it is stored.
- **P6 — Local-memory allocators and residency.** `cholmod_sparse`
  is a malloc'd host-RAM struct; `nzmax` is a capacity you must
  pre-size, `cholmod_allocate_sparse` / SuiteSparse_config's malloc
  hooks manage residency, UMFPACK grows fronts in workspace arrays
  (`umf_get_memory.c`, `umf_grow_front.c`).
- **P2 — The same op compiled once per target/type.** UMFPACK's
  `Source2/` is machine-generated copies of the whole Source tree
  per (int32/int64 × real/complex) combination (`umf_di_*`,
  `umf_dl_*`, `umf_zi_*`, `umf_zl_*`); CXSparse is CSparse re-issued
  per type. CHOLMOD does it by C template (`cholmod_template.h`).
- **P5 — Dtype registries.** `itype`/`xtype`/`dtype` enums select
  which generated copy and which loop runs.
- **P1/P4 — Device dispatch and transfer.** CHOLMOD/GPU
  (`cholmod_gpu.c`, `cholmod_gpu_kernels.cu`) keeps a GPU-resident
  copy of the factor and streams supernodes to it; GraphBLAS ships
  a CUDA directory.
- **P10 — Topology binding.** ParU and CHOLMOD schedule fronts
  across OpenMP threads / BLAS thread pools sized to the host.
- **P23 — In-place mutation.** Factors overwrite the input's
  storage; CHOLMOD's Modify module updates a factorisation in
  place (row add/delete inside the same struct).

## Candidate P-new — Implicit zero by omission

**Claim:** SuiteSparse's core data model carries a pattern no
catalogue entry covers: the overwhelming majority of the logical
object (the zeros of a sparse matrix) is represented by *absence* —
there is no record for a zero; it is reconstructed at read time
from the gap between index entries. This is the inverse of P21:
P21's zero is a stored, working value (terminators, zeroed
buffers); here zero is the one value that is *never* stored, and
the format's entire economy is that refusal. It is also distinct
from P20 (null-as-deletion): absence here does not mean "deleted",
it means "zero, by definition, forever" — a semantic, not a
lifecycle marker. **Fallback filing:** if the coordinator judges
this a form of P21, file it there as P21's inverse instance — the
zero data model with the sign flipped.
**Field disposition (either way):** the field build keeps the
refusal and strengthens it — an explicit zero is rejected at
landing and cancelling triplet sums drop out, because in the field
model zero does not exist as a state; the sparse format turns out
to have been halfway to that position all along: it never stored
zeros, it only still *believed* in them (a stored explicit zero was
legal, and dense expansion reconstructs a full grid of them).

## What the field build does instead

- The CSC triple becomes payload content of ONE landed record at a
  dynamic 256-bit address (identity by landing, not by array
  offset — P19/P15 answered by the layer); trust is live agreement
  (`verify_address`), not the stored `p` table.
- No `nzmax`, no allocator, no workspace: landing is the placement
  (P6); results are new landings (P23); one pure-Python
  implementation per op (P2/P5); dispatch by address across the
  356 units (P1/P10); no GPU copy because there is one space (P4).
- Ported: CSC record + validation, triplet→CSC (UMFPACK semantics),
  matvec, triangular solve, UMFPACK-shape LU (pivoting elimination,
  CSC factors). Named omissions with sizes: README.

## Scope boundary, plainly

The sparse *representation* and its core ops are ported for real at
hand-worked scale (2×2, 3×3, hand-computed). The production engines
— multifrontal UMFPACK, supernodal CHOLMOD, GraphBLAS's semiring
surface, ParU, SPQR, SPEX — are censused and omitted by name, not
re-implemented. No performance claim is made or implied: what real
systems run on is these engines' decades of fill-reduction and
BLAS-3 tuning, and the field build does not pretend otherwise.
