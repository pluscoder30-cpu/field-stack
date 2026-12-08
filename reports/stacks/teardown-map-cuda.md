# Teardown map — CUDA (closed source; API-surface inventory from public documentation only)

**Closed source — label first.** CUDA's implementation is proprietary
and was never seen, fetched, cloned, or measured. There is no CUDA
source tree to inventory. This map inventories the **public
documented API surface** from NVIDIA's public online documentation,
cross-checked against the wave-1 HIP map
(`teardown-map-hip.md`), whose 25-row HIP → field → CUDA
surface-mapping table is the skeleton: HIP mirrors CUDA's surface,
so most rows below cite their HIP mirror row.

## Documented surface inventoried, by domain

Pages saved as fetched in `cuda-docs/` — 9 files / 4,313,667 bytes,
**labelled everywhere as the public documentation surface
inventoried** (there is no CUDA source tree to measure):

| File | Source (docs.nvidia.com) | Domain inventoried |
|---|---|---|
| `runtime-memory.html` (664,025 B) | CUDA Runtime API — Memory Management | `cudaMalloc*`, `cudaFree*`, `cudaMemcpy*` + kinds, `cudaMallocManaged` (22 mentions), `cudaMemPrefetchAsync` (18), memset, arrays |
| `runtime-highlevel.html` (424,189 B) | CUDA Runtime API 12.6.1 — high-level groups | `cudaDeviceProp` (3), `cudaMallocManaged` (9), graphs (`cudaGraphLaunch`), events/streams groups |
| `programming-guide-intro-cuda-cpp.html` (164,159 B) | CUDA Programming Guide — Intro to CUDA C++ | kernels, `<<< >>>`, `cudaLaunchKernelEx`, `cudaMalloc` explicit management, nvcc compilation |
| `driver-api-guide.html` (76,600 B) | CUDA Programming Guide — The CUDA Driver API | `cuInit` (2), `cuCtxCreate` (4), `cuModuleLoad` (5), `cuLaunchKernel` (5), context/module/function handle model |
| `cublas-index.html` (2,510,266 B) | cuBLAS API Reference | `cublasGemmEx` (11), `cublasLtMatmul` (280), `cublasSetMathMode` (10), `cublasSaxpy`/`cublasDaxpy`, handle model, column-major, cuBLASLt/Xt APIs |
| `cudnn-overview.html` (60,754 B) | cuDNN backend API overview, v9.1.0 | graph API, sub-libraries (graph/ops/cnn/adv), `cudnnBackend*`, `cudnnConvolutionForward`, engine/heuristics libraries |
| `nccl-api.html` (89,874 B) | NCCL API | `ncclCommInitRank` (10), `ncclCommInitAll` (6), `ncclAllReduce` (5), `ncclBroadcast` (7), communicator/rank model |
| `nvrtc-index.html` (200,736 B) | NVRTC (runtime compilation) | `nvrtcCreateProgram` (15), `nvrtcCompileProgram` (18) |
| `nvfatbin-index.html` (123,064 B) | nvFatbin user guide | `nvFatbinAddCubin` (12), `nvFatbinAddPTX` (10), fatbins loaded via `cuModuleLoadData` (2) |

## Silicon assumptions the DOCUMENTED surface encodes

CUDA's documented surface is where the catalogue's patterns were
first observed; the HIP map's rows mirror them almost one to one.

| Assumption in the documented surface | Patterns | HIP mirror (teardown-map-hip.md) |
|---|---|---|
| Device selection + per-device contexts: `cudaSetDevice`, `cudaGetDeviceProperties`, driver `cuCtxCreate` creating a context "roughly equivalent to a CPU process" attached to a specific device | P1 | `hipSetDevice`/`hipGetDevice`, `hipCtx*` rows |
| Driver/runtime probing of compute capability: `cudaDeviceProp.major/minor`, total memory, multiprocessor counts decide what loads and runs | P3 | `hipGetDeviceProperties` incl. `gcnArchName`, ~306 device-name lines |
| Fat binaries with per-SM code objects: fatbin "containers that store multiple versions of code … for different GPU architectures, such as sm_61 and sm_90" (nvFatbin doc); `cuModuleLoadFatBinary`, PTX/cubin per target | P2, P8 | `hipModuleLoadFatBinary`, `--offload-arch=<GPU_ARCH>` row |
| Host↔device memcpy directions: `cudaMemcpyKind` {HostToHost, HostToDevice, DeviceToHost, DeviceToDevice, Default} over two tiers | P4 | `hipMemcpyKind` in `driver_types.h`, ~50 memcpy names |
| Allocators and residency: `cudaMalloc*` device allocations, page-locked host allocations, memory pools (`cudaMemPool*`, `cudaMallocAsync`) | P6 | allocation family ~90 names, `hipMemPool*` |
| Managed/unified memory migrating pages between tiers: `cudaMallocManaged`, `cudaMemPrefetchAsync`, `cudaMemAdvise`, unified addressing | P6 (with P4) | `hipMallocManaged`, `hipMemAdvise*`, `hipMemPrefetch*` |
| Unified-type promotion surfaces: `cublasGemmEx` explicit mixed data/compute types (int8 in, float compute, …) with `cublasSetMathMode` reduced-precision modes; cuDNN tensor-format conversions (NCHW↔NHWC, dtype/layout transforms inside the graph API) — the P7 shape inside cuDNN | P7 (P5 for the type registries behind both) | `hipMallocManaged` "no managed promotion" row; catalogue P7 |
| Streams/events/graphs bound to device queues, one process per rank in NCCL | P10 | stream/event ~264+104 lines, `hipGraph*` ~245 lines |
| Toolchain interrogation: nvcc splits host/device code, compiles per `-gencode` SM target; NVRTC compiles at runtime per target | P2, P8 | hipcc row, hiprtc header (19,804 B) |

## Honest note on the implementation

The implementation beneath this surface — the driver, the runtime
library, the per-SM kernels inside cuBLAS/cuDNN — is **closed and
uninventoriable**. Unlike HIP (public headers in a clone) there is
not even a header surface to measure here; the numbers above are
documentation-page sizes, labelled as such, and the shrink factor in
the summary compares the field build against that documentation
surface, nothing else. Replacing the documented surface's semantics
is not replacing the CUDA stack beneath it.

## Disposition per domain

| Domain | Disposition |
|---|---|
| Runtime API | **Re-expressed** in `cuda_field/runtime.py` under CUDA's names, riding the HIP dispositions row for row (land / resolve / constitution / ordering records / address dispatch) |
| Driver API | **Partially re-expressed** — the names that map to the same dispositions (`cuInit`, `cuDeviceGet*`, `cuCtxCreate` as a record, `cuCtxSynchronize`, `cuLaunchKernel`); module/fatbinary loading omitted by name |
| cuBLAS | **Representative subset re-expressed** in `cuda_field/cublas.py` under cuBLAS names, riding `openblas_field`: handle, GemmEx/Dgemm, Axpy, Ddot, Dscal, Dgemv; datatype kept, no promotion. Rest omitted by name (cuBLASLt/Xt, batched, other precisions) |
| cuDNN | **Omitted by name** — surface named above; a neural-net operator library riding the runtime, with the P7 format-conversion shape inside it |
| NCCL | **Omitted by name** — its collectives presuppose multiple devices (communicators per CUDA device, ranks bound to devices, P1/P10); in the field's terms there is one address space and no device set to collect across |
| Toolchain (nvcc / NVRTC / fatbin) | **Omitted by name** — no compilation in a field build (P2/P8) |

Replaced / omitted-by-name tables in full: `cuda-field/README.md`.
