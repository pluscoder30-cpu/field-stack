# Summary — kernel DRM subsystem field teardown (wave 3)

Source: `https://github.com/torvalds/linux` — **sparse + shallow
checkout** (`git clone --depth 1 --filter=blob:none --sparse`,
`git sparse-checkout set drivers/gpu/drm include/drm
include/uapi/drm`), HEAD `36727e33dc6a7655d52370afb22696a0b418d70c`,
read-only inventory only — never modified, executed, or built.
**Scope lock: the DRM subsystem scope of a sparse linux checkout
only** — the three areas below; NOT the whole kernel, and per-vendor
driver subdirectories inventoried as a class by size, not read
file-by-file. `drivers/dma-buf/` (dma-fence) is outside the sparse
set and is named as adjacent in the map, not measured.

**Pairing:** this is the kernel side of the DRM interface whose
userspace side, libdrm, was converted in wave 1. In the field there
is no kernel and no userspace — one space — and the two halves meet
by address: the GEM handle here is the same 256-bit field address a
libdrm-style record carries (checked by address equality, restating
the address, without importing libdrm_field).

## Before / after

| | Bytes | Files |
|---|---|---|
| `linux-drm/drivers/gpu/drm/` (DRM scope, sparse checkout, excl. `.git`) | 647,518,622 | 8,282 |
| `linux-drm/include/drm/` | 1,504,100 | 165 |
| `linux-drm/include/uapi/drm/` | 970,196 | 34 |
| **Stock total — DRM subsystem scope of a sparse linux checkout** | **649,992,918** | **8,481** |
| Field build `kernel-drm-field/` | 27,059 | 7 |

Shrink factor: **24,021.3×** — stated plainly: most of that is the
per-vendor drivers not being carried at all (588,073,432 B of the
stock scope is the `amd/` family alone, 540,402,602 B of it
generated register headers under `amd/include/`), plus the TTM
placement/eviction machinery, the ioctl channel, the GPU scheduler,
and the KMS hardware plumbing; the field build is the kernel-side
DRM surface (GEM, placement-as-record, KMS records, atomic commits,
fence records) re-expressed over the shared field layer, not the
whole subsystem in smaller form. The DRM core proper (top-level
files) is 2,648,705 B of the stock scope.

## Replaced

- GEM creation/handles (`drm_gem.c` + helpers, `drm_prime.c`,
  `drm_vma_manager.c`, `drm_mm.c`) → `gem.GemObject`: creation lands
  a payload and its handle **is** its 256-bit field address;
  read = resolve, write = land anew. No residency precondition.
- TTM placement domains (`ttm/`, `ttm_placement.h`) →
  `gem.placement_record`: a record naming the address, with
  `"placement": "field_space"` and no domains — **placement has no
  tiers in the field**.
- KMS hardware state machines (`drm_connector.c`, `drm_crtc.c`,
  `drm_plane.c`, `drm_encoder.c`, probe/EDID helpers) →
  `kms.KmsRecord`: declared connector/encoder/CRTC/plane records
  enumerated from their address.
- Atomic check/commit machinery (`drm_atomic.c`,
  `drm_atomic_helper.c`, `drm_atomic_uapi.c`) →
  `atomic.AtomicCommit`: one landed record of the property set
  applied, in order.
- Syncobj/dma-fence hardware timelines (`drm_syncobj.c`; dma-fence
  adjacent in `drivers/dma-buf/`) → `fences.FenceRecord`: ordering
  records (seqno, after-address, signalled) resolvable by address;
  signalling lands a new record.
- Driver registration/device dispatch (`drm_drv.c`, `drm_file.c`)
  → nothing to register: the constitution is declared (356 units),
  dispatch is by address.
- Shared layer copied byte-identical: `field_layer.py` md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

The ioctl channel itself (`drm_ioctl.c` handler table, `drm_ioc32.c`
compat, the open-fd model); TTM's eviction/validation/migration
machinery; per-vendor drivers by family (amd/i915/xe/nouveau/
radeon/msm/vmwgfx/imagination/vc4/omapdrm/tegra/etnaviv/panfrost/
panthor/v3d/gma500/exynos/mediatek/rockchip/sun4i/renesas/meson/
sti/imx/arm/ast/tiny/vkms/virtio/…); the GPU scheduler's hardware
queues (`scheduler/`); dma-fence machinery in `drivers/dma-buf/`
(adjacent, outside scope); EDID/display hardware plumbing
(`drm_edid.c`, bridge/panel/display helpers, vblank/page-flip);
fbdev/legacy layers; auth/master and device registration; the UAPI
and internal headers as ABI; Kconfig/Makefile build selection.
Full list with reasons in `kernel-drm-field/README.md`.

## Checks — 51/51 PASS

`reports/stacks/checks/check_kernel_drm_field.py` / `.output.txt` —
imports only `kernel_drm_field`, expected values hand-computed /
declared. Covers GEM land/resolve by handle-address and write-lands-
new-handle, TTM placement record naming the address with no tiers,
the wave-1 pairing by address equality against a restated
libdrm-style record, KMS enumeration against declared values,
atomic commit record contents and property ordering, fence/syncobj
ordering records, resolution and signalling, dispatch sanity
hand-verified against `int(address[:8], 16) % 356`, and the
cross-process persistence gate (GEM bytes, commit order and fence
seqno resolved unchanged in a fresh process). First run passed
51/51 with no corrections; recorded in the script docstring.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over `kernel-drm-field/`:

- Benign hits only: `field_layer.py:143` — a doc line in the
  verbatim shared layer contrasting stock dispatch (`cuda:0, mps,
  cpu`) with field dispatch; the substring `mps` inside
  `json.dumps` in `kms.py`/`atomic.py`/`fences.py`/`gem.py`; and
  the substring `hip` inside `rockchip` in the README's
  omitted-by-name list. No silicon token in any code path.

## Pristine verification

`git -C linux-drm status --porcelain` returns **nothing** (0 lines)
— the pristine sparse checkout is untouched: never executed, built,
or modified, inventory by reading only.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; **no kernel interop of any kind** (no stock GEM
handle, TTM placement, or dma-buf fd can be consumed; nothing here
loads into or talks to a stock kernel); **no display output** —
KMS objects are declared records, not driven hardware.
