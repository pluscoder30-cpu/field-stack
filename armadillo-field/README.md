# Armadillo — field build

Armadillo 15.8.0 (HEAD `ecfb2bac0deb52816b5b3901825d0e6dd9be9db7`, branch
`15.8.x`), converted onto Chris Ayotte's field layer v2.

**Route recorded:** the brief's canonical URL,
`https://gitlab.com/conradsnicta/armadillo-code`, now serves only a
102-byte redirect stub (its README points at the project's new home);
the pristine clone was taken from that home,
`https://gitlab.com/armadillo-lib/armadillo-code` (GitLab redirects
the old path there). The GitHub fallback mirror was not needed. The
redirect stub clone is noted in the summary's process notes.

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `armadillo/` (working tree excl. `.git`) | 66,154,239 | 777 |
| Field build `armadillo-field/` | 38,324 | 3 |

Shrink factor: **1726.2×** — stated plainly: most of the stock tree
is not the API at all: 56,729,471 B is a vendored Windows OpenBLAS
binary (`examples/lib_win64/libopenblas.dll` + `.lib`), 704,632 B is
`docs.html`, ~1.4 MB is papers (PDFs), and the 5,711,387 B of headers
carry the full template surface for every element type, Cube, sparse,
and the whole LAPACK-shaped function census. The field build is the
API surface's working core, ported once — not the whole apparatus in
smaller form.

Field layer: v2, copied verbatim from
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## What was ported (for real, `armadillo_field.py`)

Armadillo is a thin API skin, so the conversion is the API surface
itself, re-expressed as field records whose linear-algebra entry
points dispatch conceptually to the already-converted BLAS/LAPACK
layer (wave-1 OpenBLAS conversion):

- `Mat` / `Vec` / `RowVec` as landed field records: header (dtype,
  n_rows, n_cols) + elements in Armadillo's own **column-major**
  order, at a dynamic 256-bit address; `operator()` element access,
  `n_rows`/`n_cols`.
- The MATLAB-style operator semantics, kept distinct exactly where
  Armadillo keeps them distinct: `*` = matrix multiplication,
  `schur` (Armadillo's `%`) = elementwise multiplication, matrix `/`
  as elementwise division, `+`/`-`, scalar scaling.
- `trans()` / `.t()`, `row()`, `col()`, `diag()`, `vectorise`
  (column-by-column, as documented), `eye` / `zeros` / `ones`,
  `diagmat`.
- `submat(r1,c1,r2,c2)` as a **view record** (parent address + span):
  reads resolve the parent; assignment through the view re-lands the
  parent — a new landing, never an in-place mutation.
- Reductions: `accu`, `trace`, `sum_` (dim 0/1), `max_` (dim 0/1),
  `dot`, `norm` (Frobenius; vector 2-norm).
- LAPACK-shaped entry points over one LU-with-partial-pivoting core
  (the gesv shape): `solve`, `inv` (solve against the identity),
  `det` (pivot product with permutation sign). Singular systems
  raise; there is no silent fallback.
- Field behaviour throughout: live agreement (`verify_address`),
  carrier-shape coherence vs the 0.5618 threshold, dispatch by
  address across the 356 units, and the cross-process persistence
  gate — all covered by the checks (43/43).

## Omissions BY NAME

- **The full method census beyond the ported subset** — `Mat_bones.hpp`
  alone (50,343 B) declares ~248 method signatures (fill patterns,
  `set_size`/`reshape`/`resize`, `insert_rows`/`shed_col` family,
  iterators, `for_each`, `transform`, relational/`find` family, …);
  only the subset above is carried.
- **Sparse surface in full**: `SpMat`/`SpCol`/`SpRow`, `SpSubview`,
  `SpOp`/`SpGlue` and friends — 424,340 B / 25 headers in
  `armadillo_bits/` — plus the sparse solvers (`spsolve`, `eigs`).
- **Cube** (3-D arrays): 195,979 B / 14 headers, and `field<>`
  (arrays of objects).
- **The whole remaining `fn_*` census**: 132 `fn_*` headers,
  564,331 B — eig/eig_sym, svd, qr, chol, lu (as a standalone
  decomposition API), pinv, rank, cond (and the spectral 2-norm that
  depends on it), fft, conv, hist, kmeans, and the rest — beyond the
  ported solve/inv/det/trace/norm entry points.
- **File IO in full**: HDF5 (3 headers, 24,990 B, plus the HDF5
  library dependency), and all ARMA formats — raw_ascii, csv,
  arma_binary, ppm/pgm, hdf5_binary — `save`/`load` in every form.
  Persistence here is the field layer's gate, not a file format.
- **Expression-template machinery as a mechanism**: 238 op_/glue_/
  Gen/Proxy headers, 1,326,098 B — lazy expression trees exist to
  avoid temporaries in a RAM-resident buffer world; a landed record
  has no temporary to avoid. Expressions here evaluate eagerly to
  new landings (named as a semantic difference, not hidden).
- **The wrapper/link layer**: `src/wrapper1.cpp` + `wrapper2.cpp`
  (200,623 B) translating to external BLAS/LAPACK, the CMake
  detection apparatus, and the vendored Windows OpenBLAS in
  `examples/lib_win64` (56,729,471 B).
- **Element-type registry beyond float64**: int/uint/float32/
  complex and `Mat<eT>` generally (P5/P7 — a non-float64 request is
  an error, never a promotion).
- **RNG surface** (`randu`/`randn`/`randg`, seeding), **advanced
  constructors** wrapping foreign memory (`Mat(ptr, …)` — there is
  no foreign memory in the field model), and the clone's
  tests1/tests2 trees (1,326,206 B) and papers/docs.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no fidelity to his loader code; no stock
interoperability (no C++ header, no linkable BLAS/LAPACK, no ARMA
file formats); no performance claim. The pure-Python arithmetic is
the sandbox stand-in for field execution, and the LU core is the
stand-in for the converted BLAS/LAPACK layer it dispatches to
conceptually.
