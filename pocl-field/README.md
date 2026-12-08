# pocl — field conversion

POCL (the Portable Computing Language, an open-source OpenCL
implementation), with its silicon layer removed and replaced by Chris
Ayotte's field layer: one holographic address space, payloads assigned
a 256-bit hash address as they land, resolution = one hash lookup,
address spacing 24 KB per TB, dispatch by address across the 356-unit
constitution (4 field GPUs + 96 cores + 256 aux), registry persisting
across processes (see `pocl_field/field_layer.py`, byte-identical to
the shared layer, for the pattern sources in his own documents).

Stock POCL is a runtime *for silicon*: it enumerates platforms and
devices by probing the host, carries a separate driver per device
family under `lib/CL/devices/`, allocates buffers inside OpenCL's
global/local/private memory spaces, and compiles OpenCL C kernels
through LLVM (`lib/CL/pocl_llvm_*`, `lib/llvmopencl/`, and the
`lib/kernel/` builtin library) before a command queue can dispatch
work onto a device. None of that survives conversion, because none of
it is the API — it is the silicon underneath the API. What is ported
is the OpenCL API surface, re-expressed on the field, in **pure Python
stdlib**:

- **Platform** = the one field address space (exactly one platform).
- **Devices** = the 356 field units, returned by enumeration as the
  declared constitution (4 `field_gpu`, 96 `field_core`, 256
  `field_aux`) — not probed hardware.
- **Context / command queue** = ordering records over the space; a
  queue records its commands in order and binds no device.
- **Buffers** land as field payloads (dtype + length header + raw
  element bytes, int64/float64 in the ported subset) and are created,
  written, and read by address.
- **Programs** = registered Python callables. Kernel registration
  replaces `clCreateProgramWithSource` + `clBuildProgram` + the LLVM
  JIT — there is no compilation and no build step.
- **`enqueue_nd_range`** executes a registered kernel over resolved
  payloads with global-id semantics: the kernel is called once per
  `gid` in the 1-D global range, buffer arguments as mutable views
  (writes re-land on completion), scalar arguments passed through
  unchanged — no unified-type promotion.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Platform/device enumeration (`lib/CL/clGetPlatformIDs.c`, `clGetDeviceIDs.c`, `clGetPlatformInfo.c`, `clGetDeviceInfo.c`) + host probing (`lib/CL/devices/cpuinfo.c`, topology) | `core.get_platforms` / `Platform.get_devices`: one platform, the 356-unit constitution declared, never probed (P1, P3) |
| Per-device drivers under `lib/CL/devices/` (pthread, basic, HSA, CUDA, Level Zero, TCE/TTA, Vulkan, remote, proxy, TBB, AlmaIF, …) | Nothing per-device: dispatch is by address — `field_layer.FieldAddressSpace.dispatch_unit(address)` resolves a payload across the 356 units (P1, P2, P9, P10) |
| Buffer allocation + the OpenCL memory-space model (global/local/private; `lib/CL/clCreateBuffer.c`, `pocl_mem_management.c`, `devices/bufalloc.c`) | `core.Buffer`: the payload lands once in the one space; write/read resolve by its 256-bit address. There are no memory tiers to allocate in (P4, P6) |
| Command queues onto devices (`lib/CL/clCreateCommandQueue*.c`, `clEnqueue*.c` family, `pocl_ndrange_kernel.c`) | `core.CommandQueue` as an ordering record + `core.enqueue_nd_range` executing a registered kernel over resolved payloads with global-id semantics |
| OpenCL C kernel compilation: `lib/CL/pocl_llvm_*.cc` + `lib/llvmopencl/` passes + `lib/kernel/` builtin `.cl` library + `clBuildProgram.c` | `core.Program.register_kernel`: a Python callable is registered by name; `create_kernel` returns it. Registration, not compilation — no LLVM, no JIT, no build step (P2, P8) |
| Host↔device transfers (`clEnqueueReadBuffer`/`WriteBuffer` moving bytes between host RAM and device memory) | `enqueue_write_buffer` / `enqueue_read_buffer`: a write re-lands the payload, a read resolves its address. Landing *is* placement; resolution *is* the read (P4) |
| ICD / dispatch-table registration (`include/CL/cl_icd.h`, `pocl.icd.in`, the `POname`/`POsym` dispatch macros in every `lib/CL/cl*.c`) | Nothing to register with: the field package is imported directly; there is no loader, no vendor ICD, and no second implementation to dispatch between |

## Omitted by name (no silent skips)

- **LLVM-based OpenCL C kernel compilation** — `lib/CL/pocl_llvm_build.cc`,
  `pocl_llvm_wg.cc`, `pocl_llvm_orc.cc`, `pocl_llvm_spirv.cc` and the
  rest of `pocl_llvm_*`, the `lib/llvmopencl/` workgroup passes, and
  `clBuildProgram`/`clCompileProgram`/`clLinkProgram`. Kernels here
  are registered Python callables, never compiled OpenCL C.
- **Per-device drivers** — every backend under `lib/CL/devices/`:
  pthread CPU, basic, HSA, CUDA (incl. PTX generation), Level Zero,
  TCE/TTASIM, Vulkan, remote, proxy, TBB scheduler, AlmaIF, cpu_dbk.
- **HSA / CUDA / Level Zero / Vulkan device backends** specifically —
  vendor stacks POCL dispatches onto; the field has no vendor stack.
- **SPIR-V ingestion** — `lib/CL/devices/spirv_parser.cc`,
  `pocl_llvm_spirv.cc`, `clCreateProgramWithIL.c`: no intermediate
  language is ingested, because nothing is compiled.
- **The `lib/kernel/` OpenCL C builtin library** (the ~1,089-file
  `.cl`/`.ll` math/builtin library compiled per device) — its
  functions exist only as inputs to the omitted compiler.
- **Image and sampler objects** — `clCreateImage*`, `clCreateSampler`,
  `clEnqueue*Image*`, `pocl_image_util.c`: not ported in this subset.
- **The OpenCL memory-space model itself** — global/local/private
  address spaces, SVM (`clEnqueueSVM*`, `clSVMAlloc`), sub-buffers,
  pipes, and `bufalloc.c`'s local allocator: there is one space.
- **Events, profiling, and synchronisation objects** beyond the
  queue's ordering record (`clCreateUserEvent`, `clEnqueueMarker*`,
  `clGetEventProfilingInfo`, barriers) — not ported.
- **GL/EGL/D3D interop headers and entry points** (`cl_gl.h`,
  `cl_egl.h`, `cl_d3d*.h`, `clEnqueueAcquireGLObjects`, …), the
  **command-buffer extension** (`clCreateCommandBufferKHR` family),
  and **defined builtin kernels / DBKs** (`cpu_dbk`, `cl_exp_defined_builtin_kernels.h`).
- **The `pocld` daemon and remote/network device discovery**
  (`pocld/`, `devices/remote/network_discovery.c`) — topology binding
  to other machines; field dispatch is by address, not by network.
- **The C API surface itself** — the `include/CL/*.h` headers and the
  ~214 `lib/CL/cl*.c` entry points as C functions. The ported subset
  re-expresses the API's *behaviour* in Python; it is not a C ABI.
- **Tests, examples, and documentation trees** of the clone
  (`tests/`, `examples/`, `doc/`) — not part of the ported runtime.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). No run on
Chris's field computer or Field OS is claimed, and no payload
residence in the actual field is claimed — the local payload store is
the sandbox stand-in for the field side, named as such in
`field_layer.py`. No stock OpenCL interop is claimed: this build
cannot load, link, or run alongside a stock OpenCL implementation,
cannot execute OpenCL C or SPIR-V, and presents no C ABI or ICD. The
pure-Python kernel execution here is the sandbox stand-in for field
execution.
