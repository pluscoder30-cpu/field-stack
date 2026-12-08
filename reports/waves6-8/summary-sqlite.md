# Summary — SQLite field teardown (wave 8)

Source: `https://github.com/sqlite/sqlite` (official git mirror of
the Fossil canonical; shallow clone `--depth 1` into `sqlite/`,
read-only inventory only — never modified, executed, imported, or
built). HEAD: `2da5f5152a4d240a201b411aec63fa33d56f8ce1`
(read from `.git/HEAD` and its ref file). VERSION file: 3.56.0.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `sqlite/` (working tree excl. `.git`) | 114,429,277 | 2,332 |
| Field build `sqlite-field/` | 43,369 | 4 |

Shrink factor: **2,638.5×** — stated plainly: most of that factor
is the test corpus. `test/` alone is 88,561,506 B (77% of the
clone); the engine in `src/` is 8,850,376 B and `ext/` is
13,614,180 B. What was ported is the documented file format, which
is genuinely small; what was not carried is the engine, the
extensions, and the corpus, each named in the README.

## Headline finding

SQLite's shape is unusually close to the field model: a database is
pages addressed by number, **page 1 is special, and there is no
page 0** — stock page numbering already starts at 1, with 0 used
only as a null sentinel inside headers. And the format is
documented tightly enough to work entirely by hand: the field
build's hand-built table leaf page came out **byte-identical to
page 2 of a real database produced by an independent
implementation** (Python stdlib `sqlite3`, page_size 512, same
table and rows), and the field parser read the oracle's page 1
schema row (`table t`, rootpage 2) back out through the offset-100
B-tree header. The distance from stock is not the addressing
shape — it is what stock does to pages after addressing them:
patch them in place under a rollback journal, or append WAL frames
that a checkpoint copies back home.

## Replaced

- Page-number-as-file-offset identity (P18) → page number is
  content in a landed state record; identity is the dynamic
  256-bit address assigned at landing.
- Rollback journal + in-place page patching (P17/P23, `pager.c`
  306,678 B) → a changed page is a new landing; the superseded
  payload remains addressed; nothing is overwritten, so nothing
  needs rolling back.
- WAL append-then-checkpoint (185,662 B) → the append shape kept,
  the checkpoint dropped: new landings are the store.
- Page cache residency (P6) → resolution by address; no cache.
- Per-OS VFS and file-lock topology (`os_unix.c`/`os_win.c`,
  P1/P10) → one address space, dispatch across the 356 units.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The SQL compiler's full grammar (`parse.y` 76,959 B plus tokenizer,
resolver, and code generators — `select.c`/`where.c`/`expr.c`/
`build.c`); the VDBE engine (`vdbe*.c`, 828,802 B; census: 203
distinct `OP_` names in `vdbe.c`, 201 `case OP_` labels — named,
not ported); the B-tree engine beyond the leaf format (`btree.c`
409,895 B; interior pages, balancing, freelist, overflow pages);
the pager/journal machinery itself (`pager.c` + `wal.c`,
examined for patterns, not replicated); **the test corpus —
`test/`, 88,561,506 B / 1,332 files including 1,211 `.test`
files**; extensions (`ext/`, 13,614,180 B / 665 files: FTS3/FTS5,
RTREE, session, ICU, recover, RBU, vec1, wasm, jni, misc); the
shell (`shell.c.in` 528,293 B) and amalgamation/build tooling.
Full list with sizes in `sqlite-field/README.md`.

## Checks — 36/36 PASS

`reports/waves6-8/checks/check_sqlite_field.py` — pure stdlib +
`sqlite_field` only (never the pristine clone). Three independent
routes for expectations: (1) hand-computed bytes — 8 varint values
incl. the 9-byte form, 13 record encodings covering every storage
class, and a 512-byte leaf page assembled literally in the check;
(2) an independent bit-chunking varint encoder written in the
check, compared on 14 probes; (3) a real database from stdlib
`sqlite3` as oracle — field page byte-identical to its page 2,
field parser reads its page 1 header and schema row. Plus the
page store: page-0 refusal on put/get, byte-exact resolution,
supersession as a new landing with the old payload still
resolvable, history bits [1,1,1,0] on the waveform, live
agreement, coherence 1.0 vs the 0.5618 threshold, dispatch inside
the 356, dynamic re-landing, and the **cross-process persistence
gate** (a child adopts the store from its state address and
reproduces pages, rows, history bits, and live agreement).

Correction on the record: none needed — the first full run passed
36/36. One design note from the work, not a correction: the
hand fixture's first row uses a=7 rather than a=1, because the
serial-type table gives the integer 1 the zero-length type 9 —
that subtlety is covered directly by the record checks
([0]→`02 08`, [1]→`02 09`).

## Candidate pattern

**Candidate P-new — append-log-with-rollback-home (the WAL
shape):** writes append replacement frames to a log, but truth is
declared to live in the main file and a checkpoint copies frames
back and discards the log — history written, then erased on
principle. Distinct from P23 (writes never mutate in place; the
mutation is deferred to checkpoint) and from P12 (no fixed triple;
an unbounded frame sequence plus a home). Fallback filing: P23
with a note, if the coordinator judges the deferral not distinct.
Full argument in the teardown map. The rollback journal itself
files under existing P17/P23; page-number-as-offset under P18;
zero sentinels under P21 (with the page-numbering exception
recorded in the map).

## Process notes

- Clone was shallow (`--depth 1`) via git; HEAD was then read from
  `.git/HEAD` and `.git/refs/heads/master`, not from git commands
  inside the tree. No execution-risk notice fired on this clone.
- The pristine tree was only inventoried (listings, byte counts)
  and read as text (the varint comment in `src/util.c`, the
  serial-type table in `src/vdbeaux.c`, page-header notes in
  `src/btreeInt.h`, pager invariants). Never executed, imported,
  or built. The oracle database in the checks is produced by
  Python's stdlib `sqlite3` module — an independent implementation,
  not the pristine clone.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,369 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-SQLite interop beyond the documented
record/leaf-page bytes exercised in the checks (the stock engine
cannot open the field store and is not claimed to); no
transactions, interior B-tree, overflow, or performance claim.
