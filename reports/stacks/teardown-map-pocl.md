# Teardown map — pocl (pristine clone, read-only inventory)

Clone source: `https://github.com/pocl/pocl` (shallow clone, `--depth 1`)
Clone: `pocl/` — 49,249,874 bytes / 2,599 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

POCL is an OpenCL *implementation*: its whole purpose is to present
the OpenCL platform/device model on top of whatever silicon is
present, compile OpenCL C for that silicon through LLVM, and dispatch
command queues onto it. The silicon patterns below are therefore not
incidental — they are the product.

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon | Patterns |
|---|---|---|---|
| `include/CL/` (58 files in `include/`, `include/CL/` = 887,294 B) — `cl.h`, `cl_platform.h`, `cl_icd.h`, GL/EGL/D3D interop headers | 887,294 B | The OpenCL C API itself: platform/device IDs, `CL_DEVICE_GLOBAL_MEM_*` / `CL_DEVICE_LOCAL_MEM_*` queries, and the ICD dispatch-table contract every vendor implementation registers into | P1, P5, P6 |
| `lib/CL/` dispatch + registration core (~214 `cl*.c` entry points, `pocl.icd.in`, `POname`/`POsym` macros) | part of 4,492,281 B | One C file per API entry point, all routed through the ICD-style dispatch layer to the selected device driver | P1, P5 |
| Platform/device enumeration: `lib/CL/clGetPlatformIDs.c`, `clGetDeviceIDs.c`, `clGetPlatformInfo.c`, `clGetDeviceInfo.c` + `lib/CL/devices/cpuinfo.c`, `devices/topology/` (12,879 B) | — | Enumeration *is* host probing: CPU feature detection, topology discovery, per-device capability/global/local memory reporting | P1, P3 |
| Per-device drivers, `lib/CL/devices/` (164 files) | 2,597,319 B | A driver per silicon family: `pthread/` (41,009 B, CPU threads + scheduler), `basic/` (41,730 B), `hsa/` (76,347 B, AMD HSA), `cuda/` (187,302 B, incl. PTX generation `pocl-ptx-gen.cc`), `level0/` (631,612 B, Intel Level Zero), `tce/` (97,420 B, TTA), `vulkan/` (185,799 B), `remote/` (297,878 B, network devices + discovery), `almaif/` (285,338 B), `tbb/`, `proxy/`, `cpu_dbk/` | P1, P2, P9, P10 |
| LLVM kernel compiler: `lib/CL/pocl_llvm_*.cc/.h` (`pocl_llvm_build.cc` 45,599 B, `pocl_llvm_wg.cc` 60,378 B, `pocl_llvm_metadata.cc`, `pocl_llvm_orc.cc`, `pocl_llvm_spirv.cc`, …) + `lib/llvmopencl/` (691,836 B of workgroup/barrier LLVM passes) + `lib/CL/clBuildProgram.c`, `clCreateProgramWithIL.c` (SPIR-V) | ≈950,000 B + | OpenCL C is compiled per device through LLVM: workgroup function generation, barrier replication, ORC JIT, SPIR-V translation — one compiled kernel per target device | P2, P8 |
| `lib/kernel/` builtin library (1,089 files: per-function `.cl` sources, `host/` and `cuda/` variants, `.ll` barrier/address-space shims) | 11,290,945 B | The OpenCL C builtin library (math, atomics, `get_global_id`, …) maintained as source to be compiled *by* the LLVM pipeline above, per device — the single largest tree in the clone | P2, P5 |
| Buffer allocation + memory-space model: `lib/CL/clCreateBuffer.c`, `clCreateSubBuffer.c`, `pocl_mem_management.c`, `devices/bufalloc.c/.h`, SVM entry points (`clEnqueueSVM*.c`, `clCommandSVM*.c`) | — | Buffers must be allocated and resident in a device's memory; OpenCL's global/local/private address spaces are distinct tiers with distinct allocation and copy paths — the memory-space model is P6 in the spec's own terms | P4, P6 |
| Command-queue execution onto devices: `lib/CL/clCreateCommandQueue*.c`, the `clEnqueue*.c` family (NDRange, Read/Write/Copy/Fill Buffer/Image, Map/Unmap, Migrate), `pocl_ndrange_kernel.c`, per-driver schedulers (`pthread_scheduler.c`, `tbb_scheduler.cc`) | — | Queues are bound to one device; enqueueing marshals work and bytes to that device, and host↔device copies are explicit API calls | P1, P4, P10 |
| Build system: top-level + per-directory `CMakeLists.txt`, `config.h.in.cmake`, `ToolchainExample.cmake`, per-device CMake options | — | CMake interrogates the host (LLVM version, HSA/CUDA/Level Zero availability, CPU features) and builds a different POCL per machine and per enabled device | P3, P8 |
| Everything else (`pocld/` daemon 565,654 B, `lib/CL/devices/remote/` networking, examples 22,569,682 B, tests 3,763,678 B) | remainder | The daemon and remote driver extend the device model across a network; the rest of `lib/CL/` (events, images, samplers, pipes, GL interop) is written entirely against the device/memory-space substrate above | P1, P10 |

## Patterns carried (by catalogue number)

- **P1 — Device dispatch and placement:** the platform/device model
  itself; every call routes to a named device under its memory budget.
- **P2 — Same op compiled once per silicon target:** OpenCL C kernels
  and the `lib/kernel/` builtins compiled per device/ISA by LLVM.
- **P3 — Runtime host probing:** `cpuinfo.c`, topology, CMake and
  driver init interrogate CPU features, GPU presence, driver versions.
- **P4 — Host↔device transfer engines / memory hierarchies:**
  explicit Enqueue Read/Write/Copy between host RAM and device memory.
- **P5 — Dtype/kernel registries:** kernel and builtin selection keyed
  by device, plus the ICD dispatch table keyed by entry point.
- **P6 — Local-memory allocators and residency:** buffer allocation in
  global/local/private spaces, `bufalloc.c`, SVM residency.
- **P7 — Unified-type promotion:** not a POCL mechanism of its own —
  OpenCL C's own usual arithmetic conversions live in the (omitted)
  compiler; the field build carries no promotion of its own and the
  ported buffers refuse cross-dtype writes rather than promote.
- **P8 — Build-time silicon interrogation:** CMake probes LLVM,
  backends, and CPU, and packages per enabled device set.
- **P9 — Vendor HAL swapping:** the per-device driver layer *is* a
  HAL — pthread/HSA/CUDA/Level Zero backends swapped under one API.
- **P10 — Thread/process topology binding:** pthread/TBB schedulers
  sized to host cores, `pocld` and remote devices across machines.

## Honest thickness note

POCL's silicon layer is not a binding around a portable core — the
device model, the memory spaces, and the per-device compiler *are*
POCL. Strip them and what remains portable is the API's *shape*:
platforms, devices, contexts, queues, buffers, programs, kernels,
ND-range execution. That shape is what the field build re-expresses:
one platform (the address space), 356 enumerated units (the
constitution, not probed hardware), buffers as landed payloads,
programs as registered callables, ND-range execution over resolved
payloads. The implementation — LLVM compilation, every device driver,
the memory-space allocator — is omitted by name, not ported.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `pocl-field/README.md`.
