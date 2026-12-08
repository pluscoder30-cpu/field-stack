# Summary — CUDA field teardown (wave 4)

**Closed source — label first.** NVIDIA CUDA's product implementation
is proprietary and was never seen, fetched, cloned, or measured. No
toolkit binaries, no headers from non-public sources, and no
proprietary code were sought. This wave is an API-surface rebuild
from public material only. Every "before" number below is a number
about the **public documentation surface inventoried**, and there is
no CUDA source tree to measure — that label travels with the numbers
wherever they are quoted.

## Sources used (public only)

- NVIDIA's public online documentation, pages saved as fetched into
  `cuda-docs/` (HTML, unmodified after measuring): CUDA Runtime API
  Memory Management page; CUDA Runtime API 12.6.1 high-level groups
  page; CUDA Programming Guide — Intro to CUDA C++ and The CUDA
  Driver API; cuBLAS API Reference; cuDNN backend API overview
  v9.1.0; NCCL API; NVRTC; nvFatbin. Full citations with per-page
  sizes and mention counts in `teardown-map-cuda.md`.
- The wave-1 HIP teardown map (`teardown-map-hip.md`) — its 25-row
  HIP → field → CUDA surface-mapping table is this conversion's
  skeleton (HIP mirrors CUDA's surface; each CUDA name takes its HIP
  row's field disposition).

## Before / after

| | Bytes | Files |
|---|---|---|
| Public documentation surface inventoried — `cuda-docs/` (excl. nothing; it has no `.git`) | 4,313,667 | 9 |
| Field build `cuda-field/` (excl. `.git` — there is none) | 39,761 | 5 |

Shrink factor: **108.5×** — *with the label caveat in the same
breath:* this factor compares a field build against a **public
documentation tree** (9 fetched doc pages), not against the CUDA
product, whose size is closed and unknowable from public material.
The factor measures how much documented surface the implemented
subset carries, nothing about the proprietary implementation.

## Replaced

- `cudaMalloc*` family (P6) → land; the 256-bit field address is the
  pointer. `cudaMallocManaged` + Unified Memory migration,
  `cudaMemPrefetchAsync`/`cudaMemAdvise` (P4, P6) → the same landing;
  prefetch/advise are success no-ops in one space.
- `cudaMemcpy*` + all `cudaMemcpyKind` directions (P4) → resolve /
  land; kinds collapse, one space, no direction.
- Device enumeration/properties + compute-capability probing
  (P1, P3) → the declared constitution: count 356, units named
  field_gpu (0–3) / field_core (4–99) / field_aux (100–355),
  `major`/`minor`/`computeCapability` = None, nothing probed.
  `cudaSetDevice` and driver `cuCtxCreate` (P1) → a recorded
  current-unit index and a context record.
- Streams/events on device queues (P10) → ordering records over
  landings, persisted in the cuda registry.
- `cudaLaunchKernel` / `cuLaunchKernel` of per-SM compiled code
  (P2, P8) → address dispatch of a registered Python kernel.
- cuBLAS handle + per-SM kernels (P2, P5) → a call-record handle and
  `openblas_field` mathematics under cuBLAS names (GemmEx, Dgemm,
  Axpy, Ddot, Dscal, Dgemv), column-major as documented, datatype
  kept — mixed-type GemmEx requests raise (P7, no promotion).
- `cudaFree*` → registry removal record.

## Omitted by name

cuDNN domain (graph API, backend descriptors, tensor-format
conversions — the P7 shape in this stack); NCCL domain (collectives
presuppose multiple devices — communicators per CUDA device, ranks
bound to devices; in the field's terms there is one address space
and no device set to collect across); nvcc/NVRTC compilation and
the fatbin model (`cuModuleLoad*`, per-SM PTX/cubin); graphs and
stream capture; texture/surface objects; cooperative kernels; peer
access / IPC / external interop; memory pools and VM management;
occupancy/function-attribute machinery; the rest of cuBLAS
(cuBLASLt/Xt, batched forms, complex/half/bfloat16/float32
surfaces); cuFFT/cuRAND/cuSOLVER/cuSPARSE/CUB/Thrust. Full list in
`cuda-field/README.md`.

## Checks — 41/41 PASS

`reports/stacks/checks/check_cuda_field.py` / `.output.txt` —
imports `cuda_field` only (which rides `hip_field`'s dispositions
and `openblas_field`), every expected value hand-computed. Covers
malloc/memcpy round-trip with all direction kinds collapsing to
identical results, managed/host allocations in the same space,
symbol memcpy, free-then-resolve raising, device enumeration vs the
constitution (356, kind boundaries, no compute capability),
set/get device and the `cuCtxCreate` record, a launched saxpy
kernel with hand-computed results, a cuBLAS-named gemm against
hand-computed column-major values, mixed-compute-type raising (no
promotion), axpy/dot/gemv hand-computed, handle call records,
stream/event ordering records, dispatch sanity, and the
cross-process persistence gate.

Corrections on the record: run 1 failed on a missing
`cudaMemcpyHostToHost` re-export (added to `__init__`); run 2 failed
at the cuBLAS read-back with a field digest error — openblas
operands landed through a second in-memory `FieldAddressSpace` over
the same store (the oneMKL wave's recorded failure). Fixed by
constructing all openblas operands with the cuda surface's own space
in `cublas.py`; re-run to 41/41 on the final code. Recorded in the
check script's docstring.

## Pristine verification

The `cuda-docs/` tree is reference material: pages were saved as
fetched and not modified after measuring (4,313,667 B / 9 files,
re-measured at summary time). The shared field layer in the field
build is byte-identical to the source (md5
`af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

No claim about CUDA's proprietary internals, which were never seen;
no field-computer/Field OS run; no actual-field residence; no stock
CUDA interop (no NVIDIA CUDA/cuBLAS import, link, or call; a field
address is not a real device pointer); no performance claim against
the proprietary product.
