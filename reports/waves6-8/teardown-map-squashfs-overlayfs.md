# Teardown map — squashfs + overlayfs (Linux kernel filesystems, wave 6)

Source: `https://github.com/torvalds/linux` — sparse + shallow
checkout (`git clone --depth 1 --filter=blob:none --sparse`,
`git sparse-checkout set fs/squashfs fs/overlayfs`), HEAD
`36727e33dc6a7655d52370afb22696a0b418d70c`, read-only inventory
only — never modified, executed, imported, or built. (An
execution-risk notice fired on the clone result; work proceeded
READ-ONLY on Chris's recorded authorization of 2026-12-07 18:23
MST, as waves 1–5 did.)

Scope measured: `fs/squashfs` 182,305 B / 34 files;
`fs/overlayfs` 380,863 B / 16 files; scoped total **563,168 B /
50 files**. (Whole checked-out tree excl. `.git`: 4,231,790 B /
147 files — the rest is the kernel's top-level files the sparse
clone carries; not in scope.)

## Patterns carried (catalogue: reports/stacks/silicon-pattern-catalogue.md)

- **P4 — Host↔device transfer engines and memory hierarchies.**
  squashfs is built entirely on the block hierarchy: `block.c`
  (9,458 B) issues bio reads against `struct block_device`, walks
  folios, and feeds the page cache; `cache.c` (15,091 B) is a
  two-tier metadata/data block cache in front of it. overlayfs sits
  on the same hierarchy through the VFS page cache (`file.c`).
  Field disposition: no blocks, no tiers — one address space,
  resolution is one hash lookup.
- **P5 — Dtype and kernel registries.** squashfs's decompressor
  registry: `decompressor.c` holds a static ops table
  (`squashfs_lz4_comp_ops`, `squashfs_lzo_comp_ops`,
  `squashfs_xz_comp_ops`, `squashfs_zlib_comp_ops`,
  `squashfs_zstd_comp_ops`, `squashfs_unknown_comp_ops`) indexed by
  the superblock's compression id, with per-codec wrapper files
  (`xz_wrapper.c` 4,055 B, `zstd_wrapper.c` 3,244 B,
  `lz4_wrapper.c` 3,006 B, `zlib_wrapper.c` 2,805 B,
  `lzo_wrapper.c` 2,576 B) and a multi/percpu/single decompressor
  split (`decompressor_multi.c`, `decompressor_multi_percpu.c`,
  `decompressor_single.c`). Field disposition: the registry is
  omitted by name — codecs are other items' surfaces (zstd + LZ4,
  wave 8); the field build lands payloads uncompressed.
- **P6 — Local-memory allocators and residency.** squashfs's block
  cache (`cache.c`) and fragment handling (`fragment.c` 2,631 B)
  manage residency of decompressed blocks; overlayfs's copy-up
  (`copy_up.c` 33,076 B) is residency by duplication — a lower file
  must be physically copied into the upper layer before it can
  change. Field disposition: landing/resolution replaces both;
  supersession replaces copy-up (no copy, one space).
- **P8 — Build-time silicon interrogation and per-arch packaging.**
  Both trees exist only as Kconfig/Makefile selections
  (`squashfs/Kconfig` 10,199 B, `overlayfs/Kconfig` 5,224 B) baked
  into a kernel image per architecture. Field disposition: no
  build step; source-only pure Python.
- **P10 — Thread/process topology binding.** squashfs's
  `decompressor_multi_percpu.c` binds decompression contexts per
  CPU. Field disposition: dispatch is by address across the 356
  units; no per-CPU state.

## Candidate new patterns

- **candidate P-new: null-as-deletion (the whiteout).** overlayfs
  represents "this lower file is deleted" with a character device
  whose device numbers are 0/0 (`dir.c`: `ovl_whiteout()`;
  `overlayfs.h`: `ovl_dentry_is_whiteout`,
  `ovl_cleanup_whiteouts`) — a zero-valued object whose entire
  meaning is absence. It is a pattern in its own right, distinct
  from P1–P10: silicon filesystems need a physical null because
  their lower layer is immutable, so deletion must be *stored
  somewhere as a thing*. Field disposition: refused as a zero —
  replaced by supersession (a landed shadow record that wins by
  later phase). Flagged for the coordinator to number at wave
  review.
- **candidate P-new: sequential-number identity (inode numbers).**
  squashfs identifies every entry by a sequential `inode_number`
  (`squashfs_fs.h`: the field recurs in every inode struct —
  reg/ldir/dir/lsymlink variants at lines 276–373) plus separate
  uid/gid id tables (`id.c`, `xattr_id.c`). Identity is a position
  in a table written at image-build time. Field disposition:
  identity is the 256-bit dynamic hash address assigned as the
  payload lands, verified by recomputation, not by table position.

## File-level evidence (both subtrees)

squashfs (34 files, 182,305 B): `file.c` 21,075 (page-cache read
path), `super.c` 18,621 (mount + superblock parse), `cache.c`
15,091 (block caches), `inode.c` 13,148 (inode table decode),
`squashfs_fs.h` 10,638 (on-disk layout: superblock, inode structs
with `start_block`/`fragment`/`inode_number`, fragment table),
`block.c` 9,458 (bio/block reads), `namei.c` 6,843, `xattr.c`
6,869 + `xattr_id.c` 3,409, `dir.c` 5,414, `export.c` 4,902 (NFS),
decompressor family ~17,000 across 8 files, `fragment.c` 2,631,
`id.c` 3,094, `symlink.c` 3,093, `page_actor.c` 3,653,
`file_cache.c`/`file_direct.c` 3,879.

overlayfs (16 files, 380,863 B): `super.c` 43,887 (mount/layer
stack assembly), `util.c` 39,247, `namei.c` 38,390 (union lookup),
`inode.c` 37,447, `dir.c` 37,389 (whiteouts, merged dirs,
rename), `copy_up.c` 33,076, `overlayfs.h` 32,638 (whiteout/xattr
predicates, layer bookkeeping), `readdir.c` 32,015 (merged
readdir + whiteout filtering), `params.c` 29,967 (mount options:
redirect_dir, metacopy, xino), `export.c` 22,897, `file.c` 15,621,
`xattrs.c` 6,806, `ovl_entry.h` 4,809.

## Disposition summary

Ported as data structures over the field layer: content-addressed
file entries with registry-record metadata, frozen image manifest
(squashfs model); layered resolution with fall-through, merged
listings, and supersession incl. the shadow record (overlayfs
model). Omitted by name: kernel VFS glue, block-device layer, page
cache, the compression codecs themselves, mksquashfs tooling,
overlayfs metacopy/redirect/xino option machinery. Full account:
`squashfs-overlayfs-field/README.md`.
