# Summary — libdrm field teardown (wave 1)

Source: `https://gitlab.freedesktop.org/mesa/drm.git` (shallow clone
`--depth 1` into `libdrm/`, read-only inventory only — never modified,
executed, or imported). GitLab, the canonical source, was reached
directly; no GitHub mirror was needed. (One clone attempt was
interrupted by a service restart and discarded; the successful clone
is the one measured.)

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `libdrm/` (working tree excl. `.git`) | 2,804,336 | 290 |
| Field build `libdrm-field/` | 20,213 | 5 |

Shrink factor: **138.7×** — stated plainly: most of that is the
kernel channel itself (ioctl core, UAPI headers, nine vendor wrapper
libraries, and the hardware test tree) not being carried at all; the
field build re-expresses only the buffer-object and display-record
surface, not the whole library in smaller form.

## Replaced

- The ioctl core (`xf86drm.c/h`) → field landing/resolution; no fd,
  no kernel channel.
- GEM handles / VRAM residency → `BufferObject`: a buffer lands as a
  field payload and its handle is its 256-bit field address;
  map/unmap = resolve; write lands a new payload/new handle.
- Prime fd passing (`drmPrimeHandleToFD/FDToHandle`) → address
  sharing between records in the one space (`export_prime` /
  `import_prime`), no fd.
- `xf86drmMode` hardware enumeration/modesetting → declared
  display-plane records (connectors/encoders/CRTCs/planes/modes)
  enumerated from their field address. Records only.
- Device-node/PCI/udev probing → declared 356-unit constitution,
  dispatch by address.

## Omitted by name

All ioctls and the kernel channel itself; the UAPI headers under
`include/drm/` (incl. per-driver `*_drm.h`); vendor wrappers by name
— libdrm_amdgpu, libdrm_intel, libdrm_nouveau, libdrm_radeon,
libdrm_etnaviv, libdrm_exynos, libdrm_omap, libdrm_tegra, and the
vc4 headers; device-node discovery and bus probing; auth/master
machinery (`drmAuthMagic`, `drmSetMaster/DropMaster`); syncobj/fence
hardware plumbing (`drmSyncobj*`, `libsync.h`) — not ported even as
records; command submission/contexts/DMA/AGP/locks; atomic
modesetting, page-flip/vblank, cursor and property ioctls;
`xf86drmHash/SL/Random` helpers, the build system, `man/`, `data/`,
and `tests/`. Full list in `libdrm-field/README.md`.

## Checks — 29/29 PASS

`reports/stacks/checks/check_libdrm_field.py` / `.output.txt` —
imports only `libdrm_field`, expected values hand-computed. Covers
buffer create/write/read round-trip by handle-address, prime share
between two records, display-plane enumeration against declared
values, dispatch sanity (within the 356), and the cross-process
persistence gate. First run passed 29/29; no corrections needed.

## Pristine verification

`find libdrm -newer reports/stacks/.clone-marker-libdrm -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched. Shared layer verified:
`libdrm_field/field_layer.py` md5
`af47ed2880e183568b3e55eee7ac6323`, byte-identical copy.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no hardware modesetting; no stock libdrm/kernel
DRM interop.
