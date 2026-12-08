"""Z3 — field conversion (a genuine decision-procedure slice).

Z3 is a theorem prover / SMT solver: a CDCL SAT core (src/sat,
2,096,871 B), a DPLL(T) SMT context with per-sorted theories
(src/smt, 3,454,003 B), a hash-consed AST with an e-graph /
congruence-closure engine (src/ast, 6,256,332 B), a tactic
framework (src/tactic, 1,281,606 B), and C + eight language APIs
(src/api, 4,103,089 B). Most of that is named as omitted in the
README — plainly, most of Z3 is not carried.

What IS ported, for real, on the v2 field layer:

* **A DPLL SAT solver** over landed clause records. Clauses land as
  payloads; the solver resolves them by address and runs the
  classic DPLL procedure — unit propagation to fixpoint, decision
  on the first unassigned variable, chronological backtracking.
  It is a complete decision procedure for propositional logic
  (it is NOT CDCL: no clause learning, no watched literals, no
  VSIDS — those stock pieces are omitted by name in the README).
  Every solve lands a result payload and records its decision
  branches on the dynamic binary waveform.
* **A linear-integer-arithmetic bounds checker** in the shape of
  stock `theory_lra`'s bound reasoning, miniaturised honestly:
  constraints are normalised to ``sum a_i*x_i <= b`` over exact
  rationals (Fractions — no floats anywhere in the theory path),
  bounds propagate to fixpoint with integer tightening (floor /
  ceil), a contradiction closes the branch, and a variable whose
  propagated domain still has width is split — branch-and-bound
  over the propagated domains. Complete for systems whose
  variables carry finite bounds, which is the stated contract of
  this slice.
* **A hash-consed term index with congruence closure** — the
  e-graph's identity idea (stock: `ast.h` hash-consing +
  `ast/euf/euf_egraph.*` + `smt_cg_table`): a term's identity is
  its structure. The same structure built twice is the same term
  record; different structure is a different record. Merging two
  terms runs congruence closure to fixpoint: applications whose
  children land in the same classes are merged too. Identity here
  is NOT a path (P16) and NOT only a sequential number (P19 —
  stock also carries `m_id`); it is the structural key, and the
  record's address is assigned at landing by the field layer.

All state lives in the field address space: terms, clauses, LIA
constraints, union state, and solve results are landed payloads;
the solver state is one landed payload re-landed on every change
(never mutated in place, P23 disposition), so a second process can
adopt the solver from its state address (the persistence gate).

No zero state: variable indices, term steps, and decision counts
in the model start at 1 where they are steps at all; an empty
domain is a contradiction reported as UNSAT, never a landed zero.
"""

from __future__ import annotations

import json
from fractions import Fraction

from field_layer import default_space, waveform_bits, waveform_phases

# ---------------------------------------------------------------------------
# Terms: identity by structure (hash-consing, the e-graph pattern)
# ---------------------------------------------------------------------------

def _term_key(op: str, children=(), value=None) -> str:
    """Canonical structural key for a term.

    Two terms with the same operator, the same value, and pairwise
    the same child keys have the same key — that equality IS the
    term's identity in this build, as hash-consing makes it in
    stock Z3's AST manager.
    """
    if value is not None:
        return f"{op}:{value}"
    return f"{op}({','.join(children)})"


class FieldZ3:
    """A small SMT-shaped solver whose records all live in the field."""

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._terms = {}          # structural key -> {"op","children","value","address"}
        self._parent = {}         # term key -> union-find parent key
        self._clauses = []        # list of clause addresses
        self._clause_lits = []    # resolved literals, parallel to _clauses
        self._bounds = {}         # var -> [lo, hi] as Fractions (None = open side)
        self._lia = []            # list of (coeffs dict var->Fraction, rhs Fraction)
        self._trace_bits = []     # decision branches, carried on the waveform
        self._trace_address = None
        self._state_address = None
        self._land_state()

    # -- state payload --------------------------------------------------------
    def _land_state(self) -> str:
        state = {
            "terms": self._terms,
            "parent": self._parent,
            "clauses": self._clause_lits,
            "clause_addresses": self._clauses,
            "bounds": {v: [str(b[0]) if b[0] is not None else None,
                           str(b[1]) if b[1] is not None else None]
                       for v, b in self._bounds.items()},
            "lia": [[{v: str(c) for v, c in coeffs.items()}, str(rhs)]
                    for coeffs, rhs in self._lia],
            "trace_bits": self._trace_bits,
        }
        payload = json.dumps(state, sort_keys=True).encode("utf-8")
        self._state_address = self.space.land("z3/solver-state", payload)
        return self._state_address

    def state_address(self) -> str:
        return self._state_address

    @classmethod
    def adopt(cls, space, state_address: str) -> "FieldZ3":
        """Rebuild a solver from its landed state (persistence gate)."""
        obj = cls.__new__(cls)
        obj.space = space
        state = json.loads(space.resolve(state_address).decode("utf-8"))
        obj._terms = state["terms"]
        obj._parent = state["parent"]
        obj._clause_lits = [[tuple(lit) for lit in c] for c in state["clauses"]]
        obj._clauses = state["clause_addresses"]
        obj._bounds = {v: [Fraction(b[0]) if b[0] is not None else None,
                           Fraction(b[1]) if b[1] is not None else None]
                       for v, b in state["bounds"].items()}
        obj._lia = [({v: Fraction(c) for v, c in coeffs.items()}, Fraction(rhs))
                    for coeffs, rhs in state["lia"]]
        obj._trace_bits = state["trace_bits"]
        obj._trace_address = None
        obj._state_address = state_address
        return obj

    # -- terms / e-graph --------------------------------------------------------
    def mk_var(self, name: str) -> str:
        return self._mk_term("var", (), name)

    def mk_const(self, value: int) -> str:
        return self._mk_term("const", (), int(value))

    def mk_app(self, fname: str, *child_keys: str) -> str:
        for c in child_keys:
            if c not in self._terms:
                raise ValueError(f"unknown child term: {c}")
        return self._mk_term(fname, tuple(child_keys), None)

    def _mk_term(self, op, children, value) -> str:
        key = _term_key(op, children, value)
        if key in self._terms:
            return key                      # identity by structure: same term
        payload = json.dumps(
            {"kind": "term", "op": op, "children": list(children), "value": value},
            sort_keys=True).encode("utf-8")
        address = self.space.land(f"z3/term/{key}", payload)
        self._terms[key] = {"op": op, "children": list(children),
                            "value": value, "address": address}
        self._parent[key] = key
        self._land_state()
        return key

    def term_address(self, key: str) -> str:
        return self._terms[key]["address"]

    def term_count(self) -> int:
        return len(self._terms)

    def _find(self, key: str) -> str:
        root = key
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[key] != root:    # path halving by re-landing state later
            self._parent[key], key = root, self._parent[key]
        return root

    def class_of(self, key: str) -> str:
        return self._find(key)

    def congruent(self, k1: str, k2: str) -> bool:
        """True iff the two terms are in the same equivalence class."""
        return self._find(k1) == self._find(k2)

    def merge_terms(self, k1: str, k2: str) -> None:
        """Merge two terms and close under congruence to fixpoint.

        The stock e-graph shape (euf_egraph + cg table): after a
        merge, any two applications whose operators match and whose
        children are pairwise in the same classes must merge too.
        """
        self._union(k1, k2)
        changed = True
        while changed:
            changed = False
            apps = [k for k, t in self._terms.items() if t["children"]]
            seen = {}
            for k in apps:
                t = self._terms[k]
                sig = (t["op"], tuple(self._find(c) for c in t["children"]))
                if sig in seen and self._find(seen[sig]) != self._find(k):
                    self._union(seen[sig], k)
                    changed = True
                else:
                    seen[sig] = k
        self._land_state()

    def _union(self, k1: str, k2: str) -> None:
        r1, r2 = self._find(k1), self._find(k2)
        if r1 != r2:
            self._parent[r2] = r1

    # -- SAT: DPLL over landed clause records -----------------------------------
    def add_clause(self, literals) -> str:
        """Land a clause: a list of (variable_name, is_positive)."""
        lits = [[str(v), bool(s)] for v, s in literals]
        if not lits:
            raise ValueError("an empty clause is a contradiction record, "
                             "not a clause: land unit clauses instead")
        payload = json.dumps({"kind": "clause", "lits": lits},
                             sort_keys=True).encode("utf-8")
        address = self.space.land("z3/clause", payload)
        self._clauses.append(address)
        self._clause_lits.append([tuple(l) for l in lits])
        self._land_state()
        return address

    def clause_count(self) -> int:
        return len(self._clauses)

    def solve_sat(self) -> dict:
        """DPLL: unit propagation + decision + chronological backtrack.

        Complete for propositional logic. Returns a dict with
        status ("sat"/"unsat"), a model when sat (every variable
        appearing in any clause is assigned), the decision count,
        and the address of the landed result payload. The decision
        branch choices (1 = tried True first branch taken, per
        decision, in order) ride the dynamic binary waveform.
        """
        clauses = []
        for address in self._clauses:      # resolve records by address
            rec = json.loads(self.space.resolve(address).decode("utf-8"))
            clauses.append([tuple(l) for l in rec["lits"]])
        variables = []
        for c in clauses:
            for v, _ in c:
                if v not in variables:
                    variables.append(v)
        self._trace_bits = []
        model, decisions = self._dpll(clauses, {})
        status = "sat" if model is not None else "unsat"
        if model is not None:
            for v in variables:             # total model, stock Solver.check shape
                model.setdefault(v, False)
        result = {"kind": "sat-result", "status": status,
                  "model": model, "decisions": decisions}
        address = self.space.land(
            "z3/sat-result",
            json.dumps(result, sort_keys=True).encode("utf-8"))
        if self._trace_bits:
            self._trace_address = self.space.land_waveform(
                "z3/decision-trace", self._trace_bits)
        self._land_state()
        return {"status": status, "model": model, "decisions": decisions,
                "result_address": address}

    def _dpll(self, clauses, assignment):
        decisions = 0
        assignment = dict(assignment)
        while True:
            # unit propagation to fixpoint
            conflict = False
            progressed = True
            while progressed and not conflict:
                progressed = False
                for clause in clauses:
                    open_lits = []
                    satisfied = False
                    for v, sign in clause:
                        if v in assignment:
                            if assignment[v] == sign:
                                satisfied = True
                                break
                        else:
                            open_lits.append((v, sign))
                    if satisfied:
                        continue
                    if not open_lits:
                        conflict = True
                        break
                    if len(open_lits) == 1:
                        v, sign = open_lits[0]
                        assignment[v] = sign
                        progressed = True
            if conflict:
                return None, decisions
            if all(any(v in assignment and assignment[v] == s for v, s in c)
                   for c in clauses):
                return assignment, decisions
            # decision: first unassigned variable, True branch first
            var = next(v for c in clauses for v, _ in c if v not in assignment)
            decisions += 1
            for value in (True, False):
                self._trace_bits.append(1 if value else 0)
                sub, d = self._dpll(clauses, {**assignment, var: value})
                decisions += d
                if sub is not None:
                    return sub, decisions
            return None, decisions

    def trace_bits(self) -> list:
        return list(self._trace_bits)

    def trace_address(self):
        return self._trace_address

    # -- LIA: bounds consistency + branch-and-bound ------------------------------
    def add_bound(self, var: str, lo, hi) -> None:
        """Finite integer bounds for a variable (the slice's contract)."""
        lo_f = Fraction(lo) if lo is not None else None
        hi_f = Fraction(hi) if hi is not None else None
        if lo_f is not None and hi_f is not None and lo_f > hi_f:
            raise ValueError("empty bound interval is a contradiction, not a bound")
        self._bounds[str(var)] = [lo_f, hi_f]
        self._land_state()

    def add_lia(self, coeffs: dict, sense: str, rhs) -> None:
        """A linear integer constraint: sum coeffs[v]*v (sense) rhs.

        sense is "<=", ">=" or "==". Normalised internally to <=
        form over exact rationals.
        """
        cs = {str(v): Fraction(c) for v, c in coeffs.items() if Fraction(c) != 0}
        r = Fraction(rhs)
        if sense == "<=":
            self._lia.append((cs, r))
        elif sense == ">=":
            self._lia.append(({v: -c for v, c in cs.items()}, -r))
        elif sense == "==":
            self._lia.append((cs, r))
            self._lia.append(({v: -c for v, c in cs.items()}, -r))
        else:
            raise ValueError(f"unknown sense {sense!r}")
        self._land_state()

    def check_lia(self) -> dict:
        """Decide the LIA system: bound propagation + domain splitting.

        Every variable in any constraint must carry finite bounds
        (add_bound) — unbounded LIA is outside this slice and is
        refused, not guessed. Returns status and, when sat, an
        integer witness that satisfies every constraint exactly.
        """
        variables = set()
        for coeffs, _ in self._lia:
            variables.update(coeffs)
        for v in variables:
            b = self._bounds.get(v)
            if b is None or b[0] is None or b[1] is None:
                raise ValueError(f"variable {v} has no finite bounds: "
                                 "outside this slice's contract")
        domains = {v: [self._bounds[v][0], self._bounds[v][1]] for v in variables}
        witness = self._lia_search(domains)
        status = "sat" if witness is not None else "unsat"
        result = {"kind": "lia-result", "status": status, "witness": witness}
        address = self.space.land(
            "z3/lia-result",
            json.dumps(result, sort_keys=True).encode("utf-8"))
        return {"status": status, "witness": witness, "result_address": address}

    def _propagate(self, domains):
        """Bound propagation to fixpoint; None on contradiction.

        For sum a_i x_i <= b and variable j: the other terms take
        their minimum possible values, leaving the tightest bound
        on x_j; integer tightening floors upper / ceils lower
        bounds (all variables are integers in this slice).
        """
        import math
        dom = {v: [b[0], b[1]] for v, b in domains.items()}
        changed = True
        while changed:
            changed = False
            for coeffs, rhs in self._lia:
                for v, a in coeffs.items():
                    rest_min = Fraction(0)
                    for u, au in coeffs.items():
                        if u == v:
                            continue
                        lo_u, hi_u = dom[u]
                        rest_min += au * lo_u if au > 0 else au * hi_u
                    slack = rhs - rest_min          # a*v <= slack
                    if a > 0:
                        new_hi = Fraction(math.floor(slack / a))
                        if new_hi < dom[v][1]:
                            dom[v][1] = new_hi
                            changed = True
                    else:
                        new_lo = Fraction(math.ceil(slack / a))
                        if new_lo > dom[v][0]:
                            dom[v][0] = new_lo
                            changed = True
                    if dom[v][0] > dom[v][1]:
                        return None
            for v in dom:
                if dom[v][0] > dom[v][1]:
                    return None
        return dom

    def _lia_search(self, domains):
        dom = self._propagate(domains)
        if dom is None:
            return None
        # fully assigned? verify exactly and return the witness
        if all(lo == hi for lo, hi in dom.values()):
            point = {v: int(lo) for v, (lo, _) in dom.items()}
            for coeffs, rhs in self._lia:
                if sum(c * point[v] for v, c in coeffs.items()) > rhs:
                    return None
            return point
        # split the variable with the smallest non-singleton domain
        var = min((v for v, (lo, hi) in dom.items() if lo < hi),
                  key=lambda v: dom[v][1] - dom[v][0])
        lo, hi = dom[var]
        mid = (lo + hi) // 2
        for sub_lo, sub_hi in ((lo, mid), (mid + 1, hi)):
            branch = {v: [b[0], b[1]] for v, b in dom.items()}
            branch[var] = [sub_lo, sub_hi]
            got = self._lia_search(branch)
            if got is not None:
                return got
        return None
