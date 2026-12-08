# kernel DRM — field conversion

The kernel side of the DRM interface (Linux `drivers/gpu/drm` core +
`include/drm` + `include/uapi/drm`), with the kernel itself removed
and replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as payloads land, resolution by 256-bit
field address (see `kernel_drm_field/field_layer.py`,
byte-identical shared layer, md5 `af47ed2880e183568b3e55eee7ac6323`).

**Pairing with wave 1:** libdrm-field converted the userspace side
of this same interface. Stock, the two halves meet only through the
ioctl channel. In the field there is no kernel and no userspace —
one space — so this build re-expresses the kernel-side surface to
meet wave 1's: a GEM handle here **is** the same field address a
libdrm-style record carries from the other side.

## What is ported

- **GEM objects** (`gem.GemObject` / `create_gem_object`): creation
  lands a payload and returns its address as the handle.
  `read` = resolve by address; `write` lands a new payload and
  returns the new handle. No placement domains — one space.
- **TTM placement as a record** (`gem.placement_record` /
  `GemObject.placement()`): a record naming the object's address.
  Kept as a record so the pairing with the stock concept stays
  legible — **placement has no tiers in the field**: the record
  carries `"placement": "field_space"` and an empty domain list.
- **KMS objects** (`kms.declare_kms` / `KmsRecord`): connectors,
  CRTCs, planes and encoders as declared records landed in the
  space and enumerated back by address (`resources()`,
  `connectors()`, `crtcs()`, `planes()`, `encoders()`,
  `get_connector()`, `get_crtc()`, `get_plane()`). Records only.
- **Atomic commits** (`atomic.atomic_commit` / `AtomicCommit`): one
  landed record of the property set applied, in the order given,
  naming the KMS record's address it applies to.
- **Syncobj / fence ordering records** (`fences.create_fence` /
  `create_syncobj` / `resolve_fence` / `signal_fence`): a record of
  seqno, what it orders after (an address), and signalled state,
  resolvable by address. `wait` is resolution. Signalling lands a
  new record; the original is unchanged.

## Replaced

| Stock piece (pristine sparse checkout) | Field replacement |
|---|---|
| GEM creation/handles (`drm_gem.c`, `drm_gem_*_helper.c`, `drm_prime.c`, `drm_vma_manager.c`, `drm_mm.c`) | `gem.GemObject`: handle = 256-bit field address of the landed payload |
| TTM placement domains + placement selection (`ttm/`, `include/drm/ttm/ttm_placement.h`) | `gem.placement_record`: a record naming the address; no domains, no tiers |
| KMS core state machines (`drm_connector.c`, `drm_crtc.c`, `drm_plane.c`, `drm_encoder.c`, `drm_bridge.c`, `drm_mode_config.c`, probe/EDID helpers) | `kms.KmsRecord`: declared connector/encoder/CRTC/plane records enumerated from their field address |
| Atomic check/commit machinery (`drm_atomic.c`, `drm_atomic_helper.c`, `drm_atomic_uapi.c`, `drm_atomic_state_helper.c`) | `atomic.AtomicCommit`: one landed record of the ordered property set |
| Syncobj + dma-fence hardware timelines (`drm_syncobj.c`; dma-fence in adjacent `drivers/dma-buf/`, outside the sparse scope) | `fences.FenceRecord`: ordering records resolvable by address |
| Driver registration / device dispatch (`drm_drv.c`, `drm_file.c`) | Nothing to register or discover: the constitution is declared (356 units); dispatch is by address (`dispatch_unit`) |

## Omitted by name (no silent skips)

- **The ioctl channel itself** — `drm_ioctl.c`'s `DRM_IOCTL_*`
  handler table, `drm_ioc32.c` 32-bit compat translation, the
  copy-to/from-userspace ABI, and the open-fd file model
  (`drm_file.c`). The kernel/userspace split is a silicon-era
  boundary; in the field there is one space and no channel.
- **TTM's eviction/validation machinery** — `ttm_bo.c` validation,
  eviction and migration between VRAM/GTT/system domains,
  `ttm_tt.c`, `ttm_pool.c`, `ttm_resource.c`, the range/system
  managers, `ttm_bo_vm.c` fault handling. Placement survives only
  as the address record above.
- **Per-vendor drivers by family** — `amd/` (amdgpu/amdkfd, incl.
  the `amd/include/` register headers), `i915/`, `xe/`, `nouveau/`,
  `radeon/`, `msm/`, `vmwgfx/`, `imagination/`, `vc4/`, `omapdrm/`,
  `tegra/`, `etnaviv/`, `panfrost/`, `panthor/`, `v3d/`, `gma500/`,
  `exynos/`, `mediatek/`, `rockchip/`, `sun4i/`, `renesas/`,
  `meson/`, `sti/`, `imx/`, `arm/`, `ast/`, `tiny/`, `vkms/`,
  `virtio/`, and the rest — none are ported; one implementation
  over resolved payloads replaces the class (P1/P2/P9).
- **The GPU scheduler's hardware queues** — `scheduler/`
  (`sched_main.c` run queues, `sched_entity.c`, `sched_fence.c`,
  `sched_rq.c`): job submission to hardware queues and its fence
  layer. Ordering survives only as fence records.
- **dma-fence machinery in `drivers/dma-buf/`** — adjacent to this
  scope (outside the sparse checkout, not measured): fence arrays,
  chains, sync files and their hardware-timeline signalling.
- **EDID / display hardware plumbing** — `drm_edid.c` parsing of
  real monitor EDIDs, connector probe helpers, bridge/panel/display
  helper subtrees (`bridge/`, `panel/`, `display/`), hotplug, DP/HDMI
  link training, vblank/page-flip machinery (`drm_vblank.c`).
- **fbdev / legacy layers** — fbdev emulation and client layers
  (`drm_client*.c`, `drm_fbdev_*` where present), legacy non-atomic
  modeset helpers (`drm_crtc_helper.c`), dumb-buffer and lease/privacy
  layers (`drm_lease.c`, `drm_privacy_screen*.c`), writeback,
  panic/sysfs/debugfs surfaces (`drm_sysfs.c`, `drm_debugfs*.c`).
- **Auth/master and device registration** — `drm_auth.c` magic/master
  arbitration, `drm_drv.c` `drm_driver` registration, PCI/platform
  device matching, sysfs exposure.
- **The UAPI and internal headers as ABI** — `include/uapi/drm/`
  (34 files; `drm.h`'s 111 `DRM_IOCTL` defines and the per-driver
  headers) and `include/drm/` (165 files): they exist to mirror the
  ioctl channel's structs; with no channel there is nothing to
  mirror. Values that appear in declared KMS records are plain
  record fields, not UAPI structs.
- **Kconfig/Makefile build selection** for the core and every
  vendor driver (P8).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). No run on
Chris's field computer or Field OS is claimed. No payload residence
in the actual field is claimed — the local payload store is the
sandbox stand-in, named as such in `field_layer.py`. **No kernel
interop of any kind** is claimed: this build cannot register with,
talk to, or be loaded by a stock Linux kernel, cannot consume a
stock GEM handle, TTM placement, or dma-buf fd, and does not import
the stock kernel anywhere. **No display output** is claimed: KMS
connectors/CRTCs/planes are declared records, not driven hardware,
and no modeset reaches a screen.
