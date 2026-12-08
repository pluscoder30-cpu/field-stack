# Teardown map — libdrm (pristine clone, read-only inventory)

Clone source: `https://gitlab.freedesktop.org/mesa/drm.git` (shallow
clone, `--depth 1` — GitLab, the canonical source, reached directly;
no mirror needed)
Clone: `libdrm/` — 2,804,336 bytes / 290 files (working tree excl.
`.git`). Untouched: verified at the end (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| `xf86drm.c` + `xf86drm.h` — ioctl core | 135,486 + 36,531 B | `drmIoctl()` wrapper (45 ioctl mentions in the .c), every public call is a `DRM_IOCTL_*` on an open device fd: version/unique/busid, maps, bufs, DMA, contexts, AGP, locks, GEM prime, syncobj | P1, P3, P6 |
| `xf86drmMode.c` + `xf86drmMode.h` — mode-setting (KMS) API | 44,748 + 15,538 B | `drmModeGetResources/GetConnector/GetCrtc/SetCrtc/AddFB/PageFlip/Atomic*` — all `DRM_IOCTL_MODE_*` against real display hardware | P1, P6 |
| GEM handle / buffer management + prime | in `xf86drm.h` (§ prime, `drmPrimeHandleToFD/FDToHandle`) + vendor `*_bo.c` | Small-integer handles naming buffers resident in kernel-managed VRAM; sharing is dma-buf fd passing between processes/devices | P4, P6 |
| Per-vendor wrapper libraries | amdgpu 177,586 B / 18 files; intel 557,580 B / 33; radeon 181,556 B / 21; nouveau 91,854 B / 18; etnaviv 63,587 B / 15; exynos 63,730 B / 9; tegra 37,011 B / 12; omap 20,432 B / 8; vc4 26,701 B / 4 | One wrapper library per GPU vendor/family, each with its own BO/CS/bufmgr code over the same core ioctls (`amdgpu_bo.c`, `intel_bufmgr_gem.c`, `radeon_bo_gem.c`, `nouveau/pushbuf.c`, …) | P1, P2, P9 |
| Device-node discovery & bus probing | in `xf86drm.c` (`drmOpen*`, `drmOpenDevice/Minor/ByBusid`, `drmGetDevices*`, `drmGetDeviceName`) | Opens `/dev/dri/card*`/`render*`, matches PCI bus IDs, waits for udev, probes version/busid by trial ioctl | P3 |
| UAPI headers `include/drm/` | 543,527 B / 21 files (`drm.h` 48,072 B with 111 `DRM_IOCTL` defines; `drm_mode.h` 47,922 B; `drm_fourcc.h` 78,466 B; per-driver: i915 62 ioctl defines, radeon 42, tegra 22, amdgpu 19, vc4 15, …) | C structs that mirror kernel ABI exactly so userspace can ioctl them; the header set *is* the kernel channel's contract | P1, P9 |
| Auth/master + syncobj/fence plumbing | in `xf86drm.c/h` (`drmAuthMagic`, `drmSetMaster/DropMaster`, `drmSyncobj*`) + `libsync.h` 3,462 B | Kernel permission arbitration (magic auth, DRM master) and hardware fence/sync-file timelines | P6, P10 |
| Internal helpers + build | `xf86drmHash.c` 6,079 B, `xf86drmSL.c` 7,631 B, `xf86drmRandom.c` 3,773 B, `xf86atomic.h`, meson/Android build files | Host hash/skip-list tables for handle bookkeeping; build probes/installs per-vendor sub-libraries | P8 |
| `tests/` (incl. `modetest`, `modeprint`, `proptest`, vendor tests) | 663,194 B / 88 files | Hardware-in-the-loop test programs that open real devices and modeset real displays | P3 |
| `man/`, `data/` (amdgpu ASIC ids) | 33,838 + 27,681 B | Man pages for the ioctl API; a PCI ASIC-id table — a silicon catalogue | P3 |

## Honest thickness note

libdrm is thinner than numpy and thicker than a file format: it is
almost entirely a *channel*, not a computation. Strip the device fd
and the ioctl ABI and there is no kernel left to talk to — the
library's whole reason to exist is that channel. What survives
honestly is the *surface vocabulary*: buffer objects (create, write,
read, share) and display topology (connectors, encoders, CRTCs,
planes, modes). The field conversion re-expresses exactly that
surface — buffers as landed payloads whose handle is their address,
display topology as declared records — and omits the channel, the
vendor wrappers, and the hardware plumbing by name. No hardware
modesetting and no kernel interop are claimed.

## Disposition

Replaced pieces and every omitted piece by name: the tables in
`libdrm-field/README.md`. Patterns carried: P1 (device dispatch —
fd/vendor routing), P2 (same BO/CS op re-implemented per vendor),
P3 (device-node/PCI/udev probing, ASIC-id table), P4 (host↔VRAM
transfer via GEM mmap / prime fd passing), P6 (GEM VRAM residency —
a handle is useless until the buffer is resident in kernel-managed
VRAM), P8 (per-vendor build/packaging), P9 (vendor HAL wrappers),
P10 (syncobj/fence timelines bound to hardware execution topology).
P5/P7 are not materially present: libdrm has no dtype/kernel registry
or type-promotion machinery of its own.
