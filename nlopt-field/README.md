# NLopt — field conversion

NLopt, the nonlinear-optimization library whose whole public face is
one enum of 44 algorithms behind one API, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer: one holographic
address space, every evaluation of every run landed as a payload at
a dynamic 256-bit address, iterate history held as phase-space
records and never mutated in place (see `nlopt_field/field_layer.py`
— v2: phi phase walk, dynamic binary waveform, dynamic epoch-keyed
addressing, wave-carrier shapes, coherence vs the 0.5618 threshold).

## Honest starting point

NLopt is small and clean for this programme: 4,125,352 bytes / 285
files, of which the algorithms themselves are portable math. What
the field build removes is not bulk so much as the *dispatch
substrate*: the 44-value enum in `src/api/nlopt.h` is an index into
a hand-written switch in `src/api/optimize.c` (line 568) that calls
one compiled C / translated-Fortran routine per entry, the options
live in a heap-allocated `nlopt_opt_s` struct that algorithms mutate
in place, and two of the biggest algorithm directories are Fortran
translated to C (`direct/` 1,173,962 B including a 1,027,517 B PDF
user guide; `luksan/` 948,882 B). The port keeps the table, ports
two algorithms for real, and names everything else.

## What is ported (pure Python stdlib, in `nlopt_field/core.py`)

- **The dispatch table as data** — all 44 `nlopt_algorithm` entries
  in stock order, with the descriptive names from
  `src/api/general.c`'s `nlopt_algorithm_names`, each classified by
  the header's own naming convention (G/L global/local, D/N
  derivative/derivative-free): 15 gradient-based, 21 derivative-free,
  8 meta (AUGLAG/MLSL variants that need a sub-algorithm). Two
  entries carry live implementations; the other 42 are present by
  name and marked unported.
- **Nelder-Mead (`LN_NELDERMEAD`)** — a faithful translation of
  `src/algs/neldermead/nldrmd.c`: strategy constants ALPHA=1,
  BETA=0.5, GAMMA=2, DELTA=0.5; Richardson & Kuester (1973) bound
  pinning; the stock initial-simplex construction including its
  bound-edge cases *and* its mid-construction incumbent update
  (CHECK_EVAL rewrites the incumbent when a simplex point improves —
  the checks caught a hand derivation that missed this, see the
  check script's corrections record); stopping semantics ported
  from `src/util/stop.c` (`relstop`, `nlopt_stop_ftol`,
  `nlopt_stop_x`).
- **MMA (`LD_MMA`)** — Svanberg's Method of Moving Asymptotes, the
  gradient-based algorithm of NLopt's own tutorial, ported from
  `src/algs/mma/mma.c`: the separable convex approximant and its
  analytic minimizer (`dual_func`'s quadratic solve, line for
  line), the conservativeness test, the rho/rhoc increase rules,
  outer rho decay `max(0.1*rho, 1e-5)`, sigma adaptation (0.7/1.2
  oscillation factors clamped to [0.01, 10] × box width),
  `always_improve` acceptance, and the documented defaults from
  `src/api/optimize.c` (rho_init=1.0, inner_gradients=1,
  always_improve=1, sigma_min=0). **One named substitution:**
  stock solves MMA's dual subproblem with a second, pluggable NLopt
  optimizer (the `dual_algorithm` parameter, defaulting to LD_MMA
  itself); the field port plugs that slot with projected gradient
  ascent on the dual's exact gradient, which `dual_func` itself
  supplies. The dual is bound-constrained and concave, so the slot
  has a complete solver, not a stub.

Every run lands: one iterate record per objective evaluation
(x, f, gradient where taken, evaluation number starting at 1), a
result record, and the run's improvement trace (one bit per
evaluation: did it beat the best so far?) carried on the dynamic
binary waveform as a phase track.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `nlopt_algorithm` enum → the switch in `src/api/optimize.c` (line 568, ~70 `case` arms across the dispatch functions) selecting one compiled routine per value (P5) | The table is a landed payload of records: names are payload content, identity is the field address; the two ported entries resolve to the one Python implementation each |
| `nlopt_opt_s` — a heap struct of parameters (bounds, tolerances, constraint arrays, algorithm-specific `params` list) mutated by ~100 setter calls and read back by getters (P23, in-place mutation; P6, residency) | A problem is described by the call; every state change during a run is a *new landing* (iterate/result records), never an edit to a standing struct |
| The red-black tree in `nldrmd.c` (`src/util/redblack.c`, 12,198 B) used only to keep the simplex sorted by f | Sorting a list each iteration — the tree is an ordering device, not algorithm math |
| Sobol quasi-random sequences (`src/util/sobolseq.c` + the 71,763 B `soboldata.h` direction-number table) and the MT19937 RNG (`src/util/mt19937ar.c`, 7,474 B) feeding the global/stochastic algorithms (P15, stored-static tables) | Not carried: the two ported algorithms are deterministic and need no RNG or stored direction numbers; the tables are omitted by name below |
| Wall-clock / evaluation-count stopping read from mutable shared `nlopt_stopping` state threaded through every call | Stopping is computed from the run's own landed records (evaluation count = number of iterate landings, starting at 1) with `stop.c`'s formulas ported verbatim |

## Omitted by name (no silent skips)

- **The remaining 42 algorithms** — present by name in the ported
  dispatch table, not implemented: the DIRECT family and its
  cleaned-up rewrite (`src/algs/direct/` 1,173,962 B;
  `src/algs/cdirect/` 35,341 B), the Luksan Fortran suite behind
  L-BFGS / VAR1 / VAR2 / truncated Newton (`src/algs/luksan/`
  948,882 B), StoGO (`src/algs/stogo/` 300,917 B), BOBYQA
  (100,105 B), SLSQP (87,414 B), NEWUOA (74,639 B), COBYLA
  (64,708 B), Subplex (54,389 B), CCSAQ — MMA's quadratic sibling
  in the same directory (`src/algs/mma/ccsa_quadratic.c`, 21,208 B
  of the 42,336 B mma directory; MMA itself is ported), AGS
  (36,848 B), Praxis (33,078 B), CQuad (21,110 B), MLSL (17,865 B),
  ESCH (14,568 B), ISRES (13,228 B), AUGLAG (12,758 B), CRS
  (11,995 B).
- **The language bindings** — SWIG interfaces for Python / Guile /
  Java / .NET (`src/swig/` 132,409 B), the Octave/Matlab files
  (`src/octave/` 54,161 B), the Fortran-77 API (`src/api/f77api.c`
  and its function tables), and the C++ header wrapper
  (`src/api/nlopt-in.hpp`, 23,317 B). A pure-Python field build has
  nothing to bind.
- **The rest of the C API surface** — `src/api/options.c` (33,649 B:
  the setter/getter machinery over the options struct),
  `deprecated.c` (the pre-2.x `nlopt_minimize*` entry points), the
  man pages, and the parameter-list plumbing (`inner_maxeval` etc.
  are accepted as plain arguments by the ported functions instead).
- **Utilities not needed by the ported surface** — the red-black
  tree (replaced above), `qsort_r`, the getopt copy, the timer, and
  the rescale-to-unit-hypercube helper (`src/util/rescale.c`) used
  by the `_NOSCAL`-vs-scaled DIRECT variants.
- **Equality constraints and vector-valued (`nlopt_mfunc`)
  constraints** — the ported MMA accepts scalar inequality
  constraints only, matching the tutorial surface; stock's
  equality-constraint handling and multi-constraint functions are
  not carried.
- **Docs and tests** — `doc/` (343,208 B) and `test/` (87,577 B)
  are not part of the runtime surface; the tutorial *problem* from
  those docs is carried, as the checks' yardstick.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. The ported algorithms run in pure Python in this sandbox —
the sandbox stand-in for field execution, named as such. No stock
interop: this build does not link or import NLopt, and its records
are field payloads, not `nlopt_opt` state. No performance claim:
checks run at toy scale (2-D problems) where the optima are known
exactly, and say so. The documented tutorial eval count (MMA: 10
evaluations to the stopval threshold) is reproduced by the port at
that same threshold (10 evaluations), but the dual-solver
substitution above means eval counts are reported, not guaranteed
identical in general.
