# Teardown map — Z3 (pristine clone, read-only inventory)

Clone source: `https://github.com/Z3Prover/z3` (shallow clone,
`--depth 1`) into `z3/` — **55,376,674 bytes / 3,934 files**
(working tree excl. `.git`). HEAD: `f3a08fd85ff9a80f49c91776bf51d7c679851099`
(read from `.git/HEAD` → `refs/heads/master`). Read-only only —
never executed, imported, or built.

## What Z3 is made of (census)

| Tree | Bytes | Files | Contents |
|---|---|---|---|
| `src/ast/` | 6,256,332 | 516 | AST manager with hash-consing (`ast.cpp/.h`, 129,133 + 113,067 B), rewriter (1,494,520 B), simplifiers (692,282 B), seq/char (745,179 B), SLS (728,161 B), EUF e-graph `ast/euf/` (473,287 B), decl plugins per theory |
| `src/api/` | 4,103,089 | 335 | C API (`z3_api.h` 286,289 B) + C++ header (223,615 B) + bindings: JS/TS 779,789, .NET 668,480, Python 501,699, Java 480,581, OCaml 310,646, Go 176,400, Julia 38,035 |
| `src/math/` | 3,546,727 | 234 | LP simplex (`math/lp`), polynomial, Groebner, hilbert, interval, realclosure, simplex, subpaving, dd, ff |
| `src/smt/` | 3,454,003 | 182 | DPLL(T) context (`smt_context.cpp` 205,764 B), theories: arith (`theory_arith_core.h` 140,287; `theory_lra.cpp` 199,268), BV (87,618), PB (80,251), seq (86,730), arrays, datatypes, FPA, FF, special relations; E-matching `mam.cpp` (170,896 B); congruence table `smt_cg_table.cpp/.h` (7,890 + 7,040 B); enodes (11,873 + 15,896 B) |
| `src/muz/` | 2,644,222 | 224 | Datalog / fixedpoint engine, Spacer |
| `src/sat/` | 2,096,871 | 173 | CDCL solver (`sat_solver.cpp` 174,029 + `.h` 36,900), lookahead (94,553 + 24,990), simplifier (78,764), DRAT (24,754), local search (27,340), plus `sat/smt/` EUF-SAT bridge (1,111,659 B / 92 files) and `sat/tactic/` |
| `src/util/` | 1,415,592 | 196 | Host containers, allocators, mpq/mpf numerics glue, tracing |
| `src/tactic/` | 1,281,606 | 226 | Tactic framework + families: arith 364,619, core 275,618, bv 98,401, fd_solver 93,843, smtlogics 74,447, ff 52,716, aig 63,959, fpa, ufbv, portfolio |
| `src/qe/` | 857,686 | 54 | Quantifier elimination |
| `src/nlsat/` | 672,149 | 38 | Nonlinear arithmetic solver |
| `src/cmd_context/` | 541,525 | 42 | SMT-LIB command context |
| `src/opt/` | 513,082 | 47 | Optimization / MaxSAT |
| `src/solver/` | 306,604 | 36 | Solver wrapper / combined solver layer |
| `src/model/` | 215,712 | 40 | Model representation and printing |
| `src/parsers/` | 184,495 | 18 | SMT-LIB / DIMACS parsers |
| `src/params/` | 151,678 | 41 | Parameter registry (`.hpp` param tables) |
| `src/ackermannization/` | 54,283 | 20 | Ackermann reduction |
| `src/shell/` | 53,817 | 15 | CLI shell / front ends |
| `src/test/` | 3,222,224 | 228 | C++ unit tests + fuzzing drivers |
| outside `src/` | — | — | `fstar/` 9,630,031 B / 619, `examples/` 5,504,303 B / 133, `.github/` 4,292,710 B / 180, `lean/` 1,626,947 B / 82, `scripts/` 891,612 B, `doc/` 761,112 B |

## Where the silicon assumptions live

- **P19 — sequential-number identity, twice over.** SAT
  `bool_var` is a plain `unsigned` handed out in order
  (`sat_types.h`), and every AST node carries a sequential
  `m_id` (`ast.h:465`, `get_id()`), used as the index/key into
  manager tables. Variables, literals, and enodes *are* their
  counters.
- **P6 — local-memory residency.** The CDCL solver's clauses live
  in flat allocator arenas with watched-literal lists as offset
  chains (`sat_clause.h`, `sat_allocator.h`); the SMT context's
  trail, enode store, and theory tableaux (simplex in `math/lp`)
  are resident host arrays. Nothing is addressable until it sits
  at a computed offset in one of those arrays.
- **P23 — in-place state mutation.** The trail *is* the solver
  state: assignments, learned clauses, and theory bounds are
  written into long-lived records and rolled back by trail
  truncation. History exists only as the undo stack.
- **P15 — stored-static trust tables.** The hash-consing table
  (`ast.h`, "AST hash-consing" § at line 1033) and the congruence
  table are believed because they are stored: a term's identity
  resolves only through the manager's table.
- **P5 — registries.** The parameter system (`src/params/`,
  generated `.hpp` tables), the tactic registry, and the
  decl-plugin registry select behaviour by name-keyed tables.
- **P10 — topology binding.** `sat_parallel` / `smt_parallel.cpp`
  (85,289 B) bind solving to host thread portfolios.
- **P2/P8, lightly:** the build is CMake/Bazel per-arch packaging;
  there is no per-ISA op fan-out of the numpy kind — Z3's weight
  is algorithmic, not SIMD copies. P1/P4/P7 do not appear (no
  device tiers or type promotion; sorts are kept distinct by the
  AST layer itself).

## The e-graph / term-indexing pattern look (as tasked)

Z3 names terms three ways at once: (1) a sequential `m_id` —
P19; (2) a filesystem-independent *structural* identity —
hash-consing makes two structurally equal terms the same node,
so identity is computed from the term's own shape (operator +
children), not assigned; (3) in the e-graph (`ast/euf/
euf_egraph.*`, `euf_enode.*`, and the older `smt_cg_table`), a
term's working identity is its *equivalence class*, maintained by
congruence closure — merge two children and their parents merge.

**Candidate P-new — identity by term structure (hash-consed
identity).** Argument: neither P16 (identity = path string) nor
P19 (identity = assigned sequential number) covers it — here the
identifier is *derived from the content's structure* and equality
of identifiers is a theorem about the content, not a bookkeeping
act; the `m_id` counter rides on top of it (nodes are numbered
only after structure has already decided they are distinct).
Fallback filing if the coordinator disagrees: P19 with the note
that the counter is subordinate to a structural key, plus P15 for
the stored table that caches the derivation. The field build
takes the pattern at face value: the structural key is payload
content, the record's space identity is its dynamic 256-bit
landing address, and the table is replaced by live agreement.

## What the field build does instead

Scope boundary, plainly: **the solver's logical core shape,
headers/API-first** — three genuine procedures ported onto the
v2 layer in `z3-field/z3_field.py` (43,951 B / 3 files total):

1. **DPLL SAT** over landed clause records (unit propagation,
   decision, chronological backtracking) — complete for
   propositional logic; NOT CDCL (learning, watched literals,
   VSIDS, DRAT all omitted by name in the README).
2. **LIA bounds consistency** — exact-rational bound propagation
   with integer tightening + branch-and-bound over propagated
   domains; contract: finite bounds per variable.
3. **Hash-consed term index + congruence closure** — the e-graph
   slice above, with union state held in the landed solver-state
   payload (re-landed per change, P23 disposition).

Everything else — the other theories, tactics, μZ, nlsat, QE,
optimization, all APIs/bindings, parsers, models/proofs — is
omitted BY NAME with sizes in `z3-field/README.md`.

## Disposition

Ported slice, replaced pieces, and every omitted piece by name:
`z3-field/README.md`. Checks (39/39):
`reports/waves6-8/checks/check_z3_field.py`.
