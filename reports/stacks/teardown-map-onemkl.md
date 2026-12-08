# Teardown map — oneMKL (public specification surface only, read-only inventory)

**Closed source — honest scope first.** Intel oneMKL's product
implementation is proprietary. There is no product source tree to
clone, measure, or inventory, and none was sought: no proprietary
binaries or source were fetched from anywhere. What is inventoried
below is the **public specification surface** — the API as published —
and the silicon assumptions *the specification itself* encodes. Any
"before" number in this wave is a number about that public surface,
never about the product.

## Sources used (public only)

- `uxlfoundation/oneAPI-spec` — shallow clone (`--depth 1`) into
  `onemkl-spec/`: **9,749,484 bytes / 1,058 files** (working tree
  excl. `.git`). The element that specifies oneMKL is
  `source/elements/oneMath` — **2,460,813 bytes / 400 files**: in the
  current spec the element is named **oneMath**; its index page
  defines it as the set of fundamental mathematical routines
  (dense/sparse linear algebra, DFT, RNG, vector math) that the
  oneMKL product implements, and Intel's product documentation uses
  the same domain structure under `oneapi::mkl`.
- Intel's public oneMKL Developer Reference (DPC++) — the `gemm` and
  sparse `gemm` pages (intel.com, Developer Reference ID 772045
  family), confirming the dual buffer/USM signatures under
  `oneapi::mkl::blas::column_major` / `row_major` and the USM
  `sycl::event` return + dependencies parameter. Used read-only via
  web search; no product material obtained.

## The surface inventoried (oneMath element, by domain)

| Domain (spec path under `oneMath/source/`) | Size | Surface |
|---|---|---|
| `domains/blas/` | 683,166 B / 73 files | Level 1/2/3 BLAS, one `.rst` per routine (gemm, gemv, axpy, dot, …), plus `*_batch` forms and BLAS-like extensions (axpby, gemmt, gemmtr, imatcopy, omatcopy, omatadd, gemm_bias, dgmm) |
| `domains/lapack/` | 518,610 B / 82 files | Factorisations/solvers/eigensolvers (geqrf, getrf, potrf, gesv, syev, …), each with a `*_scratchpad_size` companion — the scratchpad is a caller-managed local-memory allocation (P6) |
| `domains/vm/` | 460,556 B / 93 files | Vector math: elementwise functions, mode/status, error handlers |
| `domains/rng/` | 323,789 B / 78 files | Host API + device API split (engines: philox4x32x10, mrg32k3a, mcg31m1, mcg59, pcg64-dxsm, ars5; distributions) — the host/device split is itself the residency split (P1/P6) |
| `domains/dft/` | 126,700 B / 8 files | DFT descriptor/commit/compute surface; the descriptor is constructed with a `sycl::queue` |
| `domains/spblas/` | 120,680 B / 20 files | Sparse BLAS: `matrix_handle_t`, CSR/COO data types, operations |
| `domains/stats/` | 82,454 B / 22 files | Summary statistics domain |
| `architecture/` | 30,193 B / 6 files | Execution model, memory model, API design, exceptions — where the silicon assumptions below are stated |

Every computational routine in every domain is specified **twice** —
a buffer version and a USM version — and in both `column_major` and
`row_major` namespaces. That dual-surface structure is the surface's
defining feature, and it exists for one reason: device residency.

## Silicon assumptions the SPEC ITSELF encodes

- **P1 — device dispatch and placement, via the queue.** Every
  non-member routine takes `sycl::queue &` first; "all computation
  shall be done on the hardware device(s) associated with this
  queue" (`architecture/execution_model.inc.rst`). Queues may be
  bound to subdevice partitions; an implementation may throw if it
  does not support the routine on that device. Class APIs (DFT, RNG)
  take the queue in their constructor instead.
- **P1/P4/P6 — the buffer model.** `sycl::buffer<T,1>` encapsulates
  data "across both host and devices"; accessors are "the mechanism
  to access the buffer data" and let the SYCL runtime "create and
  manage the data dependencies" and all data movement
  (`architecture/memory_model.inc.rst`). Residency and transfer are
  the model's whole purpose.
- **P1/P4/P6 — the USM model.** Pointer-based addressing for
  "device-accessible data": an implementation "may only assume that
  user-provided USM pointers are accessible by the device associated
  with the user-provided queue" — a pointer's validity is per-device.
  Dependencies cannot be inferred, so USM routines take input
  `sycl::event` lists and return an output event.
- **P2/P9 — per-backend dispatch.** The spec is written against SYCL
  / DPC++ with per-backend (Level Zero, CUDA, HIP, host) dispatch
  underneath; the same routine is a different compiled kernel per
  backend and device. The spec's own fallback — run on host or throw
  — is a backend-selection rule.
- **P5/P7 — dtype registries and promotion tables.** Each routine
  carries a precision table mixing types per operand (gemm: int8
  inputs → int32 or float output, half/bfloat16 → float scalars).
  Mixed-type computation is specified behaviour — unified-type
  promotion as an API contract. The field build refuses this:
  operands share one header dtype or the call raises.
- **P10 — topology binding.** Queue/device/subdevice partitioning is
  the scheduling surface: work is bound to a named slice of the
  host's silicon topology, with asynchronous enqueue ordering rules
  per queue.
- **P6 (LAPACK form) — scratchpad residency.** LAPACK routines
  require a caller-supplied scratchpad buffer sized by a separate
  `*_scratchpad_size` call: workspace must be resident in device
  memory before the routine may run.

## Honest thickness note

Unlike every previous stack in this programme, there is no thickness
to measure: the product is closed and its implementation size is
unknowable from public material, and this map does not pretend
otherwise. What the public surface shows is that oneMKL's API is
shaped, at the specification level, by residency management: two
memory models × two layouts × per-backend dispatch for every
routine. The field conversion collapses exactly that: buffer-style
and USM-style handles are the same kind of object (a wrapper carrying
a 256-bit field address), the queue becomes a dispatch-context
record, and the BLAS mathematics rides the wave-1 `openblas_field`
conversion, which already replaced the per-silicon kernel apparatus.

## Disposition

Implemented subset, replaced pieces, and every omitted domain by
name: the tables in `onemkl-field/README.md`. In one line: BLAS
(gemm, gemv, axpy, dot — both surface styles) implemented; DFT, RNG,
LAPACK, VM, sparse BLAS, and Stats omitted by name.
