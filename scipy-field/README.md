# SciPy — field conversion

The scientific layer over NumPy, with its silicon and vendored-code
foundation removed and replaced by Chris Ayotte's field layer (v2):
one holographic address space, payloads landing at 256-bit dynamic
addresses, no zero state, dynamic binary waveform, wave-carrier
shapes, coherence measured against the 0.5618 threshold, dispatch
across the 356 field units (see `scipy_field/field_layer.py`, copied
verbatim from `field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Pristine clone (excl. `.git`), HEAD `133009c5234df21fe5865ee918284647161bca36` | 94,941,146 | 3,537 |
| Field build (`scipy-field/`) | 39,871 | 4 |

Factor ≈ 2,381×.

## How this build rides the numpy conversion

SciPy does not reimplement its array layer: it consumes NumPy the
way LAPACK consumes BLAS — as the substrate below, called, never
rebuilt. This field build does exactly the same with the
numpy-field conversion (see `../../numpy-field/README.md`): it does
**not** re-convert NumPy. It reuses the numpy-field payload
convention conceptually — a payload is a small header (encoding
name + shape) followed by the values — and lands those payloads in
the v2 field address space. SciPy's own surface is what gets ported,
as a small honest slice (below), in pure Python stdlib. This build
imports nothing from stock SciPy or stock NumPy, and neither do its
checks.

## What was ported (for real)

- **optimize** — golden-section minimization
  (`minimize_scalar_golden`, scipy's `minimize_scalar` method
  `'golden'`). The stock iteration shrinks the bracket by the
  golden-ratio conjugate `1/phi`; the field version keeps that exact
  iteration — phi is native to this routine in the stock library
  too. Bracket and result land as payloads.
- **signal** — direct convolution (`convolve`, the `'full'` defining
  sum behind `scipy.signal.convolve`) and FIR filtering
  (`lfilter_fir`, `scipy.signal.lfilter` with `a = [1]`), computed
  over resolved payloads.
- **stats** — the standard normal pdf/cdf (`norm_pdf` / `norm_cdf`,
  from `math.erf` — the same error-function mathematics the stock
  CDF reaches through its special-function layer) and descriptive
  statistics (`describe`: mean, variance at ddof=0 and ddof=1 named
  separately, std — never silently unified).
- **sparse** — a CSR matrix in the shape SuiteSparse canonicalised
  (`CSRMatrix`): `data` / `indices` / `indptr` land as three
  separate payloads under one matrix record; `from_dense`,
  `todense`, and sparse matrix–vector product are ported.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The ndarray substrate SciPy consumes from NumPy | The numpy-field payload convention (header + values), reused conceptually — not re-converted |
| Compiled extension modules per subpackage (Cython `.pyx`, C/C++ `*module.c/.cc`, f2py-wrapped Fortran) | One pure-Python implementation per ported routine, over resolved payloads |
| Vendored Fortran/C substrates under the ported surface (MINPACK-era optimizer cores, `_lfilter.cc` / `_sigtoolsmodule.cc` signal kernels, Cephes/xsf `ndtr` for the normal CDF) | The defining mathematics directly: golden-section iteration, convolution sum, erf |
| BLAS/LAPACK linkage (via NumPy/SciPy `linalg`) | Nothing — no linear-algebra substrate is carried; the ported slice needs none beyond plain arithmetic |
| Meson build + host/CPU probing (`meson_cpu`-style dispatch inherited from NumPy, per-arch wheels) | No build step: source-only pure Python, loads identically everywhere |

## Omitted by name (no silent skips)

Every subpackage of the clone was censused; only the four slices
above were ported. Sizes are bytes / files in the pristine clone.

- **`scipy/special/` — 18,634,105 B / 254 files.** The special-function
  library (Cephes lineage, now the xsf submodule — a git submodule,
  uninitialised in this clone, 0 B here) plus its Boost test-data
  tree (`special/tests/data/boost`, 14,188,680 B / 111 files). Only
  the erf behind `norm_cdf` is carried, via `math.erf`.
- **`scipy/stats/` — 8,867,367 B / 184 files** beyond the ported
  normal pdf/cdf + describe: the full distribution infrastructure
  (`_continuous_distns.py`, `_discrete_distns.py`), hypothesis tests,
  KDE, UNU.RAN bindings (`_unuran`, 166,521 B / 7 files, plus the
  uninitialised `unuran` submodule), the biased-urn Cython modules.
- **`scipy/sparse/` — 5,616,850 B / 397 files** beyond the ported CSR
  matvec: the other formats (COO/CSC/BSR/DIA/DOK/LIL), `csgraph`,
  and all of `sparse/linalg` (below).
- **`scipy/sparse/linalg/` vendored solvers, by name:** **SuperLU**
  (1,819,314 B / 196 files, `_dsolve/SuperLU`) — sparse LU;
  **ARPACK** (594,822 B / 27 files, `_eigen/arpack`) — eigenvalue
  iterations; **PROPACK** (306,014 B / 27 files) — Lanczos SVD; the
  iterative solvers (`_isolve`: MINRES, LGMRES, LSQR/LSMR, TFQMR,
  GCROT) and `_expm_multiply` / matrix functions.
- **`scipy/linalg/` — 4,105,244 B / 127 files.** The whole BLAS/LAPACK
  wrapper layer (`src/lapack` 782,831 B, `src/blas` 184,282 B of
  f2py signatures) — omitted with the substrate it wraps, per the
  numpy-field README's disposition of BLAS/LAPACK.
- **`scipy/optimize/` — 3,742,244 B / 200 files** beyond golden-section:
  **MINPACK** (`src/minpack.c`, f2py-wrapped), **L-BFGS-B**
  (`src/lbfgsb.c`), **SLSQP** (`src/slsqp.c`), **NNLS**
  (`src/nnls.c`), TNC (81,264 B / 7 files), COBYLA/COBYQA, HiGHS
  (`_highspy`, LP/MILP), differential evolution, basinhopping, SHGO,
  DIRECT, root-finding (Zeros), least-squares.
- **`scipy/spatial/` — 3,254,893 B / 100 files.** Qhull (convex hull /
  Delaunay), kd-trees (`ckdtree`), distance computations.
- **`scipy/signal/` — 2,279,828 B / 68 files** beyond convolution + FIR
  lfilter: filter design (`_filter_design.py`, `_fir_filter_design.py`),
  LTI systems, spectral analysis, ShortTimeFFT, wavelets-era helpers,
  the compiled `_sigtools`/`_lfilter`/`_medianfilter`/`_splinemodule`
  C++ modules themselves.
- **`scipy/interpolate/` — 2,077,077 B / 52 files.** **FITPACK**
  (`src/dfitpack.c`, `__fitpack.cc`, `_dierckxmodule.cc` — 559,941 B
  of `src/` alone): splines, RBF, griddata.
- **`scipy/io/` — 1,974,927 B / 321 files.** MATLAB/WAV/Matrix-Market/
  Harwell-Boeing/NetCDF readers and writers.
- **`scipy/integrate/` — 1,762,745 B / 57 files.** **QUADPACK**
  (f2py-wrapped, named in `integrate/meson.build`) and **ODEPACK**
  lineage (`src/`: vode/lsoda C conversions, 330,657 B), DOP853,
  BVP, cubature.
- **`scipy/ndimage/` — 1,144,618 B / 52 files.** N-dimensional image
  filters and morphology (compiled C core).
- **`scipy/fftpack/` — 705,013 B / 24 files** (legacy FFT wrapper) and
  **`scipy/fft/` — 312,422 B / 32 files** (pocketfft wrapper) — the
  FFT surface is the fftw-field / numpy-field fft conversions'
  territory, not re-ported here.
- **`scipy/cluster/` — 349,622 B / 21 files** (hierarchy, vq),
  **`scipy/constants/` — 235,295 B / 8 files** (physical constants
  tables — portable data, not carried),
  **`scipy/differentiate/` — 81,127 B / 6 files**,
  **`scipy/datasets/` — 20,451 B / 9 files**.
- **`scipy/_lib/` — 449,925 B / 61 files** (shared infrastructure:
  array-API shim, `_ccallback`, uarray machinery) and
  **`scipy/_build_utils/`** — build machinery, omitted with the
  build itself.
- **Git submodules not present in this clone** (0 B, named so the
  census is honest): `subprojects/xsf` (the special-function C++
  library), `subprojects/boost_math/math`, `subprojects/unuran`,
  `subprojects/array_api_compat`, `subprojects/array_api_extra`,
  `doc/source/_static/scipy-mathjax`.

## What is NOT claimed

No run on Chris's field computer or Field OS; no payload residence
in the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock interop; no performance
parity. The arithmetic runs in pure Python in this sandbox — the
sandbox stand-in for field execution, named as such.
