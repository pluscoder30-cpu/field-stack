# HDF5 — field conversion

HDF5, the scientific data container for large structured datasets,
with its silicon substrate removed and replaced by Chris Ayotte's
field layer v2: one holographic address space, phi phase walk,
no-zero dynamic binary waveform, dynamic epoch-keyed 256-bit
addressing with live-agreement verification, wave-carrier shapes,
coherence measured against the 0.5618 threshold, dispatch across
the 356 units (see `hdf5_field/field_layer.py`, byte-identical to
canonical `field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `hdf5/` (working tree excl. `.git`) | 236,980,680 | 5,060 |
| Field build `hdf5-field/` | 43,370 | 4 |

Shrink factor: **5,465×** — stated plainly: most of the clone is
not the data model. The tools corpus alone is 101,596,004 B (of
which 98,886,935 B is tools' own test files), the test corpus
23,827,583 B, the examples tree 47,060,278 B, and the language
bindings (c++, fortran, java, hl) ~22 MB. The core library `src/`
is 21,487,662 B across 604 files. What the field build carries is
the model itself — the tree, the layout arithmetic, the type and
space records — ported once.

## The headline: identity by byte offset

Stock HDF5's whole architecture is addressed by **file offset**.
The superblock (signature `"\211HDF\r\n\032\n"`, 8 bytes at offset
0, versions 0–3) holds the root group's object-header address; every
object header, B-tree node, heap block and chunk is found by its
`haddr_t` — a byte offset in the one file. An object *is* where it
sits. The field build inverts exactly that: every group, dataset,
attribute and data payload lands at a dynamic 256-bit address
assigned as it lands; a path is payload content inside the node
record, never the identity; the sandbox store's offsets are the
mask's, never the record's.

## Ported, for real

- **The object model** — `FieldFile`: a root group; groups,
  datasets and attributes as landed node records; a dataset's raw
  values as their own landed payload; the file state (path →
  address) as one landed payload, re-landed on every change
  (nothing mutated in place). `adopt()` rebuilds a file handle from
  a state address in another process (the persistence gate).
- **Dataspaces** — rank 0..32 (`H5S_MAX_RANK`, `src/H5Spublic.h`),
  current/maximum extents (unlimited = `None` in the record),
  element count as the extent product (scalar = 1), row-major index
  arithmetic by hand.
- **Datatype records** — the class ids from `src/H5Tpublic.h`
  (INTEGER 0, FLOAT 1, TIME 2, STRING 3, BITFIELD 4, OPAQUE 5,
  COMPOUND 6, REFERENCE 7, ENUM 8, VLEN 9, ARRAY 10); fixed/float
  sizes as documented for the predefined types (STD_I32LE 4 B,
  IEEE_F64LE 8 B, …); strings by declared length; compounds by
  packed member offsets; enums over a base type.
- **Hyperslab selections, worked by hand** — start/stride/count/
  block expanded to the coordinate set; the stock operators SET and
  NOTB. Verified against the upstream's own example
  `h5ex_d_chunk.c` and its documented expected output: SET selects
  24 elements, NOTB removes the 6 block corners, and the resulting
  6×8 matrix matches `h5ex_d_chunk.tst` cell by cell.
- **The chunked layout, computed by hand** — extent tiled by chunk
  dims into a grid, edge chunks clipped (6×8 by 4×4 → chunks of
  16/16/8/8 elements; the chunking documentation's Example 1,
  12×12 by 4×4 → 9 chunks of 16); which chunks a hyperslab touches,
  computed from the selection coordinates.
- **Dataset reads through a hyperslab** — values in row-major
  coordinate order from the landed data payload.
- **The build log on the waveform** — one bit per created node
  (1 = dataset, 0 = group), landed via `land_waveform` and decoded
  back by `waveform_bits`.

## Replaced

| Stock piece | Field replacement |
|---|---|
| Object identity = object-header file offset (`haddr_t`); superblock holds the root's offset (P18, with P16's name-path as the user-facing alias) | Identity is the dynamic 256-bit address assigned at landing; paths are payload content |
| The one-file byte stream: superblock + object headers + B-trees + heaps laid out at offsets, opened by seeking (P6) | Landed payloads in the one address space; resolution is one hash lookup, no seeking |
| Link/B-tree/heap metadata machinery (`H5Gbtree2.c`, `H5Gdense.c`, `H5HF*.c`, `H5B2*.c` — 1,166,621 B) that exists to find things by offset inside the file | The state payload's path → address record; trust is live agreement (`verify_address`), not a stored table believed because stored (P15 disposition) |
| Chunk index (B-tree v1/v2, extensible/fixed arrays — `H5Dchunk.c` 421,049 B, `H5Dearray.c` 71,425 B) mapping chunk coordinates to file offsets | Chunk records computed from dims and chunk dims; a chunk's data would land as a payload — the grid arithmetic is ported, the offset index is not needed |
| hid_t handle tables (`H5I`) — integer ids into library handle registries (P19) | The address itself is the handle |
| VFD layer (`H5FD*.c`, 1,358,000 B) — drivers per storage silicon/service (sec2, stdio, core, family, mpio, ros3, hdfs, onion, …) (P1/P4) | One space, no drivers: landing is the placement, resolution is the read |

## Omitted by name (no silent skips)

- **The on-disk format itself** — superblock versions 0–3
  (`H5Fsuper.c` 81,683 B, `H5Fsuper_cache.c` 46,189 B), object
  headers v1/v2 (`H5O.c` 96,493 B, `H5Ocache.c` 65,709 B,
  `H5Oalloc.c`), symbol-table messages, fractal heaps, B-trees.
  Examined in the teardown map; the bytes are not reproduced and
  stock `.h5` files cannot be read. Persistence here is the field
  layer's gate, not stock's format.
- **The filter pipeline beyond a named slice** — `H5Z.c` (86,468 B)
  and the filters (deflate 9,623 B, szip 17,066 B, shuffle
  13,980 B, fletcher32 7,166 B, nbit 72,191 B, scale-offset
  118,396 B, plus `H5Ztrans.c`; 401,564 B together). The pipeline
  is *named* in this list and its place in a chunk's write path is
  described in the map; no filter is ported — chunk payloads land
  unfiltered.
- **The MPI-IO / parallel layer** — `H5FDmpio.c` (166,078 B),
  `H5Dmpio.c`, `H5ACmpio.c`, `H5Cmpio.c`, `H5FDmpi.c` (607,836 B
  together) and `testpar/` (3,011,685 B). Parallelism here is
  dispatch by address across the 356 units (P10 disposition).
- **The tools corpus** — `tools/` 101,596,004 B / 1,432 files
  (h5dump, h5repack, h5diff, h5ls, converters, and their 98.9 MB
  of test files). Nothing in it is the data model.
- **The test corpus** — `test/` 23,827,583 B / 416 files. The
  checks here are new, against the upstream's documented examples.
- **The language bindings and HL library** — `c++` 2,760,229 B,
  `fortran` 2,617,734 B, `java` 6,675,892 B, `hl/` 11,017,112 B.
  The field build is pure Python stdlib; there is no C library to
  bind.
- **The datatype conversion engine** — `H5Tconv*.c` (~660 KB of
  per-class conversion loops, P2/P5 in the map). Records carry
  their class and size; no value conversion between types is done.
- **Selection types beyond regular hyperslabs** — point selections,
  `H5S_ALL`/`NONE` as stored selection objects, and the
  union/intersection operators (OR, AND, XOR, NOTA) of
  `H5Sselect_hyperslab`; `H5Shyper.c` alone is 551,777 B. SET and
  NOTB over regular hyperslabs are ported; the rest are not.
- **Layouts other than chunked arithmetic** — contiguous and
  compact storage are named in the layout switch the example
  prints; only the chunked grid is computed. Virtual datasets
  (VDS), external storage, and dataset extension I/O are not
  ported (extent *arithmetic* with maxdims is).
- **Everything else in `src/` not named above** — property lists
  as a system (`H5P.c` 68,844 B; chunk dims and layout are carried
  as record fields instead), the metadata cache (`H5AC*`), error
  stacks (`H5E*`), reference-counted datatypes, object copying,
  links (soft/external/user-defined — paths here are plain names),
  the onion VFD's revision history, SWMR, and the page-buffer /
  file-space strategy machinery.

## Checks

49/49 PASS — `reports/waves6-8/checks/check_hdf5_field.py`
(documented-example expectations, datatype/dataspace values from
the headers, waveform round-trip, dynamic addressing, live
agreement, coherence, 356-unit dispatch, cross-process persistence
gate). Output: `check_hdf5_field.output.txt` beside it.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is a named stand-in); no stock
interop (no `.h5` file can be read or written); no performance
claim — the port is pure Python at fixture scale.
