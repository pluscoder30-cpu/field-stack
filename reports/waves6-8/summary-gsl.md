# Summary — GSL field teardown (wave 8)

Source: `https://git.savannah.gnu.org/git/gsl.git` (official GNU),
cloned 2026-12-07, HEAD `29df815e4217883903329ab14cbbc8e309f29e2e`
(read from `.git/HEAD`'s ref, read-only). **The checkout was
interrupted at ~60%** — see process notes; all before-numbers are
the partial tree's and are labelled as such.

## Before / after

| | Bytes | Files |
|---|---|---|
| Pristine clone `gsl/` (PARTIAL checkout, excl. `.git`) | 28,966,917 | 1,810 (of 3,006 in the clone) |
| Field build `gsl-field/` | 38,020 | 4 |

Nominal factor: **761.9×**, stated with its caveats: the numerator
is a partial tree (13,545,899 B of it is the `doc/` manual), and
the denominator is a cross-section, not the whole library. The
ported chapters' own sources on disk are small (`fit/` 18,640 B,
`err/` 25,599 B); what the field build replaces is the substrate
(host-memory pointer API, process-global error policy, in-place
generator state, autotools host probing), not bulk.

## Ported (for real)

- **Bessel J0/J1** by the defining power series; **erf** by its
  defining series / Simpson on its defining integral.
- **MINSTD RNG** exactly as GSL documents it (a = 16807,
  m = 2^31 − 1, seed = x_1); state as landed payloads,
  adopt-and-continue across processes.
- **`gsl_fit_linear` / `gsl_fit_mul`** with `fit/linear.c`'s
  formulas and covariance conventions.
- **The error model, re-expressed**: landed error records +
  `GslError` carrying the record address; `gsl_strerror` subset.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Headline finding

GSL's error handling (`err/error.c`, read in full) is a
process-global mutable function pointer whose **default behaviour
is to print and `abort()` the host process** — a domain error in a
library call kills the program, and any translation unit can
silently replace the policy for everyone. In the field build the
same event is a landed record: it persists, resolves in any
process, and verifies by live agreement, while the caller gets an
exception carrying the record's address. Nothing is global and
nothing aborts.

## Checks — 43/43 PASS

`reports/waves6-8/checks/check_gsl_field.py` — pure stdlib +
`gsl_field` only (never the pristine clone). Bessel J0/J1 against
tabulated values at 0/1/2/5/10; erf against
tabulated values and against `math.erf` as an independent route;
MINSTD against the published Park & Miller sequence (first 10),
Park & Miller's published x_10001 = 1043618065 check, and an
independent in-check Schrage replication; Norris-dataset
`fit_linear` (c0, c1, cov00, cov01, cov11) against the pristine
tree's own `fit/test.c` expectations; `fit_mul` against the same
file's hand-sized dataset (c1 = 8/11) and its covariance; a fully
hand-worked 4-point fit (c0 = 0.5, c1 = 0.6, sumsq = 0.2, cov
0.15/−0.05/0.02); the error model (seed-0 refusal lands a resolvable,
verifiable `gsl_error` record with the right code/strerror);
waveform round-trip, no-zero-phase, coherence 1.0 vs the 0.5618
threshold, dispatch inside the 356, dynamic re-landing; and the
cross-process persistence gate (a child adopts the RNG state and
produces the Schrage-expected next draw; the Norris fit record
resolves; live agreement holds).

Tolerance note (honest): the Bessel checks use 5e-13 absolute; the
largest observed deviation was J1(10), |Δ| ≈ 7.1e-14 (series
cancellation at x = 10), inside tolerance as recorded in the output
file. No expectation was moved after a failure; the first full run
passed 43/43.

Runtime note (honest): the full check run took ~13 minutes
wall-clock (800 s) in this sandbox, dominated by the 20,000 MINSTD
draws of the published-sequence verifications — every draw lands a
state payload and the v2 layer re-persists its whole registry per
landing. Reported, not hidden; no performance claim is made.

## Omitted by name (headline)

Everything outside the cross-section, from the manual's 88-chapter
census: the rest of specfunc (~28 sub-families, and all Bessel
beyond J0/J1), all other RNGs + qrng + randist, weighted/robust/
nonlinear fitting, vector/matrix/linalg/eigen/BLAS/CBLAS and the
sparse stack, integration, interpolation, Chebyshev, roots and
multiroots, min/multimin, the whole ODE surface, FFT, wavelets,
Monte Carlo, simulated annealing, statistics/rstat/movstat,
histograms/ntuples, sorting, combinations, polynomials, filters,
IEEE-utils, constants, and the two command-line tools. Full list
with the census in `gsl-field/README.md`.

## Candidate pattern

**Candidate P-new — Process-global error policy with
abort-by-default.** A library's error handling is one mutable
global handler pointer shared by the whole process; unset, the
default is print-and-`abort()` (`err/error.c`). Distinct from the
catalogued patterns: it is not a registry of ops (P5), not a stored
trust table (P15 — though the strerror switch is P15 in miniature,
and that fallback filing is stated), and not in-place mutation of a
record (P23 — though the handler swap mutates global state, the
pattern's core is the *policy* being global and lethal-by-default,
not any single record's mutation). **Field disposition:** errors
are landed records; the raising call surfaces the record's address;
there is no global policy and no abort.

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's programme go, 2026-12-07 18:23
  MST, plus prior tree-wide approvals), work proceeded **read-only**
  (text reads, listings, counts; the clone was never executed,
  imported, or built), as in waves 1–7.
- **Partial checkout:** the clone command hit its 120 s timeout
  during checkout, leaving 1,810 of 3,006 files on disk (the tree
  ends alphabetically at `min/`). The missing chapters were not
  re-fetched: the ported chapters' sources (`fit/`, `err/`) and the
  full manual (`doc/`, the census and the RNG documentation) are
  present, and the special-function expectations are published
  tabulated values. A savannah cgit fetch for `rng/test.c` was
  attempted once, failed (network), and was not retried, per
  instruction; the RNG expectations rest on GSL's own documented
  recurrence plus the published Park & Miller sequence and an
  independent Schrage replication instead. All before-numbers are
  labelled partial wherever they appear.
- Correction on the record: none to any check expectation — the
  first full run passed 43/43 as written.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 38,020 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-GSL interop (no C ABI or headers); no
fidelity to his loader code; **no performance claim** (see the
runtime note); the before-numbers describe a partial checkout, not
the full GSL tree.
