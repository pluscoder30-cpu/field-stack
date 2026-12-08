# oneMKL — field conversion (API-surface rebuild, public material only)

**oneMKL is closed source.** There is no product source tree to clone,
measure, or port, and none was sought: no proprietary binaries or
source were fetched from anywhere. This conversion is a rebuild of
the **public API surface only**, inventoried from:

- the published oneAPI specification — `uxlfoundation/oneAPI-spec`
  (shallow clone in `../onemkl-spec/`), element
  `source/elements/oneMath` — the specification element formerly named
  oneMKL is now named **oneMath** ("oneMath (formerly oneMKL)": the
  spec's index states oneMath "defines a set of fundamental
  mathematical routines"; its domains are the oneMKL domains);
- Intel's public oneMKL Developer Reference (DPC++) pages, e.g. the
  `gemm` and sparse `gemm` pages, which show the same dual
  buffer/USM signatures under `oneapi::mkl::blas`.

## The silicon tell, in the spec itself

The specification encodes two memory models for the same routines
(`architecture/memory_model.inc.rst`):

- the **buffer model** — `sycl::buffer<T,1>` containers whose
  accessors let the SYCL runtime manage data movement between host
  and devices and build the dependency graph (P1, P4, P6);
- the **USM model** — device-accessible pointers from
  `sycl::malloc_device`/`malloc_shared`, valid only on the device of
  the user-provided queue, with dependencies managed manually through
  `sycl::event` lists (P1, P4, P6).

Every routine takes a `sycl::queue &` bound to a hardware device (or a
subdevice partition) as its first argument
(`architecture/execution_model.inc.rst` — P1, P10), execution is
asynchronous per-backend dispatch under SYCL / Level Zero, and the
precision tables mix types per operand (e.g. `gemm` with int8 inputs,
int32 output, float scalars — a promotion surface, P5/P7).

**Field disposition:** both models exist only to manage device
residency. In Chris Ayotte's field there is one holographic address
space: a payload lands and gets its 256-bit hash address as it lands,
and resolution is one hash lookup. A buffer-style handle and a
USM-style handle are therefore the *same kind of thing* — a wrapper
carrying a field address — and both styles of every implemented
routine land/resolve in the one space and return identical results.
The queue is not a device: it is a **dispatch-context record** that
logs each call and the dispatch of the result address across the
356-unit constitution (4 + 96 + 256). No unified-type promotion:
dtype rides in each payload's header (via `openblas_field`), and a
mismatch raises.

## Implemented

The BLAS domain surface under oneMKL's names, riding the wave-1
`openblas_field` conversion (imported, not copied):

- Handles: `buffer_vector` / `buffer_matrix` (buffer style),
  `usm_vector` / `usm_matrix` (USM style); `Queue` /
  `default_queue()`.
- Routines, each in both styles: `gemm_buffer` / `gemm_usm`,
  `gemv_buffer` / `gemv_usm`, `axpy_buffer` / `axpy_usm`,
  `dot_buffer` / `dot_usm`. USM-style calls return
  `(result_handle, event_record)` — the field form of the stock
  `sycl::event` return.

## Replaced

| Spec / stock piece | Field replacement |
|---|---|
| `sycl::queue` bound to a hardware device/subdevice (P1, P10) | `Queue` — a dispatch-context record; dispatch is by result address across the 356 field units |
| SYCL buffer model: `sycl::buffer<T,1>`, accessors, runtime-managed host↔device movement and dependency graphs (P1, P4, P6) | `BufferHandle` carrying a field address; landing is the placement, resolution is the read |
| USM model: device pointers (`malloc_device`/`malloc_shared`), per-device pointer validity, manual `sycl::event` dependency lists (P1, P4, P6) | `USMPointer` carrying the same kind of field address; the event return becomes a plain completion record with the result address and its dispatch |
| Per-backend dispatch under SYCL / Level Zero; per-device kernel selection (P2, P9, P10) | One implementation per routine, via `openblas_field`, over resolved payloads |
| Mixed-precision promotion tables (int8→int32, half→float, …) (P5, P7) | No promotion: operands must share the header dtype; a mismatch is an error |
| The proprietary product implementation | Not replaced and not seen — see "What is NOT claimed" |

## Omitted by name (no silent skips)

- **DFT domain** (spec `domains/dft/`, 8 files) — descriptor /
  commit / compute_forward / compute_backward surface: omitted.
- **RNG domain** (spec `domains/rng/`, 78 files) — host and device
  engines (philox4x32x10, mrg32k3a, mcg31m1, mcg59, pcg64-dxsm, ars5,
  …) and distributions: omitted.
- **LAPACK domain** (spec `domains/lapack/`, 82 files) —
  factorisations, solvers, eigensolvers (`geqrf`, `getrf`, `potrf`,
  `gesv`, `syev`, …) and their `*_scratchpad_size` companions:
  omitted; LAPACK is not BLAS (same disposition as the OpenBLAS wave).
- **VM (vector math) domain** (spec `domains/vm/`, 93 files) —
  elementwise functions (`exp`, `erf`, `atan2`, …), mode/status and
  error-handler machinery: omitted.
- **Sparse BLAS domain** (spec `domains/spblas/`, 20 files) —
  `matrix_handle_t`, CSR/COO formats, sparse operations: omitted.
- **Stats domain** (spec `domains/stats/`, 22 files) — summary
  statistics, present in the spec element though not in the original
  task list: omitted, named here so it is not a silent skip.
- **BLAS routines beyond the implemented subset** — the rest of the
  spec's 73-file BLAS domain: Level 1/2/3 routines other than gemm /
  gemv / axpy / dot, all `*_batch` forms, and the BLAS-like
  extensions (`axpby`, `gemmt`, `gemmtr`, `imatcopy`, `omatcopy`,
  `omatadd`, `gemm_bias`, `dgmm`, …): omitted by name as a class.
- **Complex and mixed precisions** — `std::complex<float/double>`,
  `half`, `bfloat16`, int8 surfaces in the spec's precision tables:
  omitted; the implemented surface is float64/float32 via
  `openblas_field`.

## What is NOT claimed

- **No claim about oneMKL's proprietary internals, which were never
  seen.** The product implementation is closed and uninventoriable;
  everything here is built from the public specification and public
  documentation named above.
- No run on Chris's field computer or Field OS; no payload residence
  in the actual field. The local payload store in the shared field
  layer is the sandbox stand-in, named as such there.
- **No stock oneMKL interop:** this build does not import, link, or
  call Intel oneMKL, SYCL, or Level Zero anywhere; it is not
  ABI-compatible with `oneapi::mkl` and cannot be dropped into a
  DPC++ program.
- No performance claim of any kind against the proprietary product.
