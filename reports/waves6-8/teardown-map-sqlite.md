# Teardown map — SQLite (pristine clone, read-only inventory)

Clone source: `https://github.com/sqlite/sqlite` (the official git
mirror of the Fossil canonical; shallow clone `--depth 1`).
Clone: `sqlite/` — 114,429,277 bytes / 2,332 files (working tree
excl. `.git`). HEAD: `2da5f5152a4d240a201b411aec63fa33d56f8ce1`
(`.git/HEAD` → `refs/heads/master`, read from the ref files).
VERSION: 3.56.0 (pre-release trunk mirror). Read-only only — never
executed, imported, or built.

## What the upstream is made of (census)

| Part | Bytes | Files | Notes |
|---|---|---|---|
| `test/` | 88,561,506 | 1,332 | **77% of the tree.** 1,211 `.test` files, `permutations.test`, fuzz/harness material, Tcl test infrastructure |
| `src/` | 8,850,376 | 154 | The engine proper (below) |
| `ext/` | 13,614,180 | 665 | FTS3/5, RTREE, session, ICU, recover, RBU, expert, intck, vec1, wasm, jni, misc |
| `tool/` | 1,035,031 | 96 | Lemon inputs, `mkopcodeh.tcl`/`mkopcodec.tcl` (opcode tables are *generated*), amalgamation builders |
| `art/`, `doc/`, `contrib/`, `mptest/`, `autoconf/`, top level | ~800,000 | ~85 | Icons, docs, the Fossil manifest files |

Inside `src/` (the engine): `btree.c` 409,895 · `select.c` 354,393 ·
`vdbe.c` 332,424 · `where.c` 309,393 · `pager.c` 306,678 ·
`os_unix.c` 296,699 · `test1.c` 290,290 (test harness, in src/) ·
`expr.c` 288,127 · `build.c` 201,302 · `vdbeaux.c` 190,095 ·
`json.c` 189,125 · `wal.c` 185,662 · `os_win.c` 176,147 ·
`main.c` 175,064 · `tclsqlite.c` 150,364 · `shell.c.in` 528,293
(the shell is generated from this). The `vdbe*.c` family totals
828,802 B; 203 distinct `OP_` names appear in `vdbe.c` with
201 `case OP_` dispatch labels.

## The file-format core (what was ported)

SQLite's documented format is specified independently of the engine,
and the pristine tree carries the spec in its own comments:

- **Varint** — the comment over `sqlite3PutVarint` (`src/util.c`,
  ~line 1590): "the lower 7 bits of each byte for all bytes that
  have the 8th bit set … if we get to the 9th byte, it stores the
  full 8 bits and is the last byte."
- **Serial types** — the table in `src/vdbeaux.c` (~line 3950):
  types 0–9, reserved 10/11, N≥12 even BLOB, N≥13 odd TEXT, with
  byte counts. The field port follows this table exactly, including
  the smallest-fit integer rule and types 8/9 for the values 0/1.
- **B-tree pages** — `src/btreeInt.h` documents the page header
  fields and fractions; the leaf-page layout (header, pointer
  array, cells from the page end) is the documented format the
  port builds and parses.

## Where the silicon assumptions live

- **P18 — physical-address identity, in file form.** A page number
  *is* a location: page N sits at byte offset `(N-1)*page_size` in
  the single database file, the freelist is a chain of page
  numbers, overflow is a page number, the schema root is a page
  number. Identity and position are the same number. Field
  disposition: the page number becomes content in a landed state
  record; identity is the 256-bit address from landing.
- **P17 + P23 — the rollback journal and in-place patching.**
  `src/pager.c`'s own invariants (its header comment): original
  page images are copied to the rollback journal, then the database
  file is *overwritten in place* and synced; rollback is replaying
  the journal back over the file. Long-lived records (pages) are
  mutated in place and their history exists only in the side
  journal. Field disposition: a changed page is a new landing; the
  history is the address chain; no journal is needed because
  nothing is overwritten.
- **WAL — the near miss, examined.** `src/wal.c` (185,662 B) plus
  the WAL-mode pager paths and the shared-memory WAL index
  (`src/wal.h`, `doc/vfs-shm.txt`, `doc/wal-lock.md`): writes append
  replacement page *frames* to a `-wal` file instead of patching —
  the closest stock shape to the field model — but a checkpoint
  eventually copies frames back into the main file, restoring the
  in-place model, and the frame index lives in shared memory keyed
  by host processes. The field build keeps the append shape and
  drops the checkpoint and the shm index: new landings are the
  store, resolved by address.
- **P6 — residency.** `src/pcache.c`/`pcache1.c` page cache and the
  B-tree's pinned page images: nothing can be read until its page
  is resident in the cache. Field: an address resolves or it does
  not; no cache coherence problem exists to solve.
- **P1/P10 in file form — the VFS.** `src/os_unix.c` (296,699 B)
  and `src/os_win.c` (176,147 B) implement one VFS interface per
  host OS: file locks (POSIX/OFD/fcntl, byte-range on Windows),
  shared-memory barriers, device characteristics probing
  (`SQLITE_IOCAP_*`). Execution is bound to the host's file-locking
  semantics. Field: one space, dispatch by address across 356
  units, nothing probed.
- **P5 — generated registries.** The VDBE opcode table is generated
  at build time by `tool/mkopcodeh.tcl`/`mkopcodec.tcl` into
  `opcodes.h`; pragma, function, and collation tables are static
  registries in `src/pragma.c`/`func.c`. Omitted with the engine.
- **P21 — the null sentinel, with an honest exception.** Stock
  headers use 0 as a working sentinel pervasively (0 = no overflow
  page, no freeblock, no child pointer, cell-count edge cases).
  *But* the page-number space itself is the exception: there is no
  page 0 in stock SQLite — numbering starts at 1, page 1 is the
  special first page. The field model's "zero does not exist" is,
  for this one surface, a property the stock format already had.
  The port keeps the refusal (page 0 raises on put/get) and says
  where the agreement came from rather than claiming a removal.

## Patterns carried (catalogue numbers)

P18 (page-number-as-offset), P17/P23 (rollback journal + in-place
patching; WAL as the examined near-relative), P6 (page cache
residency), P1/P10 (per-OS VFS, lock topology), P5 (generated
opcode/registry tables), P21 (zero sentinels in headers — with the
page-numbering exception noted). P2/P3/P8 appear only in the build
system (autoconf host probing, per-platform makefiles) and are
omitted with it.

## Candidate pattern

**Candidate P-new — Append-log-with-rollback-home (the WAL shape):**
a store that writes by appending replacement frames to a log, yet
defines the log as temporary — truth is declared to live in the
main file, and a checkpoint copies the frames back home and
discards the log. Distinct from P23 (in-place mutation): WAL's
*writes* never mutate in place; the mutation is deferred and
collective, at checkpoint. Distinct from P12 (triple-buffered
commit state): there is no fixed triple, there is an unbounded
frame sequence plus a home it must return to. Argument: the
pattern is "history is written, then erased on principle" — the
system keeps the append shape for safety but refuses it as the
record. Fallback filing: P23 with a note (the checkpoint is
in-place mutation at one remove), if the coordinator judges the
deferral not distinct enough.

## Scope boundary, stated plainly

Ported: the documented file format (varints, records/serial types,
table leaf pages, the 100-byte header) and a page-addressed store
on landed payloads. Not ported: the engine — no SQL, no VDBE, no
transactions, no interior B-tree, no overflow, no journal/WAL
machinery, no extensions, and none of the 88.6 MB test corpus.
The checks verify the format against hand-computed bytes and
against a real database from an independent implementation
(stdlib `sqlite3`); they do not claim the stock engine can open
the field store.
