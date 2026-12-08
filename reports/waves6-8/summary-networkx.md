# Summary — NetworkX field teardown (wave 8)

Source: `https://github.com/networkx/networkx` (shallow clone
`--depth 1` into `networkx/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`124a3b54a9ef716d22e9ddc25ea9294d96982b51`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `networkx/` (working tree excl. `.git`) | 10,472,398 | 978 |
| Field build `networkx-field/` | 36,847 | 3 |

Shrink factor: **≈283×** — stated plainly: most of the stock tree is
library breadth (405 algorithm files, generators, drawing, readwrite,
tests), not the graph core. The field build carries the graph model
itself plus its core walks, ported once onto the field layer.

## Replaced

- Dict-of-dict-of-dict adjacency (`_node`/`_adj` in
  `classes/graph.py`), where a node's identity is the Python object
  used as the dict key → node and edge **landed payloads**: a node's
  identity is its 256-bit field address, its label is payload
  content, an edge payload holds endpoint addresses + attrs, and
  adjacency is resolved from landed edge payloads in landing order.
- In-place dict mutation (P23) → every change is a new landing and a
  new graph-state payload; the state address is the graph.
- DiGraph's `_succ`/`_pred` twin dicts kept in sync by hand (P24
  instance) → not carried (undirected port); one space, one surface.
- Stored-table trust (P15 in lookup form) → live agreement:
  `verify_address` re-derives the epoch key from the recorded phase
  and re-resolves; coherence measured vs 0.5618.
- Dijkstra's sequential heap counter (P19 in miniature) → the
  tie-break count starts at 1 and is algorithm-local state only,
  never an identity.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Headline finding

NetworkX's graph has no identity separate from the host process:
the node is the dict key, and the dict is the graph. The field
port's whole move is giving every node an address of its own —
once nodes and edges are landed payloads, the spider-walk
(BFS/DFS/Dijkstra/Brandes) runs unchanged in shape over resolved
adjacency, and the graph survives its process because the
state-payload address, not a memory image, is the graph.

## Omitted by name (headline)

DiGraph/MultiGraph/MultiDiGraph and the views apparatus; all
generators (637,040 B); drawing (624,680 B); readwrite (473,129 B);
linalg (131,225 B); community (339,969 B), flow, isomorphism,
bipartite, approximation, connectivity and every other algorithm
family beyond traversal/Dijkstra/betweenness+degree/components;
A*/Bellman-Ford/Floyd-Warshall; the other 20+ centrality modules;
any-hashable node objects (labels are strings, attrs JSON). Full
list in `networkx-field/README.md`.

## Checks — 32/32 PASS

`reports/waves6-8/checks/check_networkx_field.py` — pure stdlib +
`networkx_field` only (never the pristine clone). All expectations
hand-derived in the docstring: BFS/DFS orders walked by hand on a
7-node tree (both directions), Dijkstra distances summed by hand
({A:0, C:1, B:3, D:4, E:7}, path A-C-B-D-E), Brandes betweenness
from the pair-fraction definition on a path (raw 3/4/3, normalized
0.5 / 2/3 / 0.5) and a square (0.5 raw, 1/6 normalized — split
shortest paths), components {7,2,1}, degree centrality by hand,
plus the field-layer gates: 256-bit addressing, live agreement,
coherence 1.0 vs the 0.5618 threshold, dispatch inside the 356,
waveform round-trip with no zero phase, dynamic re-landing, and the
**cross-process persistence gate** (a child process adopts the
weighted graph from its state address and reproduces the hand
Dijkstra result, BFS order, and betweenness).

Correction on the record: the first run was 31/32 — the failing
check was the check's own hand derivation, not the field code. The
draft hand count for C's unweighted betweenness on the weighted
fixture's topology said 1.0; re-deriving by hand found two missed
shortest paths (the unique 2-hop A-C-E, and B-C-E splitting {B,E}),
giving 2.0 — exactly what the field code returned. The expectation
was corrected to the re-derived hand value and the correction is
recorded in the check docstring; no field-code change was made.

## Candidate pattern

**Candidate P-new — Object-identity-as-identity (the dict IS the
graph):** node identity is the host-language object itself as a
hash-table key; identity, addressing, and storage collapse into one
in-process structure. Distinct from P16/P19 (both assign an external
locator); **fallback filing: P16** (identity as a host-runtime
locator). Full argument in the teardown map.

## Process notes

- Clone and census were read-only (listings, byte counts, plain
  text reads of `classes/graph.py` and the algorithm module
  headers). The pristine tree was never executed, imported, or
  built; no execution-risk notice fired on this item.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 36,847 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-NetworkX interop (no dict-of-dicts API
or file-format compatibility); no performance claim — checks run
on 4–10 node hand-worked graphs and say so.
