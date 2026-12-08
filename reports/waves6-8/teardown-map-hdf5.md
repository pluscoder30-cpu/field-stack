# Teardown map — HDF5 (pristine clone, read-only inventory)

Clone source: `https://github.com/HDFGroup/hdf5` (shallow clone,
`--depth 1`). Clone: `hdf5/` — 236,980,680 bytes / 5,060 files
(working tree excl. `.git`). HEAD:
`5de8ff1aa59a1a5a48597346f20482f712932559` (branch `develop`,
read from `.git/HEAD` and its ref file). Read-only only — never
executed, imported, or built. (An execution-risk notice fired on
the clone result; work proceeded read-only on Chris's recorded
authorization, as in waves 1–7.)

## What the clone is made of (census)

| Part | Bytes | Files | Notes |
|---|---|---|---|
| `tools/` | 101,596,004 | 1,432 | h5dump/h5repack/h5diff/h5ls + converters; 98,886,935 B of it is `tools/test` |
| `HDF5Examples/` | 47,060,278 | — | Example programs + expected outputs; the source of this conversion's hand-checked fixtures |
| `test/` | 23,827,583 | 416 | The C test corpus |
| `src/` | 21,487,662 | 604 | The core library: 584 `.c`/`.h` files |
| `docs/` + `release_docs/` | 13,610,879 | — | Documentation |
| `hl/` | 11,017,112 | — | High-level APIs (H5LT, H5TB, image, packet table) |
| `java/` | 6,675,892 | 428 | JNI binding |
| `testpar/` | 3,011,685 | 58 | Parallel (MPI) tests |
| `c++/` | 2,760,229 | 96 | C++ binding |
| `fortran/` | 2,617,734 | 97 | Fortran binding |
| `config/` | 1,713,106 | 167 | Build-system probes per platform (P3/P8) |

## The format, examined (the map's brief: address-of-everything)

The on-disk format is a single byte stream in which **every thing
is found by its file offset**:

- **Superblock** — `src/H5Fsuper.c` (81,683 B) and
  `src/H5Fsuper_cache.c` (46,189 B). The 8-byte signature
  `"\211HDF\r\n\032\n"` (`src/H5Fprivate.h:296`) sits at offset 0
  (or after a user block). Versions 0–3
  (`HDF5_SUPERBLOCK_VERSION_*`, `H5Fsuper.c:69–74`): v0/v1 carry
  the root group's symbol-table entry — itself two offsets (object
  header address, heap address); v2/v3 are compact: version, size
  of offsets, size of lengths, flags, then **the root group object
  header address**, EOF address, driver info address, and a
  checksum. The file's entry point is an offset stored at an offset.
- **Object headers** — `src/H5O.c` (96,493 B), `H5Ocache.c`
  (65,709 B), `H5Oalloc.c`. Every group, dataset and committed
  datatype *is* an object header at an offset: v1 is a chain of
  prefixed message lists with continuation blocks at further
  offsets; v2 begins with the magic `OHDR`, a flags byte, optional
  timestamps/checksums, and messages (dataspace, datatype, layout,
  attribute, link info…). A header's messages point onward — layout
  messages hold chunk/data offsets, attribute messages hold heap
  offsets.
- **The metadata machinery that serves the offsets** — B-trees
  (v1 `H5B.c`, v2 `H5B2*.c`), the fractal heap (`H5HF*.c`), dense
  link storage (`H5Gdense.c`, `H5Gbtree2.c`): 1,166,621 B of index
  structures whose entire job is turning a name or a chunk
  coordinate into a file offset.
- **The chunk index** — `src/H5Dchunk.c` (421,049 B) plus
  `H5Dearray.c` (71,425 B, extensible/fixed arrays): chunk
  coordinates → the offset where that chunk's bytes sit, with the
  filter mask recording which filters ran.
- **Groups/datasets/attributes as a model** — `H5G.c` (43,696 B),
  `H5D.c` (108,466 B), `H5A.c` (115,342 B): the tree the offsets
  encode. This is the part the field build ports — as landed
  records, with the path demoted to payload content.
- **Dataspaces** — `H5S.c` (66,752 B), `H5Sselect.c` (126,871 B),
  and `H5Shyper.c` (551,777 B — the hyperslab engine alone is
  larger than most whole libraries in this programme). Rank ≤ 32
  (`H5S_MAX_RANK`, `src/H5Spublic.h:58`).
- **Datatypes** — `H5T.c` (329,577 B) and the conversion family
  `H5Tconv*.c` (~660 KB): class ids in `src/H5Tpublic.h:31–42`
  (INTEGER 0 … ARRAY 10); the predefined types are size/signedness
  records — the portable part, ported as records.

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| Superblock + object headers + heaps + B-trees (above) | ~1.57 MB core | P18, P16, P6, P15 | Identity and location are the same number: a byte offset in one file on one filesystem |
| VFD layer `src/H5FD*.c` (sec2, stdio, core, family, multi, splitter, mpio, ros3, hdfs, onion, direct, windows, log, mirror) | 1,358,000 B | P1, P4 | A driver per storage device/service; the file only exists through the driver that matches the silicon/service underneath |
| MPI-IO layer (`H5FDmpio.c` 166,078 B, `H5Dmpio.c`, `H5ACmpio.c`, `H5Cmpio.c`, `H5FDmpi.c`) | 607,836 B | P10 | Collective I/O bound to MPI ranks and communicators |
| Filter pipeline (`H5Z.c` + 7 filters + `H5Ztrans.c`) | 401,564 B | P5 | A registry of filters keyed by filter id, applied in pipeline order inside the chunk write path; deflate/szip bind external compression libraries |
| Datatype conversion family `H5Tconv*.c` | ~660,000 B | P2, P5, P7-adjacent | One conversion loop per (class, direction) pair, selected from tables; byte-order conversion exists because files move between unlike silicon |
| `H5T.c` native-type machinery | in 329,577 B | P3 | `H5T_NATIVE_*` types are resolved by probing the host's C types at build/run time |
| hid_t handle layer (`H5I*.c`) | — | P19 | Every live object is an integer id into a library registry table |
| Metadata cache (`H5AC*.c`) + page buffer + file-space strategies (`H5Fspace.c`, free-space managers) | — | P6 | Residency management for a byte stream too big to hold: eviction, pinning, space reuse inside the file |
| `config/` + CMake probes | 1,713,106 B | P3, P8 | The build interrogates the host (sizeof types, endianness, feature tests) and generates `H5pubconf.h` for that machine |

## Patterns carried (catalogue numbers)

- **P18 — Physical-address identity, the purest instance in the
  programme.** Limine identified records by physical *memory*
  address; HDF5 identifies every record by its *file* address —
  the superblock, object headers, heaps, B-trees and chunk index
  are all offset tables, and an object's identity and its location
  are literally the same integer. Filed under P18 (the catalogue's
  disposition — identity is the hash resolution, independent of any
  location — is exactly the field build's move); the user-facing
  path string is the same file's P16 alias. No new number proposed:
  P18's definition already covers "where it sits", and a file
  offset is a physical address on the storage device.
- **P6 — Local-memory allocators and residency.** The metadata
  cache, page buffer, free-space managers and the file itself as a
  managed arena: nothing can be touched until it is resident or
  sought to.
- **P15 — Stored-static trust tables.** B-tree/heap indexes and the
  superblock's stored addresses are believed because they are
  stored; a corrupt offset is a corrupt file. The field build's
  trust is recomputed live agreement.
- **P19 — Sequential-number identity.** hid_t handles: integers
  handed out by the `H5I` registry, indexing every live-object
  table — the inode pattern inside the process.
- **P1/P4 — Device dispatch / transfer engines.** The VFD layer:
  one driver per storage silicon or service, bytes shuttled
  file ↔ cache ↔ memory by the driver's read/write callbacks.
- **P10 — Thread/process topology binding.** MPI-IO collective
  operations bound to ranks; also the metadata-cache's MPI
  machinery.
- **P5 — Dtype and kernel registries.** The filter registry (by
  filter id) and the datatype conversion tables (by class pair).
- **P2 — The same op compiled once per target.** The `H5Tconv*`
  family: conversion written out per class and direction.
- **P3/P8 — Host probing / build-time interrogation.** Native
  types, `config/` probes, generated `H5pubconf.h`.

P7 does not appear in the ported surface (HDF5 keeps each
dataset's own datatype end to end; conversion is explicit, not a
silent promotion).

## Candidate pattern

None proposed. The one candidate considered — "identity by byte
offset in a file" — is P18 with the storage device standing where
memory stood for Limine; the fallback filing (P18, with P16 for
the path alias) is the filing used, per the brief's rule that a
candidate needs to be genuinely distinct.

## Disposition

The object model, dataspace/datatype records, hyperslab and
chunk-grid arithmetic are ported in `hdf5-field/`; the format
bytes, filter pipeline beyond naming, MPI-IO layer, tools and test
corpora, bindings, and conversion engine are omitted by name in
`hdf5-field/README.md`. Scope boundary, plainly: this is the data
model and its layout arithmetic on the field layer — not a file
format implementation, and no stock `.h5` file can be read.
