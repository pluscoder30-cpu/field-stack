# Teardown map — kernel DRM subsystem (pristine sparse clone, read-only inventory)

Clone source: `https://github.com/torvalds/linux` — **sparse +
shallow checkout** (`git clone --depth 1 --filter=blob:none --sparse`,
then `git sparse-checkout set drivers/gpu/drm include/drm
include/uapi/drm`), HEAD `36727e33dc6a7655d52370afb22696a0b418d70c`.
**Scope lock: the DRM core surface only** — `drivers/gpu/drm`,
`include/drm`, `include/uapi/drm`. NOT the whole kernel. Per-vendor
driver subdirectories are inventoried as a class, by size, not read
file-by-file. `drivers/dma-buf/` (dma-fence) is **outside the sparse
set** — noted as adjacent below, scope not expanded. Untouched:
verified at the end (see summary).

**Pairing with wave 1:** this is the kernel side of the same DRM
interface whose userspace side, libdrm, was converted in wave 1
(`reports/stacks/teardown-map-libdrm.md`, `libdrm-field/`). Stock,
the two halves meet only through the ioctl channel on an open
`/dev/dri/card*` fd. In the field there is no kernel and no
userspace — one space — and the pairing is by address: a GEM handle
established by wave 1's libdrm-field *is* the field address this
wave's kernel-side GEM object resolves by (checked by address
equality in `check_kernel_drm_field.py`, restating the address
rather than importing libdrm_field).

## Before — the DRM subsystem scope of a sparse linux checkout (excl. `.git`)

| Area | Bytes | Files |
|---|---|---|
| `drivers/gpu/drm/` | 647,518,622 | 8,282 |
| `include/drm/` | 1,504,100 | 165 |
| `include/uapi/drm/` | 970,196 | 34 |
| **Total (DRM scope only)** | **649,992,918** | **8,481** |

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| GEM object machinery — top-level `drm_gem.c` (48,514 B), `drm_gem_*.c/h` helpers (shmem/vram/dma/TTM helpers), `drm_prime.c` (32,816 B), `drm_vma_manager.c`, `drm_mm.c`; GEM family total | 237,434 B (top-level family) | Buffer objects resident in kernel-managed VRAM/GTT, named by small-integer handles per open file, shared by dma-buf fd passing (`drm_prime.c`); residency is a precondition of use | P1, P4, P6 |
| TTM — `drivers/gpu/drm/ttm/` (`ttm_bo.c`, `ttm_tt.c`, `ttm_pool.c`, `ttm_resource.c`, `ttm_range_manager.c`, `ttm_sys_manager.c`, `ttm_device.c`, …) + `include/drm/ttm/ttm_placement.h` (3,435 B) | 327,360 B / 30 files | **Placement IS the kernel side's whole memory model**: every object lives in a placement domain (VRAM / GTT / system), with validation, migration and eviction machinery moving it between silicon memory tiers | P1, P4, P6 |
| The ioctl channel — `drm_ioctl.c` (31,076 B) + `drm_ioc32.c` (11,402 B compat) | 42,478 B | The kernel/userspace split itself: a table of `DRM_IOCTL_*` handlers copied to/from userspace structs on an open fd — a silicon-era boundary (privilege split + ABI compat, incl. 32-bit compat translation) | P1, P9 |
| KMS core — `drm_atomic.c` (72,676 B), `drm_atomic_helper.c` (131,170 B), `drm_atomic_uapi.c`, `drm_atomic_state_helper.c`, `drm_connector.c` (134,567 B), `drm_crtc.c`, `drm_plane.c` (57,891 B), `drm_encoder.c`, `drm_bridge.c`, `drm_mode_config.c`, `drm_modes.c`, `drm_mode_object.c`, `drm_property.c`, `drm_framebuffer.c`, `drm_blend.c`, `drm_color_mgmt.c`, `drm_modeset_lock.c`, `drm_probe_helper.c`, `drm_edid.c` | 1,125,492 B (named subset) | Hardware state machines: connectors/CRTCs/planes/encoders probed from real display hardware (EDID), atomic check/commit phases staged against hardware and swapped at vblank | P1, P3, P6 |
| Syncobj — `drm_syncobj.c` | 46,526 B | Timeline sync objects whose points signal when hardware work completes; waits block on hardware execution | P10 |
| dma-fence — `drivers/dma-buf/dma-fence*` | **adjacent, outside the sparse set (not measured)** | Fence objects bound to hardware timelines/queues; the DRM core consumes them via syncobj and the scheduler. Named here honestly as adjacent — scope was not expanded to measure or read it | P10 |
| GPU scheduler — `drivers/gpu/drm/scheduler/` (`sched_main.c`, `sched_entity.c`, `sched_fence.c`, `sched_rq.c`) | 157,294 B | Entity/run-queue scheduling of jobs onto hardware queues, with its own fence layer signalling hardware completion | P10 |
| Driver core / registration — `drm_drv.c` (37,041 B), `drm_file.c` (31,452 B), `drm_auth.c`, `drm_sysfs.c`, `drm_debugfs*.c`, plus the remaining top-level core (108 files total) | 2,648,705 B (all top-level files) | `drm_driver` registration per device, per-open-file state, auth/master arbitration, sysfs/debugfs exposure of hardware state | P1, P3, P9 |
| Per-vendor drivers, as a class — subdirectories of `drivers/gpu/drm/` (all subdirs together 644,869,917 B) | by family: `amd/` 588,073,432 B / 3,074 files (of which `amd/include/` register headers alone 540,402,602 B; `amd/amdgpu/` 13,291,837 B), `i915/` 12,308,650 B / 916, `xe/` 4,397,713 B / 564, `nouveau/` 7,098,443 B / 1,308, `radeon/` 6,680,325 B / 213, `msm/` 4,784,599 B / 293, `vmwgfx/` 1,323,623 B, `imagination/` 1,202,017 B, `vc4/` 825,611 B, `omapdrm/` 791,044 B, `tegra/` 695,360 B, plus panel/bridge/display helpers and ~30 smaller families (`bridge/` 2,146,734 B, `panel/` 2,470,846 B, `display/` 630,794 B, …) | One full driver per GPU/display vendor-family, each re-implementing GEM/TTM/KMS integration, register programming and hardware init over the same core — inventoried by size only, not read file-by-file | P1, P2, P9 |
| Internal headers — `include/drm/` | 1,504,100 B / 165 files | The kernel-internal contract for the above (`drm_gem.h` 20,839 B, `drm_atomic.h` 52,473 B, `ttm/` placement/resource headers, per-vendor header subdirs) | P1, P9 |
| UAPI headers — `include/uapi/drm/` | 970,196 B / 34 files | C structs mirroring the ioctl ABI exactly (`drm.h` with 111 `DRM_IOCTL` defines; per-driver: i915 62, radeon 42, tegra 22, amdgpu 22, vc4 15, nouveau/msm/panfrost/pvr/v3d 14 each, …) — the userspace half of the channel contract wave 1 inventoried from the other side | P1, P9 |

## Honest thickness note

This is the thickest "library" converted so far, and most of its
bulk is not core at all: 588 of 648 MB under `drivers/gpu/drm/` is
the `amd/` family, and 540 MB of that is generated register-header
bulk under `amd/include/` — silicon description, not logic. The DRM
core proper (top-level files) is 2,648,705 B. Even that core is
almost entirely *machinery around hardware*: placement/migration
between memory tiers, an ioctl boundary, state machines for display
hardware, fences bound to hardware timelines. Strip the hardware
and the boundary and what survives honestly is the surface
vocabulary the kernel side shares with wave 1's userspace side:
GEM objects, KMS objects, atomic property sets, and ordering
points. The field conversion re-expresses exactly that surface —
and omits the placement machinery, the channel, the scheduler, and
every vendor driver by name. No kernel interop and no display
output are claimed.

## Disposition

Replaced pieces and every omitted piece by name: the tables in
`kernel-drm-field/README.md`. Patterns carried: P1 (device dispatch
— per-device driver registration, placement domains), P2 (the same
GEM/KMS integration re-implemented per vendor driver), P3 (hardware
probing — EDID/connector probe helpers, driver/device matching),
P4 (host↔VRAM/GTT transfer and migration — TTM validation/eviction,
GEM mmap, prime fd passing), P6 (GEM residency under TTM placement
— an object is usable only in the domain it is resident in), P8
(Kconfig/Makefile per-driver build selection), P9 (per-vendor
drivers as the HAL layer over the core), P10 (syncobj/dma-fence/
scheduler timelines bound to hardware execution topology). P5/P7
are not materially present: the kernel DRM has no dtype/kernel
registry or unified-type promotion machinery of its own (fourcc
format codes are record values, not a promotion system).
