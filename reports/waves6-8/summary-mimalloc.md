# Summary — mimalloc field teardown (wave 8)

Source: `https://github.com/microsoft/mimalloc`, shallow clone
`--depth 1` into `mimalloc/`, HEAD (read from `.git/HEAD` →
`refs/heads/main3`) `a959ed113802407dfc01bc6a53a5a60fc6ec6f54`.
Read-only inventory only — never executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `mimalloc/` (working tree excl. `.git`) | 8,768,656 | 686 |
| Field build `mimalloc-field/` | 36,047 | 3 |

Shrink factor: **243.3×** — stated plainly: 68% of the clone is
documentation/site (`doc/` + `docs/`, 5,935,724 B); of the code,
what is not carried is the residency machinery itself (OS layer,
arenas/bitmaps, heaps, secure mode) — the field build is the
allocator's arithmetic plus an accounting shell over landings.

## Headline finding — the catalogue's ground zero

P6 (local-memory allocators and residency) was catalogued from
allocator fragments inside other stacks. mimalloc is the pattern
whole: segments (v3: arenas of 64 KiB slices, 512-slice chunks),
pages (64 KiB / 512 KiB / 4 MiB / singleton), 73 size classes,
three free lists per page, one heap of 75 page queues per thread,
and the abandoned-page machinery (25 files) for when a thread
dies holding pages. Every part exists for one reason: a payload
must be resident in a specific local memory before anything can
touch it. The field build removes the reason, not the numbers:
allocation is a landing at a 256-bit dynamic address, and the
allocator's arithmetic — which class, which page kind, how many
blocks per page, how much internal waste — is ported for real and
checked against upstream's own table and config constants.

## Ported surface

- `bin_of(size)` — `mi_bin` from `src/alloc/page-queue.c`
  (64-bit, plain-alignment branch, default config: HUGE above
  81,920 B), proven against the verbatim QNULL bin table from
  `src/heap/process.c` for all default-reachable bins 1..49.
- Page geometry: kinds/sizes, `blocks_per_page`, `page_waste`
  (incl. config's own cross-checks: 81,920 B is the largest bin
  with 6 blocks/medium page; 524,288 B = large page / 8 → 8
  blocks/large page).
- Arena slice arithmetic: 64 KiB slices, 512-slice / 32 MiB chunk.
- `FieldAllocator`: allocator-shaped accounting over landed
  payloads — alloc lands header+payload with the ported numbers;
  free lands a release record and raises a per-bin slot count the
  next same-bin alloc reuses; `stats()` recomputed from the
  ledger (hand-checked scenario: 3 live, 1,200 requested,
  1,248 block bytes, 48 waste, 2 pages implied).

## Omitted by name (headline)

The OS/prim layer (all of it); secure-mode machinery (guard
slices, encoded free lists, separated meta); the C allocation
surface and fast paths; arena/bitmap machinery as code (geometry
ported); heaps/sub-process/QSBR; statistics and profiling; the
MI_ALIGN2W/MI_ALIGN4W bin variants; the test/bench corpus;
documentation and packaging. Full list in `mimalloc-field/README.md`.

## Checks — 34/34 PASS

`reports/waves6-8/checks/check_mimalloc_field.py`
(+ `.output.txt`) — pure stdlib + the field build only.
Expectations hand-computed from upstream's QNULL table,
`mi_bin` formula worked by hand, and `config.h` constants;
includes the formula-vs-table cross-check over bins 1..49, the
allocator accounting scenario, dynamic addressing, dispatch in
the 356, waveform round-trip, coherence 1.0 ≥ 0.5618, and the
cross-process persistence gate. No corrections: 34/34 on the
first run.

## Candidate patterns

None proposed. The abandoned-page machinery was considered and
filed under P6+P10 composed (topology-bound residency), with the
alternative filing argued in the teardown map for the
coordinator's judgement.

## Process notes

- An execution-risk notice fired on the clone's exec result in
  this session. Per the brief's standing method (waves 1–7), work
  proceeded read-only regardless: text reads, listings, counts
  only — no git commands inside the tree (HEAD read from
  `.git/HEAD` and its ref file), no build, no execution, no
  import of pristine code.
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and `mimalloc-field/field_layer.py`.
- `__pycache__` from the check runs was removed; the field build
  as measured is the 3 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock interop; no drop-in `malloc`
replacement — the field build ports the allocator's arithmetic,
not its memory management.
