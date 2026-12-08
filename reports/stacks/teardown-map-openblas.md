# Teardown map — OpenBLAS (pristine clone, read-only inventory)

Clone source: `https://github.com/OpenMathLib/OpenBLAS` (shallow clone, `--depth 1`)
Clone: `openblas/` — 173,544,555 bytes / 12,893 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `kernel/` — per-architecture kernel trees: `x86_64/` 11,810,145 B (516 files, incl. a `KERNEL.<microarch>` file per target: HASWELL, SKYLAKEX, SAPPHIRERAPIDS, ZEN, SANDYBRIDGE, COOPERLAKE, …), `power/` 8,309,699 B, `x86/` 4,582,681 B, `loongarch64/` 3,296,771 B, `arm64/` 3,063,618 B, `ia64/` 2,540,202 B, `riscv64/` 2,320,213 B, `mips/`+`mips64/` 2,657,274 B, `sparc/`, `arm/`, `alpha/`, `zarch/`, `wasm/`, plus `generic/` 2,366,378 B | 45,175,500 B / 2,666 files (1,273 `.S` assembly, 1,210 `.c`) | P2, P5, P9 | Every BLAS op exists as hand-written assembly/C copies per ISA, per vendor, per microarchitecture, and per dtype prefix (s/d/c/z); GEMM packing/copy kernels (`gemm_ncopy_*`, `gemm_tcopy_*`) exist to shuffle data into cache-blocked layouts for a specific memory hierarchy |
| `getarch.c` (73,024 B) + `getarch_2nd.c` + `cpuid.h` / `cpuid_*.c` per arch (`cpuid_x86.c` alone 73,966 B) + `gen_config_h.c`, `c_check`/`f_check`, `TargetList.txt` (141 lines of named silicon targets) | ~240,000 B | P3, P8 | The build's first act is interrogating the host: CPUID probing per architecture, compiler checks, then generating a config header for the silicon it found. `Makefile.system` + one `Makefile.<arch>` per architecture family drive a different build per target |
| `driver/others/` — threading & topology layer: `blas_server.c` (34,874 B), `blas_server_omp.c`, `blas_server_win32.c`, `memory.c` (92,067 B — the buffer allocator), `init.c`, `dynamic.c` + `dynamic_<arch>.c` (runtime CPU detection and per-arch library selection), `openblas_set_num_threads.c`, `openblas_get_num_procs.c`, `parameter.c` | 388,161 B / 34 files | P3, P6, P10 | A thread pool sized/bound to the host's core topology, a local-memory buffer allocator that payloads must be resident in before kernels touch them, and a runtime dispatcher that probes the CPU and swaps in the matching architecture's kernels |
| `driver/level3/` (incl. `gemm.c`, `gemm_thread_m/n/mn.c`, `level3_syrk_threaded.c`, `level3_thread.c`) | 586,529 B / 38 files | P10 | Level-3 drivers whose main job beyond the math is splitting the work across the thread pool by host topology |
| `driver/level2/` (incl. `gemv_thread.c`, `ger_thread.c`, `symv_thread.c`, `*_thread.c` throughout) | 505,548 B / 60 files | P10 | Same topology-bound threading for Level-2 ops |
| `driver/mapper/` | 7,726 B / 3 files | P10 | CPU-topology mapping for thread placement |
| `interface/` — the C/Fortran entry layer: one `.c` per routine (`gemm.c`, `gemv.c`, `axpy.c`, `dot.c`, `nrm2.c`, …), `interface/lapack/`, Fortran-facing machinery | 822,017 B / 119 files | P5 | Per-routine, per-dtype dispatch shims that validate, then hand off to the dtype/arch kernel selected from the registries in `common_s/d/c/z.h`, `common_level1/2/3.h` |
| `lapack/` (OpenBLAS's own optimised LAPACK pieces: `getrf/`, `getrs/`, `potrf`-family dirs, `laswp/`, `lauum/`, …) | 411,673 B / 79 files | P2 | LAPACK — **not BLAS** — with its own per-arch optimised kernels |
| `lapack-netlib/` — the vendored netlib LAPACK + BLAS reference in Fortran | 114,003,710 B / 9,039 files | P8 | Two-thirds of the entire clone by bytes: a vendored Fortran library carried so the build can compile it on the target. LAPACK is not BLAS; the Fortran toolchain binding is a build-time silicon/toolchain interrogation of its own |
| `relapack/` | 666,661 B / 101 files | — | Vendored recursive LAPACK — again LAPACK, not BLAS |
| `reference/` | 1,427,706 B / 245 files | — | The Fortran reference BLAS (`caxpyf.f`, `cgemmf.f`, …) — portable math in Fortran, superseded by the ported routines, not carried (no Fortran in a pure-Python field build) |
| Top-level per-arch headers & build system: `common_<arch>.h` ×~15, `Makefile.<arch>` ×~17, `param.h` (110,097 B of per-target tuning constants: cache block sizes per microarchitecture), `l1param.h`/`l2param.h`, `cmake/` | remainder | P2, P8 | Tuning is expressed as constants per named silicon target — block sizes for each chip's cache hierarchy — and the build selects among them |

## Patterns carried (catalogue numbers)

- **P2** — the same op compiled once per silicon target: the whole
  `kernel/` tree (per ISA × per microarch × per dtype), plus per-arch
  LAPACK kernels in `lapack/`.
- **P3** — runtime host probing: `cpuid_*.c`, `driver/others/dynamic*.c`
  (runtime CPU detection selecting the library), `openblas_get_num_procs`.
- **P5** — dtype registries: s/d/c/z kernel families and the
  `common_<dtype>.h` / `common_level*.h` dispatch tables behind every
  `interface/` shim. (No P7: BLAS never promotes — each routine is
  per-dtype by construction, which is exactly the field disposition:
  dtype stays in the payload header, ops read it, mismatches are errors.)
- **P6** — local-memory allocator: `driver/others/memory.c` buffer
  management; operands must be resident in its buffers before kernels run.
- **P8** — build-time silicon interrogation: `getarch.c`/`getarch_2nd.c`,
  `c_check`/`f_check`, `Makefile.system` + per-arch Makefiles, the
  vendored `lapack-netlib/` Fortran build.
- **P9** — vendor HAL swapping: `dynamic.c` swaps the whole kernel set
  for the detected vendor/microarchitecture at load time.
- **P10** — thread/process topology binding: `blas_server*.c` thread
  pool, `driver/mapper/`, the `*_thread.c` drivers in level2/level3,
  `openblas_set_num_threads`.

P1 (named-device dispatch) and P4 (host↔device transfer engines) do
not appear in their GPU form — OpenBLAS is CPU-only — but their CPU
forms are here: the "device" is the detected microarchitecture
(P3/P9 selection is the placement decision) and the GEMM pack/copy
kernels are the transfer engine into cache-resident buffers (counted
under `kernel/` above).

## Honest thickness note

OpenBLAS's silicon layer is, like numpy's, its foundation — but with a
different shape. The BLAS *mathematics* is small, old, and completely
portable: a GEMM is a triple loop. What fills 173 MB is everything
around that math that exists only because of silicon: the same triple
loop rewritten in assembly for dozens of microarchitectures, the
build-time and runtime interrogation that picks among the copies, the
thread pool bound to host topology, the buffer allocator, and a
114 MB vendored Fortran LAPACK that is not BLAS at all. The field
conversion therefore ports the BLAS surface itself — Level 1/2/3
routines for float64/float32, computed once, in pure Python, over
payloads resolved from the one address space — and omits the entire
selection/packing/threading/build apparatus by name. That surface is
deliberately clean and general: it is the BLAS layer BLIS and oneMKL
will ride in wave 2.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `openblas-field/README.md`. LAPACK is omitted by name —
it is not BLAS.
