# Teardown map — HIP (ROCm/HIP, pristine clone, read-only inventory)

Clone source: `https://github.com/ROCm/HIP` (shallow clone, `--depth 1`)
Clone: `hip/` — 9,187,554 bytes / 327 files (working tree excl. `.git`).
Untouched: verified at the end (see summary).

## Silicon-bound parts, inventoried

Public headers (`include/hip/`, 550,651 B) ARE the API surface — this
repo is headers + docs; the implementation (ROCclr over ROCr/HSA)
lives in other ROCm repos and is not in the clone.

| Part | Size / evidence | Patterns |
|---|---|---|
| `include/hip/hip_runtime_api.h` — the whole runtime API | 457,262 B, 10,540 lines, ~1,141 distinct `hip*` names | all below |
| Device enumeration & properties: `hipGetDeviceCount`, `hipGetDeviceProperties`, `hipChooseDevice`, `hipDeviceGetAttribute`, `hipDeviceProp_t` (incl. `gcnArchName[256]`, multiprocessor/memory/clock fields); ~306 device-name lines | in header above | P1, P3 |
| Allocation family: `hipMalloc`, `hipMallocPitch`, `hipMallocArray`, `hipMalloc3D`, `hipMallocAsync`, `hipMallocFromPoolAsync`, `hipFree*`, memory pools `hipMemPool*` | ~90 malloc-name lines | P6 |
| Managed/unified memory: `hipMallocManaged`, `hipMemAdvise*`, `hipMemPrefetch*`, `hipMemRangeGetAttribute*`, `hipMemoryTypeManaged/Unified` | in header + `driver_types.h` | P4, P7 |
| Transfer family: `hipMemcpy` + 2D/3D/Peer/Array/Symbol/Async/Batch variants (~50 distinct names), `hipMemcpyKind` {HostToHost, HostToDevice, DeviceToHost, DeviceToDevice, Default} in `driver_types.h` (30,514 B), `hipMemset*` | ~197 memcpy-name lines | P4 |
| Stream/event machinery: `hipStreamCreate*`, `hipStreamSynchronize`, capture (`hipStreamBeginCapture*`), `hipEventCreate/Record/Synchronize/ElapsedTime` | ~264 stream + ~104 event lines | P10 |
| Kernel-launch path: `hipLaunchKernel`, `hipLaunchKernelExC`, `hipLaunchCooperativeKernel*`, `hipModuleLaunchKernel`, launch configs, occupancy `hipOccupancy*`/`hipModuleOccupancy*` | ~72 launch lines | P2, P10 |
| Per-arch binary loading: `hipModuleLoad`, `hipModuleLoadData*`, `hipModuleLoadFatBinary` ("fatbin"), code objects built with `--offload-arch=<GPU_ARCH>`, `hipRegisterFatBinary` family, `hipLibrary*` | in header above | P2, P8 |
| hipcc compiler driver: named in `README-doc.md` ("hipcc will call nvcc or HIP-Clang") and `cmake/FindHIP.cmake` (44,349 B tree); clone carries only `bin/hipcc_cmake_linker_helper` + `bin/hipdemangleatp` (1,291 B) | P2, P8 |
| Texture/surface objects: `hipCreateTextureObject`, `hipCreateSurfaceObject`, `hipBindTexture*`, `hipArray*` (~109 lines), `texture_types.h` (5,500 B), `surface_types.h` (955 B), `channel_descriptor.h` | P6 |
| Graphs: `hipGraph*` node/exec family (kernel/memcpy/memset/event/host nodes, capture-to-graph) | ~245 graph lines | P10 |
| Cooperative groups: `hip_cooperative_groups.h` (879 B), `cooperative_groups/hip_reduce.h`, cooperative launch APIs | P10 |
| Contexts / peer / IPC / external interop: `hipCtx*`, peer access, `hipIpc*`, `hip_gl_interop.h` (447 B) | P1, P4 |
| hiprtc runtime compilation: `include/hip/hiprtc.h` | 19,804 B, 458 lines | P2, P8 |
| Docs tree (programming model, host↔device flow, memory hierarchy, per-arch hardware pages) | 8,533,805 B — 93% of the clone | — (not runtime) |
| Example `.hip`/`.cpp` device code under `docs/tools/example_codes/` (49 `.hip`, 21 `.cpp` in clone) | in docs tree | P2 |

## Honest thickness note

HIP's silicon layer in this clone is **a surface, not an
implementation**: 457 KB of header declares a runtime whose engines
(transfer, allocation, scheduling) live underneath in ROCclr/ROCr/HSA.
That makes the conversion unusually clean to scope — the field build
re-expresses exactly the declared surface named above — and unusually
important to state honestly: replacing the header's semantics is not
replacing the ROCm stack beneath it. HSA is its own wave-4 conversion;
ROCclr is omitted by name in the field README.

## Surface mapping — HIP → field → CUDA (wave-4 base)

Wave 4 rebuilds the CUDA surface from this table: each row is one
concept, its field disposition, and the CUDA analogue name that must
map to the same field disposition.

| HIP name | Field disposition | CUDA analogue name |
|---|---|---|
| `hipMalloc` | land a payload; return its 256-bit field address as the pointer | `cudaMalloc` |
| `hipMallocManaged` | land (same space; no managed promotion) | `cudaMallocManaged` |
| `hipMallocHost` | land (no host tier) | `cudaMallocHost` |
| `hipMallocPitch` / `hipMallocArray` | land | `cudaMallocPitch` / `cudaMallocArray` |
| `hipFree` | registry removal record; pointer no longer resolves | `cudaFree` |
| `hipMemcpy` (all `hipMemcpyKind`) | resolve / land — kinds collapse, one space, no direction | `cudaMemcpy` |
| `hipMemcpyAsync` | land/resolve + stream ordering record | `cudaMemcpyAsync` |
| `hipMemcpyPeer` | resolve + land (no peer devices) | `cudaMemcpyPeer` |
| `hipMemcpyToSymbol` / `hipMemcpyFromSymbol` | land / resolve under a named landing | `cudaMemcpyToSymbol` / `cudaMemcpyFromSymbol` |
| `hipMemset` | land a repeated-byte payload over the allocation | `cudaMemset` |
| `hipGetDeviceCount` | declared constitution total: 356 | `cudaGetDeviceCount` |
| `hipGetDeviceProperties` | declared unit record (field_gpu 0–3, field_core 4–99, field_aux 100–355); never probed, no arch name | `cudaGetDeviceProperties` |
| `hipSetDevice` / `hipGetDevice` | recorded current-unit index; no selection | `cudaSetDevice` / `cudaGetDevice` |
| `hipDeviceSynchronize` | no-op success — landings are already ordered records | `cudaDeviceSynchronize` |
| `hipStreamCreate` / `hipStreamSynchronize` | ordering record over landings; synchronise returns the record list | `cudaStreamCreate` / `cudaStreamSynchronize` |
| `hipEventCreate` / `hipEventRecord` / `hipEventSynchronize` | ordering marker at a stream position | `cudaEventCreate` / `cudaEventRecord` / `cudaEventSynchronize` |
| `hipLaunchKernel` | dispatch a registered Python kernel over resolved payloads by address | `cudaLaunchKernel` |
| `hipModuleLaunchKernel` | same dispatch (no module/code object) | `cuLaunchKernel` |
| `hipLaunchCooperativeKernel` | omitted by name (hardware grid sync) | `cudaLaunchCooperativeKernel` |
| `hipModuleLoad` / `hipModuleLoadFatBinary` | omitted by name (per-arch code objects) | `cuModuleLoad` / `cuModuleLoadFatBinary` |
| `hipGraphLaunch` / graph capture | omitted by name (capture onto device queues) | `cudaGraphLaunch` / `cudaStreamBeginCapture` |
| `hipCreateTextureObject` / `hipCreateSurfaceObject` | omitted by name (hardware texture/surface objects) | `cudaCreateTextureObject` / `cudaCreateSurfaceObject` |
| hipcc compilation | omitted by name (no compilation) | nvcc compilation |

## Disposition

Re-expressed surface, replaced pieces, and every omitted piece by
name: the tables in `hip-field/README.md`.
