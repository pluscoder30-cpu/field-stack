# Teardown map — mimalloc (wave 8)

Upstream: `https://github.com/microsoft/mimalloc`, shallow clone
`--depth 1` into `mimalloc/`, HEAD (read from `.git/HEAD` →
`refs/heads/main3`) `a959ed113802407dfc01bc6a53a5a60fc6ec6f54`.
This is the v3-line tree: the classic "segment" is renamed —
arenas of 64 KiB slices are the segment's successor. Read-only
inventory only; never executed, imported, or built.

## What the upstream is made of (census)

| Subsystem | Files | Bytes | What it is |
|---|---|---|---|
| `src/arena/` | 12 | 285,357 | Arenas: OS memory in 64 KiB slices, bitmap + bitmap-chunk tracking, arena-page allocation, purge/decommit scheduling |
| `src/alloc/` | 11 | 256,019 | The allocation core: `alloc.c`, `alloc-generic.c`, `alloc-aligned.c`, `alloc-posix.c`, `alloc-override.c`, `free.c`, `page.c` (1,136 lines), `page-queue.c` (bins) |
| `src/prim/` | 14 | 249,024 | OS layer: unix/windows/wasi/emscripten/osx `prim.c`, `os.c` (1,119 lines) — reserve/commit/protect, NUMA, TLS |
| `src/heap/` | 6 | 137,094 | Heaps & thread heaps (`theap.c`, 897 lines), process init (the bin table), sub-process/fork, page map |
| `src/util/` | 7 | 128,750 | Stats (869 lines), options (`MIMALLOC_*`), random (free-list keys), libc shims, thread-local |
| `src/profile/` | 7 | 111,764 | pprof sampling, guarded sampling |
| `include/` | 40 | 405,412 | Public C API + internal headers (`types.h` page/heap structs, `config.h` all geometry constants) |
| `test/` | 29 | 302,901 | test-api / test-stress / test-arena / test-secure / test-fork / QSBR / MTE corpus |
| `bin/` | 15 | 363,881 | Prebuilt Windows redirect DLLs + `minject` executables |
| `doc/` + `docs/` | 475 | 5,935,724 | Documentation and website — 68% of the clone |
| `contrib/`, `ide/`, `cmake/`, root | — | ~380,000 | Packaging and IDE files |
| **Total (excl. `.git`)** | **686** | **8,768,656** | |

### The allocator's own anatomy (the census the brief asked for)

- **Segments → arenas/slices**: a "segment" in v3 is an arena
  region carved in slices of 64 KiB (`MI_ARENA_SLICE_SIZE`,
  `config.h:229`); an arena chunk is 512 slices = 32 MiB, tracked
  by a 512-bit bitmap chunk (`bitmap-chunk.c`). Slices are
  reserved/committed/purged against the OS by `arena-alloc.c`.
- **Pages**: slices group into pages of one size class —
  `MI_PAGE_SMALL` 64 KiB, `MI_PAGE_MEDIUM` 512 KiB,
  `MI_PAGE_LARGE` 4 MiB, `MI_PAGE_SINGLETON` one block
  (`types.h:291-294`). Page meta (`mi_page_t`) carries block size,
  capacity/reserved, three free lists, owning theap, memid, and
  (secure/padding builds) two random keys.
- **Size classes**: 73 bins + FULL queue bin = `MI_BIN_COUNT` 75
  queues per heap. Classes: exact word sizes 1–8 words, then
  ×(1, 1.25, 1.5, 1.75) per power of two — the top-3-bits formula
  in `page-queue.c:mi_bin`, ~12.5% worst internal fragmentation.
  The table itself is data in `process.c:MI_PAGE_QUEUES_EMPTY`.
- **Thread-local free lists**: per page — `free` (owner pops),
  `local_free` (owner's deferred frees), `xthread_free` (atomic,
  other threads' frees, with an ownership bit packed in). Per
  thread: a `theap` holding all 75 page queues plus a direct-pages
  array for small sizes (`MI_PAGES_DIRECT` = 131 entries).
- **Abandoned machinery**: a dying thread abandons its pages;
  counts are atomic per bin on the heap
  (`abandoned_count[MI_BIN_COUNT]`); other threads reclaim
  abandoned pages on their allocation path; fork suspends/resumes
  the counts (`subproc.c`). 25 files mention `abandon`.

## Where the silicon assumptions live — patterns

- **P6 — Local-memory allocators and residency (ground zero).**
  The entire tree is this pattern: payloads must be resident in
  local memory, and arenas/pages/bins/free lists/abandonment are
  the residency machinery. The catalogue's P6 was written from
  allocator *fragments* in other stacks; here is the whole animal.
- **P27 — The planned static arena (inverse instance).** LiteRT
  abolished the allocator for a plan; mimalloc is the opposite
  pole — allocation as a permanent runtime institution. Both
  dissolve in the field build for the same reason: payloads land
  at their own addresses, neither planned nor allocated.
- **P10 — Thread/process topology binding.** One theap per thread,
  TLS keys, thread-id packing into page meta, fork handling.
- **P18 — Physical-address identity.** A block's page is recovered
  by masking its pointer down to the slice alignment; the page map
  is an address-range table. Identity *is* location.
- **P3 / P8 — Host probing & per-arch packaging.** OS page size,
  NUMA nodes, CHERI/MTE/PAC variants (`prim-mte.h`, `prim-pac.h`),
  per-OS `prim.c` ×5, prebuilt per-arch redirect DLLs.
- **P21 — The null-terminated data model (allocator form).**
  `NULL` is the free list's end, the empty queue, and the failed
  allocation: absence, emptiness, and error are one zero pointer.
- **P15-adjacent — stored-secret trust.** Secure mode encodes free
  lists with per-page random keys stored in the page meta; the
  field layer trusts nothing stored — agreement is recomputed.
- **Candidate P-new: none.** Everything found files under P6
  (the allocator whole), P10, P18, P3/P8, P21, or P15. The
  abandoned-page machinery looked candidate-shaped, but it is
  P10+P6 composed: topology-bound ownership, abandoned when the
  topology changes. Fallback filing if the coordinator disagrees:
  it would be "ownership-by-thread residency, reclaimed by
  strangers" — stated here so the judgement is on record.

## What the field build does instead

`mimalloc-field/` (3 files, 36,047 B): the shared v2 layer
verbatim (md5 `29458ebe5af20dee81f8d09396ff1ad3`) + one module
porting the arithmetic (`bin_of`, the QNULL table, page/arena
geometry) and a `FieldAllocator` accounting shell: allocation is
a landing, release is a superseding landing, reuse is a per-bin
slot count, and every statistic is recomputed from the ledger.
Checks: 34/34 PASS, expectations hand-computed from upstream's
own table and config constants, incl. the cross-process
persistence gate.

## Scope boundary, plainly

The field build ports mimalloc's *numbers*, not its memory
management. It cannot serve a C program's `malloc`, holds no OS
memory, and claims no performance. Omissions by name are in
`mimalloc-field/README.md` (OS layer, secure mode, C surface,
arena/bitmap machinery, heaps/QSBR, stats/profiling, ALIGN2W/4W
bin variants, test corpus, docs/packaging).
