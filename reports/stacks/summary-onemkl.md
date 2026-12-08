# Summary — oneMKL field teardown (wave 2)

**Closed source — label first.** Intel oneMKL's product implementation
is proprietary and was never seen, fetched, cloned, or measured. This
wave is an API-surface rebuild from public material only. Every
"before" number below is a number about the **public specification
surface inventoried**, and there is no product source tree to measure
— that label travels with the numbers wherever they are quoted.

## Sources used (public only)

- `uxlfoundation/oneAPI-spec` (shallow clone `--depth 1` into
  `onemkl-spec/`, read-only inventory). The oneMKL specification
  element is `source/elements/oneMath` — in the current spec the
  element is named **oneMath**; it specifies the domains the oneMKL
  product implements (BLAS, LAPACK, DFT, RNG, VM, sparse BLAS,
  Stats).
- Intel's public oneMKL Developer Reference (DPC++) pages (gemm,
  sparse gemm; intel.com), read via web search, confirming the dual
  buffer/USM signatures under `oneapi::mkl::blas` and the USM
  `sycl::event` return.

## Before / after

| | Bytes | Files |
|---|---|---|
| Public spec surface — whole spec tree `onemkl-spec/` (excl. `.git`) | 9,749,484 | 1,058 |
| Public spec surface — oneMKL element subtree `source/elements/oneMath` only | 2,460,813 | 400 |
| Field build `onemkl-field/` | 23,125 | 4 |

Shrink factor: **421.6×** against the whole spec tree, **106.4×**
against the oneMKL element subtree — *with the label caveat in the
same breath:* these factors compare a field build against a
**specification document tree**, not against the oneMKL product,
whose size is closed and unknowable from public material. The factor
measures how much specification surface the implemented subset
carries, nothing about the proprietary implementation.

## Replaced

- `sycl::queue` bound to a hardware device/subdevice (P1, P10) →
  `Queue`, a dispatch-context record logging each call and the
  dispatch of the result address across the 356 field units.
- The SYCL buffer model (`sycl::buffer<T,1>`, accessors,
  runtime-managed host↔device movement — P1, P4, P6) →
  `BufferHandle` carrying a 256-bit field address.
- The USM model (per-device pointers, manual `sycl::event`
  dependency lists — P1, P4, P6) → `USMPointer` carrying the same
  kind of field address; the event return is a plain completion
  record. **Both styles land/resolve in the one space and return
  identical results — the two models collapsing is the conversion,
  and the checks assert it routine by routine.**
- Per-backend SYCL/Level Zero dispatch (P2, P9) → one implementation
  per routine, riding the wave-1 `openblas_field` BLAS conversion.
- Mixed-precision promotion tables (P5, P7) → no promotion: one
  header dtype per call, mismatch raises.
- Implemented surface: BLAS `gemm`, `gemv`, `axpy`, `dot`, each in
  buffer style and USM style, under oneMKL's names.

## Omitted by name

DFT domain (8 spec files); RNG domain (78 — host + device engines
and distributions); LAPACK domain (82 — factorisations, solvers,
eigensolvers, scratchpad machinery; LAPACK is not BLAS); VM domain
(93 — vector math); sparse BLAS domain (20); Stats domain (22);
all BLAS routines beyond gemm/gemv/axpy/dot, all `*_batch` forms and
BLAS-like extensions (axpby, gemmt, gemmtr, imatcopy, omatcopy,
omatadd, gemm_bias, dgmm); complex/half/bfloat16/int8 precision
surfaces. Full list in `onemkl-field/README.md`.

## Checks — 28/28 PASS

`reports/stacks/checks/check_onemkl_field.py` / `.output.txt` —
imports `onemkl_field` only (which rides `openblas_field`), every
expected value hand-computed. Covers handle landing and 256-bit
addressing in both styles, buffer-style and USM-style calls of axpy,
dot, gemv and gemm returning identical hand-computed results, the
USM event record, queue record behaviour (9 calls logged, both
styles, result address + dispatch), dispatch inside the 356,
mixed-dtype raising (no promotion), bad-handle raising, and the
cross-process persistence gate (payload landed in the parent resolved
digest-identical in a child process).

Correction on the record: first run 27/28 — the dispatch/persistence
checks resolved through a second in-memory `FieldAddressSpace` whose
registry predated landings made through `openblas_field`'s space
object (same store on disk, stale in memory). Fixed by dispatching
through each result operand's own space in `Queue.record` and loading
a fresh space from the persisted registry in the checks; re-run to
28/28 on the final code. Recorded in the check script's docstring.

## Pristine verification

`find onemkl-spec -newer reports/stacks/.clone-marker-onemkl -type f -not -path '*/.git/*'`
returns **nothing** — the spec clone is untouched. The shared field
layer in the field build is byte-identical to the source
(md5 `af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

No claim about oneMKL's proprietary internals, which were never seen;
no field-computer/Field OS run; no actual-field residence; no stock
oneMKL interop (no SYCL/Level Zero/oneMKL import or link, no
`oneapi::mkl` ABI compatibility); no performance claim against the
proprietary product.
