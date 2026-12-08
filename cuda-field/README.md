# CUDA — field conversion (API-surface rebuild, public documentation only)

**CUDA is closed source.** There is no CUDA source tree to clone,
measure, or port, and none was sought: no toolkit binaries, no
headers from non-public sources, no proprietary code were fetched
from anywhere. This conversion is a rebuild of the **public
documented API surface only**, inventoried from NVIDIA's public
online documentation (pages saved as fetched in `../cuda-docs/`,
9 files / 4,313,667 bytes — the public documentation surface
inventoried; that label travels with the number), cross-checked
against the wave-1 HIP teardown map
(`../reports/stacks/teardown-map-hip.md`), whose 25-row
HIP → field → CUDA surface-mapping table is this build's skeleton:
HIP mirrors CUDA's surface, so each CUDA name below takes the field
disposition its HIP row already carries.

Sources inventoried (all in `../cuda-docs/`):

- CUDA Runtime API — Memory Management page
  (`runtime-memory.html`, docs.nvidia.com/cuda/cuda-runtime-api) and
  the 12.6.1 Runtime API high-level page (`runtime-highlevel.html`):
  `cudaMalloc*`, `cudaMemcpy*` + `cudaMemcpyKind`,
  `cudaMallocManaged`, `cudaMemPrefetchAsync`, `cudaDeviceProp`,
  graphs, texture objects.
- CUDA Programming Guide — Intro to CUDA C++
  (`programming-guide-intro-cuda-cpp.html`): kernels, `<<< >>>` /
  `cudaLaunchKernelEx`, explicit memory management, nvcc.
- CUDA Programming Guide — The CUDA Driver API
  (`driver-api-guide.html`): `cuInit`, `cuDeviceGet`, `cuCtxCreate`,
  `cuModuleLoad`, `cuLaunchKernel`, contexts as per-device processes.
- cuBLAS API Reference (`cublas-index.html`): `cublasGemmEx` (11
  mentions), `cublasLtMatmul`, `cublasSetMathMode`, `cublasSaxpy` /
  `cublasDaxpy`, the handle model, column-major storage.
- cuDNN backend API overview (`cudnn-overview.html`, v9.1.0): the
  graph API, sub-libraries (`cudnn_graph`/`ops`/`cnn`/`adv`), tensor
  descriptors, format conversions.
- NCCL API (`nccl-api.html`): `ncclCommInitRank` / `ncclCommInitAll`,
  `ncclAllReduce`, `ncclBroadcast` — communicators over ranks/devices.
- NVRTC (`nvrtc-index.html`): `nvrtcCreateProgram` /
  `nvrtcCompileProgram`; nvFatbin (`nvfatbin-index.html`):
  `nvFatbinAddCubin` / `nvFatbinAddPTX`, fatbins loaded by
  `cuModuleLoadData`.

## The silicon tell, in the documented surface itself

CUDA's documented surface *is* the catalogue's original set: device
selection and per-device contexts (P1 — `cudaSetDevice`, driver
`cuCtxCreate` "roughly equivalent to a CPU process" per device),
fat binaries bundling per-SM code objects (P2/P8 — nvFatbin "stores
different architectures, such as sm_61 and sm_90"), driver/runtime
probing of compute capability (P3 — `cudaDeviceProp.major/minor`),
host↔device memcpy directions (P4 — `cudaMemcpyKind`
HostToDevice/DeviceToHost/DeviceToDevice/HostToHost), local-memory
allocators and residency (P6 — `cudaMalloc*` device allocations,
memory pools), managed/unified memory migrating pages between tiers
(P6 — `cudaMallocManaged`, `cudaMemPrefetchAsync`, `cudaMemAdvise`),
and unified-type promotion surfaces (P7 — `cublasGemmEx` mixed
data/compute types, cuDNN tensor-format conversions).

**Field disposition:** one holographic address space — a payload
lands and gets its 256-bit hash address as it lands; resolution is
one hash lookup; address spacing 24 KB per TB; dispatch by address
across the 356-unit constitution (4 + 96 + 256); the registry
persists. There are no tiers to migrate between, no devices to
select, no SM targets to compile for, and no type is ever promoted.

## Implemented

- **Runtime surface under CUDA's names**, riding the HIP
  dispositions: `cudaMalloc`/`cudaMallocManaged`/`cudaMallocHost`/
  `cudaHostAlloc` (all one landing), `cudaFree` (registry removal
  record), `cudaMemcpy` in all direction kinds (collapsed),
  `cudaMemcpyAsync`, `cudaMemcpyPeer`, `cudaMemcpyToSymbol` /
  `cudaMemcpyFromSymbol`, `cudaMemset`, `cudaMemPrefetchAsync` /
  `cudaMemAdvise` (success no-ops — nothing migrates in one space),
  `cudaGetDeviceCount`/`cudaGetDeviceProperties`/`cudaSetDevice`/
  `cudaGetDevice`/`cudaDeviceSynchronize`, streams and events as
  ordering records, and `cudaLaunchKernel`/`cudaLaunchKernelEx`
  dispatching a registered Python kernel over resolved payloads by
  address.
- **Driver-API names that map to the same dispositions:** `cuInit`,
  `cuDeviceGetCount`, `cuDeviceGet`, `cuCtxCreate` (a context
  *record*, not a per-device process), `cuCtxSynchronize`,
  `cuLaunchKernel`.
- **cuBLAS subset under cuBLAS names, riding `openblas_field`:**
  `cublasCreate`/`cublasDestroy` (handle = call record),
  `cublasSetStream`/`cublasGetStream`, `cublasGemmEx` → `gemm`
  (datatype kept — a compute type different from the operands'
  dtype raises; no promotion), `cublasDgemm`, `cublasAxpy` /
  `cublasDaxpy`, `cublasDdot`, `cublasDscal`, `cublasDgemv`.
  Column-major storage, as documented. One honest signature note:
  `cublasDdot` returns the scalar directly where stock writes it
  through a result pointer.

## Replaced

| Documented stock piece | Field replacement |
|---|---|
| `cudaMalloc*` / device-pointer allocation (P6) | `runtime.cudaMalloc`: payload lands in the field space; the 256-bit field address *is* the "device pointer" |
| `cudaMallocManaged` + Unified Memory page migration, `cudaMemPrefetchAsync`/`cudaMemAdvise` (P4, P6) | Same landing as every allocation — one space, no tiers, nothing to prefetch or advise |
| `cudaMemcpy*` family, `cudaMemcpyKind` H2D/D2H/D2D/H2H (P4) | `runtime.cudaMemcpy`: all kinds collapse — write = land, read = resolve, D2D = resolve + land |
| Device enumeration/properties, `cudaDeviceProp` incl. compute capability `major`/`minor`, driver probing (P1, P3) | Declared constitution: `cudaGetDeviceCount()` = 356; `cudaGetDeviceProperties(u)` names unit u as field_gpu (0–3), field_core (4–99) or field_aux (100–355), with `major`/`minor`/`computeCapability` = None. Nothing is probed |
| `cudaSetDevice` / per-device contexts, driver `cuCtxCreate` (P1) | A recorded current-unit index and a context record; no selection semantics, because there are no devices to select |
| Streams/events on device queues (P10) | Ordering records over landings: `cudaStreamCreate`, `cudaMemcpyAsync`, `cudaEventRecord` append sequenced records, persisted in the cuda registry |
| `cudaLaunchKernel` / `cuLaunchKernel` of compiled device code (P2, P8) | `runtime.cudaLaunchKernel`: a registered Python kernel, resolved payloads passed in, mutated lists re-landed, returned values landed as a new allocation; dispatch reported per address across the 356 |
| cuBLAS handle + per-SM GEMM kernels, `cublasGemmEx` mixed types (P2, P5, P7) | `cublas.CublasHandle` call record; mathematics via `openblas_field` (wave 1), one implementation; datatype kept, mixed-type requests raise |
| `cudaFree*` | Registry removal record: the pointer is marked freed in the persisted cuda registry and no longer resolves through this surface |

## Omitted by name (no silent skips)

- **cuDNN domain — omitted by name.** Its documented surface
  (graph API, `cudnnBackend*` descriptors, legacy
  `cudnnConvolutionForward` etc., tensor descriptors and the
  NCHW↔NHWC format-conversion machinery — the P7 shape inside this
  stack) is named in the teardown map and not implemented: it is a
  neural-net operator library riding the runtime, not the runtime
  surface this wave converts.
- **NCCL domain — omitted by name.** Its documented collectives
  (`ncclAllReduce`, `ncclBroadcast`, `ncclCommInitRank` over
  ranks/devices) presuppose multiple devices — communicators are
  created per CUDA device and ranks are processes bound to devices
  (P1, P10). In the field there is one address space and no device
  set to collect across, so the domain has no field disposition;
  named here and in the map, not silently skipped.
- **nvcc compilation, NVRTC runtime compilation, and the fatbin
  model** — `nvrtcCreateProgram`/`nvrtcCompileProgram`,
  `nvFatbinAddCubin`/`nvFatbinAddPTX`, `cuModuleLoad*` /
  `cuModuleLoadFatBinary`, PTX/cubin code objects per SM target
  (sm_61, sm_90, …): P2/P8, omitted, not emulated. No compilation
  in a field build.
- **Graphs and capture onto device queues** — `cudaGraph*`,
  `cudaGraphLaunch`, `cudaStreamBeginCapture*`: streams here are
  ordering records; there is no device queue to capture onto.
- **Texture / surface hardware objects** — `cudaCreateTextureObject`,
  `cudaCreateSurfaceObject`, `cudaArray*`, mipmapped arrays.
- **Cooperative kernels' hardware grid synchronisation** —
  `cudaLaunchCooperativeKernel*`.
- **Peer access, IPC, external memory/semaphores, graphics interop**
  — `cudaDeviceEnablePeerAccess`, `cudaIpc*`, `cudaImportExternal*`,
  CUDA-GL/Vulkan interop.
- **Memory pools and virtual-memory management** — `cudaMemPool*`,
  `cudaMallocAsync` from pools, `cuMemMap*` / address-reservation.
- **Occupancy calculators and function-attribute machinery** —
  `cudaOccupancy*`, `cudaFuncGet/SetAttribute*` beyond the launch
  surface.
- **The rest of cuBLAS** — cuBLASLt (`cublasLtMatmul` and the Lt
  descriptor surface), cuBLASXt, batched/strided-batched GEMM,
  Level 1/2/3 routines beyond the implemented subset, and all
  complex/half/bfloat16/float32 surfaces (the implemented numeric
  surface is float64/int64, via the runtime payload encoding and
  `openblas_field`).
- **The rest of the documented libraries** — cuFFT, cuRAND,
  cuSOLVER, cuSPARSE, CUB, Thrust: named in the CUDA documentation
  tree, not part of the domains this wave inventoried in depth, and
  not implemented.
- **The driver/runtime implementation itself** — closed, beneath the
  documented surface, never seen (see below).

## What is NOT claimed

- **No claim about CUDA's proprietary internals, which were never
  seen.** The implementation is closed and uninventoriable;
  everything here is built from the public documentation named
  above and the HIP map's mapping table.
- No run on Chris's field computer or Field OS; no payload
  residence in the actual field (the local payload store is the
  sandbox stand-in, named as such in `field_layer.py`).
- **No stock CUDA interop:** a field address is not a real device
  pointer, no stock CUDA program can use this package, and nothing
  here imports, links, or calls NVIDIA CUDA, cuBLAS, or any toolkit
  component.
- No performance parity or claim of any kind against the
  proprietary product.
