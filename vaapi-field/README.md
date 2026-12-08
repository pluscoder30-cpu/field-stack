# VA-API (libva) — field conversion

Stock VA-API is a thin API over thick silicon: the whole API exists to
reach fixed-function media hardware. `vaGetDisplay` opens a connection
to a display/DRM device, `vaQueryConfigProfiles` asks the loaded
backend driver what the chip implements, surfaces live in GPU memory,
and `vaBeginPicture`/`vaRenderPicture`/`vaEndPicture` submit buffers
to a hardware decode/encode engine. Underneath, the Intel media driver
(iHD) is 246 MB of per-generation codec kernels and media engines.

This field version re-expresses the libva surface over Chris Ayotte's
shared field layer (`field_layer.py`, copied byte-identical, md5
`af47ed2880e183568b3e55eee7ac6323`): one holographic address space,
payloads assigned a 256-bit hash address as they land, resolution =
one hash lookup, 24 KB/TB address spacing, dispatch by address across
the 356-unit constitution (4+96+256), registry persists.

**What a "decode" is here, exactly:** a dispatch record that *names*
the decode operation and lands a declared output payload. The output
payload's contents are supplied by the caller as the decoded-frame
stand-in. No bitstream is decoded or encoded anywhere in this package.

## Replaced

| Stock piece | Field replacement |
|---|---|
| `vaGetDisplay` / DRM, X11, Wayland, GLX, EGL display plumbing (`va/va.c`, `va/drm/`, `va/x11/`, `va/wayland/`, `va/glx/`) | `core.get_display()` — the one field address space |
| Per-backend driver loading (`va_openDriver`: `dlopen` of `<driver>_drv_video.so` from `LIBVA_DRIVERS_PATH`; backends iHD, i965, nouveau, radeon, etc.) | Nothing to load: the constitution is declared (356 units), the build is pure Python and loads identically everywhere |
| `vaQueryConfigProfiles` / `vaQueryConfigEntrypoints` probing the chip via the backend | `profiles.query_config_profiles/entrypoints` — a DECLARED record set (`profiles.DECLARED_PROFILES`: H264/HEVC/VP9/AV1/JPEG/MPEG2 profiles, VLD decode + EncSlice/EncSliceLP/EncPicture encode + VideoProc entrypoints as records). The codec set is data, not probed silicon |
| `vaCreateConfig` / `vaCreateContext` | `core.Config` / `core.Context` — landed records naming profile, entrypoint, dimensions, surface addresses |
| `vaCreateSurfaces` — surfaces resident in GPU memory | `core.Surface` — lands as a payload; declared width/height/format kept as its own encoding header, never promoted |
| `vaCreateBuffer` / `vaMapBuffer` — buffers submitted to hardware engines | `core.Buffer` — lands as a payload; buffer type is a name on the record |
| `vaBeginPicture`/`vaRenderPicture`/`vaEndPicture` — submission to a fixed-function engine | `core.PictureDispatch` — one ordered dispatch record (begin → renders in order → end); the end step names the operation and lands the caller-supplied output stand-in payload |
| Backend interface `va/va_backend.h` (the vtable every vendor driver implements) | No vtable: one implementation per surface operation, over resolved payloads |

## Omitted by name

- **The Intel media driver entire, as an implementation** (`intel-media-driver/`, 246,609,227 B): per-generation codec kernels/media engines (gen8–gen12, Xe_M/Xe_R, Xe2/Xe3 softlet trees), the MOS (Media OS) layer, renderhal, per-codec HALs. It is inventoried in the teardown map, not carried.
- All codec kernels/engines in any backend — no H.264/HEVC/VP9/AV1/JPEG/MPEG2 decode or encode implementation exists here.
- Per-backend drivers (iHD, i965, nouveau, radeon, virtio-gpu, …) and the `dlopen` driver-loading machinery.
- DRM/display plumbing beneath libva (`va/drm/`, `va/x11/`, `va/wayland/`, `va/glx/`, `va/va_egl.h`, DRI2/DRI3, dmabuf import/export, `vaExportSurfaceHandle`).
- Protected-content paths (`va/va_prot.h`, `va_backend_prot.h`, `VAProfileProtected`, `VAEntrypointProtectedContent`/`ProtectedTEEComm`, protected sessions).
- FEI / stats entrypoints (`va/va_fei*.h`, `VAEntrypointFEI`, `VAEntrypointStats`), subpicture/image APIs (`vaCreateImage`, `vaCreateSubpicture`, …), video-processing filter/pipeline caps beyond the single declared `VideoProc` entrypoint record, trace (`va_trace.*`), and the C ABI itself (headers as ABI, `.syms`/`.def` export lists, meson/autotools build).

## What is NOT claimed

- No run on Chris's field computer / Field OS.
- No payload residence in the actual field (the local payload store is a stand-in, named as one in `field_layer.py`).
- No stock VA-API interop: no stock `VADisplay`, `VASurfaceID`, config, context, or buffer can be consumed, and nothing here talks to a stock driver or GPU.
- **NO actual decoding or encoding of any bitstream.** A "decode"/"encode" record names the operation and lands its declared output payload, whose contents are the caller-supplied stand-in. No codec is implemented.
- No display output: nothing is presented to a screen.
