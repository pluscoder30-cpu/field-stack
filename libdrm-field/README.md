# libdrm — field conversion

The stock userspace DRM library (mesa/drm), with its kernel-device
channel removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as payloads land,
resolution by 256-bit field address (see
`libdrm_field/field_layer.py`, byte-identical shared layer, md5
`af47ed2880e183568b3e55eee7ac6323`).

## What is ported

- **Buffer objects** (`buffers.BufferObject` / `create_buffer`): a
  buffer lands as a field payload; its handle **is** its field
  address. `read`/`map` = resolve by address; `write` lands a new
  payload and returns the new handle. No GEM handle table, no VRAM
  residency.
- **Prime sharing** (`export_prime` / `import_prime`): sharing a
  buffer between two records in the one space by sharing its address.
  No dma-buf fd passing.
- **Display-plane records** (`display.declare_display` /
  `DisplayRecord`): connectors, encoders, CRTCs and planes as declared
  records landed in the space and enumerated back by address
  (`resources()`, `connectors()`, `encoders()`, `crtcs()`,
  `planes()`, `get_connector()`, `get_crtc()`). Records only.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `xf86drm.c` ioctl core (`drmIoctl`, `DRM_IOCTL_*` wrappers, open device fd) | Field landing/resolution (`FieldAddressSpace.land/resolve`); there is no fd and no kernel channel |
| GEM handle / buffer management (`xf86drm.h` GEM + prime, vendor `*_bo.c`) | `buffers.BufferObject`: handle = 256-bit field address of the landed payload |
| `drmPrimeHandleToFD` / `drmPrimeFDToHandle` (dma-buf fd passing) | `export_prime` / `import_prime`: address sharing between records in the one space |
| `xf86drmMode.c/h` mode-setting API (GETRESOURCES / GETCONNECTOR / SETCRTC ioctls) | `display.DisplayRecord`: declared connector/encoder/CRTC/plane records enumerated from their field address |
| Device-node discovery / bus probing (`drmOpen*`, `drmGetDevices*`, PCI bus-id matching, udev wait) | Nothing to discover: the constitution is declared (356 units); dispatch is by address (`dispatch_unit`) |
| Per-vendor wrapper libraries (`amdgpu/`, `intel/`, `nouveau/`, `radeon/`, `etnaviv/`, `exynos/`, `omap/`, `tegra/`, `vc4/`) | One implementation over resolved payloads; no vendor HAL (P1/P9) |

## Omitted by name (no silent skips)

- **All ioctls and the kernel channel itself** — every
  `DRM_IOCTL_*` in `xf86drm.c`/`xf86drmMode.c` and in
  `include/drm/*.h` (111 `DRM_IOCTL` defines in `drm.h` alone, plus
  per-driver headers: i915 62, radeon 42, tegra 22, amdgpu 19, etc.),
  the `drmIoctl()` retry wrapper, and the open-fd device model.
- **The UAPI headers under `include/drm/`** (`drm.h`, `drm_mode.h`,
  `drm_fourcc.h`, `drm_sarea.h`, and the per-driver `*_drm.h` files) —
  they mirror kernel structs for the ioctl channel; with no channel
  there is nothing for them to mirror. Fourcc/mode values that appear
  in declared display records are plain record fields, not UAPI structs.
- **Vendor wrapper libraries by name**: `libdrm_amdgpu`
  (`amdgpu/`), `libdrm_intel` (`intel/`, incl. `intel_bufmgr_gem.c`),
  `libdrm_nouveau` (`nouveau/`), `libdrm_radeon` (`radeon/`),
  `libdrm_etnaviv` (`etnaviv/`), `libdrm_exynos` (`exynos/`),
  `libdrm_omap` (`omap/`), `libdrm_tegra` (`tegra/`), and the `vc4/`
  packet/QPU headers. None are ported.
- **Device-node discovery and bus probing**: `drmOpen`,
  `drmOpenByBusid`, `drmOpenByName`, `drmGetDevices`/`drmGetDevice`,
  `/dev/dri/card*`/`render*` node naming, PCI bus-id matching, sysfs/
  udev waiting, and `drmGetBusid`/`drmGetVersion` probing.
- **Auth / master machinery**: `drmAuthMagic`, `drmSetMaster`,
  `drmDropMaster`, `drmGetMagic`, and the kernel permission model
  behind them — there is no kernel device to be master of.
- **Syncobj / fence hardware plumbing**: `drmSyncobj*`
  (create/destroy/wait/signal/timeline/eventfd), `libsync.h`
  sync-file / fence fd handling — not ported, not even as records;
  no hardware timeline exists in the declared surface.
- **Command submission, contexts, DMA/AGP, scatter-gather, locks**:
  the vendor CS/bufmgr code and the legacy `DRM_IOCTL_ADD_CTX`,
  `ADD_MAP`, `ADD_BUFS`, `DMA`, `AGP_*`, `LOCK`/`UNLOCK` wrappers in
  `xf86drm.c`.
- **Atomic modesetting, page-flip / vblank events, cursor ioctls,
  property ioctls** in `xf86drmMode.c` (`drmModeAtomic*`,
  `drmModePageFlip`, `drmModeSetCursor*`, `drmModeObjectSetProperty`,
  …) — the display surface is ported as declared records only.
- **`xf86drmHash.c`, `xf86drmSL.c`, `xf86drmRandom.c`** internal
  hash/skip-list/random helpers, the meson/Android build system,
  `man/`, `data/` (amdgpu ids), and `tests/` (incl. `modetest`,
  `modeprint`, `proptest`) — not part of the ported surface.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). No run on
Chris's field computer or Field OS is claimed. No payload residence
in the actual field is claimed — the local payload store is the
sandbox stand-in, named as such in `field_layer.py`. No hardware
modesetting is claimed: display connectors/CRTCs/planes are declared
records, not driven hardware. No stock libdrm / kernel DRM interop
is claimed: this build cannot talk to a stock kernel DRM device,
cannot consume a stock GEM handle or dma-buf fd, and does not import
the stock library anywhere.
