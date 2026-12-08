# SuiteSparse — field build

Upstream: https://github.com/DrTimothyAldenDavis/SuiteSparse —
SuiteSparse **7.15.0** (README dated Nov 16, 2026), shallow clone,
HEAD `39d0c10cb5a2664b50ce02bbaf7224a7d96a77c8` (branch `dev`).
Pristine tree read-only: counted and text-read only, never executed,
imported, or built.

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `suitesparse/` (excl. `.git`) | 268,739,346 | 13,359 |
| Field build `suitesparse-field/` | 35,479 | 3 |

Shrink factor: **7,574.6×**. Stated plainly: most of the clone
is not the sparse idea — it is 21 packages' worth of C, generated
per-type source copies, GPU kernels, MATLAB tooling, and the ssget
index of the SuiteSparse Matrix Collection. The field build carries
the one data model all of them share — the CSC sparse matrix — and
the core ops on it.

Field layer: v2, copied verbatim from
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## The story: the sparse representation itself

Stock CSC (`cholmod_sparse`, CHOLMOD/Include/cholmod.h) is three
arrays: `p` (ncol+1 column pointers), `i` (one row index per
nonzero), `x` (one value per nonzero). A million-by-million matrix
with a million nonzeros is carried as a million entries, not a
trillion. **The format already refuses to store zeros** — a zero is
represented by absence, by there being no entry at that (row, col).

What the field build does differently:

1. **An explicit zero is refused at landing.** Stock CSC will store
   a zero value in `x` if you hand it one (it wastes an entry and
   breaks the format's own economy). Here it is a contradiction:
   zero does not exist, so it cannot be an entry. Triplet sums that
   cancel to zero drop out for the same reason.
2. **Identity is the address, not the array position.** In stock
   code an entry *is* its sequential offset in `i`/`x`, and a column
   *is* its slot in `p` (P19/P15). Here the matrix is one landed
   payload at a dynamic 256-bit address; the CSC arrays are payload
   content, resolved by address and verified by live agreement.
3. **Results are new landings.** Stock UMFPACK/CHOLMOD write into
   caller-allocated structs and workspace (P23/P6). A product, a
   factor, a solution here is a new payload linked to its source by
   address; the input is never mutated.

## Ported for real (`suitesparse_field.py`)

- **CSC matrix record** — land/get, nnz, density, dense expansion,
  full validation of the p/i/x contract.
- **`csc_from_triplets`** — UMFPACK's documented triplet→CSC
  conversion (duplicates summed, cancellations dropped).
- **`sparse_matvec`** — y = A·x over the CSC arrays.
- **`triangular_solve`** — forward/back substitution on triangular
  CSC matrices (the umf_lsolve / CHOLMOD solve core in miniature).
- **`lu_factor` / `lu_solve`** — UMFPACK-shape LU: partial-pivoting
  elimination, L and U returned as landed CSC payloads (fill carried
  only where elimination creates it), permutation as a landed
  record; factor once, solve many.

Checks: `reports/waves6-8/checks/check_suitesparse_field.py` —
**27/27 PASS**, all expectations hand-computed (matvec [5,6,19];
trisolve [1, 2, 14/5]; LU perm [1,2,0], L and U worked by hand,
L·U = P·A re-multiplied independently in the check; LU solve
recovers [1,2,3]), including the cross-process persistence gate.

Correction on the record: the first check run exposed a bug in this
build — `space or default_space()` treated an empty address space
as falsy (the layer defines `__len__`), so landings silently went
to the default space. Fixed to explicit `is not None` checks; no
expectation was changed. A second failure was the check's own
substring expectation (floats print as `5.0`), corrected to the
true printed form.

## Census of the collection (measured in the pristine tree)

| Package | Bytes | Files | What it is |
|---|---|---|---|
| GraphBLAS | 66,795,881 | 5,823 | sparse matrices as graph ops (incl. CUDA dir) |
| ParU | 58,036,994 | 191 | parallel UMFPACK (OpenMP multifrontal) |
| LAGraph | 34,981,608 | 595 | graph algorithms on GraphBLAS |
| CHOLMOD | 20,559,142 | 764 | supernodal Cholesky, incl. GPU/CUDA |
| ssget | 19,210,751 | 2,884 | index of the SuiteSparse Matrix Collection |
| Mongoose | 14,200,858 | 161 | graph partitioning for ordering |
| MATLAB_Tools | 13,271,675 | 353 | MATLAB interface/tooling |
| CXSparse | 10,940,078 | 511 | extended CSparse (complex, int64) |
| SPQR | 8,107,964 | 251 | sparse QR (Householder, multifrontal) |
| CSparse | 7,935,764 | 313 | the textbook sparse library |
| UMFPACK | 5,539,579 | 602 | unsymmetric multifrontal LU |
| SPEX | 3,366,128 | 268 | exact/rational sparse solvers |
| KLU | 1,333,889 | 122 | LU for circuit matrices (BTF + Gilbert–Peierls) |
| RBio | 919,133 | 69 | Rutherford–Boeing / Matrix Market I/O |
| LDL | 695,875 | 71 | simple LDL^T |
| AMD | 666,315 | 65 | approximate minimum degree ordering |
| CAMD | 521,707 | 57 | constrained AMD |
| SuiteSparse_config | 354,242 | 21 | shared config / allocator hooks |
| CCOLAMD | 278,279 | 31 | constrained column AMD |
| COLAMD | 248,302 | 29 | column approximate minimum degree |
| BTF | 181,344 | 38 | block triangular form |

## Omissions by name

Everything not ported is named here; nothing was silently skipped.

- **UMFPACK's multifrontal method itself** (UMFPACK, 5,539,579 B) —
  frontal matrices, element assembly, BLAS-3 updates, its generated
  Source2 per-type copies. The field build ports the LU *surface*
  (CSC in, CSC factors + permutation out) with plain pivoting
  elimination at hand-worked scale.
- **CHOLMOD** (20,559,142 B) — supernodal Cholesky, the Modify /
  MatrixOps / Partition (METIS) modules, and its GPU module
  (`GPU/cholmod_gpu.c`, `cholmod_gpu_kernels.cu` — CUDA, P1/P4).
- **GraphBLAS** (66,795,881 B — the largest single package) and
  **LAGraph** (34,981,608 B): the semiring/graph-operation surface
  is a whole second sparse universe; named, not carried. Matvec
  above is the one kernel it shares with this build.
- **ParU** (58,036,994 B), **SPQR** (8,107,964 B), **SPEX**
  (3,366,128 B), **KLU** (1,333,889 B), **CSparse** (7,935,764 B),
  **CXSparse** (10,940,078 B), **LDL** (695,875 B): solver siblings
  on the same CSC model — the model is ported, these engines are not.
- **The ordering packages as engines** — AMD (666,315 B), CAMD,
  COLAMD, CCOLAMD, BTF, Mongoose (14,200,858 B): fill-reducing
  orderings are not ported; the LU here pivots by magnitude only.
- **ssget / the Matrix Collection index** (19,210,751 B): a stored
  catalogue of other people's matrices (P15 in archive form) — the
  field build carries matrices, not a catalogue of them.
- **RBio** (919,133 B) file-format I/O, **MATLAB_Tools**
  (13,271,675 B), the CMake/Make build system, all Demo/Tcov/Doc
  trees, and SuiteSparse_config's malloc-hook machinery (P6).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no stock
interop (no C ABI, no Matrix Market/RB file compatibility); no
performance or scale claim — checks run on 2×2 and 3×3 systems
worked by hand, and say so.
