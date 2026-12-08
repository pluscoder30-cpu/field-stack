# Summary — hnswlib field teardown (wave 7)

Source: `https://github.com/nmslib/hnswlib` (shallow clone `--depth 1`
into `hnswlib/`, read-only inventory only — never modified, executed,
imported, or built). HEAD: `ca426729609b3221563047ceb269cc1213e0d376`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `hnswlib/` (working tree excl. `.git`) | 379,638 | 67 |
| Field build `hnswlib-field/` | 47,114 | 4 |

Shrink factor: **8.1×** — stated plainly: hnswlib starts small (the
algorithm is one 63,898 B header), so the factor is modest next to
the library waves. What is not carried is the substrate the
algorithm was fused to: the SIMD distance copies in the two space
headers, the pybind11 binding layer (41,448 B), the flat malloc'd
graph store with its lock arrays, and the `-march=native` build.
The field build is the HNSW algorithm itself — construction, the
documented distance functions, and search — ported once onto the
field layer.

## Replaced

- Flat `data_level0_memory_` graph store + per-element `linkLists_`
  mallocs, pre-sized to `max_elements` (P6) → elements and adjacency
  lists as landed payloads; the graph is payloads (nodes/edges
  landed, resolved by address), changed adjacencies are new
  landings named by the re-landed index-state payload.
- Sequential internal id from the atomic `cur_element_count` (P19)
  → the dynamic 256-bit field address assigned as an element lands;
  labels are payload data inside the element payload.
- `label_lookup_` / `element_levels_` stored tables (P15) → label
  and level live in the element payloads and the landed state
  payload; trust is live agreement (`verify_address`), recomputed.
- SIMD distance specializations behind the probed `fstdistfunc_`
  pointer (P2, P9, P3) → one scalar implementation per documented
  distance (l2 squared, ip = 1 − inner product, cosine = 1 − cos θ).
- Mutex arrays / multi-threaded build apparatus (P10) → nothing to
  lock; dispatch by address across the 356 units.
- **The rhyme, handled honestly:** HNSW finds neighbours by graph
  walk, the field layer resolves by hash — the field build keeps the
  graph as payloads and does NOT claim the hash replaces the search.
  The search is the ported algorithm (greedy descent, ef-bounded
  layer search, stock heuristic); the addressing is where its data
  lives.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The SIMD distance specializations (AVX-512/AVX/SSE/NEON
function-pointer tables, P2/P9); the Python binding machinery
(pybind11 `bindings.cpp`, numpy marshaling, LazyIndex); the
multi-threaded build apparatus (mutex arrays, parallel
construction); serialization format compat beyond naming (stock
binary index files cannot be loaded — persistence is the field
layer's gate, not stock's bytes); the update/replace and deletion
apparatus (duplicate labels refused instead); `bruteforce.h`;
filters/multivector/epsilon-search machinery. Full list with
reasons in `hnswlib-field/README.md`.

## Checks — 40/40 PASS

`reports/waves6-8/checks/check_hnswlib_field.py` — pure stdlib +
`hnswlib_field` only (never the pristine clone). Covers the distance
functions against hand-computed values (l2_sqr = 25, ip = −10,
cosine = 0.04 and 1−1/√2, zero-vector refusal), the documented level
rule against hand values and against an independent in-check
replication of `-ln(u)/ln(M)` over the seeded RNG (all 8 levels
match; entry point and max level follow), the build-log **waveform
round-trip** (bits match the replicated level history; no zero
phase; identical bits advance; `phase_at(0)` raises), **dynamic
addressing** (identical vector lands at a new address, both
resolve), live agreement, dispatch inside the 356, layer-0 degree
bounds [1, maxM0=8] and full layer-0 connectivity, **search verified
against brute force computed independently in the check** over the
same points (two well-separated clusters; knn labels and distances
equal brute force and the hand values 0.05/0.65/0.85; k=8 returns
the full brute-force order), the ip and cosine spaces against hand
values, single-element search, error paths, **coherence** (intact
state = 1.0, `is_coherent` vs the 0.5618 threshold), and the
**cross-process persistence gate** (a child process adopts the index
from its state-payload address and reproduces the knn result, build
bits, levels, and live agreement).

Correction on the record: none needed — the first full run passed
40/40 (a draft total of 36 in the script's summary line was corrected
to the true count of 40 before the recorded run; no expectation was
changed).

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–6.
- No new pattern: the sequential internal id is filed as a second
  instance of **P19** and the label/lookup tables as **P15** in
  lookup form (see teardown map) — reported as instances, not
  inventions.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 47,114 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-hnswlib interop (no C extension, no
binary index-format compatibility); **no scale or performance
claim** — checks run at toy scale (8-element and 3-element indexes)
and say so; HNSW search is approximate by design and is verified
exact only on the tiny, well-separated fixture where the expected
neighbour is exact by construction.
