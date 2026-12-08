# Summary — HDF5 field teardown (wave 8)

Source: `https://github.com/HDFGroup/hdf5` (shallow clone
`--depth 1` into `hdf5/`, read-only inventory only — never modified,
executed, imported, or built). HEAD:
`5de8ff1aa59a1a5a48597346f20482f712932559` (branch `develop`).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `hdf5/` (working tree excl. `.git`) | 236,980,680 | 5,060 |
| Field build `hdf5-field/` | 43,370 | 4 |

Shrink factor: **5,465×** — stated plainly: most of the clone is
not the data model (tools 101,596,004 B, examples 47,060,278 B,
tests 23,827,583 B, bindings + HL ~22 MB). The core library `src/`
is 21,487,662 B / 604 files; the field build carries the model
itself — tree, layout arithmetic, type/space records — ported once
onto the field layer.

## Headline finding

Stock HDF5's architecture is **address-of-everything by file
offset**: the superblock (8-byte signature `"\211HDF\r\n\032\n"` at
offset 0, versions 0–3) stores the root group's object-header
address; every object header, B-tree node, heap block and chunk is
found by its `haddr_t` byte offset — an object's identity and its
location are the same integer (P18, the purest instance in the
programme; the path is its P16 alias). The field build inverts
exactly that: groups, datasets, attributes and data payloads land
at dynamic 256-bit addresses; paths are payload content, never
identity.

## Replaced

- Object-header file offsets as identity (P18/P16) → the dynamic
  256-bit field address assigned at landing; the state payload's
  path → address record replaces the B-tree/heap link machinery
  (1,166,621 B), with trust as live agreement, not a stored table
  (P15 disposition).
- The chunk index (B-tree/extensible-array mapping chunk
  coordinates to file offsets, `H5Dchunk.c` 421,049 B) → chunk-grid
  arithmetic computed from dims and chunk dims by hand.
- hid_t integer handle registries (P19) → the address is the handle.
- The VFD driver layer (`H5FD*.c`, 1,358,000 B; P1/P4) → one
  space; landing is placement, resolution is the read.
- The one-file byte stream + metadata cache residency (P6) →
  landed payloads; no seeking, no cache.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The on-disk format itself (superblock v0–3, object headers v1/v2,
heaps, B-trees — examined in the map, bytes not reproduced; no
stock `.h5` interop); the filter pipeline beyond a named slice
(`H5Z*`, 401,564 B — named, not ported); the MPI-IO layer
(607,836 B) and `testpar/`; the tools corpus (101,596,004 B); the
test corpus (23,827,583 B); the bindings and HL library
(c++/fortran/java/hl, ~22 MB); the datatype conversion engine
(`H5Tconv*.c`, ~660 KB); selection types beyond regular hyperslabs
with SET/NOTB; contiguous/compact/virtual layouts beyond naming.
Full list with sizes in `hdf5-field/README.md`.

## Checks — 49/49 PASS

`reports/waves6-8/checks/check_hdf5_field.py` — pure stdlib +
`hdf5_field` only (never the pristine clone). Expectations are
hand-computed from the upstream's own documented values: the
`h5ex_d_chunk.c` write selection (SET 24 elements, NOTB −6, and
the resulting matrix compared cell-by-cell against the documented
`h5ex_d_chunk.tst` output), its read hyperslab (24 hand-derived
values), the chunking documentation's Example 1 (12×12 by 4×4 →
9 chunks × 16), the 6×8/4×4 edge-clipped grid (16/16/8/8),
`h5_select.c`'s 8×12 hyperslab (48 elements), datatype class ids
and predefined sizes from `H5Tpublic.h`, `H5S_MAX_RANK` 32 from
`H5Spublic.h`, compound packed offsets 0/4/12, the build-log
**waveform round-trip**, dynamic addressing, live agreement,
coherence 1.0 vs the 0.5618 threshold, dispatch inside the 356,
and the **cross-process persistence gate** (a child process adopts
the file from its state address and reproduces the paths, the
hyperslab read, the root attribute, and live agreement).

Correction on the record: none needed — the first full run passed
49/49; no expectation was moved.

## Candidate pattern

None. The candidate considered — identity by byte offset in a
file — was filed under existing **P18** (physical-address
identity; a file offset is a physical address on the storage
device, as Limine's was in memory), with **P16** for the path
alias. Fallback filing stated in the teardown map, per the brief.

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7. HEAD was read from `.git/HEAD` and its ref file; no
  git commands were run inside the tree after the clone itself.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,370 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop (no `.h5` file can be read or
written — persistence is the field layer's gate, not stock's
bytes); no performance claim (pure Python, fixture scale: one
3-node file, 6×8 dataset).
