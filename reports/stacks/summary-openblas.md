# Summary — OpenBLAS field teardown (wave 1)

Source: `https://github.com/OpenMathLib/OpenBLAS` (shallow clone
`--depth 1` into `openblas/`, read-only inventory only — never
modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `openblas/` (working tree excl. `.git`) | 173,544,555 | 12,893 |
| Field build `openblas-field/` | 36,075 | 5 |

Shrink factor: **4810.7×** — stated plainly: most of that is two
things not being carried at all — the 114 MB vendored Fortran
LAPACK (`lapack-netlib/`), which is not BLAS, and the 45 MB of
per-microarchitecture kernel copies of the same routines — plus the
getarch/cpuid host interrogation, the topology-bound thread pool,
and the buffer allocator; the field build is the BLAS surface
itself, ported once, not the whole apparatus in smaller form.

## Replaced

- The per-arch kernel trees (`kernel/`, 45,175,500 B / 2,666 files —
  P2, P9) → one implementation per routine in
  `openblas_field/blas.py`, computed over resolved payloads, results
  landed as new field payloads.
- `getarch.c` + `cpuid_*.c` build-time interrogation and
  `driver/others/dynamic*.c` runtime CPU detection (P3, P8) → nothing
  to probe: the 356-unit constitution is declared in the shared field
  layer; the build is pure Python stdlib, no build step.
- The threading/topology layer (`blas_server*.c`, `driver/mapper/`,
  `*_thread.c` drivers — P10) → dispatch by address across the 356
  field units.
- `driver/others/memory.c`, the local-memory buffer allocator (P6) →
  field landing/resolution with the persistence gate.
- `interface/` per-routine, per-dtype shims and the s/d/c/z dtype
  registries (P5) → the routines read dtype from the payload header;
  operands must share one dtype — a mismatch is an error, never a
  promotion (no P7).
- Ported surface (float64 + float32): Level 1 `axpy, dot, nrm2,
  scal, copy, swap, asum, iamax`; Level 2 `gemv, ger, symv, trmv`;
  Level 3 `gemm, syrk, trsm` — transpose/uplo/diag flags honoured.
  This is the BLAS surface BLIS and oneMKL will ride in wave 2.

## Omitted by name

LAPACK in full (`lapack/`, the vendored `lapack-netlib/` at
114,003,710 B, `relapack/`, `interface/lapack/`) — it is not BLAS;
the per-architecture kernel trees incl. every `KERNEL.<microarch>`
variant and the GEMM pack/copy kernels; getarch/cpuid host
interrogation (`getarch.c`, `cpuid_*.c`, `c_check`/`f_check`,
`TargetList.txt`); the threading layer (`blas_server*.c`,
`openblas_set_num_threads` and kin, `driver/mapper/`, all
`*_thread.c`); the Fortran interface machinery and `reference/`
Fortran BLAS; complex/bf16/mixed-precision routine families
(`c`/`z` kernels, `bf16*.c`, `dsdot`, `gemm_batch`, `imatcopy`, …);
BLAS routines beyond the ported subset (banded/packed storage forms,
the rotation family, `gemm3m`, `hemm`, `herk`, `syr2k`, `trmm`, …);
and the clone's test/utest/ctest/benchmark/docs trees. Full list
with reasons in `openblas-field/README.md`.

## Checks — 42/42 PASS

`reports/stacks/checks/check_openblas_field.py` / `.output.txt` —
pure stdlib + `openblas_field` only (never the pristine clone, never
numpy), every expected value hand-computed. Covers operand landing
and 256-bit addressing, dispatch inside the 356, every ported
routine at least once, all gemm transpose paths (NN/TN/NT/TT),
symv/syrk unread-triangle behaviour (junk 999 in the un-read
triangle must not leak), trmv/trsm unit-diagonal handling, trsm
side L and R, a float32 dot and gemm with dtype carried through, a
mixed-dtype call raising (no promotion), error paths, and the
cross-process persistence gate (matrix landed in the parent resolved
byte-identical — digest-matched — in a child process).

Correction on the record: none needed — the first run passed 42/42.
One dead line in the triangular solver, left over from drafting, was
removed after that run and the checks re-run to 42/42 on the final
code; recorded in the check script's docstring.

## Pristine verification

`find openblas -newer reports/stacks/.clone-marker-openblas -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched. The shared field layer
in the field build is byte-identical to the source
(md5 `af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-BLAS interop (no `libopenblas`, no
CBLAS/Fortran ABI). The pure-Python arithmetic here is the sandbox
stand-in for field execution, named as such in the README.
