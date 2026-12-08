# sqlite — field conversion

SQLite, with its silicon apparatus removed and replaced by Chris
Ayotte's field layer: one holographic address space, pages assigned a
256-bit dynamic address as they land, page payloads resolved by
address (see `sqlite_field/field_layer.py`, v2 — phi phase walk,
dynamic binary waveform, dynamic epoch-keyed addressing, coherence
vs 0.5618).

## Honest starting point

SQLite's shape is unusually close to the field model already, and
this conversion says so plainly instead of inventing distance:

- A database **is** pages addressed by number. Page 1 is special
  (the 100-byte database header, then its B-tree header at offset
  100). **There is no page 0** — stock page numbers start at 1, and
  0 appears in stock headers only as a null sentinel ("no overflow
  page", "no freeblock"). The field layer's rule is the same shape:
  steps start at 1, zero does not exist. This is the one stock in
  the programme where the no-zero rule is a *match*, not a removal.
- The file format is a documented byte format, separable from the
  engine: varints, records, and page layouts are specified tightly
  enough to work by hand — and the checks do, then verify the
  hand work byte-for-byte against a real database file produced by
  an independent implementation.

What makes the stock clone 114,429,277 bytes is everything else:
the SQL compiler and VDBE engine, the pager with its two journal
machineries, the per-OS VFS layers, the extensions — and, dwarfing
all of it, the test corpus: `test/` alone is 88,561,506 bytes
(77% of the tree, 1,211 `.test` files plus permutation machinery).

## Ported for real (`sqlite_field/core.py`, pure Python stdlib)

- **Varints** — encode/decode per the documented rule (big-endian,
  7 bits/byte, high-bit continuation, a 9th byte carries all 8
  bits; unsigned 64-bit). Checked against hand values and against
  an independent bit-chunking encoder written in the check script.
- **Records / serial types** — encode/decode of rows across every
  storage class (NULL, all six integer widths with the smallest-fit
  rule, the zero-length types 8/9 for the integers 0 and 1, float64,
  BLOB, TEXT), header-length fixpoint included.
- **Table B-tree leaf pages** — build and parse: 8-byte page
  header, cell-pointer array in rowid order, cells laid from the
  page end; leaf cells as payload-length varint + rowid varint +
  record. Page 1 parsing with the offset-100 header, plus the
  100-byte database header parser.
- **A page-addressed store** (`FieldPageStore`) — pages as landed
  payloads; the page-number → address record is itself a landed
  state payload; superseding a page is a new landing, never an
  in-place patch; the write history (first landing vs supersession)
  rides the dynamic binary waveform. Page 0 is refused on put and
  get.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Page number as file offset — page N at `(N-1)*page_size` in one file image (P18) | Page number is content in the landed state record; identity is the dynamic 256-bit address assigned at landing; a page resolves by hash, not by position |
| Rollback journal + in-place page patching (`src/pager.c`, 306,678 B): original page images journaled, then the database file is overwritten in place (P17, P23) | A changed page is a new landing; the superseded payload remains addressed in its own layer; there is nothing to roll back because nothing was overwritten |
| WAL (`src/wal.c`, 185,662 B): replacement frames appended to a side file, checkpointed back into the main file later | The append shape without the checkpoint: new landings *are* the store; no main file exists to be patched back into |
| Page cache (`src/pcache.c`, `src/pcache1.c`) and the B-tree's resident page images (P6) | No residency: a page payload resolves by address or it does not; no cache to keep coherent |
| OS VFS layer — `src/os_unix.c` (296,699 B), `src/os_win.c` (176,147 B), file locks, shared-memory WAL index (P1/P10 in file form) | One address space; dispatch by address across the 356 units; no files, no locks, no shared memory |
| `sqlite3_file` / page-0-as-null sentinels throughout the headers (0 = no overflow page, no freeblock, no child) | Absence is host-language `None` at the API edge, never a landed value; page numbers and steps start at 1 (P21 disposition, with the honest note above: stock's *page numbering* already agreed) |

## Omitted by name (no silent skips)

- **The SQL compiler's full grammar** — `src/parse.y` (76,959 B,
  Lemon grammar), the tokenizer (`src/tokenize.c`), name resolution
  (`src/resolve.c`, 90,472 B), and the code generators
  (`src/build.c`, `src/select.c` 354,393 B, `src/where*.c`,
  `src/expr.c` 288,127 B, insert/update/delete/trigger/alter/vacuum
  and friends). No SQL is parsed here; rows arrive as values.
- **The VDBE bytecode engine** — `src/vdbe*.c` family (828,802 B
  across vdbe.c/vdbeaux.c/vdbeapi.c/vdbemem.c/vdbesort.c and kin):
  203 distinct `OP_` opcodes appear in `src/vdbe.c` (201 `case OP_`
  labels). The opcode census is named, not ported: no bytecode is
  generated or executed in the field build.
- **The B-tree engine beyond the leaf format** — `src/btree.c`
  (409,895 B): interior pages, balancing/splitting, free-list
  management, cursors, incremental blob I/O. The leaf *format* is
  ported; the tree machinery is not. Overflow pages likewise:
  a row too big for one leaf page raises instead of spilling.
- **The pager/journal machinery itself** — `src/pager.c`
  (306,678 B) and `src/wal.c` (185,662 B): transactions, savepoints,
  rollback journal files, WAL frames/checkpointing, page cache,
  locking state machines, crash recovery. Examined in the teardown
  map for its patterns (P17/P23 in-place patching; WAL's append
  shape); not replicated — the field store's new-landing rule
  supersedes both.
- **The test corpus** — `test/`: 88,561,506 bytes / 1,332 files,
  including 1,211 `.test` files, the TH3-style permutation suites
  (`test/permutations.test`), fuzz corpora, and the Tcl test
  harness (`src/test1.c`–`test9.c` and `src/tclsqlite.c` in `src/`
  besides). Named with its size because it *is* most of the clone;
  none of it is carried.
- **Extensions** — `ext/`: 13,614,180 bytes / 665 files: FTS3/FTS5
  full-text (fts5's C sources alone ~859 KB), RTREE/geopoly
  (~517 KB with session), the session/changeset extension, ICU,
  recover, RBU, expert, intck, vec1, the WASM and JNI bindings,
  and the `ext/misc` grab-bag. None ported.
- **The shell and the amalgamation tooling** — `src/shell.c.in`
  (528,293 B), `src/main.c`, `tool/` (1,035,031 B: `mkopcodeh.tcl`,
  the Lemon parser generator inputs, amalgamation builders), and
  the autoconf build (`configure`, `auto.def`, `autoconf/`).
  A pure-Python field build has no shell to embed and nothing to
  amalgamate.
- **The VFS/OS implementations and mutex/thread layers** —
  `src/os_unix.c`, `src/os_win.c`, `src/mutex*.c`, `src/threads.c`,
  memory allocators (`src/malloc.c`, `src/mem0.c`–`mem5.c`),
  and the in-memory/journal VFS variants (`src/memjournal.c`,
  `src/test_*.c` harnesses).
- **Everything else in `src/` not named above** — JSON functions
  (`src/json.c`, 189,125 B), date/window/aggregate function
  libraries (`src/func.c`, `src/window.c`, `src/date.c`), PRAGMA
  handling (`src/pragma.c`), ATTACH/auth/analyzer/backup APIs,
  virtual tables (`src/vtab.c`, `src/dbstat.c`, `src/dbpage.c`).
  The ported surface is the file format, deliberately.

## Checks

36/36 — see `reports/waves6-8/checks/check_sqlite_field.py` and its
recorded output. Headline: the hand-built leaf page is
**byte-identical** to page 2 of a real database produced by an
independent implementation (Python stdlib `sqlite3`), and the field
parser reads that database's page 1 schema row back out.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no stock
SQLite interop beyond the read/write of the documented leaf-page
and record bytes exercised in the checks (no stock engine loads the
field store, and no claim is made that one could); no transactions,
no concurrency, no performance claim.
