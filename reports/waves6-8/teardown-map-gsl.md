# Teardown map — GSL (GNU Scientific Library), wave 8

Upstream: `https://git.savannah.gnu.org/git/gsl.git`, HEAD
`29df815e4217883903329ab14cbbc8e309f29e2e` (read from `.git/HEAD`'s
ref file). **Checkout caveat:** the clone's checkout was interrupted
at ~60% — 1,810 of 3,006 files on disk (28,966,917 B excl. `.git`).
Present in full: `doc/` (the whole manual, 88 `.rst` chapter files,
13,545,899 B), `fit/`, `err/`, `matrix/`, `linalg/`, `integration/`,
`fft/`, `eigen/`, `cblas/` and the alphabetical run through `min/`.
Absent from disk: `specfunc/`, `rng/`, `multifit/`,
`multifit_nlinear/`, `ode-initval/`, `ode-initval2/`, `multimin/`,
`multiroots/`, `monte/`, `randist/`, `statistics/`, `vector/`,
`sort/`, `roots/`, `specfunc` and the rest past `min/`. Everything
below about absent chapters is from the manual in `doc/` (present)
and the chapter census, and is labelled as such; everything about
`fit/` and `err/` is from the sources themselves.

## What the upstream is made of

GSL is a large C numerical library organised as one directory per
manual chapter, each with its sources, a `gsl_*.h` header, a test
program, and a `Makefile.am`. The manual census (88 chapter files in
`doc/`): introduction/usage, mathematical functions, complex
numbers, polynomials, the special-functions family (~30 sub-chapters:
Bessel, erf, gamma, elliptic, hypergeometric, Legendre, zeta, …),
vectors, BLAS and CBLAS, linear algebra, eigensystems, FFT,
integration, differentiation, interpolation, Chebyshev, least
squares (linear, robust, nonlinear), B-splines, RNG + quasi-RNG +
random distributions, statistics (incl. running and moving),
histograms and ntuples, Monte Carlo, simulated annealing, ODEs,
root finding (1-D and multi), minimization (1-D and multi),
summation, wavelets, discrete Hankel transform, filters, sparse
matrices/BLAS/linear algebra, IEEE754 utilities, error handling,
physical constants, sorting, permutations, combinations, multisets.

The library's computational core is portable C math (the series,
recurrences and solver iterations are the real content). Its
silicon-era weight is the substrate around that math:

## Where the silicon assumptions live

- **Results through host-memory pointers (the API's shape).** Every
  GSL routine writes into caller-allocated host memory:
  `gsl_fit_linear(..., double *c0, double *c1, double *cov_00, ...)`
  (`fit/gsl_fit.h`, `fit/linear.c`), `gsl_sf_result { val, err }`
  structs for special functions, `gsl_vector`/`gsl_matrix` as
  host-RAM arrays with strides. Residency in host memory is the
  substrate — **P6**. The field build returns landed records.
- **The process-global error handler (the pattern worth the look).**
  `err/error.c` (read in full): a single mutable global,
  `gsl_error_handler_t * gsl_error_handler = NULL;`. `gsl_error()`
  calls through it if set; otherwise it prints via
  `gsl_stream_printf`, writes "Default GSL error handler invoked."
  to stderr, and calls **`abort()`** — the library's default
  response to a domain error is to kill the host process.
  `gsl_set_error_handler` swaps the global and returns the previous
  one; `gsl_set_error_handler_off` installs a do-nothing handler so
  callers can poll return codes. Three silicon-era assumptions in
  one small file: (1) error policy is **process-global mutable
  state** — any TU can replace it for everyone; (2) the default
  policy is **process death**, because a C library has no other
  channel back; (3) with the handler off, errors exist only as
  integer codes whose meaning lives in a stored table
  (`err/strerror.c`'s switch over `gsl_errno.h`'s enum) — **P15**
  (stored-static table) in miniature. **Field disposition:** an
  error is a landed payload (reason, code, strerror text, origin);
  the raising call surfaces a `GslError` exception carrying the
  record's 256-bit address. The record persists, resolves in any
  process, and passes live agreement (`verify_address`); there is
  no global to swap and nothing aborts. Filed as a **candidate
  P-new** (see summary) with fallback filings P15/P23.
- **Generator state as a mutable struct, advanced in place.** The
  RNG chapter's generators (manual, `doc/rng.rst`) are state
  structs behind a `gsl_rng_type` vtable; each draw mutates the
  struct in place — **P23** (and the vtable is a name-keyed
  registry, **P5**). The field build lands each state as a new
  payload; history is the address chain.
- **Build-time host interrogation.** `configure.ac` + the
  `Makefile.am` forest probe the host (IEEE arithmetic behaviour,
  `gsl_machine.h` machine constants, `ieee-utils/` reading the
  platform's floating-point environment) and compile the matching
  artifact — **P3/P8**. The field build is pure Python, no build.
- **IEEE-environment dependence.** `ieee-utils/` (present, 35 files)
  exists to read and set the host FPU's rounding/trap modes, and
  test programs call `gsl_ieee_env_setup()` before running (seen in
  `fit/test.c`). The ported math needs no FPU mode: Python floats
  are IEEE doubles and the algorithms are mode-independent at the
  checked tolerances.
- **BLAS linkage.** GSL's linear algebra sits on an external BLAS
  whose whole reason for existing is per-silicon kernels (**P2/P9**
  by reference to the openblas map). Not ported; omitted by name.

## What the field build does instead

`gsl-field/gsl_field/core.py` (pure stdlib) on the v2 layer:

- `bessel_j0` / `bessel_j1` by the defining power series
  (term recurrence, convergence-guarded, GSL_EDIVERGE past the cap);
  `erf` by its defining series (|x| ≤ 2.5) and a Simpson evaluation
  of its defining integral beyond. Checked against tabulated values
  (A&S) and, for erf, against `math.erf` as an independent route.
- `MinstdRng`: MINSTD as GSL documents it (a = 16807, m = 2^31 − 1,
  seed = x_1). Checked against the published Park & Miller sequence,
  the published x_10001 = 1043618065 check, and an independent
  Schrage replication inside the check script. State = landed
  payloads; adopt-and-continue verified cross-process.
- `fit_linear` / `fit_mul` with `fit/linear.c`'s formulas and
  covariance conventions, checked against the pristine tree's own
  `fit/test.c` expectations on the NIST Norris dataset (c0, c1 and
  all three covariances) and its hand-sized no-intercept dataset,
  plus a fully hand-worked 4-point fit.
- The error model above: codes and strerror text carried as data;
  errors landed as records.

## Scope boundary, stated plainly

Ported: J0/J1, erf, MINSTD, two linear fits, the error model.
Everything else in the census is omitted by name in the field
README. The before-numbers are a **partial checkout's** numbers
(1,810 files / 28,966,917 B) and are never presented as the full
library's size. No stock interop, no performance claim (the check
run's ~13-minute wall time, caused by per-draw landings, is
reported in the summary), no field-hardware claim.
