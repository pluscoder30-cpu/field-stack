# Intel NEO + Level Zero — field conversion

Intel's compute stack — the Level Zero specification and loader
(`oneapi-src/level-zero`) plus NEO, Intel's compute runtime
(`intel/compute-runtime`) that implements Level Zero (and OpenCL)
on actual Intel GPUs — with its silicon layer removed and replaced
by Chris Ayotte's field layer: one holographic address space,
payloads assigned a 256-bit hash address as they land, resolution =
one hash lookup, address spacing 24 KB per TB, dispatch by address
across the 356-unit constitution (4 field GPUs + 96 cores + 256
aux), registry persisting across processes (see
`intel_neo_field/field_layer.py`, byte-identical to the shared
layer, md5 `af47ed2880e183568b3e55eee7ac6323`, for the pattern
sources in his own documents).

Stock, this stack enumerates real Intel GPUs through the driver,
binds command queues to hardware command-queue groups (copy /
compute / link engines), allocates device / host / shared memory
in distinct tiers with SVM/USM residency and coherency machinery,
and compiles SPIR-V modules to per-generation ISA (Gen12LP, Xe-HPG,
Xe-HPC, Xe2, Xe3, Xe3P) before a command list can launch a kernel.
None of that survives conversion, because none of it is the API —
it is the silicon underneath the API. What is ported is the Level
Zero surface, re-expressed on the field, in **pure Python stdlib**:

- **Drivers / devices** = the declared constitution.
  `ze_driver_get` returns one field driver; `ze_device_get`
  returns the 356 field units as dispatch kinds — 4 `gpu`, 96
  `core`, 256 `aux` — never probed hardware.
- **Context** = a record landed in the one space; it binds no
  device and owns no separate memory.
- **Command queues / command lists** = ordering records. Their
  queue groups are dispatch kinds (gpu / core / aux), not hardware
  copy/compute/link engine queues.
- **Memory**: `ze_mem_alloc_device` / `ze_mem_alloc_host` /
  `ze_mem_alloc_shared` **all land in the one space** and return
  the field address. The allocation kind survives only as a label
  on the record; the three kinds collapsing into one space is the
  point — identical payloads land byte-identically and round-trip
  identically through any of the three.
- **Kernels**: a module is a registry of Python callables.
  Registration replaces SPIR-V module creation and NEO's
  per-generation compilation — there is no compilation and no
  build step. A command list records launches in order and
  executes them in order over resolved payloads; scalar arguments
  pass through unchanged, and a payload keeps its own encoding
  (no unified-type promotion).

## Replaced

| Stock piece (pristine clones) | Field replacement |
|---|---|
| Driver/device enumeration (`ze_api.h`: `zeDriverGet`, `zeDeviceGet`, device properties incl. per-device compute/copy engine counts) + NEO's device discovery in `level_zero/core/source/device/`, `shared/source/device/`, `shared/source/os_interface/` | `core.ze_driver_get` / `ze_device_get` / `ze_device_get_dispatch_kinds`: one driver, the 356-unit constitution declared as dispatch kinds (4 gpu / 96 core / 256 aux), never probed (P1, P3) |
| Loader/driver dispatch (`source/loader/` — `ze_ldrddi.cpp`, per-API DDI tables for ze/zet/zes/zer, driver discovery on Linux/Windows) and the null driver (`source/drivers/null/`) | Nothing to dispatch between: the field package is imported directly; there is no loader, no DDI table, and no second implementation |
| Command queues bound to hardware command-queue groups (`zeCommandQueueCreate` with a queue-group ordinal; NEO `level_zero/core/source/cmdqueue/` per-gen `.inl` files) | `core.CommandQueue` as an ordering record whose group is a dispatch kind (gpu / core / aux), not a hardware engine (P1, P10) |
| Command lists (`zeCommandListAppendLaunchKernel` family; NEO `level_zero/core/source/cmdlist/`, incl. per-gen `cmdlist_hw_*.inl`) | `core.CommandList`: appended launch/copy records executed in append order over resolved payloads |
| Device/host/shared memory allocation (`zeMemAllocDevice/Host/Shared`, `zeMemAllocOrdinal`…; NEO `level_zero/core/source/memory/`, `shared/source/memory_manager/`, `shared/source/unified_memory/` — SVM/USM) | `core.ze_mem_alloc_device` / `ze_mem_alloc_host` / `ze_mem_alloc_shared`: all three land once in the one space and return the 256-bit field address. No tiers, no residency, no coherency machinery (P4, P6) |
| SPIR-V module creation + per-generation compilation (`zeModuleCreate`; NEO `shared/source/compiler_interface/`, `shared/source/program/`, `level_zero/core/source/module/`, the offline compiler `shared/offline_compiler/`) | `core.Module.register_kernel`: a Python callable is registered by name; `ze_kernel_create` returns it. Registration, not compilation (P2, P8) |
| NEO built-in kernels (`shared/source/built_ins/kernels/*.builtin_kernel` — copy/fill/image builtins compiled per generation) and the SIP/system kernels | Not carried: the ported kernels are the caller's registered Python callables; copies and fills are command-list records in the one space |
| Shared layer | `field_layer.py` copied byte-identical (md5 `af47ed2880e183568b3e55eee7ac6323`, verified) |

## Omitted by name (no silent skips)

- **NEO's implementation entire, as an implementation** — the whole
  `intel-neo` clone as a C++ runtime: `level_zero/core/` L0 device
  implementation, `shared/source/` device/memory/command-stream
  machinery, `level_zero/tools/`, DDI glue. The field build
  re-expresses the Level Zero *surface*; it ports none of NEO's
  code.
- **Per-generation support trees** — `shared/source/gen12lp/`,
  `xe_hpg_core/`, `xe_hpc_core/`, `xe2_hpg_core/`, `xe3_core/`,
  `xe3p_core/`, `gen_common/`, `generated/`, and the per-gen
  `cmdlist_hw_*.inl` / `cmdqueue_hw_*.inl` files under
  `level_zero/core/source/`: one compiled code path per silicon
  generation (P2, P9) — the field has one implementation per op.
- **Built-in kernels** — `shared/source/built_ins/` incl.
  `kernels/*.builtin_kernel` (copy_buffer, copy_image, fill,
  aux_translation, …) and the SIP kernel machinery.
- **The SPIR-V compilation path** — module build from SPIR-V /
  native binaries, `shared/source/compiler_interface/` (IGC/NEO
  compiler interface), `shared/source/device_binary_format/`,
  `shared/offline_compiler/` (ocloc), and kernel binary caches.
- **The OpenCL runtime side** — NEO's entire `opencl/` tree
  (1,300 files): a named sibling surface sharing the same silicon
  substrate, not part of the Level Zero surface ported here.
- **SVM / USM coherency machinery** — `shared/source/unified_memory/`,
  `level_zero/core/source/memory/cpu_page_fault_memory_manager.*`,
  memory migration, prefetch/advise semantics
  (`zeCommandListAppendMemoryPrefetch`, `...MemAdvise`): there is
  one space, so there is nothing to keep coherent between tiers.
- **Sysman and metrics** — the `zes*` API (`zes_api.h`, 703,951 B)
  and NEO's `level_zero/sysman/` (726 files): hardware telemetry,
  power, fans, RAS — silicon instrumentation with no field object.
- **Tools / tracing / validation layers** — the `zet*` API,
  `source/layers/validation/` and `source/layers/tracing/` in the
  Level Zero repo, NEO's `level_zero/tools/` (650 files: debugger,
  metrics, tools), and the `zer*` runtime API.
- **Events, fences, semaphores, images, samplers, graphs, mutable
  command lists, fabric/multi-device links, host functions, RTAS**
  and the rest of the `ze*` surface beyond the ported subset
  (enumeration, context, queues/lists, the three allocations,
  module/kernel registration and launch, memory copy records).
- **Direct submission / hardware command-stream machinery** —
  `shared/source/direct_submission/`, `command_stream/`,
  `command_container/`, `indirect_heap/`, page-fault manager,
  GMM helper (`gmm_helper/`): the plumbing that writes hardware
  command buffers.
- **The C API surface itself** — `include/ze_api.h` (1,320,844 B)
  and the other headers as a C ABI, plus both repos' CMake build
  systems (build-time host interrogation, P3/P8). The ported
  subset re-expresses the API's *behaviour* in Python; it is not
  a C ABI and has no build step.
- **Tests, samples, and documentation trees** of both clones —
  not part of the ported runtime.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/stacks/`).
No run on Chris's field computer or Field OS is claimed, and no
payload residence in the actual field is claimed — the local
payload store is the sandbox stand-in for the field side, named as
such in `field_layer.py`. **No stock Level Zero / NEO interop is
claimed**: this build cannot be loaded by the stock Level Zero
loader, cannot consume a stock `ze_*` handle, SPIR-V module, or
driver, cannot run on or enumerate an actual Intel GPU, and
presents no C ABI. The pure-Python kernel execution here is the
sandbox stand-in for field execution.
