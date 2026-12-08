# Summary — squashfs + overlayfs field teardown (wave 6)

Source: `https://github.com/torvalds/linux` — **sparse + shallow
checkout** (`git clone --depth 1 --filter=blob:none --sparse`,
`git sparse-checkout set fs/squashfs fs/overlayfs`), HEAD
`36727e33dc6a7655d52370afb22696a0b418d70c`, read-only inventory
only — never modified, executed, imported, or built.
**Scope lock: the two filesystem subtrees only** — not the whole
kernel. (Whole checked-out tree excl. `.git` is 4,231,790 B / 147
files; the scoped subtrees below are the measured surface.)

## Before / after

| | Bytes | Files |
|---|---|---|
| `linux-fs/fs/squashfs/` | 182,305 | 34 |
| `linux-fs/fs/overlayfs/` | 380,863 | 16 |
| **Stock total — scoped subtrees** | **563,168** | **50** |
| Field build `squashfs-overlayfs-field/` | 35,810 | 4 |

Shrink factor: **15.7×** — stated plainly: this is a small,
honest factor. The stock scope is two filesystem implementations,
not a driver tree; what disappears is the block/page-cache/VFS
apparatus around the two models, and the field build is those
models (content-addressed entries + metadata records; layered
resolution with supersession) re-expressed over the shared field
layer, not the filesystems in smaller form. `field_layer.py` is
17,133 B of the 35,810 — the shared layer, copied verbatim.

Shared layer: `field_layer.py` v2, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified, byte-identical to
`field-layer-v2/field_layer.py`).

## Replaced (headline)

- squashfs block layout + inode/fragment/id tables → landed
  payloads whose registry records ARE the metadata; a frozen
  landed manifest is the read-only image **view** (in Chris's
  design a filesystem is a view over landed payloads, not a block
  layout).
- overlayfs union + whiteouts + copy-up → layered resolution
  through phase-space layers: later landing wins. **The whiteout
  mapping is supersession, not a null**: stock's whiteout is a 0/0
  char-device deletion marker; zero does not exist in the field
  model, so the upper layer lands a real `shadow` record that
  supersedes by phase — the lower payload is never nulled and
  stays readable in its own layer (checked).

## Omitted by name (headline)

The actual kernel VFS glue; the block-device layer; the page
cache; **the compression codecs themselves** (xz/lz4/zstd/lzo/zlib
wrappers + decompressor registry — other items' surfaces, zstd +
LZ4 cross-referenced as wave 8); mksquashfs tooling (userspace,
not in this subtree); overlayfs metacopy/redirect_dir/xino option
machinery. Full list in `squashfs-overlayfs-field/README.md`.

## Checks — 38/38 PASS

`reports/waves6-8/checks/check_squashfs_overlayfs_field.py` —
imports only `squashfs_overlayfs_field`, hand-computed
expectations. Covers: metadata-record landing and exact byte
read-back, stat, symlinks, dynamic addressing + live agreement
from a fresh instance, waveform round-trip + no-zero
(`phase_at(0)` raises), coherence 1.0 vs the 0.5618 threshold,
image freeze/listing/read-only refusal, overlay layered
resolution (upper supersedes lower at the same name, fall-through,
later-in-layer landing wins, shadow supersession + merged
listing), and the cross-process persistence gate (a child process
re-resolves the overlay, the shadow, and the lower payload
unchanged). Corrections: first run 36/38 — two failures were the
check author's own listing expectations omitting `etc/motd2`, a
file the script itself lands earlier; expectations corrected to
include it, no field code changed, no expectation weakened
(recorded in the script docstring).

## Process notes

- An execution-risk notice fired on the clone tool result.
  Per the task authorization (Chris's direct go, 2026-12-07
  18:23 MST, plus prior tree-wide approvals) and the waves 1–5
  precedent, all work on the clone proceeded **read-only**:
  inventory by reading/grep only, never executed, imported, or
  built, and no git commands were run inside it after the notice.
- New patterns reported as candidates in the teardown map:
  "candidate P-new: null-as-deletion (the whiteout)" and
  "candidate P-new: sequential-number identity (inode numbers)" —
  for the coordinator to number at wave review.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; **no stock interop** and **no mountable
filesystem is produced** — nothing here can be mounted by a stock
kernel, and no stock squashfs image or overlay mount can be read
by this build.
