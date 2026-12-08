# HIP — field conversion

The stock HIP runtime API (ROCm's CUDA-like layer for AMD GPUs), with
its silicon layer removed and replaced by Chris Ayotte's field layer:
one holographic address space, payloads assigned a 256-bit hash
address as they land, resolution = one hash lookup, address spacing
24 KB per TB, dispatch by address across the 356-unit constitution
(4 field GPUs + 96 cores + 256 aux), registry persisting across
processes (see `hip_field/field_layer.py`, byte-identical shared
layer, md5 `af47ed2880e183568b3e55eee7ac6323`).

## Honest starting point

This clone of ROCm/HIP is the **API surface itself**: public headers
(`include/hip/hip_runtime_api.h` alone is 457,262 B / 10,540 lines)
plus documentation (8,533,805 B of the 9,187,554 B clone). The runtime
implementation beneath the headers — ROCclr over ROCr/HSA — is not in
this repo at all. So the field build re-expresses the runtime surface
named in the headers, in pure Python stdlib. It does not port C++ that
was never here, and it claims no interop with a stock ROCm install.

What is ported: `hipMalloc`/`hipMallocManaged`/`hipMallocHost` (all
one landing), `hipFree`, `hipMemcpy` in all kinds (collapsed),
`hipMemset`, `hipGetDeviceCount`/`hipGetDeviceProperties`/
`hipSetDevice`/`hipGetDevice`, streams and events as ordering records,
and `hipLaunchKernel` dispatching a registered Python kernel over
resolved payloads by address. Numeric payloads are carried as
float64/int64 struct-encoded bytes, recorded per allocation.

## Replaced

| Stock piece | Field replacement |
|---|---|
| `hipMalloc*` / device-pointer allocation (P6) | `runtime.hipMalloc`: payload lands in the field space; the 256-bit field address *is* the "device pointer" |
| `hipMallocManaged` + unified/managed promotion, `hipMemAdvise`/`hipMemPrefetch*` (P4, P7) | Same landing as every allocation — one space, no promotion, no prefetch tier |
| `hipMemcpy*` family, `hipMemcpyKind` H2D/D2H/D2D/H2H (P4) | `runtime.hipMemcpy`: all kinds collapse — write = land, read = resolve, D2D = resolve + land |
| Device enumeration/properties, `hipDeviceProp_t` incl. `gcnArchName`, host probing (P1, P3) | Declared constitution: `hipGetDeviceCount()` = 356; `hipGetDeviceProperties(u)` names unit u as field_gpu (0–3), field_core (4–99) or field_aux (100–355). Nothing is probed |
| `hipSetDevice` / device selection (P1) | A recorded current-unit index only; no selection semantics, because there are no devices to select |
| Streams/events on device queues (P10) | Ordering records over landings: `hipStreamCreate`, `hipMemcpyAsync`, `hipEventRecord` append sequenced records, persisted in the hip registry |
| `hipLaunchKernel` / `hipModuleLaunchKernel` of compiled device code (P2, P8) | `runtime.hipLaunchKernel`: a registered Python kernel, resolved payloads passed in, mutated lists re-landed, returned values landed as a new allocation; dispatch reported per address across the 356 |
| `hipFree*` | Registry removal record: the pointer is marked freed in the persisted hip registry and no longer resolves through this surface |

## Omitted by name (no silent skips)

- **hipcc / HIP-Clang compilation path** — the compiler driver named
  in `README-doc.md` and `cmake/FindHIP.cmake` (this clone carries
  only `bin/hipcc_cmake_linker_helper`); no compilation in a field build.
- **Per-arch code objects and fat binaries** — `hipModuleLoad*`,
  `hipModuleLoadFatBinary`, `hipModuleLoadData*`, `--offload-arch=<GPU_ARCH>`,
  `gcnArchName` targets (gfx…): P2/P8, omitted, not emulated.
- **ROCr / HSA runtime beneath HIP** — the actual implementation
  layer under these headers; HSA is its own wave-4 conversion.
- **ROCclr** — likewise beneath the headers, not in this clone.
- **Texture / surface hardware objects** — `hipCreateTextureObject`,
  `hipCreateSurfaceObject`, `hipBindTexture*`, `hipArray*`,
  mipmapped arrays, `texture_types.h` / `surface_types.h` machinery.
- **Cooperative groups' hardware synchronisation** —
  `hipLaunchCooperativeKernel*`, `hipCooperativeGroups` grid/multi-device
  sync (`include/hip/hip_cooperative_groups.h`, `cooperative_groups/`).
- **Graph capture onto device queues** — `hipGraph*`, `hipStreamBeginCapture*`
  and the whole graph-node family: streams here are ordering records,
  there is no device queue to capture onto.
- **Contexts, peer access, IPC, external memory/semaphores, GL interop**
  — `hipCtx*`, `hipDeviceEnablePeerAccess`, `hipIpc*`, `hipImportExternal*`,
  `hip_gl_interop.h`.
- **Memory pools and virtual-memory management** — `hipMemPool*`,
  `hipMallocFromPoolAsync`, `hipMemMap*`/address-reservation family.
- **hiprtc runtime compilation** (`include/hip/hiprtc.h`, 19,804 B) —
  compiling kernels at runtime is the compilation path, omitted above.
- **Occupancy calculators, function/module attribute machinery** —
  `hipOccupancy*`, `hipFuncGet/SetAttribute*` beyond the launch surface.
- **The C++ device-function / math headers as compiled device code** —
  `device_functions.h`, `math_functions.h`, fp16/bf16/fp8 device types:
  kernels here are Python callables over decoded values.
- **The clone's docs tree** (8,533,805 B) and CMake packaging —
  not runtime surface; not carried.

## What is NOT claimed

No run on Chris's field computer or Field OS; no payload residence in
the actual field (the local payload store is the sandbox stand-in,
named as such in `field_layer.py`); no stock HIP/ROCm interop — a
field address is not a real device pointer and no stock HIP program
can use this package; no performance parity. Kernel execution by pure
Python in this sandbox is the stand-in for field execution.
