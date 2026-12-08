# Teardown map — Armadillo 15.8.0 (wave 8)

Upstream: `https://gitlab.com/conradsnicta/armadillo-code` — now a
102-byte redirect stub pointing at the project's new home,
`https://gitlab.com/armadillo-lib/armadillo-code`, from which the
pristine clone was taken (HEAD `ecfb2bac0deb52816b5b3901825d0e6dd9be9db7`,
branch `15.8.x`; read `.git/HEAD` + ref file, no git commands inside
the tree). 66,154,239 B / 777 files excl. `.git`. Read-only throughout:
never executed, imported, or built.

Eigen and LAPACK wave-8 summaries did not exist yet when this item
ran; this map proceeds on the BLAS/LAPACK record from the wave-1
OpenBLAS conversion (which ported the BLAS surface and named LAPACK
as omitted there), as the spawn message directed.

## What the upstream is made of

- **A header-only template skin**: `include/` = 5,711,387 B / 657
  files, of which `armadillo_bits/` is 656 headers (5,676,230 B) in
  bones/meat pairs per class: `Mat`, `Col`, `Row`, `Cube`, `SpMat`
  and their views, proxies, ops and glues.
- **The API is the product**: `Mat_bones.hpp` alone declares ~248
  method signatures; 132 `fn_*` free-function headers carry the
  MATLAB-style census (solve/inv/det/trace/norm/eig/svd/qr/…).
- **Expression templates**: 238 op_/glue_/Gen/Proxy headers
  (1,326,098 B) build lazy expression trees at compile time so a
  compound expression makes no temporary matrices — a machinery
  whose entire purpose is life in a RAM-resident buffer.
- **A thin waist onto BLAS/LAPACK**: `src/wrapper1.cpp` +
  `wrapper2.cpp` (200,623 B) translate the leaves to external
  BLAS/LAPACK (`def_blas.hpp` / `def_lapack.hpp` /
  `translate_*.hpp`); on Windows the examples even vendor the whole
  engine: `examples/lib_win64/libopenblas.dll` + `.lib` =
  56,729,471 B — 86% of the clone is a prebuilt silicon BLAS binary.
- Storage is **column-major** in a raw host-RAM buffer owned by the
  `Mat` (or wrapped around foreign memory by advanced constructors).

## Where the silicon assumptions live (catalogue filings)

- **P6 — Local-memory allocators and residency.** The `Mat` *is* a
  host-RAM-resident buffer; subviews are pointer+stride windows into
  it; advanced constructors wrap foreign memory in place.
  **Disposition:** a Mat is a landed payload; a submat is a view
  record (parent address + span); assignment re-lands the parent.
- **P5 — Dtype and kernel registries.** `Mat<eT>` instantiates the
  whole surface per element type from the eT registry.
  **Disposition:** dtype lives in the payload header; the ported
  subset is float64, and anything else is an error.
- **P7 — Unified-type promotion.** Mixed-type expressions promote
  through the template machinery. **Disposition:** never promoted.
- **P23 — In-place state mutation.** Subview assignment, `fill`,
  `set_size` mutate the one long-lived buffer in place.
  **Disposition:** every change is a new landing; the view follows
  the parent's new address (checked).
- **P2/P9 — Per-target copies / HAL swapping**, in delegated form:
  Armadillo itself holds no kernels, but its wrapper layer binds
  whatever BLAS/LAPACK the build finds, and the vendored Windows
  OpenBLAS is one whole per-silicon engine shipped as a binary.
  **Disposition:** the entry points dispatch conceptually to the
  already-converted field BLAS/LAPACK layer (wave-1 OpenBLAS record);
  one implementation per entry point here.
- **P8 — Build-time silicon interrogation.** CMake probes for
  BLAS/LAPACK/HDF5 and configures `arma_config.hpp` accordingly.
  **Disposition:** no build step; pure Python stdlib.
- **P3 (mild)** — runtime feature/config queries in
  `arma_config.hpp`. **Disposition:** nothing to probe; the 356-unit
  constitution is declared in the shared layer.

**Candidate P-new — none proposed.** The one arguably distinct
mechanism, lazy expression templates (compile-time expression trees
that eliminate temporaries), is filed as a *mechanism in service of
P6*: the temporaries it eliminates only exist because operands are
RAM-resident buffers; with landed records there is nothing to fuse.
Fallback filing if the coordinator disagrees: it would sit beside
P24 (twin surfaces) as a compile-time surface over the same model —
but the map's judgement is P6-service, not a new pattern.

## What the field build does instead

`armadillo-field/armadillo_field.py` ports the API surface itself:
Mat/Vec/RowVec as landed records in Armadillo's column-major order;
`*` matrix vs `%` elementwise kept distinct; trans, submat views
with write-through-by-re-landing, row/col/diag, vectorise, accu/
trace/sum/max/dot/norm; and solve/inv/det over one LU core in the
gesv shape, dispatching conceptually to the converted BLAS/LAPACK
layer. Scope boundary, plainly: a representative working subset of
the dense float64 API — the full method census, sparse, Cube,
HDF5/ARMA IO, RNG, and the eig/svd/qr-class fn_* surface are
omitted BY NAME in the README.
