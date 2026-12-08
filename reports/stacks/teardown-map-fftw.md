# Teardown map — FFTW (fftw3) (pristine clone, read-only inventory)

Clone source: `https://github.com/FFTW/fftw3` (shallow clone, `--depth 1`)
Clone: `fftw3/` — 2,484,156 bytes / 589 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `api/` (83 files) | 157,461 B | The public surface: `fftw3.h`, the `plan-*.c` family (basic, `plan-many-*`, `plan-guru-*` incl. 64-bit guru, r2r/c2r/r2c/split variants), `execute*.c`, `the-planner.c`, and the wisdom machinery (`export-wisdom*.c`, `import-wisdom*.c`, `import-system-wisdom.c`, `forget-wisdom.c`) plus `malloc.c` (aligned `fftw_malloc`) and the Fortran 77/2003 API (`f77api.c`, `genf03.pl`) |
| `kernel/` (46 files) | 186,468 B | The engine room: `planner.c` (the runtime benchmarker — cost estimation, plan timing, timelimit impatience), `plan.c`/`problem.c`/`solver.c`/`solvtab.c` (the solver registry plans are assembled from), `timer.c` + `cycle.h` (host cycle counters the planner times with), `alloc.c`/`kalloc.c`/`align.c` (aligned host-memory allocation), `twiddle.c`, `primes.c`, `hash.c`/`md5.c` (plan/wisdom hashing) |
| `genfft/` (59 files, OCaml) | 255,830 B | **P2/P8 at the source:** a special-purpose compiler that *generates* the codelets — `gen_notw.ml`, `gen_twiddle.ml`, `gen_r2cf.ml`, `gen_r2cb.ml`, `gen_r2r.ml`, `gen_hc2c.ml`, `gen_mdct.ml`, … — with its own scheduler/simplifier (`schedule.ml`, `algsimp.ml`, `simd.ml`, `simdmagic.ml`). The shipped clone carries the generator and the codelet *lists*; the generated `.c` codelets themselves are produced at build time |
| Codelet families (build-time generated) | — (lists only in clone) | `dft/simd/codlist.mk` (79 lines: `n1fv_<n>`, `n2fv_`, `n1bv_`, `t1fv_<r>`, `q1*` … hard-coded transforms per size, forward and backward) and `rdft/simd/codlist.mk` name the codelets genfft emits — one family per transform kind × size × direction, then fanned out per ISA under `dft/simd/` and `rdft/simd/` (altivec, avx, avx-128-fma, avx2, avx2-128, avx512, kcvi, lasx, lsx, neon, sse2, sve128…sve2048, vsx, generic-simd128/256); scalar codelet trees at `dft/scalar/codelets/`, `rdft/scalar/{r2cf,r2cb,r2r}/` |
| `dft/` (76 files) | 167,105 B | The complex-DFT solvers that assemble codelets into plans: Cooley–Tukey (`ct.c`, `kdft-dit.c`, `kdft-dif.c`), `direct.c`, `generic.c` (arbitrary-size), `rader.c`, `bluestein.c`, `buffered.c`, `indirect.c`, rank/vector-rank decomposition (`rank-geq2.c`, `vrank-geq1.c`) |
| `rdft/` (88 files) | 277,015 B | The real-input solvers: r2c/c2r (`direct-r2c.c`, `kr2c.c`), half-complex Cooley–Tukey (`hc2hc*.c`, `ct-hc2c*.c`), r2r (`kr2r.c`, `direct-r2r.c`), DHT, plus its own scalar/simd codelet trees |
| `reodft/` (12 files) | 76,801 B | The real-even/odd (DCT/DST) solvers: `redft00e-*`, `reodft00e-splitradix.c`, `reodft010e-*`, `reodft11e-*`, `rodft00e-*` |
| `simd-support/` (38 files) | 198,989 B | **P3:** runtime host probing and per-ISA support — `x86-cpuid.h`, `amd64-cpuid.h`, and one support file + header per ISA (`sse2.c`, `avx.c`, `avx2.c`, `avx512.c`, `neon.c`, `altivec.c`, `vsx.c`, `kcvi.c`, `lsx.c`, `lasx.c`, `sve.c`, masked-SVE headers at six widths, `taint.c`) |
| `threads/` (13 files) | 57,654 B | **P10:** pthreads and OpenMP (`openmp.c`) plan execution bound to host core counts; threaded rank/vector-rank solvers |
| `mpi/` (43 files) | 251,012 B | **P10:** the distributed surface — MPI plans, rank-decomposed DFT/rdft solvers, all-to-all and pairwise transposes (`transpose-alltoall.c`, `transpose-pairwise.c`), MPI wisdom (`wisdom-api.c`) |
| `libbench2/` (39 files) + `tests/` + `tools/` | 188,055 B | The benchmark harness the planner's philosophy extends into user space (`speed.c`, `bench-main.c`, verify-*), the bench test programs, and the `fftw-wisdom` tool (`tools/fftw-wisdom.c`) that pre-computes wisdom for a host |
| Build system: `configure.ac`, `CMakeLists.txt`, `Makefile.am` trees, `m4/` (acx_mpi, acx_pthread, acx_sve, ax_cc_maxopt, compiler-vendor probes) | — | **P8:** the build interrogates the host (compiler, ISA, MPI, threads) and generates a different artifact — different codelet set, different SIMD support — per architecture |
| `doc/` (38 files) | 472,022 B | Manual (texinfo) incl. `threads.texi`, `mpi.texi`, wisdom documentation — not runtime, not carried |

## Patterns carried (silicon-pattern catalogue)

- **P2 — same op compiled once per silicon target:** the extreme
  case in the programme so far. The DFT exists as genfft-generated
  codelets per size × direction × kind, multiplied again per SIMD
  ISA. The copies *and* the generator are the silicon layer.
- **P3 — runtime host probing:** `simd-support/` CPUID probing picks
  the codelet set at runtime; the planner additionally *benchmarks
  the host itself* (below).
- **P3, planner form (the stack's signature):** the planner is a
  runtime host-benchmarking engine — `FFTW_MEASURE`/`FFTW_PATIENT`
  time candidate decompositions with `kernel/timer.c` cycle counters
  and cache the verdict as **wisdom** (`api/*wisdom*.c`), a
  host-specific cache file format with its own import/export/system
  locations and tool. No other stack in the catalogue carries a
  benchmark-and-cache layer as its central API act.
- **P5 — dtype/kernel registries:** the solver registry
  (`kernel/solvtab.c`, per-module `conf.c`) keyed by problem kind,
  plus four precision instantiations of the whole library
  (double/float/long-double/quad — separate `fftw_`/`fftwf_`/
  `fftwl_`/`fftwq_` symbols throughout `api/`).
- **P6 — local-memory allocators and residency:** `fftw_malloc`
  (`api/malloc.c`) exists because plans require SIMD-aligned,
  host-resident buffers; `kernel/align.c` tracks alignment of user
  arrays and plans change if alignment changes.
- **P8 — build-time silicon interrogation:** configure/CMake/m4
  probes + genfft codelet generation produce a per-arch artifact.
- **P10 — thread/process topology binding:** `threads/` sizes
  execution to host cores (pthreads/OpenMP); `mpi/` shards transforms
  across process ranks with topology-dependent transposes.
- **P1/P4/P7/P9:** P1 weakly (no named devices — execution is always
  "this host", which is the assumption itself); P4 weakly (no memory
  tiers, but MPI transposes are a transfer engine between ranks);
  **P7 explicitly refused by the field build** — FFTW itself keeps
  precisions separate, and the field build keeps payload encodings
  separate the same way; P9 in effect (SIMD support is a HAL swapped
  per ISA, dispositioned with P2).

## Honest thickness note

FFTW's silicon layer is not a binding around a portable core — like
numpy, it is the foundation, but with an extra storey: not only is
every transform a compiled, per-ISA artifact (generated by its own
compiler, no less), the *choice* among decompositions is itself a
runtime benchmark against the host, cached as wisdom. There is no
hardware-free plan concept in stock FFTW to keep: a plan only means
"the fastest decomposition this host timed". The field conversion
therefore redefines the plan as what it names — a landed record of
kind, size, direction, normalization — and the transform as one
algorithm, and omits the benchmarking, the wisdom, the codelets, and
the ISA fan-out by name. The DFT mathematics itself (sign and
normalization conventions) is portable and is honoured exactly.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `fftw-field/README.md`.
