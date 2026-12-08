# mimalloc — field conversion

Microsoft's allocator, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, dynamic 256-bit hash addressing on a phi phase walk,
wave-carrier payloads, coherence measured against 0.5618 (see
`field_layer.py`, byte-identical to `field-layer-v2/field_layer.py`,
md5 `29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `mimalloc/` (working tree excl. `.git`) | 8,768,656 | 686 |
| Field build `mimalloc-field/` | 36,047 | 3 |

Shrink factor: **243.3×**. Stated plainly: most of the clone is not
allocator arithmetic — it is `doc/` + `docs/` (5,935,724 B of
documentation and site), prebuilt Windows redirect binaries in
`bin/` (363,881 B), the test/bench corpus, and the OS layer. The
field build is the allocator's arithmetic, ported once, plus an
accounting shell over landed payloads.

## Honest starting point — this item is P6's ground zero

The catalogue's P6 (local-memory allocators and residency) names
the habit; mimalloc *is* the habit, engineered to its limit. Its
whole structure exists because a payload must be resident in a
specific local memory before anything can touch it:

- **Segments/arenas**: OS memory is claimed in arenas, managed in
  64 KiB slices tracked by bitmaps (`src/arena/`, 285,357 B).
- **Pages**: each slice group becomes a page (small 64 KiB, medium
  512 KiB, large 4 MiB) holding blocks of exactly one size class.
- **Size classes**: 73 bins, spaced ~12.5% apart, so a request is
  rounded up to a class and the waste is bounded.
- **Thread-local free lists**: every page carries three free lists
  (`free`, `local_free`, `xthread_free` — `include/mimalloc/types.h`)
  so allocation is usually a pop from the owning thread's list.
- **Abandoned segments/pages**: when a thread dies, its pages are
  not freed — they are *abandoned*, atomically counted per bin
  (`heap->abandoned_count[MI_BIN_COUNT]`), and reclaimed by other
  threads later (machinery across 25 files, incl. `src/heap/theap.c`,
  897 lines).

In the field build none of that machinery exists, because there is
no local memory for it to manage: a payload lands once, at its own
256-bit address, and resolution is the read. What survives — and is
ported for real — is the allocator's *arithmetic*, which is
portable math and upstream's own numbers.

## What is ported (pure Python stdlib, `mimalloc_field.py`)

- **`bin_of(size)`** — `mi_bin` from `src/alloc/page-queue.c`,
  line-for-line on the 64-bit plain-alignment branch: word size 8,
  sizes ≤ 8 words exact, above that the top-3-bits formula
  `((b << 2) + ((wsize >> (b-2)) & 3)) - 3` with ~12.5% worst
  internal fragmentation. Default-config threshold
  (`MI_ENABLE_LARGE_PAGES == 0`, `config.h:139`): above 81,920 B
  the bin is `MI_BIN_HUGE` (73).
- **The bin → block-size table** — the `QNULL(...)` word sizes from
  `src/heap/process.c:MI_PAGE_QUEUES_EMPTY`, bins 1..72, verbatim.
  The check suite proves the formula reproduces this table for
  every bin reachable under the default config (1..49).
- **Page geometry** — `page_kind` / `page_size_for` /
  `blocks_per_page` / `page_waste` from `config.h` + `types.h`:
  small page 64 KiB (blocks ≤ 10,240 B), medium 512 KiB (≤ 81,920 B
  — config's own note: the largest bin with 6 blocks per medium
  page, checked), large 4 MiB (≤ 524,288 B = large page / 8,
  checked), singleton beyond. Hand geometry: upstream's runtime
  capacity can be lower by its first-block cache offset and
  page-meta placement, never higher.
- **Arena slice arithmetic** — `slices_of`: 64 KiB slices counted
  up; arena chunk = 512 slices = 32 MiB (`config.h`).
- **`FieldAllocator`** — the field contrast, an allocator-shaped
  API over landed payloads: `alloc` computes the bin/block/page
  numbers by the ported arithmetic and lands header + payload as
  one payload; `free` lands a *release record* (nothing is deleted,
  no pointer is nulled — P20) and raises the bin's released-slot
  count, which the next same-bin `alloc` reuses, mirroring
  free-list reuse in accounting only; `stats()` recomputes live /
  requested / block / internal-waste / pages-implied from the
  ledger. Double free raises; zero-length allocation is refused
  (zero does not exist).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The allocator itself: arenas/slices/pages/free lists managing residency in local memory (P6 — this item is its ground zero; also P27's inverse: mimalloc allocates at runtime, the field build has no arena plan either) | Landing: a payload gets its 256-bit address as it lands; resolution is one hash lookup. The allocator-shaped API is accounting over landings, not memory management |
| Thread-local free lists + thread heaps (`theap`, `src/heap/`, `src/alloc/free.c`) — P10 (topology binding: one heap per thread) | No threads to bind: dispatch is by address across the 356 units; "reuse" is a per-bin slot count in the ledger |
| Abandoned-page machinery (25 files carry `abandon`: theap abandon/reclaim, per-bin atomic `abandoned_count`, fork suspension in `subproc.c`) | Nothing to abandon: a payload is not owned by a thread. Supersession/release is a later landing |
| Encoded free lists & padding canaries (`keys[2]` per page, `MI_ENCODE_FREELIST`, secure-mode MACs) — P15-adjacent stored-secret trust | Trust is live agreement: `verify_address` re-derives the epoch key from the recorded phase and re-resolves; nothing stored is trusted |
| Pointer-as-identity: a block *is* its address in the page; the page is found by masking the pointer (`page-map`, aligned page meta) — P18 (physical-address identity) | Identity is the hash resolution, independent of location; the sandbox store's offsets are the mask's, never the identity |
| OS layer (`src/prim/`, 249,024 B: `mmap`/`VirtualAlloc`, commit/decommit, NUMA, TLS, per-OS `prim.c` for unix/windows/wasi/emscripten/osx) — P3, P6 | Nothing to probe or commit: the 356-unit constitution is declared in the shared layer; the build is source-only pure Python (P8) |

## Omitted by name (no silent skips)

- **The OS / prim layer — all of it.** `src/prim/` (14 files,
  249,024 B) + `src/util/`'s OS-facing parts: virtual-memory
  reserve/commit/decommit, page protection, NUMA affinity, thread
  creation, TLS destructors, the Windows DLL redirect/inject
  binaries in `bin/` (363,881 B). There is no OS memory under a
  field payload.
- **Secure-mode machinery.** `MI_SECURE` levels 1–5 (`config.h`):
  guard slices/pages, separated+encrypted page metadata, free-list
  encoding with random per-page keys and 128-bit MACs, checked
  free lists, randomized arena addresses, delayed reuse. The
  field layer's integrity is the carrier-shape coherence check
  and live address re-derivation, not these.
- **The allocation fast paths and all C surface.** `src/alloc/`
  (256,019 B: `alloc.c`, `alloc-generic.c`, `alloc-aligned.c`,
  `alloc-posix.c`, `alloc-override.c`, `free.c`, `page.c` 1,136
  lines, `page-queue.c`), the public C API in `include/mimalloc.h`
  and the override/new-delete headers: `mi_malloc` and family are
  a C ABI; a Python accounting shell is not one and does not
  pretend to be.
- **Arena/bitmap machinery as code.** `src/arena/` (285,357 B:
  bitmap + bitmap-chunk slice tracking, arena-page allocation,
  purging/decommit scheduling). Its *geometry* is ported above;
  its machinery manages OS slices and has no field equivalent.
- **Heaps, sub-processes, QSBR.** `src/heap/` (137,094 B):
  heap destroy/collect, fork handling (`subproc.c`), QSBR
  quiescent-state reclamation, the page map. No processes or
  threads exist over field payloads.
- **Statistics and profiling.** `src/util/stats.c` (869 lines),
  `src/profile/` (111,764 B: pprof sampling, guarded sampling),
  `include/mimalloc-stats.h`, options parsing
  (`MIMALLOC_*` environment options, `src/util/options.c`).
  `FieldAllocator.stats()` is a ledger recomputation, not a port
  of upstream's stat counters.
- **The `MI_ALIGN2W` / `MI_ALIGN4W` bin variants** of `mi_bin`
  (platforms whose maximum alignment is 2 or 4 words round small
  word sizes to even/quad classes). The ported branch is the
  1-word-alignment branch; the table it is checked against is
  upstream's own.
- **The test/bench corpus.** `test/` (29 files, 302,901 B:
  test-api, test-stress, test-arena, test-secure, test-fork, …)
  and `contrib/` (127,527 B). The field checks are
  `reports/waves6-8/checks/check_mimalloc_field.py`, not a port.
- **Documentation and packaging.** `doc/` + `docs/` (5,935,724 B),
  `ide/` (244,831 B), CMake/`Package.swift` build system: P8 —
  no build step exists here.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no stock
interop; **no drop-in allocator replacement** — nothing here can
serve a C program's `malloc`.
