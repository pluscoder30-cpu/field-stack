# Summary — Z3 field teardown (wave 8)

Source: `https://github.com/Z3Prover/z3` (shallow clone
`--depth 1` into `z3/`, read-only inventory only — never modified,
executed, imported, or built). HEAD:
`f3a08fd85ff9a80f49c91776bf51d7c679851099` (read from `.git/HEAD`
and its ref file; no git commands run inside the tree beyond the
clone itself).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `z3/` (working tree excl. `.git`) | 55,376,674 | 3,934 |
| Field build `z3-field/` | 43,951 | 3 |

Shrink factor: **~1,260×** — stated plainly: the factor is large
because Z3 is enormous and the ported slice is deliberately the
logical core only; 17,133 of the field build's 43,951 bytes are
the shared field layer itself. **Most of Z3 is named omissions**
(see headline below) — that is the honest shape of this item, as
the brief anticipated.

## Ported (for real)

- **DPLL SAT solver** over landed clause records: unit
  propagation, decision, chronological backtracking. Decides the
  forced chain (unique model, 0 decisions), `(a),(¬a)` UNSAT, and
  the 3-pigeon/2-hole pigeonhole UNSAT (9 clauses); agrees with
  brute-force enumeration computed independently in the check on
  a 12-instance random 3-SAT batch. Decision trace rides the
  dynamic binary waveform.
- **LIA bounds checker**: exact-rational (`Fraction`) bound
  propagation with integer tightening + branch-and-bound.
  Unique witness x=3, y=1 for x+y=4, x−y=2; rational UNSAT;
  integer-only UNSAT 2x=3 (rationally SAT at 3/2 — the tightening
  is what decides it); unbounded variables refused by contract.
- **Hash-consed term index + congruence closure**: identity by
  term structure; `f(a)~f(b)` and `g(f(a))~g(f(b))` after merging
  `a~b`, transitively; rebuilding a term creates no new record.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Headline finding

Z3's identity system is three-layered: a sequential `m_id`
(P19), a *structural* identity underneath it (hash-consing —
structure decides distinctness before the counter numbers
anything), and, in the e-graph, an *equivalence-class* identity
maintained by congruence closure. The field build ports the
second and third layers directly: structural key as payload
content, class state in the landed solver-state payload, and the
dynamic 256-bit landing address as the space identity — the
stored manager tables (P15) and the in-place trail (P23) are
what get replaced.

## Omitted by name (headline)

Nearly everything, with sizes in `z3-field/README.md`: the CDCL
engine and all of `src/sat/` (2,096,871 B — clause learning,
watched literals, VSIDS, DRAT, lookahead, local search, the
EUF-SAT bridge); the DPLL(T) context and every theory except the
LIA-bounds shape (`src/smt/`, 3,454,003 B); the AST layer beyond
the term-index idea (`src/ast/`, 6,256,332 B — rewriter,
simplifiers, e-graph plugins); tactics (1,281,606 B); all APIs
and eight language bindings (`src/api/`, 4,103,089 B); μZ/Datalog
(2,644,222 B); the math substrate and nlsat (3,546,727 +
672,149 B); QE, optimization, parsers, cmd_context, models and
proofs.

## Checks — 39/39 PASS

`reports/waves6-8/checks/check_z3_field.py` — pure stdlib +
`z3_field` only (never the pristine clone). Hand-computed /
independent expectations throughout: unique forced-chain model
and 0-decision count, pigeonhole UNSAT, brute-force cross-check
of the random batch with models re-verified by the check's own
evaluator, LIA unique witness and substitution-verified SAT
witness, textbook congruence expectations, dynamic addressing,
live agreement, 356-unit dispatch, waveform trace round-trip,
coherence 1.0 vs the 0.5618 threshold, and the cross-process
persistence gate (child adopts the solver and re-decides the
pigeonhole UNSAT and the LIA witness).

Correction on the record: the first full run passed every check;
the check script's hardcoded total was corrected from a draft 37
to the true 39 before the recorded run — no expectation changed.

## Candidate pattern

**Candidate P-new — identity by term structure (hash-consed
identity):** the identifier is derived from the content's own
structure, so identifier equality is a theorem about content,
not a bookkeeping act — distinct from P16 (path-as-identity) and
P19 (sequential number; Z3's `m_id` rides on top of the
structural decision, not instead of it). Fallback filing: P19
with the subordination noted, plus P15 for the stored table.
Full argument in the teardown map.

## Process notes

- Clone and all inventory were read-only (text reads, listings,
  counts); no git commands were run inside the tree beyond the
  clone, and nothing from the pristine tree was executed,
  imported, or built. No execution-risk notice fired on this
  item's clone results.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,951 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock-Z3 interop (no SMT-LIB, no C API,
no stock proof/model formats); **no performance or scale claim**
— DPLL without clause learning is exponentially weaker than
CDCL on hard instances, and the port is checked at hand scale
and says so.
