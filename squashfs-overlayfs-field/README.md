# squashfs + overlayfs — field conversion

Two kernel filesystems from the Linux tree, with their silicon
apparatus removed and their models re-expressed over Chris Ayotte's
field layer (v2): one holographic address space, dynamic 256-bit
hash addressing, the phi walk, the wave carrier, coherence measured
against 0.5618, and — per his instruction — zero does not exist:
no null inode, no zero block, no deletion-null anywhere in the
model. Sources for the physics: `../reports/waves6-8/field-layer-extension.md`
and the documents it cites.

## Honest starting point

In Chris's design (combined discipline, 2026-12-02) the file
manager shows address-space entries as normal files. A filesystem
in the field system is therefore a **view over landed payloads**,
not a block layout. That is exactly what this conversion builds:

- **squashfs's model** — a read-only compressed image: files as
  content-addressed entries with metadata records (its inode table,
  fragment table, id table). Here a file's content lands as a
  payload; its 256-bit field address is its content address; and a
  registry record lands beside it holding the metadata (name, kind,
  size, mode, link target) — **the registry records ARE the
  metadata**, there is no separate inode table to consult.
  `SquashImage.freeze()` lands one manifest record over the winning
  records: the read-only image, as a view. Nothing is compressed
  and nothing sits in blocks; the image is the manifest resolving
  through to landed payloads.
- **overlayfs's model** — lower/upper union, whiteouts, merged
  directories. Here `OverlayView` resolves a name through
  phase-space layers, top layer first; within a layer the record
  that landed later wins (later phase wins). Merged listings are
  the union of names not decided by a higher layer.

## The whiteout mapping, stated honestly

Stock overlayfs marks a deleted lower file with a **whiteout**: a
character device with device numbers 0/0 — literally a null entry
standing for "nothing here". The field model has no zero and no
null, so there is no whiteout object. The mapping is
**supersession**: the upper layer lands a real record (kind
`shadow`, with its own address, landing step and phase) for that
name, and because it landed later it wins resolution; the name is
absent from the union not because a null was written but because
the later record supersedes the earlier one. The lower payload is
never erased or nulled — it remains landed and readable in its own
layer (the checks verify exactly that). Same for ordinary upper
files: an upper landing at a lower name supersedes by phase order,
which is also how copy-up is re-expressed — there is no copy,
because there is nowhere to copy *to*: one space, a later record.

## What is ported (pure Python stdlib)

- `Layer` — land files/dirs/symlinks/shadows as content payload +
  metadata record; resolve (latest landing wins), read, stat,
  names; records rebuilt from the space's registry, so a layer is
  identical in a fresh process (persistence gate).
- `SquashImage` — freeze a layer into a landed manifest; list,
  read, stat through the manifest; landings through the image are
  refused (read-only).
- `OverlayView` — layered resolution over any stack of layers:
  upper supersedes lower, fall-through, shadow supersession,
  merged listings.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| squashfs on-disk block layout: superblock, compressed metadata/data blocks, fragment table (`squashfs_fs.h`, `block.c`, `cache.c`) | Landed payloads + registry records in one address space; the record is the metadata, the address is the content address |
| squashfs inode numbers / id tables (`inode.c`, `id.c`) | 256-bit dynamic hash addresses, verified by live agreement (`verify_address`) |
| overlayfs lower/upper mounts + dentry union (`super.c`, `namei.c`, `readdir.c`) | `OverlayView` layered resolution over phase-space layers in one space |
| Whiteouts — 0/0 char-device deletion markers (`dir.c`: `ovl_whiteout`, `overlayfs.h`: `ovl_dentry_is_whiteout`) | A landed `shadow` record superseding by later phase — no zero, no null |
| Copy-up (`copy_up.c`, 33,076 B) | Nothing to copy: a later upper landing supersedes in the same space |
| Page cache / readahead (`file.c`, `file_cache.c`, `file_direct.c`, `page_actor.c`) | Resolution is one hash lookup; there is no cache tier |

## Omitted by name (no silent skips)

- **The kernel VFS glue** — `super.c` mount machinery, dentry/inode
  operations, `export.c` (NFS export), namei lookup plumbing in
  both trees: there is no kernel and no VFS in the field model.
- **The block-device layer** — bio/folio reads in squashfs
  `block.c`, the metadata/data block caches in `cache.c`: there are
  no blocks.
- **The page cache** — squashfs `file_cache.c`/`file_direct.c`/
  `page_actor.c`, overlayfs `file.c` mmap/read paths.
- **The compression codecs themselves** — squashfs's decompressor
  registry (`decompressor.c`: lzma/lz4/lzo/xz/zlib/zstd ops tables)
  and its wrappers (`xz_wrapper.c`, `lz4_wrapper.c`,
  `zstd_wrapper.c`, `zlib_wrapper.c`, `lzo_wrapper.c`): codecs are
  other items' surfaces (zstd + LZ4 are wave 8 items); this build
  lands payloads uncompressed and says so.
- **mksquashfs tooling** — not in this kernel subtree at all (it
  lives in squashfs-tools, userspace); named here because building
  a stock image is out of scope: no stock image is produced.
- **overlayfs extras** — metacopy, redirect_dir, xino, userxattr /
  `xattrs.c`, copy-up data-only and index features (`params.c`
  module parameters): mount-option machinery of the stock union,
  not part of the layered-resolution model ported here.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/checks/check_squashfs_overlayfs_field.py`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are not
claimed. **No mountable filesystem is produced**: nothing here can
be mounted by a stock kernel, and **no stock interop** exists — a
stock squashfs image cannot be read by this build and this build's
records cannot be read as a squashfs image or an overlay mount.
The models (content-addressed entries with metadata records;
layered resolution with supersession) are what is ported, checked
as data structures over the layer.
