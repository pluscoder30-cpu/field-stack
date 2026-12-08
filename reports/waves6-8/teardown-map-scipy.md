# Teardown map — SciPy

Upstream: https://github.com/scipy/scipy — pristine clone at
`~/workspace/field-stack-teardown/scipy/`, HEAD
`133009c5234df21fe5865ee918284647161bca36` (read from `.git/HEAD` +
ref file; no git commands run inside the tree). Measured before any
work, excluding `.git`: **94,941,146 bytes / 3,537 files**.

## What the upstream is made of

SciPy is a thin Python surface over three stacked substrates:

1. **NumPy** — every subpackage consumes ndarrays; SciPy reimplements
   none of it. The exact relationship of LAPACK to BLAS: the layer
   above calls the layer below and is meaningless without it.
2. **Vendored Fortran/C libraries carried in-tree**, wrapped by f2py
   or Cython — the actual numerics. Named, with measured sizes:
   - **SuperLU** — `sparse/linalg/_dsolve/SuperLU`, 1,819,314 B /
     196 files (sparse LU factorisation).
   - **ARPACK** — `sparse/linalg/_eigen/arpack`, 594,822 B / 27 files
     (implicitly-restarted Arnoldi eigenvalues).
   - **PROPACK** — `sparse/linalg/_propack`, 306,014 B / 27 files
     (Lanczos bidiagonalisation for SVD).
   - **QUADPACK** — adaptive quadrature, f2py-wrapped, named in
     `integrate/meson.build`; **ODEPACK lineage** — `integrate/src/`
     vode/lsoda/zvode C conversions, 330,657 B.
   - **FITPACK** — `interpolate/src/` (`dfitpack.c`, `__fitpack.cc`,
     `_dierckxmodule.cc`), 559,941 B (Dierckx splines).
   - **MINPACK, L-BFGS-B, SLSQP, NNLS** — `optimize/src/`
     (`minpack.c`, `lbfgsb.c`, `slsqp.c`, `nnls.c`), 329,753 B;
     **TNC** 81,264 B / 7 files; COBYLA wrappers alongside.
   - **Cephes → xsf** — the special-function core under
     `scipy/special/` (18,634,105 B / 254 files in-tree, of which
     14,188,680 B is Boost test data); the xsf library itself is a
     git submodule (`subprojects/xsf`), uninitialised in this clone.
   - **BLAS/LAPACK signature layer** — `linalg/src/` 1,434,852 B
     (`lapack` 782,831 B, `blas` 184,282 B of f2py signature files)
     over whatever BLAS/LAPACK the host links.
   - UNU.RAN (`stats/_unuran`, 166,521 B + submodule), Qhull
     (spatial), pocketfft (fft, via NumPy's lineage), HiGHS
     (optimize/_highspy bindings).
3. **Compiled extension machinery** — hundreds of Cython `.pyx`,
   C `*module.c` and C++ `.cc` extension modules, built by Meson
   with NumPy's host-probing inherited (per-arch wheels, SIMD
   dispatch through the NumPy substrate).

Subpackage census (bytes / files): special 18,634,105/254 · stats
8,867,367/184 · sparse 5,616,850/397 · linalg 4,105,244/127 ·
optimize 3,742,244/200 · spatial 3,254,893/100 · signal
2,279,828/68 · interpolate 2,077,077/52 · io 1,974,927/321 ·
integrate 1,762,745/57 · ndimage 1,144,618/52 · fftpack
705,013/24 · _lib 449,925/61 · cluster 349,622/21 · fft
312,422/32 · constants 235,295/8 · differentiate 81,127/6 ·
_external 44,309/8 · _build_utils 29,887/10 · datasets 20,451/9.

## Where the silicon assumptions live

- **P1/P10** — execution placement and topology are inherited from
  the NumPy/torch-free CPU world: everything is host-RAM residency
  (P6, the ndarray *is* the residency, as in the numpy map) with
  thread pools bound to host cores under the compiled kernels.
- **P2** — the same numerics compiled per target: every subpackage's
  kernels exist as compiled extension binaries per platform/ISA,
  selected by the build, plus pocketfft/BLAS variants beneath.
- **P3/P8** — Meson build interrogates the host (BLAS/LAPACK
  discovery, CPU features via the NumPy substrate) and packages
  per-arch wheels.
- **P5** — dtype/backend registries inherited from NumPy's ufunc
  tables; SciPy adds its own method registries (optimizer names,
  sparse format classes) keyed by string.
- **P7** — unified-type promotion inherited from NumPy: sparse and
  stats routines upcast mixed inputs to a common dtype before the
  kernels will touch them.
- **P15 (in lookup form)** — distribution and special-function
  parameter tables carried as stored data (e.g. `stats/_distr_params.py`,
  special's precomputed coefficient tables in `special/_precompute/`)
  and believed because they are stored. Noted as the existing
  pattern, not a new one: the field build's `describe` carries its
  two variance conventions named in the record rather than as a
  lookup, and no coefficient table is carried at all — the ported
  CDF is the erf definition itself.

**Candidate P-new: none.** Everything found files under P1/P2/P3/
P5/P6/P7/P8/P10/P15 as above. (Fallback note: the vendored-substrate
stacking — a library whose numerics live in a second, older library
carried in-tree — is a *structure*, not a silicon assumption; the
field disposition handles it by porting the defining mathematics
and omitting the substrate by name, so no new pattern is proposed.)

## What the field build does instead

`scipy-field/` (4 files) rides the numpy-field conversion
conceptually — the numpy-field payload convention (header: encoding
+ shape, then values), **not** a re-conversion of NumPy — on the v2
field layer (md5 `29458ebe5af20dee81f8d09396ff1ad3`). Ported slice,
each routine landing inputs and results as payloads at 256-bit
dynamic addresses, coherence-checked against 0.5618:

- optimize: golden-section minimization — the one optimizer whose
  stock iteration already walks by phi's conjugate.
- signal: direct convolution + FIR lfilter, the defining sums.
- stats: normal pdf/cdf via erf + descriptive stats (ddof variants
  named, never unified — P7 refused).
- sparse: CSR in the SuiteSparse shape — data/indices/indptr as
  three landed payloads under one matrix record; matvec.

## Scope boundary, plainly

SciPy is ~95 MB across 20 subpackages; the ported slice is four
routines/families, chosen to be hand-checkable end to end. Everything
else is omitted **by name** in the field README — including all of
linalg, special, spatial, interpolate, integrate, io, ndimage,
cluster, and the unported remainder of optimize/signal/stats/sparse
(SuperLU, ARPACK, PROPACK, QUADPACK, FITPACK, MINPACK, ODEPACK and
the rest, each named with its measured size). The submodules
(xsf, boost_math, unuran, array_api_compat/extra) were not present
in the clone and are named as absent, not silently skipped.
