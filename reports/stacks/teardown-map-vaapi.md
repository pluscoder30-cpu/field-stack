# Teardown map — VA-API: libva (surface) + Intel media driver (implementation)

Clone sources (both shallow, `--depth 1`, read-only inventory, never
executed/imported/built/modified):
- `https://github.com/intel/libva` → `libva/` — HEAD `f052e98`,
  **1,589,830 bytes / 127 files** (working tree excl. `.git`).
- `https://github.com/intel/media-driver` → `intel-media-driver/` —
  HEAD `a3053f9`, **246,609,227 bytes / 8,019 files**.
- **Combined: 248,199,057 bytes / 8,146 files.**

## libva — the surface (inventoried in full)

| Part | Size | What binds it to silicon |
|---|---|---|
| `va/va.h` | 219,447 B | The whole public API in one header: display, config, context, surface, buffer, picture calls; `VAProfile*` (42 profiles incl. H264/HEVC/VP9/AV1/VVC/JPEG/MPEG2/VC1) and `VAEntrypoint*` (VLD=decode, IDCT, IZZ, MoComp, Deblocking, EncSlice, EncPicture, EncSliceLP, VideoProc, FEI, Stats, Protected*) enums — every entrypoint names a stage of fixed-function hardware |
| `va/va.c` | 70,352 B | Core + driver loading: `va_openDriver` `dlopen`s `<driver>_drv_video.so` from `LIBVA_DRIVERS_PATH`/`VA_DRIVERS_PATH` (P1/P9); `vaInitialize` asks the backend what exists |
| `va/va_backend.h` | 21,761 B | The backend vtable every vendor driver implements (iHD, i965, nouveau, radeon…) — the HAL-swap point (P9) |
| Per-codec headers `va_dec_*.h` / `va_enc_*.h` / `va_fei*.h` (AV1, HEVC, VVC, H264, VP8/VP9, JPEG, MPEG2) | ~285 KB combined | Bitstream parameter/slice buffer structures per codec — the exact data the hardware engines consume (P10 submission payloads) |
| `va/va_vpp.h` | 65,619 B | Video-processing filter/pipeline caps — hardware VPP engine surface |
| `va/va_prot.h` + `va_backend_prot.h` | 23,276 B | Protected-content (DRM/TEE) paths bound to hardware trust zones |
| Display plumbing `va/drm/` (21,872 B), `va/x11/` (79,296 B), `va/wayland/` (85,151 B), `va/glx/` (50,990 B), `va/va_egl.h`, `va/va_x11.h`, `va_drmcommon.h` | ~250 KB | One `vaGetDisplay*` variant per windowing/DRM stack; surfaces shared with display hardware via DRI2/DRI3/dmabuf (P4/P6) |
| `va/va_trace.c/.h` | 362,704 B | Tracing of hardware submissions |
| Rest (`va_str`, compat, win32/android headers, meson/autotools, docs) | remainder | Build-time platform selection (P8) |

Pattern evidence (libva): **P1** per-vendor backend selected by name
at runtime; **P2/P3** `vaQueryConfigProfiles`/`Entrypoints` probe the
loaded driver for what this chip generation implements — the same API
call returns different sets per silicon; **P6** surfaces are
GPU-memory-resident objects (`VASurfaceID`) that must exist before
any picture call; **P9** `va_backend.h` vtable; **P10**
`vaRenderPicture` submits typed buffers to the hardware engine.

## Intel media driver — the implementation (inventory by size + representative structure only; very large, not read broadly)

| Part | Size | What it is |
|---|---|---|
| `media_driver/` | 175,839,105 B | The iHD driver proper |
| `media_driver/agnostic/` | 165,454,662 B | Per-generation trees: `gen8` (10,664,253 B), `gen9` family (~38 MB across skl/kbl/bxt/cml/cmpv/glk), `gen11` + `gen11_icllp` (29,286,712 B), `gen12` + `gen12_tgllp` (42,289,361 B), `Xe_M` (27,592,732 B), `Xe_R`, `g12`; each generation carries its own `codec/`, `vp/`, `renderhal/`, `hw/`, `media_interfaces/` subtrees — the same codecs re-implemented per chip generation (P2 at driver scale) |
| `media_softlet/` | 65,400,289 B | The newer softlet tree (59,932,058 B under `agnostic/`: Xe_M_plus/Xe2/Xe3 generations) + Linux glue (5,281,371 B) — codec/media engines rewritten again for Xe2/Xe3 |
| `media_driver/agnostic/common/` | 11,916,181 B | Shared codec/HAL/MOS-adjacent common code (`codec/`, `hw/`, `os/`, `renderhal/`, `shared/`, `vp/`, `cm/`) |
| `media_driver/linux/` | 5,204,008 B | Linux OS glue per generation (gen8–gen12, Xe_M): GEM/TTM buffer submission, DRM ioctls |
| `media_common/` + `cmrtlib/` + rest | ~5.4 MB | Shared headers, compute-runtime library, build/docs |

Representative structure (sampled, not read broadly): every
generation directory repeats the same shape — `codec/` (per-codec
decode/encode HALs + kernels for that generation's fixed-function
engines), `vp/`, `renderhal/`, `hw/` (engine command submission),
`media_interfaces/` (the per-generation capability tables libva's
profile queries ultimately read). The MOS layer (Media Operating
System abstraction, under `common/os/` and the softlet OS trees) is
the driver's own HAL over the kernel DRM interface (P9/P10).

## Honest thickness note

This stack's "compute" is **fixed-function hardware**, and that
changes what a surface conversion can mean. A CPU/GPU library's ops
are algorithms that can in principle be re-expressed; a VA-API
decode is not an algorithm in libva at all — it is a *submission
protocol* to a dedicated media engine whose behaviour lives in the
chip (and, driver-side, in 246 MB of per-generation kernels/HALs).
So the field build converts the **protocol surface honestly and
nothing more**: profiles/entrypoints become declared records,
surfaces/buffers land as payloads, and a picture sequence becomes an
ordered dispatch record whose decode/encode step *names* the
operation and lands a caller-supplied stand-in output payload. No
codec work is claimed, ported, or implied — claiming a "field
decoder" from this conversion would be inventing the one thing the
stack never contained in software.

## Disposition

Replaced / omitted-by-name tables: `vaapi-field/README.md`. The media
driver entire is omitted as an implementation; libva's surface is
re-expressed in `vaapi_field/` (profiles, core).
