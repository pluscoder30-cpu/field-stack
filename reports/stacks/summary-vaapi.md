# Summary — VA-API (libva + Intel media driver) field teardown (wave 4)

Sources (both shallow clones, `--depth 1`, read-only inventory —
never executed, imported, built, or modified):
- `https://github.com/intel/libva` → `libva/`, HEAD `f052e98` — the surface (cloned in full).
- `https://github.com/intel/media-driver` → `intel-media-driver/`, HEAD `a3053f9` — the iHD implementation layer beneath it (inventoried by directory sizes + representative structure only; very large, not read broadly).

## Before / after

| | Bytes | Files |
|---|---|---|
| `libva/` (excl. `.git`) | 1,589,830 | 127 |
| `intel-media-driver/` (excl. `.git`) | 246,609,227 | 8,019 |
| **Stock total — combined** | **248,199,057** | **8,146** |
| Field build `vaapi-field/` | 23,546 | 5 |

Shrink factor: **10,541.0×** — stated plainly: almost all of that is
the Intel media driver not being carried at all (246,609,227 B of
per-generation codec kernels/media engines and the MOS layer), plus
libva's per-backend driver loading and DRM/display plumbing; the
field build is the libva surface (declared profiles/entrypoints,
configs/contexts as records, surfaces/buffers as payloads, picture
sequences as dispatch records) re-expressed over the shared field
layer, not VA-API in smaller form — and it contains no codec.

## Replaced

- `vaGetDisplay` + DRM/X11/Wayland/GLX plumbing → `core.get_display()`: the one field address space.
- `vaQueryConfigProfiles`/`vaQueryConfigEntrypoints` (chip probing via the backend) → `profiles.query_config_profiles/entrypoints`: a DECLARED record set — H264 (ConstrainedBaseline/Main/High), HEVC (Main/Main10), VP9 (Profile0/2), AV1 Profile0, JPEG Baseline, MPEG2 Main, None/VideoProc; VLD decode + EncSlice/EncSliceLP/EncPicture encode entrypoints as records. The codec set is data, not probed silicon.
- `vaCreateConfig`/`vaCreateContext` → `core.Config`/`core.Context`: landed records.
- `vaCreateSurfaces` (GPU-resident surfaces) → `core.Surface`: lands as a payload, declared width/height/format kept as its own encoding header.
- `vaCreateBuffer` → `core.Buffer`: lands as a payload, type as a name on the record.
- `vaBeginPicture`/`vaRenderPicture`/`vaEndPicture` (hardware submission) → `core.PictureDispatch`: one ordered dispatch record; the end step names the operation (decode/encode/videoproc) and lands a declared output payload whose contents are the caller-supplied decoded/encoded-frame **stand-in**.
- Shared layer copied byte-identical: `field_layer.py` md5 `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

The Intel media driver entire as an implementation (all codec
kernels/engines per generation, MOS layer, renderhal); all codec
implementations in any backend; per-backend drivers (iHD, i965,
nouveau, radeon, …) and the `dlopen` loading machinery; DRM/display
plumbing beneath libva (DRI2/DRI3, dmabuf, EGL/GLX/Wayland/X11);
protected-content paths; FEI/stats entrypoints; subpicture/image
APIs; trace; the C ABI and build systems. Full list in
`vaapi-field/README.md`.

## Checks — 35/35 PASS

`reports/stacks/checks/check_vaapi_field.py` / `.output.txt` —
imports only `vaapi_field`, expectations hand-computed/declared.
Covers declared profile/entrypoint enumeration, config rejection of
undeclared entrypoints, surface land/resolve round-trip with format
kept (NV12 and YUV420, no promotion), buffer payloads, a
begin/render/render/end picture record in order with buffers in
render order and its declared output stand-in resolvable, the encode
path naming encode, dispatch sanity hand-verified against
`int(address[:8], 16) % 356`, and the cross-process persistence gate.
One correction: the first run failed on `PictureDispatch.end`
reading entrypoint/profile off Context instead of its Config —
fixed in `core.py`, no check logic changed; recorded in the script
docstring. Second run 35/35.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over `vaapi-field/`:

- Benign hits only: `field_layer.py:143` — the verbatim shared
  layer's doc line contrasting stock dispatch (`cuda:0, mps, cpu`);
  the substring `mps` inside `json.dumps` in `core.py`; the substring
  `hip` inside the word `chip` in doc text/README. No silicon token
  in any code path.

## Pristine verification

`git -C libva status --porcelain` and
`git -C intel-media-driver status --porcelain` both return
**nothing** (0 lines each) — both pristine clones untouched.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock VA-API interop (no stock VADisplay,
surface, config, context, or buffer can be consumed; nothing talks
to a stock driver or GPU); **no actual decoding or encoding of any
bitstream** — a decode/encode record names the operation and lands
its declared output payload (caller-supplied stand-in); no display
output.
