# FFTW (fftw3) — field conversion

The stock FFT library, with its silicon machinery removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as payloads land, payloads resolved by
their 256-bit field address (see `fftw_field/field_layer.py` for the
pattern sources in his own documents: the stock-engine conversion
brief and the combined discipline, 2026-12-02/03, and the holographic
VRAM stick table, 2026-11-18).

## Honest starting point

FFTW's identity *is* its silicon machinery. A stock plan is not a
description of a transform — it is the survivor of a runtime
benchmark: the planner (`kernel/planner.c`, `api/the-planner.c`)
decomposes the problem many ways, times candidate plans on the host
(`FFTW_MEASURE` / `FFTW_PATIENT`), and caches the winning
decomposition as "wisdom" (`api/*wisdom*.c`) for reuse on similar
hosts. The transform itself is executed by codelets — small,
hard-coded transforms for fixed sizes generated at build time by a
special-purpose compiler, `genfft/` (OCaml), fanned out per SIMD ISA
(SSE2 / AVX / AVX2 / AVX-512 / NEON / AltiVec / VSX / SVE …) from the
lists in `dft/simd/codlist.mk` and `rdft/simd/codlist.mk`, and probed
at runtime by `simd-support/` (CPUID and friends). Around that sit an
aligned allocator (`api/malloc.c`, `kernel/alloc.c` — payloads must
sit in SIMD-aligned host memory), thread and MPI layers that bind
execution to the host topology, and four precision variants of the
whole API.

The field conversion therefore does not port FFTW's internals. It
re-expresses the plan/execute surface honestly: **a plan is a landed
record, not a benchmark result** — creating a plan lands a small
record naming the kind, size/shape, direction, and normalization in
the address space, and the plan is that record's address. **The
transform is one algorithm** — the direct DFT definition
(X_k = Σ_j x_j · exp(sign·2πi·jk/n)), applied separably for 2-D —
computed over payloads resolved by address, with the result landed
as a new payload. In **pure Python stdlib** (`math`/`cmath` only);
this build replaces the stock library, so it imports nothing from
it, and neither do its checks.

What is ported (double precision only): `plan_dft_1d`,
`plan_dft_2d`, `plan_dft_r2c_1d`, and `execute` / `execute_address`.
FFTW's conventions are honoured exactly: `FFTW_FORWARD = -1`,
`FFTW_BACKWARD = +1` (the exponent sign), and **unnormalized in both
directions** — backward(forward(x)) = n·x (2-D: (n0·n1)·x), with no
1/n applied anywhere. The r2c plan returns the non-redundant half,
n//2 + 1 complex values, as FFTW does.

No type promotion (catalogue pattern P7): each payload keeps its own
encoding — DFT payloads are encoded `complex128`, r2c inputs
`float64` — recorded in the payload itself and checked on execute; a
plan refuses a payload of the other encoding rather than converting
it.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The planner (`kernel/planner.c`, `api/the-planner.c`) + planner flags (`FFTW_MEASURE`, `FFTW_PATIENT`, `FFTW_ESTIMATE`, `FFTW_WISDOM_ONLY`) — runtime benchmarking that times candidate decompositions on the host and picks the fastest | Nothing to benchmark: `plan_dft_*` lands a plan record naming kind/size/direction/normalization; the plan is the record's 256-bit address, resolvable in any later process |
| Wisdom (`api/export-wisdom*.c`, `api/import-wisdom*.c`, `api/import-system-wisdom.c`, `api/forget-wisdom.c`, `tools/fftw-wisdom.c`) — the on-disk cache of benchmark verdicts, keyed to the host that produced them | The field registry itself: it persists by design (his persistence gate), and what it stores is the plan record, not a host-specific timing verdict. No wisdom files, no import/export |
| `genfft/` (the OCaml codelet compiler) + the codelet families it generates per size and ISA (lists in `dft/simd/codlist.mk`, `rdft/simd/codlist.mk`; scalar trees `dft/scalar/`, `rdft/scalar/`) + the solver tables that register them (`dft/`, `rdft/`, `reodft/` solvers) | One algorithm: the direct DFT in `transform._dft_1d`, for every size. There are no per-size or per-ISA copies to generate, register, or select |
| SIMD dispatch (`simd-support/` CPUID probes + per-ISA codelet sets under `dft/simd/`, `rdft/simd/`) | Field dispatch: a payload's (or plan's) address resolves across the 356 field units (`field_layer.FieldAddressSpace.dispatch_unit`); no host CPU is probed because there is no host-silicon kernel to pick |
| Aligned allocation / residency (`api/malloc.c` — `fftw_malloc` et al., `kernel/alloc.c`, `kernel/align.c`) — payloads must be resident in SIMD-aligned host RAM before a plan can touch them | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`): landing is the placement, resolution is the read; no alignment, no allocator |
| `threads/` (pthreads/OpenMP plan execution bound to host cores) and `mpi/` (rank-distributed transforms, all-to-all transposes) | Dispatch by address across the 356 units. No threads, no ranks, no topology |
| The configure/CMake build (`configure.ac`, `CMakeLists.txt`, `Makefile.am` trees, `m4/` probes) — build-time host interrogation that decides which SIMD/codelet set to compile | Nothing to build: the field package is pure Python stdlib, the same bytes on every machine |

## Omitted by name (no silent skips)

- **Planner benchmarking and wisdom, entirely** — `FFTW_MEASURE`,
  `FFTW_PATIENT`, `FFTW_ESTIMATE`, `FFTW_ESTIMATE_PATIENT`,
  `FFTW_WISDOM_ONLY`, the timelimit machinery, wisdom import/export/
  forget, system wisdom, and the `fftw-wisdom` tool. A field plan is
  a landed record; there is no host timing to cache.
- **All codelet families** — every genfft-generated codelet (scalar
  `n`/`t`/`q` families, SIMD `n1fv_*`/`t1fv_*`/… families, rdft
  r2c/c2r/r2r codelets, reodft REDFT/RODFT codelets) and `genfft/`
  itself. One algorithm replaces the whole generated forest.
- **SIMD support and dispatch** — `simd-support/` (SSE2, AVX,
  AVX-128-FMA, AVX2, AVX-512, NEON, AltiVec, VSX, KCVI, LSX, LASX,
  SVE at every width) and the per-ISA trees under `dft/simd/` and
  `rdft/simd/`.
- **Threads and MPI layers** — `threads/` (pthreads and OpenMP
  backends, `fftw_init_threads`, thread-count planning) and `mpi/`
  (the whole distributed transform surface, transposes, MPI wisdom).
- **The other precision variants** — float (`fftwf_`), long double
  (`fftwl_`), and quad precision (`fftwq_`) APIs. Only double is
  ported; the variants are omitted, not promoted into it.
- **The guru and advanced interfaces beyond the ported subset** —
  `api/guru*.h` / `plan-guru*.c` (arbitrary stride/vector/iodim
  plans), split real/imaginary arrays (`execute-split-dft*.c`),
  `plan-many-*`, in-place vs out-of-place plan variants as distinct
  plan types, `plan-r2r-*` and the whole real-to-real family
  (REDFT/RODFT/DHT kinds in `reodft/`), c2r plans, higher-rank DFTs
  (3-D and beyond), and the Fortran 77/2003 APIs (`api/f77api.c`,
  `api/genf03.pl`).
- **FFTW's own allocation and utility surface** — `fftw_malloc` /
  `fftw_alloc_*` / `fftw_free`, `fftw_execute_dft` and the other
  plan-specific execute entry points as separate symbols (the field
  build has one `execute`), `fftw_print_plan`, `fftw_flops`,
  `fftw_cost`, `fftw_forget_wisdom`, alignment queries
  (`fftw_alignment_of`), and the `libbench2/` benchmark harness and
  `tests/` bench programs.
- **The build system** — autotools/CMake/m4 host probing and
  per-architecture packaging generally (pattern P8).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
arithmetic in the ported transform is executed by pure Python in
this sandbox — that is the sandbox stand-in for field execution,
named as such. This build does not import stock FFTW anywhere, does
not interoperate with stock FFTW plans, wisdom files, or binaries,
and **no performance claim of any kind** is made: the direct DFT is
O(n²) and is not represented as fast, competitive, or comparable to
FFTW's planned/codelet execution.
