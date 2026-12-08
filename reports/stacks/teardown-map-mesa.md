# Teardown map — Mesa (pristine clone, read-only inventory)

Clone source: `https://gitlab.freedesktop.org/mesa/mesa.git` (shallow
clone, `--depth 1` — GitLab, the canonical source, reached directly;
no mirror needed)
Clone: `mesa/` — **278,506,197 bytes / 11,907 files** (working tree
excl. `.git`). Untouched: verified at the end of the wave (see
summary). Inventory by directory sizes and headers only — never
executed, imported, built, or modified.

**Scope lock (approved plan):** the Gallium core is converted **once**.
The per-driver work — Intel iris/ANV, AMD radeonsi/RADV, Panfrost,
Freedreno — is **maps on top of that core**: each family gets a named
section below riding the Gallium disposition, not a separate field
build. Mesa sits between wave 1's two graphics layers: the Vulkan
loader dispatches *into* Mesa's drivers (ANV, RADV, PanVK, TU are the
ICDs the loader loads), and libdrm is how Mesa's winsys layers reach
the kernel.

## The Gallium core (converted once)

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| Pipe interface: `src/gallium/include/pipe/` (`p_screen.h`, `p_context.h`, `p_state.h`, `p_defines.h`, `p_shader_tokens.h`, `p_video_*.h`) — whole `src/gallium/include/` | 440,195 B | The contract every driver implements: `pipe_screen` caps/format queries (`get_param`, `is_format_supported`, `resource_get_param` in `p_screen.h`), `pipe_context` draw/transfer/fence vtable (`transfer_map`, `flush`, `create_fence_fd` in `p_context.h`), `pipe_resource` residency in driver-managed VRAM/GTT. The interface exists so one API front-end can sit on N silicon drivers | P1, P3, P6 |
| Gallium auxiliary: `src/gallium/auxiliary/` (util, draw, tgsi, translate, gallivm, pipebuffer, cso_cache, hud, vl, pipe-loader, …) | 6,346,771 B | Shared driver machinery: the draw module (software vertex fetch/prim conversion for hardware that can't), TGSI→NIR translation, LLVM JIT plumbing (gallivm/rtasm), and `util/` (1,058,570 B) holding the format tables below | P2, P7, P9 |
| Format conversion/promotion tables: `src/gallium/auxiliary/util/u_format.yaml` + `u_format.c/.h`, `u_format_bptc/s3tc/etc` decode/encode, `format_utils.h` | in `auxiliary/util/` above | The `pipe_format` enum is generated from `u_format.yaml`; per-format block layout, channel swizzle, and CPU-side convert/pack/unpack routines for hundreds of formats, plus per-driver format→hardware-encoding translation in each backend (`ac_formats.*`, ISL formats, panfrost formats…). **This is where P7 lives in Mesa**: APIs and hardware disagree on formats, so payloads are converted/promoted through these tables before silicon will touch them | P7, P5 |
| State trackers / frontends: `src/mesa/state_tracker/` (the classic GL state tracker, `st_atom_*`, `st_*_to_nir`) | 1,313,394 B | Translates the OpenGL state machine (atoms, fixed-function state) into pipe state objects + NIR — a per-API translation layer over the pipe interface | P1, P7 |
| Gallium frontends: `src/gallium/frontends/` — dri 352,748 B, wgl 259,670 B, va 498,782 B, rusticl (OpenCL) 909,884 B, lavapipe frontend 1,051,715 B, mediafoundation 901,384 B, torx, teflon, hgl | 4,198,533 B | One frontend per API/OS binding (GL-over-DRI, GL-over-WGL, VA-API video, OpenCL, Vulkan-software plumbing): each translates its API into the same pipe calls | P1 |
| Classic Mesa core above Gallium: `src/mesa/` — `main/` 5,481,352 B, `glapi/` 4,126,705 B, `vbo/`, `program/`, `math/` | 11,649,476 B | The GL dispatch table (glapi — generated per-entry dispatch), the GL object/state core the state tracker feeds on | P1, P8 |
| Winsys layer: `src/gallium/winsys/` — amdgpu 244,571 B, radeon 230,103 B, svga 239,638 B, virgl 118,601 B, sw 71,786 B, nouveau 58,842 B, i915 19,864 B, iris 4,203 B, kmsro, panfrost, freedreno, … (one subdir per kernel driver) | 1,066,969 B | The binding between a Gallium driver and its kernel driver: opens the DRM fd, submits command buffers, imports/exports GEM/dma-buf handles via libdrm — one winsys per kernel driver because each kernel ABI differs | P1, P4, P6, P9 |
| Reference/software drivers: `src/gallium/drivers/softpipe/` 670,290 B, `llvmpipe/` 1,571,948 B | 2,242,238 B | Complete pipe drivers that rasterize on the host CPU (softpipe is the readable reference implementation of the pipe interface; llvmpipe JITs shaders through LLVM) — the pipe surface with no GPU under it, still per-"driver" code | P2, P9 |
| Gallium targets + pipe-loader: `src/gallium/targets/` 257,986 B, `auxiliary/pipe-loader/` | in above | Loadable-driver plumbing: discovers and `dlopen`s the per-driver pipe binaries a build produced | P3, P8 |

## The compiler stack (`src/compiler/` — 12,395,161 B)

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| NIR: `src/compiler/nir/` | 6,219,620 B | The shared shader IR: every frontend lowers to NIR, every backend lowers NIR to its own ISA; carries per-vendor intrinsic/opcode sets and format-conversion ops | P2, P5 |
| GLSL compiler: `src/compiler/glsl/` | 3,567,145 B | GLSL→NIR front-end compiler (parser, AST, linker) feeding the pipe/NIR path | P2 |
| SPIR-V: `src/compiler/spirv/` | 1,924,769 B | SPIR-V→NIR translation for the Vulkan drivers | P2 |
| Shared compiler support: `glsl_types.*`, `shader_enums.*`, `isaspec/`, `clc/`, `libcl/`, `rust/` | remainder | Type system, ISA-spec description tooling used to generate per-vendor assembler/disassembler tables | P8 |

Per-vendor codegen (NIR→ISA) does not live here — it lives inside
each driver family below (Intel compiler, ACO, Panfrost compiler,
ir3), which is exactly the P2/P8 fan-out: one shader, N compiled
copies, one per vendor ISA.

## Per-driver families — MAPS on the Gallium core (scope lock)

Each family = a Gallium pipe driver (GL) and/or a native Vulkan
driver, its own NIR→ISA compiler, its own winsys binding, and its own
resource/residency layer. All of it rides the Gallium disposition:
in the field build there is one space, a resource lands once, and
there is no winsys and no per-driver anything.

### Intel — iris (Gallium) + ANV (Vulkan)

| Part | Size | What binds it |
|---|---|---|
| `src/intel/` total | 68,070,225 B | |
| `src/intel/perf/` (OA/perf-monitoring code + generated metric sets) | 45,756,394 B | Hardware performance-counter plumbing per GPU generation — the single largest directory in the tree is silicon telemetry, not rendering |
| `src/intel/compiler/` (brw — NIR→Gen ISA codegen, incl. SIMD8/16/32 variants) | 9,798,421 B | P2/P8: shader compiled per Gen architecture and per SIMD width |
| `src/intel/vulkan/` (ANV) + `vulkan_hasvk/` (older-Gen ANV) | 5,025,908 + 1,597,986 B | Native Vulkan ICD — the binary wave 1's loader dispatches into; two copies split by hardware generation |
| `src/intel/genxml/` (per-Gen packet XML → generated headers), `isl/` (surface layout/format table), `blorp/`, `dev/` (per-device info tables) | 2,058,383 + 855,781 + 530,407 + 401,744 B | P5/P7: ISL is Intel's format/layout translation table; genxml generates per-Gen command-packet structs (P8) |
| `src/gallium/drivers/iris/` + `winsys/iris/` | 1,439,632 + 4,203 B | The Gallium pipe driver over the i915/xe kernel drivers (P1/P6 residency in GTT/VRAM via its resource layer) |

### AMD — radeonsi (Gallium) + RADV (Vulkan)

| Part | Size | What binds it |
|---|---|---|
| `src/amd/` total | 26,057,902 B | |
| `src/amd/vulkan/` (RADV) | 4,937,936 B | Native Vulkan ICD over the amdgpu kernel driver |
| `src/amd/common/` (ac — surface/format/command code shared by radeonsi+RADV, `ac_formats.*`) | 3,910,798 B | P7 format translation for AMD hardware encodings |
| `src/amd/compiler/` (ACO — NIR→GCN/RDNA ISA) + `src/amd/llvm/` | 3,248,227 + 341,336 B | P2: two shader compilers for one vendor (ACO and the LLVM path) |
| `src/amd/registers/`, `src/amd/addrlib/` (tiling/addressing library), `src/amd/packets/`, `src/amd/vpelib/` | 3,788,816 + 2,926,995 + 1,284,269 + 5,067,026 B | Per-ASIC register databases and the closed-form tiling math each GPU generation's memory layout needs (P3/P8) |
| `src/gallium/drivers/radeonsi/` + `winsys/amdgpu/` + `winsys/radeon/` (+ legacy `r600/` 3,377,118 B, `r300/` 1,491,013 B) | 3,168,283 + 244,571 + 230,103 B | The Gallium pipe driver and its two kernel bindings (amdgpu and legacy radeon) — P1/P4/P6 |

### Panfrost (Mali)

| Part | Size | What binds it |
|---|---|---|
| `src/panfrost/` total | 12,283,169 B | |
| `src/panfrost/compiler/` (bifrost/valhall — NIR→Mali ISA, per-generation) | 6,989,851 B | P2/P8 codegen split by Mali generation |
| `src/panfrost/vulkan/` (PanVK), `genxml/` (per-gen packet XML), `lib/` (tiling/format/layout), `perf/` | 1,562,586 + 1,211,019 + 782,091 + 1,080,391 B | Native Vulkan ICD + generated per-gen command structs |
| `src/gallium/drivers/panfrost/` + `winsys/panfrost/` | 794,703 + 7,420 B | Gallium pipe driver over the panfrost kernel driver |

### Freedreno (Qualcomm Adreno)

| Part | Size | What binds it |
|---|---|---|
| `src/freedreno/` total | 14,448,736 B | |
| `src/freedreno/tests/` (hardware-in-the-loop test/dump corpus) | 6,526,660 B | Test fixtures that only mean anything against real Adreno silicon (P3) |
| `src/freedreno/vulkan/` (TU — Turnip) | 2,618,352 B | Native Vulkan ICD over MSM/KGSL |
| `src/freedreno/ir3/` (NIR→a3xx–a7xx ISA compiler), `registers/` (per-gen register XML/db), `fdl/` (format/descriptor layout), `drm/` (kernel binding) | 1,779,965 + 1,281,635 + 210,138 + 213,608 B | P2 codegen + P5/P7 layout tables per Adreno generation |
| `src/gallium/drivers/freedreno/` + `winsys/freedreno/` | 1,870,572 + 1,955 B | Gallium pipe driver over the same kernel binding |

### The rest of the driver zoo (named, same disposition)

`src/gallium/drivers/`: nouveau 4,738,617 B, zink (GL-on-Vulkan)
2,932,996 B, svga 2,926,991 B, d3d12 2,594,450 B, crocus 1,189,167 B,
etnaviv 1,030,268 B, lima 935,571 B, vc4 920,769 B, v3d 666,613 B,
virgl 539,901 B, i915 504,833 B, asahi 445,672 B, tegra, rocket,
earthqaic, ethosu — plus vendor trees outside Gallium:
`src/nouveau/` 18,219,570 B, `src/asahi/` 4,234,793 B,
`src/broadcom/` 3,242,061 B, `src/etnaviv/` 3,290,537 B,
`src/imagination/` 4,705,017 B, `src/gfxstream/` 5,555,723 B,
`src/microsoft/` 2,165,104 B, `src/virtio/` 1,158,502 B,
`src/kosmickrisp/` 1,161,016 B. Every one is the same shape: a pipe
or Vulkan front door, a per-vendor compiler, a winsys, a residency
layer. None gets its own field build.

### Shared Vulkan substrate

`src/vulkan/` 7,041,995 B — `runtime/` 2,258,037 B (the common
runtime every Mesa Vulkan driver links: dispatch, object base,
queue/fence plumbing), `wsi/` 819,258 B (per-platform window-system
integration), `registry/` 3,374,442 B (vk.xml). This is the layer
wave 1's loader dispatches through into ANV/RADV/PanVK/TU.

### Platform / front-door substrate

`src/egl/` 1,028,404 B, `src/glx/` 836,061 B, `src/gbm/` 128,080 B,
`src/loader/` 69,194 B (Mesa's own driver loader — PCI-id probing and
`dlopen` of driver binaries, P3), top-level `include/` 5,752,223 B
(public GL/GLES/EGL headers), `docs/` 15,725,965 B, `src/util/`
4,649,263 B (shared host utilities), build system (meson, per-driver
option matrix — P8).

Patterns carried, by catalogue number: **P1** (the pipe interface
itself is device dispatch: state trackers route API calls into a
per-driver vtable), **P2** (NIR→ISA codegen per vendor/generation —
Intel brw, ACO + AMD LLVM, Panfrost bifrost/valhall, ir3, plus
softpipe/llvmpipe), **P3** (loader PCI probing, per-ASIC/device info
tables, `get_param` caps interrogated at runtime by frontends),
**P4** (winsys command submission and GEM/dma-buf transfer between
host and VRAM/GTT), **P5** (format enums and per-vendor format/layout
registries — ISL, ac_formats, fdl, u_format), **P6** (each driver's
resource layer manages VRAM/GTT residency; a pipe_resource is a
residency handle before it is data), **P7** (pipe_format translation
and conversion/promotion tables — u_format and every per-vendor
format table), **P8** (genxml/register-XML codegen per generation,
meson per-driver build matrix), **P9** (the whole per-driver stack
*is* a HAL: same pipe surface, vendor implementation swapped per
chip), **P10** (fences/queues bound to hardware engine timelines in
each winsys/driver).

## Honest thickness note

Mesa is the thickest stack in the programme so far — 278.5 MB, and
unlike the Vulkan loader (pure routing) or libdrm (pure channel),
most of it is real computation: shader compilers, format conversion,
tiling math, rasterizer logic in softpipe. But every byte of that
computation is *addressed at a specific piece of silicon*: NIR exists
to be lowered per-vendor, the format tables exist to translate
between API formats and hardware encodings, each driver's resource
layer exists to keep buffers resident in that chip's memory. Strip
the silicon and the honest remainder is the Gallium **surface
vocabulary**: a screen that answers caps/format queries, a context,
resources created and transferred, fences, and draws dispatched
against resources. The field conversion re-expresses exactly that
surface once — over the one address space, with the format recorded
as the payload's own encoding and never translated — and omits every
compiler, every driver, and every winsys by name. **No rendering
output of any kind is claimed**: a field "draw" is a dispatch record
applying a registered Python operation over a landed resource, not a
rasterizer.

## Disposition

Surface re-expressed once (the Gallium core), replaced pieces, and
every omitted piece by name — including each driver family as
mapped-not-built, per the scope lock: the tables in
`mesa-field/README.md`.
