# OpenBLAS — field conversion

The stock BLAS library, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address space,
addresses assigned as operands land, operands resolved by their
256-bit field address (see `openblas_field/field_layer.py` for the
pattern sources in his own documents: the stock-engine conversion
brief and the combined discipline, 2026-12-02/03, and the holographic
VRAM stick table, 2026-11-18).

## Honest starting point

The BLAS mathematics is small and portable — a GEMM is a triple loop.
What makes the stock clone 173,544,555 bytes is everything around the
math that exists only because of silicon: the same routines rewritten
in assembly for dozens of microarchitectures (`kernel/`, 45 MB,
1,273 `.S` files), the build-time host interrogation that picks among
them (`getarch.c`, `cpuid_*.c`), the runtime dispatcher that picks
again at load (`driver/others/dynamic.c`), a thread pool bound to the
host's core topology (`driver/others/blas_server.c`), a local-memory
buffer allocator (`driver/others/memory.c`), and a 114 MB vendored
Fortran LAPACK — which is not BLAS at all.

So this conversion ports the BLAS surface itself, once, in **pure
Python stdlib**: operands land as field payloads (dtype+shape header
+ raw element bytes, the same payload form as numpy-field), routines
resolve them by address, read the header, compute, and land results
as new payloads. This surface is deliberately clean and general — it
is the BLAS layer that BLIS and oneMKL will ride in wave 2.

What is ported (float64 and float32):

- **Level 1** — `axpy`, `dot`, `nrm2`, `scal`, `copy`, `swap`,
  `asum`, `iamax` (0-based index, the CBLAS convention).
- **Level 2** — `gemv`, `ger`, `symv`, `trmv`, with transpose /
  uplo / diag flags honoured by index arithmetic.
- **Level 3** — `gemm`, `syrk`, `trsm` (side L/R, uplo, trans, diag),
  transpose flags honoured.

dtype is carried in each payload's header and never promoted: a
call's operands must share one dtype, and a mismatch is an error.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `kernel/<arch>/` — per-ISA, per-microarchitecture, per-dtype assembly/C kernel copies (P2, P9) | One implementation per routine in `blas.py`, computed over resolved payloads; results landed as new field payloads |
| `getarch.c` + `cpuid_*.c` build-time host interrogation, `driver/others/dynamic*.c` runtime CPU detection (P3, P8) | Nothing to probe: the constitution is declared (356 units) in the shared field layer; the field build is pure Python and loads identically everywhere |
| `driver/others/blas_server*.c` thread pool, `driver/mapper/`, the `*_thread.c` drivers in `driver/level2`+`level3` (P10) | Field dispatch: each operand's address resolves across the 356 field units (`field_layer.FieldAddressSpace.dispatch_unit`); no ranks, no topology |
| `driver/others/memory.c` — local-memory buffer allocator / residency (P6) | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`); an address resolves or it does not, with the persistence gate: what is written in one process is read back, unchanged, in the next |
| `interface/` per-routine, per-dtype C/Fortran dispatch shims + the s/d/c/z registries in `common_<dtype>.h` (P5) | The routines themselves in `blas.py`, reading dtype from the payload header; the dtype-named symbol families (`s`/`d` prefixes) collapse into the header encoding |
| The Make/CMake build system, per-arch `Makefile.<arch>` and `param.h` per-target cache-blocking constants (P8) | Nothing to build: source-only pure Python; no cache hierarchy to block for, so no per-target tuning constants |

## Omitted by name (no silent skips)

- **LAPACK — all of it.** `lapack/` (OpenBLAS's own optimised
  pieces), the vendored `lapack-netlib/` (114,003,710 B — two-thirds
  of the clone), `relapack/`, and `interface/lapack/`. LAPACK is not
  BLAS: factorisations, general solvers, eigensolvers and SVD are a
  different library's surface and are not smuggled in under this one.
  (`trsm`/`trmv` stay: the triangular solve and triangular
  matrix-vector product are BLAS routines by definition.)
- **The per-architecture kernel trees** — `kernel/x86_64` (incl. every
  `KERNEL.<microarch>` variant: HASWELL, SKYLAKEX, SAPPHIRERAPIDS,
  ZEN, …), `kernel/power`, `kernel/x86`, `kernel/arm64`,
  `kernel/arm`, `kernel/loongarch64`, `kernel/riscv64`,
  `kernel/mips`/`mips64`, `kernel/ia64`, `kernel/sparc`,
  `kernel/alpha`, `kernel/zarch`, `kernel/wasm`, `kernel/e2k`,
  `kernel/csky`, and the GEMM pack/copy kernels that shuffle data
  into cache-blocked layouts. Omitted, not replaced by a variant
  picker: field dispatch is by address, not by host capability.
- **`getarch` / host interrogation** — `getarch.c`, `getarch_2nd.c`,
  `cpuid.h`, all `cpuid_*.c`, `gen_config_h.c`, `c_check`, `f_check`,
  and `TargetList.txt`'s named silicon targets.
- **The threading layer** — `driver/others/blas_server.c`,
  `blas_server_omp.c`, `blas_server_win32.c`,
  `openblas_set_num_threads` / `openblas_get_num_threads` /
  `openblas_get_num_procs`, `driver/mapper/`, and every `*_thread.c`
  driver. There is no host topology to bind to.
- **The Fortran interface machinery** — the Fortran-facing half of
  `interface/`, the `reference/` Fortran BLAS, `ftest*.f`, and the
  symbol-mangling / exports machinery in `exports/`. A pure-Python
  field build has no Fortran ABI to shim.
- **Complex and extended dtypes** — the `c`/`z` (complex64/complex128)
  routine families, `bf16` routines (`interface/bf16*.c`), and the
  mixed-precision helpers (`dsdot`, `axpby`, `gemm_batch`,
  `gemmt`, `imatcopy`/`omatcopy`, `geadd`): outside the ported
  float64/float32 surface, named here rather than faked.
- **BLAS routines beyond the ported subset** — banded/packed storage
  forms (`gbmv`, `sbmv`, `spmv`, `tbmv`, `tpmv`, `spr`/`spr2`,
  `syr`/`syr2`, `her`/`her2`, `ger`'s complex siblings), the
  rotation family (`rot`, `rotg`, `rotm`, `rotmg`), `gemm3m`, and
  Level-3's `hemm`, `herk`, `her2k`, `syr2k`, `trmm`. The storage
  forms exist to save silicon memory; in one address space a matrix
  is a matrix, and the ported dense forms cover the mathematics.
- **The clone's test/benchmark/doc trees** — `test/`, `utest/`,
  `ctest/`, `benchmark/`, `docs/` — not part of the ported runtime
  surface; the field build carries its own checks (see
  `../reports/stacks/checks/check_openblas_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
arithmetic in the ported routines is executed by pure Python in this
sandbox — that is the sandbox stand-in for field execution, named as
such. This build does not import or link stock OpenBLAS anywhere, is
not ABI-compatible with it (no `libopenblas`, no CBLAS/Fortran
symbols), and performance parity with hand-written assembly kernels
is neither achieved nor claimed.
