"""Wave 8 runnable checks — networkx-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + networkx_field only.

ALL expectations below are HAND-DERIVED in this docstring from the
fixture graphs — worked on paper from the definitions (BFS/DFS
adjacency-order walks, Dijkstra by hand, Brandes betweenness by the
pair-fraction definition), NOT produced by running NetworkX (the
pristine tree is never imported) and not by running the field code.

Fixture 1 — tree, edges landed in this order:
  A-B, A-C, B-D, B-E, C-F, E-G
  Adjacency (landing order): A:[B,C] B:[A,D,E] C:[A,F] D:[B]
                             E:[B,G] F:[C] G:[E]
  BFS from A by hand: A, then A's neighbours B,C, then B's new
  neighbours D,E, then C's new neighbour F, then E's new neighbour G
    -> [A, B, C, D, E, F, G]; tree edges in that discovery order:
    (A,B),(A,C),(B,D),(B,E),(C,F),(E,G)
  DFS preorder by hand (neighbours in adjacency order): A->B->D
  (dead end), back to B->E->G (dead end), back to A->C->F
    -> [A, B, D, E, G, C, F]
  Degrees: A2 B3 C2 D1 E2 F1 G1; degree centrality = deg/(7-1):
    B = 3/6 = 0.5, A = 2/6 = 1/3, G = 1/6.

Fixture 2 — weighted, edges: A-B(4), A-C(1), C-B(2), B-D(1),
  C-D(5), D-E(3), C-E(8). Dijkstra from A by hand:
  A=0; C=1 (direct); B = min(4, 1+2) = 3 via C; D = min(3+1, 1+5) = 4
  via B; E = min(4+3, 1+8) = 7 via D.
  dist = {A:0, C:1, B:3, D:4, E:7}; path to E = A-C-B-D-E.

Fixture 3 — path A-B-C-D-E, betweenness by the pair definition
  (fraction of unordered shortest paths through v, v not an end):
  B: pairs {A,C},{A,D},{A,E} -> 3
  C: pairs {A,D},{A,E},{B,D},{B,E} -> 4
  D: pairs {A,E},{B,E},{C,E} -> 3 ; A = E = 0.
  Normalized: divide by (n-1)(n-2)/2 = 6 -> B 0.5, C 2/3, D 0.5.

Fixture 4 — square A-B, A-C, B-D, C-D (two shortest paths across):
  Pair {B,C}: paths B-A-C and B-D-C -> A and D get 1/2 each.
  Pair {A,D}: paths A-B-D and A-C-D -> B and C get 1/2 each.
  Raw betweenness: every node 0.5. Normalized (n=4, pairs=3): 1/6.

  (Persistence-gate reuse of fixture 2's topology, UNWEIGHTED
  betweenness of C by hand: pairs not involving C — {A,D}: two
  2-hop shortest paths (A-B-D, A-C-D), one through C -> 1/2;
  {A,E}: the unique 2-hop shortest path is A-C-E (A-B-D-E is 3
  hops) -> 1; {B,E}: two 2-hop shortest paths (B-D-E, B-C-E),
  one through C -> 1/2; {A,B}, {B,D}, {D,E} are direct edges.
  Total C = 2. CORRECTION ON THE RECORD: the first run failed this
  check with the field code returning 2.0 against a first-draft
  hand value of 1.0 — re-deriving by hand showed the DRAFT was
  wrong (it missed the A-C-E 2-hop path and the B-C-E path); the
  corrected hand value is 2.0 and the code was right. The
  expectation was fixed to the corrected hand derivation, not to
  the code.)

Fixture 5 — fixture 1 plus edge H-I and isolated node J:
  components = [{A..G}, {H,I}, {J}] -> 3 components, not connected;
  fixture 1 alone is connected.

Corrections record: one — the persistence-gate betweenness hand
value, corrected in its derivation above (draft 1.0 -> correct 2.0;
the field code was right, the draft hand count missed two paths).
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="networkx-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "networkx-field"))

from networkx_field import (
    FieldGraph,
    betweenness_centrality,
    bfs_edges,
    bfs_order,
    connected_components,
    degree_centrality,
    dijkstra,
    dfs_order,
    is_connected,
    number_connected_components,
)
from field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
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


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


space = default_space()

# --- Fixture 1: traversal ---------------------------------------------------
g = FieldGraph(space)
g.add_edges_from([("A", "B"), ("A", "C"), ("B", "D"), ("B", "E"),
                  ("C", "F"), ("E", "G")])
check("node address is 256-bit hex", len(g.node_address("A")) == 64
      and all(c in "0123456789abcdef" for c in g.node_address("A")))
check("graph holds 7 nodes / 6 edges", len(g) == 7 and g.number_of_edges() == 6)
check("BFS order from A == hand [A,B,C,D,E,F,G]",
      bfs_order(g, "A") == ["A", "B", "C", "D", "E", "F", "G"])
check("BFS edges == hand discovery order",
      bfs_edges(g, "A") == [("A", "B"), ("A", "C"), ("B", "D"),
                            ("B", "E"), ("C", "F"), ("E", "G")])
check("DFS preorder from A == hand [A,B,D,E,G,C,F]",
      dfs_order(g, "A") == ["A", "B", "D", "E", "G", "C", "F"])
check("DFS from leaf G == hand [G,E,B,A,C,F,D]",
      dfs_order(g, "G") == ["G", "E", "B", "A", "C", "F", "D"])
check("degree centrality: B=0.5, A=1/3, G=1/6 (hand)",
      close(degree_centrality(g)["B"], 0.5)
      and close(degree_centrality(g)["A"], 1.0 / 3.0)
      and close(degree_centrality(g)["G"], 1.0 / 6.0))
check("fixture 1 is connected", is_connected(g) is True)

# --- Fixture 2: Dijkstra ------------------------------------------------------
w = FieldGraph(space)
w.add_edges_from([("A", "B", {"weight": 4}), ("A", "C", {"weight": 1}),
                  ("C", "B", {"weight": 2}), ("B", "D", {"weight": 1}),
                  ("C", "D", {"weight": 5}), ("D", "E", {"weight": 3}),
                  ("C", "E", {"weight": 8})])
dist, paths = dijkstra(w, "A")
check("Dijkstra dist == hand {A:0,C:1,B:3,D:4,E:7}",
      dist == {"A": 0.0, "C": 1.0, "B": 3.0, "D": 4.0, "E": 7.0}, str(dist))
check("Dijkstra path to E == hand A-C-B-D-E",
      paths["E"] == ["A", "C", "B", "D", "E"])
check("Dijkstra path to B == A-C-B", paths["B"] == ["A", "C", "B"])
check("edge attrs resolved from payload: A-B weight 4",
      w.edge_attrs("A", "B") == {"weight": 4})

# --- Fixtures 3+4: betweenness --------------------------------------------------
p = FieldGraph(space)
p.add_edges_from([("A", "B"), ("B", "C"), ("C", "D"), ("D", "E")])
raw = betweenness_centrality(p, normalized=False)
check("path5 betweenness raw == hand {A:0,B:3,C:4,D:3,E:0}",
      all(close(raw[k], v) for k, v in
          {"A": 0, "B": 3, "C": 4, "D": 3, "E": 0}.items()), str(raw))
norm = betweenness_centrality(p, normalized=True)
check("path5 betweenness normalized == hand {B:0.5,C:2/3,D:0.5}",
      close(norm["B"], 0.5) and close(norm["C"], 2.0 / 3.0)
      and close(norm["D"], 0.5) and close(norm["A"], 0.0))

sq = FieldGraph(space)
sq.add_edges_from([("A", "B"), ("A", "C"), ("B", "D"), ("C", "D")])
raw_sq = betweenness_centrality(sq, normalized=False)
check("square betweenness raw == hand 0.5 for every node (split paths)",
      all(close(v, 0.5) for v in raw_sq.values()), str(raw_sq))
norm_sq = betweenness_centrality(sq, normalized=True)
check("square betweenness normalized == hand 1/6 for every node",
      all(close(v, 1.0 / 6.0) for v in norm_sq.values()))

# --- Fixture 5: components --------------------------------------------------------
g.add_edge("H", "I")
g.add_node("J")
comps = connected_components(g)
check("components == hand [{A..G},{H,I},{J}]",
      [sorted(c) for c in comps] == [["A", "B", "C", "D", "E", "F", "G"],
                                     ["H", "I"], ["J"]], str(comps))
check("number_connected_components == 3", number_connected_components(g) == 3)
check("extended graph is not connected", is_connected(g) is False)

# --- Field-layer behaviour ---------------------------------------------------------
addr_a = g.node_address("A")
check("live agreement: verify_address(node A)", space.verify_address(addr_a))
check("coherence of node payload == 1.0 and >= threshold",
      space.coherence(addr_a) == 1.0 and space.is_coherent(addr_a)
      and COHERENCE_THRESHOLD == 0.5618)
d = space.dispatch_unit(addr_a)
check("dispatch inside the 356 units", 0 <= d["unit"] < FIELD_UNITS_TOTAL == 356
      and d["kind"] in ("field_gpu", "field_core", "field_aux"))
bits = [1, 0, 1, 1, 0, 0, 1]
phases = waveform_phases(bits)
check("waveform round-trip on build bits", waveform_bits(phases) == bits)
check("waveform has no zero phase and identical bits still advance",
      all(p != 0.0 for p in phases) and phases[2] != phases[3])
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
new_addr = g.add_node("A", role="hub")
check("re-landing same label lands a NEW address, both resolve (dynamic addressing)",
      new_addr != addr_a and space.verify_address(new_addr)
      and json.loads(space.resolve(addr_a))["label"] == "A")
check("node attrs carried in payload", g.node_attrs("A") == {"role": "hub"})
check("non-string label refused", raises(lambda: g.add_node(7), TypeError))

# --- Cross-process persistence gate --------------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, os.environ["NF_FIELD_DIR"])
from field_layer import FieldAddressSpace
from networkx_field import FieldGraph, bfs_order, dijkstra, betweenness_centrality
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
g = FieldGraph.adopt(space, os.environ["NF_STATE"])
dist, paths = dijkstra(g, "A")
print(json.dumps({"bfs": bfs_order(g, "A"), "dist": dist,
                  "pathE": paths["E"],
                  "betC": betweenness_centrality(g, normalized=False)["C"],
                  "verify": space.verify_address(os.environ["NF_STATE"])}))
"""
env = dict(os.environ)
env["NF_FIELD_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "networkx-field")
env["NF_STATE"] = w.state_address
out = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, env=env)
try:
    got = json.loads(out.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("persistence gate: child process adopts weighted graph from state address",
      out.returncode == 0 and got.get("verify") is True, out.stderr.strip()[-200:])
check("persistence gate: child reproduces hand Dijkstra dist and path",
      got.get("dist") == {"A": 0.0, "C": 1.0, "B": 3.0, "D": 4.0, "E": 7.0}
      and got.get("pathE") == ["A", "C", "B", "D", "E"])
check("persistence gate: child BFS on weighted graph == [A,B,C,D,E] (adjacency order)",
      got.get("bfs") == ["A", "B", "C", "D", "E"])
check("persistence gate: child betweenness C on weighted fixture (unweighted) == 2 by hand",
      close(got.get("betC", -1), 2.0), str(got.get("betC")))

print(f"\nfailures: {failures}")
if failures:
    sys.exit(1)
print("ALL CHECKS PASSED")
