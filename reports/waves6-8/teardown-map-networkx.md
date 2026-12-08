# Teardown map — NetworkX (wave 8)

Source: `https://github.com/networkx/networkx`, shallow clone, HEAD
`124a3b54a9ef716d22e9ddc25ea9294d96982b51`. Read-only census only;
the pristine tree was never executed, imported, or built.
Before: **10,472,398 B / 978 files** (excl. `.git`).

## What the upstream is made of

| Tree | Files | Bytes | Contents |
|---|---|---|---|
| `networkx/algorithms/` | 405 | 4,467,192 | 17 subpackages + loose modules (825,048 B) + tests (514,194 B) |
| `networkx/classes/` | 26 | 563,333 | Graph/DiGraph/MultiGraph/MultiDiGraph, views, filters |
| `networkx/generators/` | 60 | 637,040 | graph generators + atlas data |
| `networkx/drawing/` | 19 | 624,680 | matplotlib drawing/layouts |
| `networkx/readwrite/` | 35 | 473,129 | GML/GraphML/JSON/edgelist formats |
| `networkx/utils/` | 21 | 277,434 | dispatch machinery, decorators, RNG wrappers |
| `networkx/linalg/` | 16 | 131,225 | spectral / matrix forms |
| `networkx/tests/` | 11 | 83,913 | core tests |
| doc/examples/benchmarks/etc. | — | rest | docs, examples, benchmarks |

Algorithms census (bytes): approximation 237,184 · assortativity
57,126 · bipartite 251,706 · centrality 349,368 (43 files) ·
coloring 60,218 · community 339,969 · components 66,173 ·
connectivity 267,795 · flow 409,821 · isomorphism 421,864 ·
link_analysis 37,691 · minors 45,873 · operators 81,984 ·
shortest_paths 238,593 · traversal 79,520 · tree 183,065.

## Where the silicon assumptions live

- **Identity is the host object.** `classes/graph.py` (line 232):
  "The Graph class uses a dict-of-dict-of-dict data structure" —
  `self._node` (node object → attr dict), `self._adj` (node object →
  neighbour object → edge attr dict). A node IS its Python object
  used as a hash-table key: identity, structure, and storage are the
  same in-process dict. Nothing survives the process except through
  readwrite serializers. → **candidate P-new** (below), fallback P16.
- **In-place mutation everywhere (P23).** `add_edge` writes
  `self._adj[u][v]` in place; removals `del` keys; the views
  (`coreviews.py`, `reportviews.py`, `graphviews.py` — the bulk of
  the classes tree) exist precisely to be live windows onto dicts
  that change under them.
- **Twin kept-in-sync surfaces (P24 instance).** DiGraph maintains
  `_succ` and `_pred` as two adjacency dicts that every mutator must
  update in lockstep — the same graph maintained twice.
- **Stored-adjacency as the only trust (P15 in lookup form).**
  Membership, neighbours, and degrees are all answered by consulting
  the stored dicts; there is no recomputation or agreement check —
  the table is believed because it is there.
- **Zero as a working value (P21 in miniature).** Absent edges are
  the empty dict default (`edge_attr_dict_factory()`), degrees and
  counts are plain ints starting at 0, and Dijkstra's fringe is a
  `heapq` of `(distance, counter, node)` tuples
  (`shortest_paths/weighted.py`) — the counter is a sequential
  tie-breaker (P19 in miniature).
- The pure-Python core has no device dispatch (no P1–P10 silicon
  substrate of its own); its optional numpy/scipy surface inherits
  those stacks' patterns, which waves 1–5 already mapped.

## What the field build does instead (`networkx-field/`)

- A node's identity is its **256-bit dynamic address** assigned at
  landing; the label is payload content inside the node payload.
  An edge is a landed payload holding the two endpoint **addresses**
  plus its attribute dict — adjacency-as-dict-of-dicts becomes
  adjacency-as-landed-payloads, resolved by address in landing
  order. The graph-state payload (label→address map + ordered
  edge-address list) is the only graph record; another process
  adopts the graph from that address alone (persistence gate).
- Mutation is a new landing (P23 disposition): re-adding a node or
  edge lands a fresh payload and a fresh state; nothing is patched,
  nothing is deleted — supersession by phase.
- The spider-walk is graph traversal over resolved payloads:
  BFS/DFS (stock visit semantics), Dijkstra (stock heap algorithm),
  Brandes betweenness (stock accumulation from
  `centrality/betweenness.py`), degree centrality, and connected
  components. Trust is live agreement (`verify_address` re-derives
  the epoch key from the recorded phase); coherence is measured
  against the 0.5618 threshold; dispatch is by address across the
  356 units.

## Scope boundary (plainly)

Ported: the undirected simple `Graph` model, BFS/DFS, Dijkstra,
betweenness + degree centrality, connected components. Omitted by
name: DiGraph/MultiGraph and the views apparatus, all generators,
drawing, readwrite, linalg, and every other algorithm family —
full named list in `networkx-field/README.md`. Labels are strings,
attrs are JSON values; stock's any-hashable nodes are not carried.

## Candidate pattern

**Candidate P-new — Object-identity-as-identity (the dict IS the
graph).** In NetworkX a node's identity is the host-language object
itself, used as a hash-table key, and the graph's structure is the
same nested dict that stores it: identity, addressing, and storage
collapse into one in-process data structure that cannot outlive or
leave the process except by serialization. Argument for distinctness:
P16 (path-as-identity) and P19 (sequential-number identity) both
assign an external locator as identity; here there is no locator at
all — the object is the identity. **Fallback filing:** P16, with
identity read broadly as "a host-runtime locator" (the object's
place in the process's hash table). Field disposition either way:
identity is the 256-bit address assigned at landing; labels are
payload content.
