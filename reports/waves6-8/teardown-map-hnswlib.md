# Teardown map — hnswlib (pristine clone, read-only inventory)

Clone source: `https://github.com/nmslib/hnswlib` (shallow clone, `--depth 1`)
Clone: `hnswlib/` — 379,638 bytes / 67 files (working tree excl. `.git`).
HEAD: `ca426729609b3221563047ceb269cc1213e0d376`. Read-only only —
never executed, imported, or built. (An execution-risk notice fired
on the clone result; work proceeded read-only on Chris's recorded
authorization, as in waves 1–6.)

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `hnswlib/hnswalg.h` — the whole algorithm in one header: flat graph store `data_level0_memory_` malloc'd at `max_elements_ * size_data_per_element_` (lines 126–137), per-element `linkLists_` mallocs (line 145), sequential internal ids from the atomic `cur_element_count` (line 30), `label_lookup_` `std::unordered_map` + `label_lookup_lock` (lines 65–66), `element_levels_` vector (line 58), mutex arrays `link_list_locks_` / `label_op_locks_` (lines 46–49), binary `saveIndex`/`loadIndex` POD serialization (lines ~700–900), level rule `mult_ = 1 / log(1.0 * M_)` (line 152) and `getRandomLevel` `-log(distribution(level_generator_)) * reverse_size` (lines 227–231) | 63,898 B | P6, P10, P15, P19 | The graph exists only as offsets inside preallocated host RAM; identity is a counter; labels resolve only through the stored table; concurrent inserts are a lock protocol over those arrays |
| `hnswlib/space_l2.h` — `L2Sqr` scalar plus `L2SqrSIMD16ExtAVX512` (line 26), `…AVX` (line 61), `…SSE` (line 98), `L2SqrSIMD4Ext*` and residual wrappers; the `fstdistfunc_` pointer is bound at construction by `AVX512Capable()` / `AVXCapable()` probing (lines 209–235) | 8,561 B | P2, P9, P3 | One distance, four-plus compiled copies, chosen by interrogating the host CPU at runtime |
| `hnswlib/space_ip.h` — the same structure for inner product: `InnerProduct` / `InnerProductDistance` (lines 7–18) plus AVX512/AVX/SSE 4- and 16-wide specializations and distance wrappers (lines 25–202+) | 11,336 B | P2, P9, P3 | As above |
| `hnswlib/hnswlib.h` — `SpaceInterface` / `DISTFUNC` function-pointer typedefs (lines 353–360), `labeltype`, the algorithm-interface surface | 12,843 B | P5 | Behaviour is selected through a registered function pointer per space — a one-entry registry whose entries are the SIMD tables above |
| `hnswlib/visited_list_pool.h` — `VisitedListPool`: visited-tag arrays pooled and sized to the element count | (small) | P6 | Search state is a resident host array, recycled between queries |
| `hnswlib/bruteforce.h` — a second, flat-array brute-force index (own malloc'd store, own label map) | 6,587 B | P6, P19 | Same substrate, no graph |
| `hnswlib/stop_condition.h` — epsilon-search stop conditions / search filters machinery | 8,883 B | — | Extra search modes over the same arrays; outside the ported surface |
| `python_bindings/bindings.cpp` — pybind11 binding: numpy array marshaling, GIL/thread handling, parallel add/search entry points | 41,448 B | P10, P8 | The library's only Python face is a compiled extension bound to the host interpreter and its thread model |
| `python_bindings/LazyIndex.py`, `python_bindings/__init__.py`, `python_bindings/tests/` | ~2,000 B | — | Lazy-loading shim over the compiled extension |
| `setup.py` (line 77: `'-march=native'`) + `CMakeLists.txt` (line 177: `add_first_supported_cxx_flag(-march=native -mcpu=apple-m1)`) | 4,798 B + 10,620 B | P8 | The build interrogates/compiles for the exact host silicon it runs on |
| `tests/` (C++ SIFT/recall/update/MT suites + Python binding tests), `examples/`, `README.md`, `ALGO_PARAMS.md`, `TESTING_RECALL.md` | remainder | — | Docs/tests/benchmarks, not part of the runtime surface; `ALGO_PARAMS.md` is the parameter documentation the port follows |

## Patterns carried (catalogue numbers)

- **P2 — the same op compiled once per silicon target.** The
  distance functions are the clearest instance in the whole
  programme: one squared-L2, copied per ISA (AVX-512/AVX/SSE/NEON)
  and per width (4/16) with residual wrappers, in both space headers.
- **P9 — vendor HAL swapping.** The `fstdistfunc_` function pointer
  *is* a HAL seam: the space's core operation is swapped per
  instruction set behind one typedef (`hnswlib.h`'s `DISTFUNC`).
- **P3 — runtime host probing.** `AVX512Capable()` / `AVXCapable()`
  interrogate the CPU at space construction and bind the pointer
  accordingly; `-march=native` (P8) does the same at build time.
- **P6 — local-memory allocators and residency.** The graph is one
  flat malloc'd array plus per-element mallocs, pre-sized to a
  declared `max_elements`; nothing can be touched until it is
  resident at a computed offset in that array. The visited-list pool
  is the same pattern in miniature.
- **P19 — sequential-number identity.** An element *is* its
  internal id: the atomic `cur_element_count` hands out the next
  integer, and that integer is the index into every array (links,
  levels, locks, visited tags). Filed under the coordinator's P19
  (inode numbers) — same pattern, new instance.
- **P15 — stored-static trust tables, in lookup form.** The stock
  form of a record believed because it is stored: `label_lookup_`
  (label → internal id) and `element_levels_` are preallocated
  tables whose contents are the only way names and levels resolve.
  (Noted per the brief: these label/lookup tables are also the stock
  form of the resting-state model the field layer replaces — slots
  pre-exist their contents, an unfilled slot is a null entry, and
  `enterpoint_node_` has no value until the first insert. In the
  field build there is no table and no null slot: before the first
  element lands there is no state payload at all.)
- **P10 — thread/process topology binding.** Mutex arrays sized to
  the element count, per-node locks during insert, and the bindings'
  parallel construction bind execution to the host's thread model.
- **P5 — registries, in one-entry form.** `SpaceInterface` +
  `DISTFUNC` select behaviour through a function-pointer slot per
  space; the registry is small because the spaces are few, but the
  mechanism is the catalogue's.
- **P8 — build-time silicon interrogation.** `-march=native` /
  `-mcpu=apple-m1` first-supported-flag selection in both build
  systems.

P1/P4/P7 do not appear (no device tiers, no transfers, no type
promotion — vectors are float arrays end to end).

## No new pattern

Nothing here needs a candidate P-new: the sequential internal id is
P19's pattern in a second instance, and the label/lookup tables are
P15's stored-table pattern in lookup form. Both are reported as
instances, not inventions, per the catalogue's growth rule.

## Honest thickness note

hnswlib's silicon layer is the inverse of nnn's: the *algorithm* is
genuinely separable from the substrate — it is documented
(ALGO_PARAMS.md, the paper's Algorithm 1–5 shape in the code) and
small — while the substrate (SIMD copies, flat arrays, lock arrays,
native build) is most of the bytes. So this conversion is a real
port, not a model port: construction, the heuristic, and search are
implemented genuinely and checked against independent brute force.
The honest limit is scale: the port is pure Python and is checked at
toy scale, and no performance or recall-at-scale claim is made —
hnswlib's reason to exist is speed at millions of vectors, and that
reason is silicon's, not the algorithm's.

## Disposition

Ported algorithm, replaced pieces, and every omitted piece by name:
the tables in `hnswlib-field/README.md`. The SIMD distance
specializations, the Python binding machinery, the multi-threaded
build apparatus, and serialization format compat are omitted by
name — stated plainly there.
