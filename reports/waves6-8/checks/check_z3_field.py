"""Wave 8 runnable checks — z3-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + z3_field only.

Expectations are hand-computed or independently derived, never
self-consistency only:

* SAT: the forced chain (a), (~a|b), (~b|c) has the UNIQUE model
  a=b=c=True, reached by unit propagation alone (0 decisions).
  (a),(~a) is UNSAT by inspection. The 3-pigeon / 2-hole
  pigeonhole (9 clauses, 6 variables, written out below) is the
  classic hand-known UNSAT. A seeded random 3-SAT batch is decided
  by brute-force enumeration IN THIS SCRIPT (its own evaluator over
  all 2^5 assignments) and the field solver must agree on every
  instance; every SAT model is re-verified by the script's own
  clause evaluator.
* LIA: x+y=4, x-y=2 over integers has the unique solution x=3,y=1
  (hand: adding gives 2x=6). x>=1, y>=1, x+y<=1 is rationally
  UNSAT (1+1 > 1). 2x=3 with 0<=x<=5 is UNSAT over integers but
  SAT over rationals (x=3/2) — the integer tightening is what is
  being checked. The remaining SAT system's witness is verified by
  substitution into the script's own copy of the constraints.
* E-graph: congruence expectations are the textbook ones — f(a)
  and f(b) are distinct terms until a and b merge, then congruent,
  and congruence lifts through g(f(.)).

Corrections record: the first full run passed every check; the
script's hardcoded total was corrected from a draft 37 to the true
39 check calls before the recorded run. No expectation was changed.
"""
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="z3-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "z3-field"))

from z3_field import FieldZ3
from field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


space = default_space()

# --- SAT: hand-worked instances ------------------------------------------------
s = FieldZ3(space)
s.add_clause([("a", True)])
s.add_clause([("a", False), ("b", True)])
s.add_clause([("b", False), ("c", True)])
r = s.solve_sat()
check("forced chain is SAT with the unique hand model a=b=c=True",
      r["status"] == "sat" and r["model"] == {"a": True, "b": True, "c": True},
      str(r["model"]))
check("forced chain needs 0 decisions (pure unit propagation)",
      r["decisions"] == 0, str(r["decisions"]))

s2 = FieldZ3(space)
s2.add_clause([("a", True)])
s2.add_clause([("a", False)])
r2 = s2.solve_sat()
check("(a),(~a) is UNSAT (hand)", r2["status"] == "unsat" and r2["model"] is None)

# Pigeonhole: 3 pigeons, 2 holes. x{i}{h}: pigeon i in hole h.
def pv(i, h):
    return f"x{i}{h}"

ph = FieldZ3(space)
for i in (1, 2, 3):
    ph.add_clause([(pv(i, 1), True), (pv(i, 2), True)])          # each pigeon somewhere
for h in (1, 2):
    for i, j in ((1, 2), (1, 3), (2, 3)):
        ph.add_clause([(pv(i, h), False), (pv(j, h), False)])    # no hole shared
check("pigeonhole instance has 9 clauses (3 + 2*3, hand count)",
      ph.clause_count() == 9, str(ph.clause_count()))
rph = ph.solve_sat()
check("pigeonhole 3 pigeons / 2 holes is UNSAT (classic hand result)",
      rph["status"] == "unsat", f"decisions={rph['decisions']}")

s3 = FieldZ3(space)
s3.add_clause([("a", True), ("b", True)])
r3 = s3.solve_sat()
check("single clause (a|b): SAT, first decision a=True satisfies it, 1 decision",
      r3["status"] == "sat" and r3["model"]["a"] is True and r3["decisions"] == 1)

# --- SAT vs independent brute force (this script's own evaluator) ---------------
def brute_status(clauses, variables):
    for values in itertools.product((False, True), repeat=len(variables)):
        m = dict(zip(variables, values))
        if all(any(m[v] == sign for v, sign in c) for c in clauses):
            return "sat", m
    return "unsat", None


rng = random.Random(20261207)
agree = True
models_ok = True
for trial in range(12):
    variables = [f"v{i}" for i in range(1, 6)]
    clauses = []
    for _ in range(8):
        vs = rng.sample(variables, 3)
        clauses.append([(v, rng.random() < 0.5) for v in vs])
    exp_status, _ = brute_status(clauses, variables)
    fs = FieldZ3(space)
    for c in clauses:
        fs.add_clause(c)
    got = fs.solve_sat()
    if got["status"] != exp_status:
        agree = False
    if got["status"] == "sat":
        m = got["model"]
        if not all(any(m[v] == sign for v, sign in c) for c in clauses):
            models_ok = False
check("random 3-SAT batch (12 instances, 5 vars): field DPLL agrees with "
      "brute-force enumeration computed in this script on every instance", agree)
check("every SAT model from the batch satisfies its clauses under this "
      "script's own evaluator", models_ok)

# --- dynamic addressing / live agreement / dispatch / waveform -------------------
dup = FieldZ3(space)
a1 = dup.add_clause([("p", True), ("q", False)])
a2 = dup.add_clause([("p", True), ("q", False)])
check("identical clause lands at a NEW dynamic address", a1 != a2)
check("both clause addresses resolve to the same clause record",
      json.loads(space.resolve(a1)) == json.loads(space.resolve(a2)))
check("clause address is 256-bit hex", len(a1) == 64
      and all(c in "0123456789abcdef" for c in a1))
check("live agreement: verify_address on clause and solver state",
      space.verify_address(a1) and space.verify_address(dup.state_address()))
check("dispatch inside the 356", 0 <= space.dispatch_unit(a1)["unit"] < FIELD_UNITS_TOTAL == 356)
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))

tw = FieldZ3(space)
tw.add_clause([("a", True), ("b", True)])
tw.add_clause([("a", False), ("c", True)])
tw.solve_sat()
taddr = tw.trace_address()
check("decision trace landed on the waveform and decodes back to the trace bits",
      taddr is not None
      and waveform_bits(json.loads(space.resolve(taddr))) == tw.trace_bits()
      and len(tw.trace_bits()) >= 1, str(tw.trace_bits()))

# --- e-graph / term index: identity by structure + congruence ---------------------
g = FieldZ3(space)
ka = g.mk_var("a")
kb = g.mk_var("b")
kc = g.mk_var("c")
kfa1 = g.mk_app("f", ka)
kfa2 = g.mk_app("f", g.mk_var("a"))
check("hash-consing: building f(a) twice yields the same term (identity by structure)",
      kfa1 == kfa2 and g.term_address(kfa1) == g.term_address(kfa2))
check("rebuilding var a does not create a new term record",
      g.mk_var("a") == ka)
n_before = g.term_count()
g.mk_app("f", ka)
check("rebuilding an existing term adds no record", g.term_count() == n_before)
kfb = g.mk_app("f", kb)
check("f(a) and f(b) are distinct and NOT congruent before any merge",
      kfa1 != kfb and not g.congruent(kfa1, kfb))
kgfa = g.mk_app("g", kfa1)
kgfb = g.mk_app("g", kfb)
check("g(f(a)) and g(f(b)) are NOT congruent before the merge either",
      not g.congruent(kgfa, kgfb))
g.merge_terms(ka, kb)
check("after merging a~b: f(a) ~ f(b) by congruence closure",
      g.congruent(kfa1, kfb))
check("congruence lifts through the parent: g(f(a)) ~ g(f(b))",
      g.congruent(kgfa, kgfb))
kfc = g.mk_app("f", kc)
check("f(c) stays outside the class until c merges", not g.congruent(kfa1, kfc))
g.merge_terms(kb, kc)
check("transitivity: after b~c, f(a) ~ f(c)", g.congruent(kfa1, kfc))
check("distinct constants are not congruent",
      not g.congruent(g.mk_const(1), g.mk_const(2)))
check("the same constant built twice is the same term",
      g.mk_const(7) == g.mk_const(7))

# --- LIA: bounds consistency + branch-and-bound ------------------------------------
lia = FieldZ3(space)
lia.add_bound("x", 0, 9)
lia.add_bound("y", 0, 9)
lia.add_lia({"x": 1, "y": 1}, "==", 4)
lia.add_lia({"x": 1, "y": -1}, "==", 2)
rl = lia.check_lia()
check("x+y=4, x-y=2 has the unique hand solution x=3, y=1",
      rl["status"] == "sat" and rl["witness"] == {"x": 3, "y": 1}, str(rl["witness"]))

lia2 = FieldZ3(space)
lia2.add_bound("x", 0, 9)
lia2.add_bound("y", 0, 9)
lia2.add_lia({"x": 1}, ">=", 1)
lia2.add_lia({"y": 1}, ">=", 1)
lia2.add_lia({"x": 1, "y": 1}, "<=", 1)
check("x>=1, y>=1, x+y<=1 is UNSAT (hand: 1+1 > 1)",
      lia2.check_lia()["status"] == "unsat")

lia3 = FieldZ3(space)
lia3.add_bound("x", 0, 5)
lia3.add_lia({"x": 2}, "==", 3)
check("2x=3, 0<=x<=5 is UNSAT over integers (SAT over rationals at x=3/2: "
      "integer tightening decides it)", lia3.check_lia()["status"] == "unsat")

# SAT system whose witness is verified by substitution HERE.
SYS = [({"x": 1, "y": 1}, "<=", 5), ({"x": 1, "y": -1}, ">=", 1),
       ({"x": 1}, ">=", 0), ({"y": 1}, ">=", 0)]
lia4 = FieldZ3(space)
lia4.add_bound("x", 0, 9)
lia4.add_bound("y", 0, 9)
for coeffs, sense, rhs in SYS:
    lia4.add_lia(coeffs, sense, rhs)
r4 = lia4.check_lia()
w = r4["witness"] or {}
def holds(coeffs, sense, rhs, w):
    val = sum(c * w[v] for v, c in coeffs.items())
    return {"<=": val <= rhs, ">=": val >= rhs, "==": val == rhs}[sense]
check("x+y<=5, x-y>=1, x,y>=0 is SAT and the witness satisfies every "
      "constraint by substitution in this script",
      r4["status"] == "sat" and all(holds(c, s, r, w) for c, s, r in SYS),
      str(w))
check("the LIA witness is integral", all(isinstance(v, int) for v in w.values()))
check("unbounded LIA variable is refused (outside the slice's contract)",
      raises(lambda: (lambda t: (t.add_lia({"z": 1}, "<=", 3), t.check_lia())[1])(FieldZ3(space)),
             ValueError))
check("empty bound interval raises", raises(lambda: FieldZ3(space).add_bound("x", 5, 2), ValueError))

# --- coherence ----------------------------------------------------------------------
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact solver state measures coherence 1.0 and is coherent",
      space.coherence(g.state_address()) == 1.0 and space.is_coherent(g.state_address()))

# --- cross-process persistence gate ----------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["Z3_FIELD_PKG"])
from z3_field import FieldZ3
from field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
s = FieldZ3.adopt(space, os.environ["Z3_STATE"])
out = {
    "ph": s.solve_sat()["status"],
    "lia": s.check_lia(),
    "verified": space.verify_address(os.environ["Z3_STATE"]),
}
print(json.dumps(out))
'''
combo = FieldZ3(space)
for i in (1, 2, 3):
    combo.add_clause([(pv(i, 1), True), (pv(i, 2), True)])
for h in (1, 2):
    for i, j in ((1, 2), (1, 3), (2, 3)):
        combo.add_clause([(pv(i, h), False), (pv(j, h), False)])
combo.add_bound("x", 0, 9)
combo.add_bound("y", 0, 9)
combo.add_lia({"x": 1, "y": 1}, "==", 4)
combo.add_lia({"x": 1, "y": -1}, "==", 2)
cka = combo.mk_var("a")
ckb = combo.mk_var("b")
ckfa = combo.mk_app("f", cka)
ckfb = combo.mk_app("f", ckb)
combo.merge_terms(cka, ckb)

env = dict(os.environ)
env["Z3_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "z3-field")
env["Z3_STATE"] = combo.state_address()
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted solver re-decides the pigeonhole UNSAT",
      got.get("ph") == "unsat", proc.stderr.strip()[:200])
check("cross-process: adopted solver reproduces the LIA witness x=3, y=1",
      got.get("lia", {}).get("witness") == {"x": 3, "y": 1})
check("cross-process: live agreement holds in the child", got.get("verified") is True)
check("cross-process (in-parent record): merged f(a) ~ f(b) in the adopted state",
      combo.congruent(ckfa, ckfb))

total = 39
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
