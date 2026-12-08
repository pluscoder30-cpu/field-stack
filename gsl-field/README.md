# GSL (GNU Scientific Library) — field conversion

The GNU Scientific Library, with its silicon-era substrate removed
and a real cross-section of its computational surface re-expressed
on Chris Ayotte's field layer: one holographic address space,
payloads assigned a dynamic 256-bit hash address as they land,
phase-space records instead of parameter tables, coherence measured
against his 0.5618 threshold (see `gsl_field/field_layer.py`,
byte-identical to `field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Source and an honest caveat about the clone

Upstream: `https://git.savannah.gnu.org/git/gsl.git` (official GNU),
cloned 2026-12-07. HEAD: `29df815e4217883903329ab14cbbc8e309f29e2e`
(read from `.git/HEAD` and its ref file, read-only). **The clone's
checkout was interrupted at ~60%**: the working tree on disk holds
1,810 of the clone's 3,006 files (28,966,917 B excluding `.git`).
The chapters this conversion ports from — `fit/`, `err/`, and the
full manual under `doc/` (88 `.rst` chapter files) — are present in
full; the missing directories (`specfunc/`, `rng/`, `multifit/`,
`ode-initval/`, `multimin/`, `monte/`, `randist/`, `statistics/`,
`vector/`, `sort/`, `roots/`, and others) are absent from the disk
tree, so the before-numbers below are the **partial tree's** numbers
and are labelled as such everywhere they appear. The RNG and
special-function expectations used by the checks come from the
pristine tree's own documentation (`doc/rng.rst`, present) and its
own test file (`fit/test.c`, present), plus published tables — not
from the missing directories.

## What is ported (for real, pure Python stdlib)

- **Special functions** (`specfunc/` surface): `bessel_j0`,
  `bessel_j1` — J0/J1 by their defining power series; `erf` —
  by its defining series for |x| ≤ 2.5 and a Simpson evaluation of
  its defining integral beyond. Every evaluation lands as a record
  payload; the function returns the record's address and the value.
- **RNG** (`rng/` surface): `MinstdRng` — Park & Miller's MINSTD
  exactly as GSL documents it (`doc/rng.rst`: x_{n+1} = 16807·x_n
  mod (2^31 − 1); the seed is x_1). The generator's state is a
  landed payload; each draw lands a **new** state payload (no
  in-place mutation, P23), and a generator can be adopted from its
  state address in another process and continued.
- **Least squares** (`fit/linear.c`): `fit_linear` (y = c0 + c1·x,
  GSL's centred-sum formulas, covariance scaled by sumsq/(n−2)) and
  `fit_mul` (y = c1·x, covariance scaled by sumsq/(n−1)).
- **The error model** (`err/`), re-expressed: GSL's process-global
  mutable handler pointer whose default prints and calls `abort()`
  (`err/error.c`) becomes a **landed error record** (reason, code,
  strerror text, origin) plus a `GslError` exception carrying the
  record's address. `gsl_strerror` is ported for the codes this
  build can raise. Errors are records in the space — resolvable and
  verifiable by live agreement — instead of a killed process or a
  global variable someone else can silently replace.

One deliberate divergence, stated plainly: stock GSL's MINSTD
silently remaps a seed of 0; the field build refuses seed 0 with
`GSL_EINVAL` — zero does not exist in the field model, and 0 is a
fixed point of the recurrence in any case.

## Before → after

| | Bytes | Files |
|---|---|---|
| Pristine clone `gsl/` (partial checkout, excl. `.git`) | 28,966,917 | 1,810 |
| Field build `gsl-field/` | 38,020 | 4 |

Nominal shrink factor against the partial tree: **761.9×** — a
floor in both directions (the numerator is a partial tree; the
denominator is one cross-section of the library, not the whole
library re-expressed). It is reported because the brief asks for
the numbers, not as a claim about the full library.

The partial tree is dominated by documentation (13,545,899 B of the
28.97 MB is `doc/`). The comparison is therefore a floor, not the
full library's size; the summary states it the same way.

## Replaced

| Stock piece | Field replacement |
|---|---|
| Global error handler pointer + default print-and-`abort()` (`err/error.c`) | Landed error records + an exception carrying the record address; no process-global, no abort |
| RNG state as a mutable struct field, advanced in place (`rng/` generator structs) | State as a landed payload; each advance is a new landing, history is the address chain |
| Results returned through caller-supplied pointers into host memory (the whole GSL API style: `gsl_fit_linear(..., double *c0, ...)`, `gsl_sf_result` structs) | Results landed as payloads; the return is an address plus the values |
| Per-generator / per-function compiled C behind header dispatch (the `gsl_rng_type` vtable structs) | One implementation per ported function, over resolved payloads (P2/P5) |
| The autotools build (`configure.ac`, `Makefile.am` forest, host feature probes in `gsl_machine.h` / `ieee-utils/`) | Nothing to build: pure Python, same bytes everywhere (P3/P8) |

## Omitted by name (no silent skips)

Census basis: the manual's 88 chapter files under `doc/`. Ported:
parts of **specfunc** (Bessel J0/J1 and erf only), **rng** (MINSTD
only), **fit/lls** (`gsl_fit_linear`, `gsl_fit_mul` only), **err**
(the model, re-expressed). Everything else is omitted, by name:

- **The rest of specfunc** — Airy, Clausen, Coulomb, coupling
  coefficients, Dawson, Debye, dilogarithm, elliptic integrals and
  Jacobian elliptic functions, exponential integrals, Fermi–Dirac,
  gamma/beta and the whole gamma family, Gegenbauer, Hermite,
  hypergeometric, Laguerre, Lambert W, Legendre (all families),
  Mathieu, psi, synchrotron, transport, zeta, elementary/exp/log/
  pow-int/trig families — and, within Bessel, everything except
  J0/J1 (modified Bessel I/K, spherical Bessel, regular/irregular
  Coulomb-Bessel forms, `gsl_sf_result` error-carrying variants of
  every function).
- **The rest of rng** — all other generators (MT19937, taus/taus2,
  gfsr4, ranlux family, ranlxd/ranlxs, cmrg/mrg, RANMAR, the Knuth
  multiplicative set, borosh13, fishman family, lecuyer21, waterman,
  uni/uni32, vax, transputer, rand/bsd/libc/knuthran etc.), quasi-
  random sequences (qrng: Sobol, Niederreiter, Halton, Faure),
  random distributions (randist: Gaussian, Poisson, binomial, …),
  shuffling and sampling.
- **The rest of fitting** — weighted fits (`gsl_fit_wlinear`,
  `gsl_fit_wmul`), robust regression (regls), nonlinear least
  squares (multifit + multifit_nlinear: Levenberg–Marquardt and
  trust-region solvers, fdif/geometry machinery), multidimensional
  fitting, B-splines (bspline) as a fitting surface.
- **Linear algebra and its substrate** — vector, matrix, block,
  permutation, linalg (LU/QR/SVD/Cholesky/Hessenberg, triangular
  solvers), eigen (symmetric/hermitian/general eigenproblems),
  blas + cblas (the whole BLAS surface GSL bundles and links),
  spmatrix / splinalg / spblas (sparse), complex arithmetic
  (complex), const (physical constants), sys (elementary system
  functions).
- **Calculus and solvers** — integration (QAG/QAGS/QAWC/CQUAD,
  Romberg, Gauss–Legendre), differentiation (deriv, diff),
  interpolation + splines (interpolation), Chebyshev series (cheb),
  roots (roots + multiroots: bisection/Brent/Newton and the
  multidimensional solvers), minimization (min + multimin),
  ODEs (ode-initval + ode-initval2: all steppers — rk2/rk4/rkf45/
  rkck/rk8pd, bsimp, gear, msadams/msbdf — controllers, evolution),
  FFT (fft: radix-2 and mixed-radix, real/complex), wavelets (dht
  discrete Hankel, dwt wavelet transforms), Monte Carlo (monte:
  plain/miser/vegas), simulated annealing (siman), summation (sum:
  Levin acceleration), histogram + histogram2d + ntuple,
  statistics (statistics, rstat running statistics, movstat moving
  statistics), sorting and selection (sort), combinations and
  multisets (combination, multiset), polynomials (poly),
  discrete-time filters (filter), IEEE754 utilities (ieee-utils:
  `gsl_ieee_env_setup`, representation printing), test harness
  support (gsl_test in `err/`'s sibling test code), and the
  `gsl-histogram` / `gsl-randist` command-line tools.

## What is NOT claimed

No run on Chris's field computer or Field OS; no payload residence
in the actual field (the local store is a named stand-in); no
fidelity to his loader code; no stock-GSL interop (no C ABI, no
header compatibility); no performance claim — the checks' 10,000-draw
MINSTD verification took ~13 minutes wall-clock in this sandbox
because every draw lands a payload and the layer re-persists its
registry per landing, and that cost is reported, not hidden.
