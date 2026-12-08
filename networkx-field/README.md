# networkx-field — NetworkX on the field layer v2

Wave 8 field-stack teardown. Source: `https://github.com/networkx/networkx`
(shallow clone `--depth 1` into `../networkx/`, read-only inventory
only — never executed, imported, or built). HEAD:
`124a3b54a9ef716d22e9ddc25ea9294d96982b51` (refs/heads/main).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `networkx/` (working tree excl. `.git`) | 10,472,398 | 978 |
| Field build `networkx-field/` | 36,847 | 3 |

Shrink factor: **≈283×** — stated plainly: most of the stock tree is
the breadth of the library (405 algorithm files, 60 generator files,
drawing, readwrite, the test suites), not the graph core this port
carries. The port is the graph MODEL plus its core walks: nodes and
edges as landed payloads, BFS/DFS, Dijkstra, Brandes betweenness,
degree centrality, and connected components.

## What was ported

- **The graph model, re-expressed.** Stock: adjacency is a
  dict-of-dict-of-dict (`_node`, `_adj` in `classes/graph.py`) where
  a node's identity is the Python object used as the dict key. Field:
  a node's identity is its **256-bit field address**, assigned as its
  payload lands; the label is payload content. An edge is a landed
  payload `{u: address, v: address, attrs}`; adjacency is resolved
  from the landed edge payloads in landing order (the analogue of
  stock's insertion-ordered adjacency). A graph-state payload holds
  the label→address map and the ordered edge-address list; every
  mutation is a **new landing**, never an in-place dict edit.
- **Traversal (the spider-walk):** `bfs_order`, `bfs_edges`,
  `dfs_order` over resolved adjacency, stock visit semantics.
- **Shortest paths:** single-source Dijkstra (heap algorithm, weights
  from edge payload attrs, default 1), returning distances and paths.
- **Centrality:** Brandes betweenness (unweighted, normalized and
  raw) and degree centrality.
- **Components:** connected components / count / is_connected as
  repeated spider-walks over unvisited addresses.
- Field-layer behaviour throughout: dynamic epoch-keyed addressing
  with live-agreement verification (`verify_address`), wave-carrier
  coherence vs the 0.5618 threshold, dispatch across the 356 units,
  and the cross-process persistence gate (a second process adopts a
  graph from its state-payload address alone).

Field layer: v2, byte-identical copy of
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## Omissions BY NAME

Everything in stock NetworkX not listed above, including:

- **Graph classes:** `DiGraph` (the `_succ`/`_pred` twin adjacency),
  `MultiGraph`, `MultiDiGraph`, self-loops, and the whole views
  apparatus (`classes/coreviews.py`, `graphviews.py`, `reportviews.py`,
  `filters.py` — live windows onto the mutable dicts). Node labels are
  strings and attrs JSON values here; stock's any-hashable node
  objects are not carried.
- **Generators (637,040 B, 60 files):** classic, random_graphs,
  lattice, small, social, degree_seq, community generators, atlas,
  trees, triads, and all the rest — no graph generation at all.
- **Drawing (624,680 B):** matplotlib/pylab layouts and drawing.
- **Readwrite (473,129 B):** GML, GraphML, JSON graph formats, edgelists,
  adjacency formats, sparse/dense matrix conversion
  (`convert.py` / `convert_matrix.py` likewise).
- **Linalg (131,225 B):** adjacency/Laplacian spectra, algebraic
  connectivity, modularity matrices.
- **Algorithm families not ported:** approximation (237,184 B),
  assortativity, bipartite (251,706 B), coloring, **community
  (339,969 B — full census omitted)**, connectivity/flow (267,795 B /
  409,821 B), isomorphism (421,864 B), link_analysis, minors,
  operators, tree algorithms beyond traversal, A* and Bellman-Ford /
  Floyd-Warshall / Johnson shortest paths, all centrality beyond
  betweenness + degree (the other 20+ centrality modules, incl.
  eigenvector/Katz/PageRank-style, current-flow, closeness),
  strongly/weakly/biconnected component variants, cycles, cliques,
  MST, matching, planarity, and the remaining top-level algorithm
  modules (825,048 B of loose modules in `algorithms/`).
- **Utils/backends:** the `_dispatchable` backend-dispatch machinery,
  decorators, RNG state wrappers, and the optional numpy/scipy/
  pandas integration surface.

## Checks

`../reports/waves6-8/checks/check_networkx_field.py` — **32/32 PASS**.
Every expectation is hand-derived in the check docstring from the
fixture graphs (BFS/DFS orders walked by hand, Dijkstra distances
summed by hand, betweenness from the pair-fraction definition on a
path, a square, and the weighted fixture's topology) — never by
running the pristine NetworkX. One correction on the record: the
first run failed the persistence-gate betweenness check because the
check's own first-draft hand count (1.0) missed two shortest paths;
the corrected hand derivation gives 2.0, which the field code had
returned — details in the check docstring and the summary.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no stock
NetworkX interop (no dict-of-dicts API compatibility, no file-format
compatibility); no performance claim — checks run on 4–10 node
hand-worked graphs and say so.
