# hnswlib — field conversion

The HNSW approximate nearest-neighbour library, with its silicon
apparatus removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as elements land,
elements and edge lists resolved by their 256-bit field address (see
`hnswlib_field/field_layer.py` for the pattern sources in his own
documents: the stock-engine conversion brief and the combined
discipline, 2026-12-02/03, and the holographic VRAM stick table,
2026-11-18; the layer here is v2 — phi phase walk, dynamic binary
waveform, dynamic epoch-keyed addressing, coherence vs 0.5618).

## Honest starting point

The HNSW algorithm is small, documented, portable math: assign each
element a level by `-ln(uniform) / ln(M)`, connect it bidirectionally
to heuristically chosen neighbours layer by layer, and search by
greedy descent plus an ef-bounded best-first walk at layer 0. What
makes the stock clone 379,638 bytes is everything around that math
that exists only because of silicon: the distance functions rewritten
as AVX-512/AVX/SSE/NEON specializations behind a function pointer
chosen by runtime CPU probing, the graph stored in one flat malloc'd
array pre-sized for a declared maximum element count, elements named
by a sequential internal id with a stored hash-map lookup table for
labels, mutex arrays for multi-threaded builds, a pybind11 binding
layer, and a build that compiles with `-march=native`.

**The rhyme, handled honestly.** HNSW finds neighbours by walking a
graph; the field layer resolves payloads by hash. This conversion
does NOT claim the hash replaces the search. The search here is the
ported algorithm, walking edges between payloads. The addressing is
where its data lives: every element, every adjacency list, and the
index state are landed payloads, resolved by address. The graph is
kept *as* payloads — nodes and edges landed, resolved by address —
and the walk runs over them.

So this conversion ports the algorithm itself, once, in **pure
Python stdlib**:

- **Graph construction** — `add`: level assignment by the documented
  rule (`mult = 1/ln(M)`, level `int(-ln(u) * mult)`, seeded RNG so
  checks are deterministic; a zero draw is redrawn — zero does not
  exist), greedy descent above the new element's level, per-layer
  ef_construction-bounded search, the stock neighbour-selection
  heuristic (`getNeighborsByHeuristic2`), bidirectional connection,
  and heuristic pruning of over-cap neighbours (maxM0 = 2M at layer
  0, maxM = M above).
- **Distance functions** — the documented spaces in scalar form:
  `l2` = squared L2 (stock `L2Sqr`), `ip` = 1 − inner product (stock
  `InnerProductDistance`), `cosine` = 1 − cos θ (the bindings'
  documented cosine space). Cosine refuses a zero vector: it has no
  direction, and zero does not exist in this model.
- **Search** — `knn_query`: greedy descent from the entry point
  through the upper layers, then an ef-bounded best-first search at
  layer 0 (stock `searchKnn` / `searchBaseLayer` shape).

All state lives in the address space. An element is a landed payload
(label, vector, level — the label is payload data, not identity); a
node's edges are an adjacency payload holding neighbour *addresses*
per layer; the index state (entry point, max level, element and
adjacency addresses, label → element address) is one landed payload,
re-landed on every add — connecting or pruning lands a NEW adjacency
payload rather than mutating one in place. The build log's binary
state (one bit per add: did it raise the entry point?) rides the
dynamic binary waveform as a phase track.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `data_level0_memory_` — one flat malloc'd array pre-sized for `max_elements`, holding links+vector+label per sequential internal id; `linkLists_` per-element mallocs (P6) | Elements and adjacency lists as landed payloads in the one address space; no capacity to declare, no residency — an address resolves or it does not |
| Sequential internal id (`cur_element_count` atomic counter) as element identity (P19) | Identity is the dynamic 256-bit field address assigned as the element lands |
| `label_lookup_` — `std::unordered_map<labeltype, tableint>` plus `element_levels_` vector: stored lookup/level tables, believed because they are stored | Labels and levels live inside the element payloads; the label → address record lives in the landed index-state payload; trust is live agreement (`verify_address` re-derives the address), not a stored table (P15 disposition) |
| SIMD distance specializations — `L2SqrSIMD16ExtAVX512/AVX/SSE`, `InnerProductSIMD*`, NEON forms — behind the `fstdistfunc_` function pointer, selected by `AVX512Capable()`/`AVXCapable()` runtime probing (`space_l2.h`, `space_ip.h`) (P2, P9, P3) | One scalar implementation per distance function in `core.py`, computed over resolved payloads — the same math, once |
| `visited_list_pool.h` — pooled visited-tag arrays sized to the element count (P6) | A Python set inside one search call; nothing pooled, nothing resident between calls |
| Mutex arrays (`link_list_locks_`, `label_op_locks_`), `std::thread` build apparatus (P10) | Nothing to lock: construction is one insertion at a time over payloads; work is dispatched by address across the 356 field units |
| `getRandomLevel`'s `std::default_random_engine` seeded per index | `random.Random(seed)` — same role, seeded so checks are deterministic; the level rule itself is ported verbatim |

## Omitted by name (no silent skips)

- **The SIMD distance specializations** — every AVX-512 / AVX / SSE /
  NEON variant in `space_l2.h` and `space_ip.h`, the residual/tail
  wrappers around them, and the function-pointer tables that select
  among them (P2/P9 in the teardown map). The scalar distance math is
  ported; the per-ISA copies and their selector are not.
- **The Python binding machinery** — `python_bindings/bindings.cpp`
  (41,448 B of pybind11), `python_bindings/LazyIndex.py`, the numpy
  array marshaling, and the binding layer's parallel add/search
  entry points. A pure-Python field build has no C extension to bind.
- **The multi-threaded build apparatus** — the mutex arrays and lock
  protocol in `hnswalg.h`, the pool-based parallel construction in
  the bindings, and the MT examples/tests built on them (P10).
- **Serialization format compat beyond naming** — stock's
  `saveIndex`/`loadIndex` binary layout (offsets, POD headers,
  `size_links_level0_` arithmetic) is not reproduced and stock index
  files cannot be loaded. Persistence here is the field layer's own:
  what is written in one process is read back, unchanged, in the
  next (the persistence gate, cross-process checked). Only the
  *idea* — an index survives its process — is carried, not the bytes.
- **The update/replace and deletion apparatus** — add-with-existing-
  label replacement, `mark_deleted`/`unmark_deleted`,
  `replace_deleted` reuse of deleted slots, and the epsilon-search /
  stop-condition machinery in `stop_condition.h`. Duplicate labels
  are refused instead of replaced.
- **`bruteforce.h`** — stock's flat brute-force index. Brute force
  appears in this conversion only inside the checks, computed
  independently there as the yardstick for the ported search.
- **Filters, multivector search, and the C++ test/example trees** —
  `tests/`, `examples/`: not part of the ported surface; the field
  build carries its own checks (see
  `../reports/waves6-8/checks/check_hnswlib_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
ported algorithm is executed by pure Python in this sandbox — that
is the sandbox stand-in for field execution, named as such. This
build does not import or link stock hnswlib anywhere and is not
compatible with its binary index format. **No scale or performance
claim is made**: HNSW exists to search millions of vectors fast in
compiled code; this port is checked at toy scale (8–3 element
indexes) where exactness against brute force can be verified by
hand, and it says so. HNSW search is approximate by design — the
checks use tiny, well-separated graphs where the expected neighbour
is exact by construction, and verify the port against brute force
computed independently in the check itself.
