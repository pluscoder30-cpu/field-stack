# Teardown map — Intel NEO + Level Zero (pristine clones, read-only inventory)

Clone sources: `https://github.com/oneapi-src/level-zero` and
`https://github.com/intel/compute-runtime` (both shallow clones,
`--depth 1`). ONE stack, two repos: Level Zero is the API/loader
specification; NEO is Intel's implementation of it (plus OpenCL)
on Intel GPUs.

Clones: `level-zero/` — 25,301,681 bytes / 303 files;
`intel-neo/` — 80,541,429 bytes / 7,654 files; **combined
105,843,110 bytes / 7,957 files** (working trees excl. `.git`).
Untouched: verified at the end of the wave (see summary).

Cross-reference: POCL's map (`teardown-map-pocl.md`) inventories
its `lib/CL/devices/level0/` backend (631,612 B) from the consumer
side — POCL dispatching *onto* this stack. This map is the stack
itself; the two inventories meet at the `ze*` API and are not
duplicated.

## Level Zero repo — the API surface first

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| `include/ze_api.h` (1,320,844 B; ~396 `ZE_APICALL` declarations) + `ze_ddi.h` (144,798 B) | part of `include/` 4,063,550 B / 17 files | The core API itself: `zeDriverGet`/`zeDeviceGet` enumeration of actual GPUs, device properties reporting per-device compute/copy engine counts, contexts, command-queue groups, `zeMemAllocDevice/Host/Shared`, module/kernel, command-list appends | P1, P5, P6 |
| `include/zes_api.h` (703,951 B) + `zes_ddi.h` — Sysman | — | Hardware telemetry API: power, fans, temperature, RAS, memory bandwidth of physical devices | P1, P3 |
| `include/zet_api.h` (235,685 B) + `zet_ddi.h`; `include/zer_api.h` (6,619 B); `include/loader/ze_loader.h`; `include/layers/` tracing headers (3 files) | — | Tools/metrics API, runtime API, loader entry points, tracing-layer contract | P1, P5 |
| `source/loader/` (in `source/` 12,195,199 B / 155 files) — `ze_ldrddi.cpp`, per-API DDI tables (`ze/zet/zes/zer_ldrddi*_driver_ddi.cpp`), `driver_discovery.h`, linux/windows discovery | — | The loader discovers installed drivers at runtime, loads them, and dispatches every call through DDI function tables to the selected vendor driver | P1, P3, P9 |
| `source/layers/` | 6,024,450 B / 90 files | Validation layer (parameter/state checking against real driver behaviour) and tracing layer — layers that exist to sit between an application and silicon drivers | P5, P9 |
| `source/drivers/null/` | 970,167 B / 7 files | The null driver: a stub implementation of the full DDI — evidence the API's shape is defined by what a driver must implement against hardware | P1 |
| `source/lib/` | 1,988,356 B / 19 files | Loader library support code | P1 |
| Everything else (`test/` 527,149 B, `samples/` 46,271 B, `bindings/` 437,534 B, `third_party/`, `doc/`) | remainder | Tests/samples/bindings written against the driver model above | — |

## NEO repo — the implementation

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| `level_zero/` | 34,465,026 B / 2,783 files | NEO's Level Zero implementation entire: `core/` 17,147,532 B / 896 files (driver, device, context, cmdqueue, cmdlist, memory, module, kernel, event, fence, image, fabric, per-gen subtrees), `api/` 3,551,103 B / 426 files (the `ze*` entry points), `sysman/` 6,298,758 B / 726 files, `tools/` 6,487,168 B / 650 files, `ddi/` 52,896 B, `experimental/` 509,918 B | P1, P2, P5, P6, P10 |
| Command queues/lists bound to hardware engines: `level_zero/core/source/cmdqueue/` + `cmdlist/` (incl. `cmdlist_hw_gen12lp_to_xe3.inl`, `cmdlist_hw_xe_hpc_and_later.inl`, …) | — | Queues are created against a command-queue group ordinal (copy/compute/link engine groups on the device); command lists encode hardware command buffers per generation | P1, P2, P10 |
| Device/memory managers: `level_zero/core/source/memory/` + `device/`; `shared/source/memory_manager/` (546,823 B / 78 files), `shared/source/unified_memory/` (2,823 B), `cpu_page_fault_memory_manager.*` | — | Allocations must be resident in device memory; SVM/USM shared allocations carry migration, page-fault and coherency machinery between host and device tiers | P4, P6 |
| SPIR-V → per-gen ISA compilation: `shared/source/compiler_interface/` (223,969 B / 35 files), `shared/source/program/` (51,811 B), `shared/source/kernel/` (67,709 B), `shared/source/device_binary_format/`, `shared/offline_compiler/` (371,961 B / 63 files, ocloc) | — | Modules arrive as SPIR-V / device binaries and are compiled through the IGC interface to the ISA of one GPU generation; binaries are cached per generation | P2, P8 |
| Per-generation support trees: `shared/source/gen12lp/` (179,315 B / 86), `xe_hpg_core/` (99,179 B / 62), `xe_hpc_core/` (87,287 B / 39), `xe2_hpg_core/` (75,415 B / 50), `xe3_core/` (68,850 B / 47), `xe3p_core/` (87,183 B / 52), `gen_common/`, `generated/` (1,844,041 B / 7 files of generated register/command definitions) + per-gen trees repeated under `level_zero/core/source/` (`gen12lp/`, `xe_hpg_core/`, `xe_hpc_core/`, `xe2_hpg_core/`, `xe3_core/`, `xe3p_core/`) | ≈2.4 MB named, more repeated | The same runtime operations re-implemented per GPU generation — Gen12LP, Xe-HPG, Xe-HPC, Xe2-HPG, Xe3, Xe3P — selected at device initialisation | P2, P9 |
| Built-in kernels: `shared/source/built_ins/` (115,117 B / 30 files, incl. `kernels/*.builtin_kernel` — copy_buffer, copy_image*, fill, aux_translation, copy_kernel_timestamps…) + SIP system kernels (`sip.cpp`, `sip_init.cpp`) | — | Precompiled per-generation builtin kernels for copies/fills/image ops the runtime itself needs, plus the SIP kernel resident on the device | P2, P5 |
| Command-stream / direct-submission substrate: `shared/source/command_stream/` (562,394 B / 71), `direct_submission/` (173,644 B / 35), `command_container/`, `indirect_heap/`, `gmm_helper/`, `page_fault_manager/`, `os_interface/` (1,859,951 B / 359 — DRM/ioctl OS glue) | — | The machinery that builds hardware command buffers and submits them to kernel-driver ring buffers for specific engines | P1, P4, P10 |
| `shared/` remainder (incl. `shared/source/` total within 27,886,516 B / 3,258 files; `shared/test/`, `shared/generate_cpp_array/`, `wsl_compute_helper/`) | remainder | Shared substrate for both the L0 and OpenCL sides: helpers, debug settings, AUB capture, execution environment | P3, P8 |
| `opencl/` — the OpenCL side | 12,828,294 B / 1,300 files | A named sibling surface: NEO's OpenCL implementation standing on the same device/memory/compiler substrate. Inventoried as a sibling, not part of the Level Zero surface | P1, P2, P6 |
| Build system: top-level + per-tree `CMakeLists.txt`, `platforms.cmake`, `config.h.in`, SKU info (`shared/source/sku_info/`) | — | CMake interrogates the host and target platform set and builds a different NEO per enabled generation/platform | P3, P8 |
| Everything else (`third_party/` 4,852,377 B / 137 files, `documentation/`, `programmers-guide/`, unit/AUB test trees) | remainder | Vendored deps and test/doc trees written against the substrate above | — |

## Patterns carried (by catalogue number)

- **P1 — Device dispatch and placement:** the driver/device model
  itself; queues, contexts, and allocations are all bound to an
  enumerated physical device and its engine groups.
- **P2 — Same op compiled once per silicon target:** SPIR-V →
  per-generation ISA compilation, per-gen `cmdlist_hw_*.inl` files,
  per-gen built-in kernels.
- **P3 — Runtime host probing:** loader driver discovery,
  NEO device initialisation and SKU/feature detection, CMake
  platform selection.
- **P4 — Host↔device transfer engines / memory hierarchies:**
  device/host/shared tiers, explicit memory-copy command-list
  appends between them, direct submission to engine ring buffers.
- **P5 — Dtype/kernel registries:** the DDI dispatch tables keyed
  by entry point; kernel/builtin selection keyed by device and
  generation.
- **P6 — Local-memory allocators and residency:** device-memory
  allocation and residency, SVM/USM migration and page-fault
  coherency (`cpu_page_fault_memory_manager`, `memory_manager/`).
- **P7 — Unified-type promotion:** not a Level Zero mechanism of
  its own; the field build carries no promotion and its
  allocations refuse cross-dtype writes rather than promote.
- **P8 — Build-time silicon interrogation:** both repos' CMake
  systems probe host, toolchain, and enabled platform/generation
  sets and package per target.
- **P9 — Vendor HAL swapping:** the loader/DDI layer *is* a HAL
  dispatch contract; NEO's per-generation trees swap core
  implementations per chip generation under one API.
- **P10 — Thread/process topology binding:** command queues bound
  to hardware engine groups (copy/compute/link engines), direct
  submission rings, per-engine scheduling.

## Honest thickness note

Level Zero's API layer is thin in the way an ABI is thin — the
headers and loader are a contract, and everything the contract
promises is NEO's 80 MB of per-generation implementation against
real silicon. Strip the silicon and what remains portable is the
API's *shape*: drivers, devices, contexts, queues, lists, three
allocation entry points, modules, kernels. That shape is what the
field build re-expresses: enumeration returns the constitution
(devices as dispatch kinds, 4 gpu / 96 core / 256 aux), contexts
and queues are records over the one space, the three allocation
kinds collapse into the one space and return the field address,
and kernels are registered Python callables executed by a command
list in order. NEO's implementation entire — per-generation trees,
built-in kernels, the SPIR-V compilation path, the OpenCL side,
SVM coherency, sysman/metrics — is omitted by name, not ported.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `intel-neo-field/README.md`.
