# Mesa — field conversion (the Gallium core, converted once)

The stock Mesa graphics stack, with its silicon layer removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as payloads land, resolution by 256-bit
field address (see `mesa_field/field_layer.py`, byte-identical
shared layer, md5 `af47ed2880e183568b3e55eee7ac6323`).

Per the approved scope lock, the **Gallium core is converted once**;
the per-driver work (Intel iris/ANV, AMD radeonsi/RADV, Panfrost,
Freedreno, and the rest of the driver zoo) is **mapped** in
`../reports/stacks/teardown-map-mesa.md`, not separately built. In
this build there is one space: a resource lands once; there is no
winsys and no per-driver anything.

## What is ported — the Gallium surface, re-expressed once

- **Screen** (`screen.FieldScreen` / `create_screen`): one screen
  record. Caps/queries (`get_param`, `caps`) return the **declared
  constitution** — 356 field units (4 field GPUs + 96 field cores +
  256 aux units), 256-bit addressing, 24 KB address spacing per TB —
  never probed from any host or hardware. `is_format_supported`
  answers whether a format can be recorded as a payload encoding.
- **Context** (`context.FieldContext` / `create_context`): a context
  record landed in the space, holding the registered operations.
- **Resources** (`resources.create_buffer` / `create_texture` /
  `Resource`): a buffer or texture lands as a payload whose handle
  **is** its field address. The requested pipe_format is recorded in
  the payload's own header as its encoding and kept end to end —
  never translated, never promoted. Texture size is computed from
  the recorded format's byte width.
- **Transfers** (`transfer_map` / `transfer_unmap`): map = resolve
  by address; unmap = land. A modified transfer lands as a new
  payload with a new address; the original is unchanged. No staging
  boxes, no transfer objects in a driver.
- **Fences** (`FieldContext.create_fence` / `flush`): ordering
  records landed with a monotonic sequence number per context.
  Ordering is read from the records; there is no hardware timeline.
- **Draws** (`FieldContext.draw`): a **dispatch record** — op name,
  input address, output address, input format, and the field unit
  the dispatch resolves to across the 356 units — applying a
  registered Python operation over the landed resource and landing
  the result as a new resource. Records only: **no rasterization,
  no rendering output of any kind**.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `pipe_screen` per driver + runtime caps probing (`p_screen.h` `get_param`/`is_format_supported`) | `screen.FieldScreen`: caps are the declared constitution (356 units, 256-bit, 24 KB/TB), returned, never probed (P3) |
| The pipe interface as a per-driver vtable (`src/gallium/include/pipe/`) | One implementation of the surface over resolved payloads — there is no second driver for a vtable to select (P1) |
| Per-driver resource layers + VRAM/GTT residency (`pipe_resource` in every driver) | `resources.Resource`: lands once in the one space; handle = field address (P6) |
| Winsys layer (`src/gallium/winsys/`, one binding per kernel driver, over libdrm) | Nothing: no kernel driver, no fd, no command submission. Landing is the placement (P4) |
| `transfer_map`/`transfer_unmap` staging boxes in each driver | `transfer_map` = resolve, `transfer_unmap` = land (P4) |
| Format translation/conversion tables (`u_format.yaml/.c`, ISL, `ac_formats`, fdl) | The format is recorded as the payload's own encoding in its header and read from there; no table, no conversion, no promotion (P7) |
| Hardware fences / engine timelines in each winsys | `context.Fence`: ordering records with monotonic sequence numbers (P10) |
| `draw_vbo` → per-driver command buffers → GPU engines | `FieldContext.draw`: a dispatch record applying a registered Python op over a resolved payload; dispatch by address across the 356 units (P1/P10) |

## Omitted by name (no silent skips)

- **State trackers / frontends by name**: the classic GL state
  tracker (`src/mesa/state_tracker/`, `st_atom_*`, `st_*_to_nir`),
  the GL core above it (`src/mesa/main/`, `src/mesa/glapi/` dispatch
  table, `vbo/`, `program/`), and the Gallium frontends — `dri`,
  `wgl`, `hgl`, `va` (VA-API), `rusticl` (OpenCL), `lavapipe`,
  `mediafoundation`, `torx`, `teflon`. No API is translated into
  pipe calls here; the surface is the pipe surface itself.
- **The compiler stack, whole**: NIR (`src/compiler/nir/`), the
  GLSL compiler (`src/compiler/glsl/`), SPIR-V→NIR
  (`src/compiler/spirv/`), `glsl_types`, `isaspec`, `clc`/`libcl`,
  and Gallium's TGSI path (`auxiliary/tgsi/`, `translate/`). No
  shader is compiled to anything; a "draw" applies a registered
  Python operation, named as the sandbox stand-in it is.
- **Every per-driver backend, by family** (mapped in the teardown
  map, not built — scope lock):
  - **Intel**: iris (`src/gallium/drivers/iris/`), ANV + ANV-hasvk
    (`src/intel/vulkan/`, `vulkan_hasvk/`), the brw compiler
    (`src/intel/compiler/`), ISL, blorp, genxml, `src/intel/perf/`,
    and the iris/i915 winsys.
  - **AMD**: radeonsi (`src/gallium/drivers/radeonsi/`) plus legacy
    r600/r300, RADV (`src/amd/vulkan/`), ACO (`src/amd/compiler/`)
    and the AMD LLVM path, `ac_formats`/addrlib/registers/packets/
    vpelib, and the amdgpu/radeon winsys.
  - **Panfrost**: the Gallium panfrost driver, PanVK
    (`src/panfrost/vulkan/`), the bifrost/valhall compiler
    (`src/panfrost/compiler/`), genxml, lib/libpan, and the panfrost
    winsys.
  - **Freedreno**: the Gallium freedreno driver, TU/Turnip
    (`src/freedreno/vulkan/`), the ir3 compiler, registers/fdl/drm,
    and the freedreno winsys.
  - **The rest of the zoo**: nouveau (Gallium + `src/nouveau/`),
    zink, svga, d3d12, crocus, i915, etnaviv, lima, vc4, v3d, virgl,
    asahi, tegra, rocket, earthqaic, ethosu, and the out-of-Gallium
    vendor trees (`src/asahi/`, `src/broadcom/`, `src/etnaviv/`,
    `src/imagination/`, `src/gfxstream/`, `src/microsoft/`,
    `src/virtio/`, `src/kosmickrisp/`).
- **The Vulkan drivers as implementations** (ANV, RADV, PanVK, TU,
  lavapipe): they are the ICDs wave 1's loader dispatches into;
  as implementations they are per-vendor codegen + winsys + runtime,
  omitted with their families. The shared Vulkan substrate
  (`src/vulkan/runtime/`, `wsi/`, `registry/`) goes with them.
- **softpipe and llvmpipe as implementations**
  (`src/gallium/drivers/softpipe/`, `llvmpipe/`): complete CPU
  rasterizers implementing the pipe interface. softpipe's role as
  the readable reference for the pipe surface informed this build's
  shape; neither implementation is ported, and no rasterizer of
  any kind is included.
- **Winsys, entire** (`src/gallium/winsys/` — amdgpu, radeon,
  svga, virgl, nouveau, i915, iris, panfrost, freedreno, kmsro,
  sw, …): every kernel-driver binding, GEM/dma-buf import/export,
  and command-submission path.
- **Format translation tables**: `u_format.yaml` + the generated
  `pipe_format` machinery and per-format convert/pack/unpack code
  in `auxiliary/util/`, and every per-vendor format/layout table
  (ISL, `ac_formats`, Panfrost lib, Freedreno fdl). Formats beyond
  the declared recording set in `screen.FORMAT_BPP` are not
  recorded by this build, and no format is ever converted to
  another.
- **Gallium auxiliary machinery**: the draw module, gallivm/LLVM
  JIT plumbing, `cso_cache`, `pipebuffer`, the HUD, `pipe-loader`
  driver discovery/`dlopen`, and `src/loader/` PCI-id probing.
- **Platform front doors**: EGL (`src/egl/`), GLX (`src/glx/`),
  GBM (`src/gbm/`), WSI everywhere, and the meson per-driver
  build matrix (P8).

## What is NOT claimed

No run on Chris's field computer or Field OS is claimed. No payload
residence in the actual field is claimed — the local payload store
is the sandbox stand-in, named as such in `field_layer.py`. No
stock Mesa interop is claimed: this build cannot load a stock
Gallium driver, speak to a DRM device, or consume a pipe_resource,
a GEM handle, or a shader in any form. **No rendering output of
any kind is claimed** — no rasterization, no pixels, no presented
frames: a field draw is a dispatch record plus a landed payload,
and the registered Python operations are the sandbox stand-in for
field execution, named as such.
