# Teardown map — NLopt (pristine clone, read-only inventory)

Clone source: `https://github.com/stevengj/nlopt` (shallow clone,
`--depth 1`). Clone: `nlopt/` — 4,125,352 bytes / 285 files
(working tree excl. `.git`). HEAD: `846cfa555641872cfaa8050334abe7ed068e53c6`
(`master`). Read-only only — never executed, imported, or built.
(An execution-risk notice fired on the clone result; work proceeded
read-only on Chris's recorded authorization, as in waves 1–7.)

## What the upstream is made of

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `src/api/nlopt.h` — the public face: the 44-value `nlopt_algorithm` enum (lines 72–154), result enum, the opaque `nlopt_opt` handle, ~100 setter/getter declarations | 15,819 B | P5 | One enum is the library's entire dispatch surface; behaviour is selected by integer value |
| `src/api/optimize.c` — `nlopt_optimize_`'s switch on the enum (line 568; ~70 `case` arms across the file's dispatch functions) wiring each value to one compiled routine, plus the meta-algorithm wrappers (AUGLAG/MLSL create a sub-optimizer; MMA/CCSAQ create a dual optimizer) | 38,724 B | P5 | The table exists only as compiled code paths; there is no data form of it to inspect or move |
| `src/api/options.c` + `general.c` + `nlopt-internal.h` — the `nlopt_opt_s` heap struct: bounds arrays, tolerances, constraint arrays, and a string-keyed algorithm-parameter list, mutated by setters for the object's whole life | 33,649 + 9,883 + 5,153 B | P23, P6 | Problem state is one long-lived mutable struct in host RAM; a run's history exists only as the struct's current values |
| `src/algs/neldermead/nldrmd.c` — Nelder-Mead + the red-black-tree simplex ordering; strategy constants and Richardson-Kuester bound pinning | 10,860 B (dir 26,211 B with Sbplx) | — (portable math) | Nothing silicon-bound in the math; the tree (`src/util/redblack.c`, 12,198 B) is an ordering device over host pointers, its tie-break literally a pointer difference (`(int)(k1 - k2)`) |
| `src/algs/mma/mma.c` + `ccsa_quadratic.c` — MMA and CCSAQ: dual subproblem solved by *another* `nlopt_opt` created per run (optimize.c lines 818–829, `dual_algorithm` param) | 17,097 + 21,208 B | P5 (recursion through the registry) | The algorithm composes through the same enum dispatch it is itself an entry of |
| `src/algs/direct/` — the original DIRECT: Fortran translated to C (`DIRect.c`, `DIRsubrout.c` 60,186 B, parallel variant) plus a 1,027,517 B PDF user guide | 1,173,962 B | P8 (translated-code artifact), P10 (DIRparallel) | The algorithm ships as machine-translated Fortran and a binary document |
| `src/algs/luksan/` — Luksan's Fortran suite (L-BFGS, VAR1/2, truncated Newton) as translated C | 948,882 B | P8 | Same: 17 translated-Fortran files behind 8 enum entries |
| Remaining algorithm dirs — stogo 300,917 B (C++), bobyqa 100,105 B, slsqp 87,414 B, newuoa 74,639 B, cobyla 64,708 B, subplex 54,389 B, ags 36,848 B, cdirect 35,341 B, praxis 33,078 B, cquad 21,110 B, mlsl 17,865 B, esch 14,568 B, isres 13,228 B, auglag 12,758 B, crs 11,995 B | ~2.9 MB total for `src/algs/` | P5 | Each is one arm of the switch; none is reachable except through the enum |
| `src/util/` — Sobol sequences + the 71,763 B `soboldata.h` direction-number table, MT19937, red-black tree, stop.c stopping rules, timer, rescale | 143,526 B | P15 (soboldata.h: a stored table believed because stored), P21 in miniature (stop/result codes keyed off 0-valued tolerances: `xtol_abs == NULL`/0 disables a test) | The stochastic algorithms' quality lives in a stored constant table; stopping is read from shared mutable state |
| `src/swig/` (132,409 B) + `src/octave/` (54,161 B) + Fortran API + C++ wrapper header | ~210 KB | P8 | One binding generator per host language runtime |
| `doc/` 343,208 B, `test/` 87,577 B (incl. `t_tutorial.cxx`, the tutorial problem as a test) | 430,785 B | — | The tutorial problem is the library's own canonical check — the field checks use it as theirs |

## Patterns carried (catalogue numbers)

- **P5 — dtype/kernel registries, in its purest API form.** The
  whole library is a registry: a 44-value enum keying a switch of
  compiled routines, plus a second string-keyed registry inside
  every options object (`set_param("inner_maxeval", …)` — the
  tutorial test itself exercises it). NLopt is the catalogue's
  limiting case: the registry *is* the product. Field disposition:
  the table becomes landed data; entries without a port are present
  by name, marked unported — a registry row no longer implies a
  compiled copy behind it.
- **P23 — in-place state mutation.** The `nlopt_opt_s` struct is
  created once and mutated by every setter, every constraint add,
  and the run itself (`last_optimize_result`, forced-stop flags in
  shared `nlopt_stopping`). A problem's history is unrecoverable —
  only its current values exist. Field disposition: each
  evaluation is a new landing; the run *is* its record chain.
- **P6 — local-memory allocators and residency, light form.** No
  device tiers, but all state is host-RAM structs and scratch
  arrays (`nldrmd`'s `(n+1)*(n+1) + 2*n` malloc'd scratch, MMA's
  single `6n + 2mn + 7m` malloc carved into ~15 aliased arrays —
  mma.c lines ~205–225). Nothing exists until it is resident in
  the one process's heap.
- **P15 — stored-static tables.** `soboldata.h` (71,763 B of Sobol
  direction numbers) is a constant table the quasi-random
  algorithms trust because it is compiled in. Not carried: the
  ported algorithms are deterministic.
- **P8 — build-time packaging, translated-code form.** The two
  largest algorithm directories are not written C but Fortran run
  through a translator, shipped as generated artifacts; the build
  (CMake + SWIG) then generates a further artifact per language
  runtime. Field disposition: source-only pure Python, same bytes
  everywhere.

P1–P4, P7, P9, P10 do not materially appear (no devices, no
transfers, no per-ISA copies — NLopt is scalar C throughout; the
one parallel file, `DIRparallel.c`, is noted under `direct/`).

## The dispatch table, given a pattern look (per the item scope)

The enum deserves the look the brief asked for. Its structure:
entries 0–7 are one algorithm (DIRECT) in eight scalings; 24–25
(MMA, COBYLA) carry most real-world use; four entries are *meta*
(AUGLAG ×2, MLSL ×2 in the second block) whose implementation is
"create another optimizer from the same table" — the registry is
recursive, and MMA recurses through it too for its dual. Two
entries are marked NOT COMPILED in the name table unless the C++
build is enabled (StoGO, AGS), and one (LBFGS_NOCEDAL) is
permanently "(NOT COMPILED)" in the shipped names — the table
advertises rows the binary may not contain. In the field build the
table is data, so this is all inspectable: each row states its
scope, its derivative requirement, and whether it is ported.

## Candidate pattern

None proposed. The dispatch table is P5 in its limiting form (a
registry that is the whole API), the options struct is P23/P6, and
the Sobol table is P15 — all filed under existing patterns, per the
catalogue's growth rule. The recursion (algorithms creating
optimizers from their own registry, MMA's dual) is a *use* of P5,
not a new substrate: stock NLopt's dual slot is an explicit
parameter (`dual_algorithm`), and the field port fills that same
slot. Reported as an observation, not an invention.

## What the field build does instead

`nlopt-field/`: the 44-entry table as landed data; Nelder-Mead and
MMA ported once each in pure Python over resolved payloads; every
evaluation a landed iterate record; the improvement trace on the
dynamic binary waveform; stopping by `stop.c`'s own formulas over
the landed record count. Scope boundary, plainly: 2 of 44
algorithms, scalar inequality constraints only, no bindings, no
stock interop — the remaining 42 algorithms and every omitted
subsystem are named in `nlopt-field/README.md`.
