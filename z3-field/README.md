# Z3 — field conversion

The Z3 theorem prover / SMT solver, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer: one holographic
address space, payloads assigned a dynamic 256-bit hash address as
they land, records resolved by address, coherence vs the 0.5618
threshold (see `field_layer.py`, v2 — phi phase walk, dynamic binary
waveform, dynamic epoch-keyed addressing; md5
`29458ebe5af20dee81f8d09396ff1ad3`, byte-identical to canonical
`field-layer-v2/field_layer.py`).

## Honest starting point — most of Z3 is NOT carried

The pristine clone is **55,376,674 bytes / 3,934 files** (working
tree excl. `.git`), of which `src/` alone is 31,576,202 B. This
field build is **43,951 bytes / 3 files** (a ~1,260× byte shrink,
most of it the shared field layer itself). That is not a port of Z3;
it is a port of Z3's *logical core shape* — the solver's decision
procedures in miniature — with everything else named as omitted
below. Said plainly, as the brief required: **most of Z3 will be
named omissions, and it is.**

What is ported, for real, in pure Python stdlib (`z3_field.py`):

- **A DPLL SAT solver over landed clause records.** Clauses land as
  payloads and are resolved by address at solve time. The procedure
  is the classic complete one: unit propagation to fixpoint,
  decision on the first unassigned variable (True branch first),
  chronological backtracking. It decides hand-worked SAT and UNSAT
  instances including the 3-pigeon/2-hole pigeonhole UNSAT, and
  agrees with independent brute-force enumeration on a random
  3-SAT batch. Decision branches ride the dynamic binary waveform
  as a landed phase track. This is DPLL, **not** stock's CDCL —
  see omissions.
- **A linear-integer-arithmetic bounds checker**, in the shape of
  `theory_lra`'s bound reasoning miniaturised: constraints
  normalised to `sum a_i*x_i <= b` over exact rationals
  (`fractions.Fraction` — no floats in the theory path), bound
  propagation to fixpoint with integer tightening (floor/ceil), and
  branch-and-bound splitting of the smallest non-singleton domain.
  Complete for systems whose variables carry finite bounds — that
  finiteness is the slice's stated contract, and an unbounded
  variable is refused, not guessed. It decides a unique-witness
  system (x+y=4, x−y=2 → x=3, y=1), a rationally-unsat system, and
  an integer-only UNSAT (2x=3) that rational reasoning alone would
  call SAT.
- **A hash-consed term index with congruence closure** — the
  e-graph pattern (stock: `ast.h` hash-consing, `ast/euf/`
  e-graph, `smt_cg_table`): a term's identity is its structure.
  Building `f(a)` twice yields the same term record; merging
  `a ~ b` closes under congruence so `f(a) ~ f(b)` and
  `g(f(a)) ~ g(f(b))`, transitively. The structural key is payload
  content; the record's identity in the space is its dynamic
  256-bit landing address.

All solver state is one landed payload, re-landed on every change
(never mutated in place); a second process adopts the solver from
its state address and re-decides the same instances (the
cross-process persistence gate, checked).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `sat_solver.cpp/.h` (174,029 + 36,900 B) clause store: clauses as offsets in flat watched-literal arrays, `bool_var` = sequential `unsigned` (P19, P6) | Clauses as landed payloads resolved by 256-bit address; variables are names inside the clause payload, not indices into a resident array |
| CDCL search state mutated in place on the trail (P23) | Each solve resolves records fresh; results and the decision trace are new landings |
| `ast.h` hash-consing table + sequential `m_id` per AST node (P19 instance; identity by structure — see candidate pattern in the teardown map) | Structural key as payload content, identity in the space = the dynamic landing address; trust = live agreement (`verify_address`), not the stored table (P15 disposition) |
| `theory_lra.cpp` (199,268 B) + `math/lp` simplex machinery: floating/rational tableau resident in host arrays (P6) | Exact-rational bound propagation over resolved payloads; no tableau, no residency |
| Parameter/registry surface (`params/`, tactic registry, P5) | No registry: the three procedures are the surface |

## Omitted by name (no silent skips)

- **The CDCL engine itself** — `src/sat/` in full (2,096,871 B /
  173 files): conflict-driven clause learning, watched literals,
  VSIDS, DRAT proof production (`sat_drat.cpp`, 24,754 B), the
  lookahead solver (`sat_lookahead.cpp`, 94,553 B), the simplifier
  (78,764 B), local search, MUS, parallel SAT, and the whole
  `sat/smt/` EUF-SAT bridge (1,111,659 B / 92 files). The ported
  DPLL is complete but has none of this machinery and no
  performance claim is made.
- **The DPLL(T) SMT context and all other theories** — `src/smt/`
  (3,454,003 B / 182 files): `smt_context.cpp` (205,764 B), the
  arith theory headers (`theory_arith_core.h`, 140,287 B;
  `theory_lra.cpp`, 199,268 B — only its bound-reasoning *shape*
  is ported, as the small checker above), bit-vectors
  (`theory_bv.cpp`, 87,618 B), arrays, datatypes, sequences
  (`theory_seq`/`theory_nseq.cpp`, 86,730 B), pseudo-booleans
  (`theory_pb.cpp`, 80,251 B), floating point, finite fields/sets,
  special relations, quantifier instantiation (E-matching `mam`,
  170,896 B), model generation, and the old congruence table
  (`smt_cg_table`, 7,890 B — its *idea* is ported in the term
  index).
- **The rest of the AST layer** — `src/ast/` beyond the term-index
  idea (6,256,332 B / 516 files): the rewriter (1,494,520 B),
  simplifiers (692,282 B), sequence/char machinery (745,179 B),
  SLS (728,161 B), the EUF e-graph plugins beyond congruence
  closure itself (`ast/euf/`, 473,287 B — AC/arith/BV/seq plugins,
  proof production), patterns, substitutions, proof terms.
- **The tactic framework** — `src/tactic/` (1,281,606 B / 226
  files): all tactic families (arith, bv, core, fpa, ff, ufbv,
  portfolio solvers), tacticals, probes, and goals-as-tactic-state.
- **All APIs and bindings** — `src/api/` (4,103,089 B / 335 files):
  the C API (`z3_api.h`, 286,289 B), C++ header (223,615 B), and
  the .NET (668,480 B), Java (480,581 B), JS/TS (779,789 B),
  Python (501,699 B), OCaml (310,646 B), Go (176,400 B), and Julia
  (38,035 B) bindings. The field build's surface is its Python
  module only.
- **Datalog / fixedpoint (μZ)** — `src/muz/` (2,644,222 B / 224
  files), including Spacer.
- **The math substrate** — `src/math/` (3,546,727 B / 234 files):
  the LP simplex (`math/lp`), polynomial/Groebner machinery,
  realclosure, intervals, subpaving — and with it **nlsat**
  (672,149 B, nonlinear arithmetic) entirely.
- **Quantifier elimination** (`src/qe/`, 857,686 B),
  **optimization** (`src/opt/`, 513,082 B — MaxSAT/OMT),
  **ackermannization** (54,283 B).
- **Front ends and plumbing** — SMT-LIB parsers (`src/parsers/`,
  184,495 B; `src/cmd_context/`, 541,525 B), the shell (53,817 B),
  model printing (`src/model/`, 215,712 B), the solver wrapper
  layer (`src/solver/`, 306,604 B), `src/util/` (1,415,592 B —
  host containers, allocators, tracing), `src/params/` (151,678 B),
  the C++/SMT test suites (`src/test/`, 3,222,224 B), and the
  non-`src` trees: `fstar/` (9,630,031 B), `lean/` (1,626,947 B),
  `examples/` (5,504,303 B), `scripts/`, `doc/`, `.github/`.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock-Z3 interop (no SMT-LIB
parsing, no C API, stock proof/model formats are not produced);
**no performance or scale claim** — DPLL without clause learning
is exponentially weaker than CDCL on hard instances, and the
checks run at hand scale (≤9 clauses for the named instances, a
12-instance random batch at 5 variables) and say so.
