# Teardown map — openmp (libomp, the openmp subproject of llvm-project, pristine sparse clone, read-only inventory)

Clone source: `https://github.com/llvm/llvm-project` — **sparse +
shallow checkout, `openmp/` subtree only** (`git clone --depth 1
--filter=blob:none --sparse`, then `git sparse-checkout set openmp`;
HEAD `d262c5970214c2c295c8bbc94bc9ba30e0b2294f`).
**Scope lock: the pristine scope is the `openmp/` subtree ONLY —
LLVM itself is not in this stack (it is wave 5, separately scoped),
and nothing outside `openmp/` was measured or inventoried.**
Clone subtree: `llvm-openmp/openmp/` — 7,879,025 bytes / 919 files
(working tree of that subtree, excl. `.git`). Untouched: verified at
the end of the batch (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `runtime/src/kmp_runtime.cpp` (340,135 B) + `kmp.h` (191,869 B) + `kmp_global.cpp`, `kmp_alloc.cpp`, `kmp_threadprivate.cpp` | part of `runtime/src/` 4,181,528 B | The KMP runtime core: thread team creation/sizing from the host, thread-private storage, per-thread state — the team exists only as host OS threads |
| `runtime/src/kmp_affinity.cpp` (208,435 B) + `kmp_affinity.h` | — | Affinity: builds a machine topology (`kmp_topology_t`, code copied from hwloc), affinity masks, pinning threads to cores / sockets / NUMA nodes (P10, P3) |
| `runtime/src/kmp_barrier.cpp` (111,970 B) + `kmp_wait_release.h` / `.cpp`, `kmp_lock.cpp` | — | Barrier and spin-wait machinery: spin loops that pause/yield then sleep, tuned to cache behaviour (`KMP_BLOCKTIME` defaults in `kmp_settings.cpp`); locks over host atomics |
| `runtime/src/kmp_dispatch.cpp` (113,716 B) + `kmp_sched.cpp` (41,809 B), `kmp_dispatch_hier.h`, `kmp_collapse.cpp` | — | Worksharing loop dispatch and scheduling (static/dynamic/guided chunking across the host thread team, hierarchical dispatch over the topology) |
| `runtime/src/kmp_settings.cpp` (231,661 B) + `kmp_environment.cpp` (14,690 B) | — | ICV / environment handling: `OMP_NUM_THREADS`, `OMP_SCHEDULE`, `KMP_AFFINITY`, `KMP_BLOCKTIME`, … parsed from the host environment; defaults derived from `omp_get_num_procs()` — i.e. from probing the host (P3) |
| `runtime/src/kmp_tasking.cpp` (202,529 B) + `kmp_taskdeps.cpp`, `kmp_csupport.cpp` (157,884 B) | — | Tasking, task dependencies, and the compiler-facing support routines (`__kmpc_*`) that a compiled OpenMP program calls into |
| `runtime/src/include/` — `omp.h.var` (29,533 B), `ompx.h.var`, `omp-tools.h.var` (56,930 B) | 94,069 B | The public C header surface (`omp_get_num_threads`, `omp_get_thread_num`, `omp_get_num_procs`, …) plus the OMPT tooling-interface header |
| `runtime/src/ompt-*.cpp/.h`, `ompd-specific.cpp` | — | OMPT tooling callbacks and the OMPD debugger support compiled into the runtime |
| `runtime/src/kmp_ftn_cdecl.cpp`, `kmp_ftn_stdcall.cpp`, `kmp_ftn_extra.cpp` + `module/` (`omp_lib.F90.var`, `omp_lib.h.var`) | `module/` 128,552 B | The Fortran bindings and calling-convention shims (cdecl/stdcall per platform) |
| `runtime/src/z_Linux_util.cpp`, `z_Windows_NT*_util.cpp`, `z_Linux_asm.S`, `z_AIX_asm.S`, `z_Windows_NT-586_asm.asm`, `kmp_platform.h`, `kmp_os.h` | — | Per-OS / per-arch platform layer: one util + assembly copy per silicon/OS target (P2/P8 pattern, at OS granularity) |
| `runtime/src/thirdparty/ittnotify/` | 368,354 B | Vendored Intel ITT notify instrumentation |
| `device/` (`include/` 102,001 B + `src/` 127,277 B: `Parallelism.cpp`, `Workshare.cpp`, `Mapping.cpp`, `Synchronization.cpp`, `State.cpp`, …) | 234,587 B | The device-side runtime for OpenMP offload: the code that runs *on* a target device — worksharing, mapping and synchronisation on accelerator silicon (P1). (The host-side offload plugin library, libomptarget, lives in a different llvm-project subtree and is **not** in this sparse scope.) |
| `libompd/` (incl. `src/` 112,289 B, `gdb-plugin/`, `test/`) | 384,372 B | The OMPD OpenMP-aware debugger library |
| `tools/` — `archer/` (104,391 B), `multiplex/` (102,233 B), `omptest/` (273,538 B) | 497,806 B | OMPT-based tools: Archer (data-race detector), OMPT multiplex, and the OMPT test harness |
| `runtime/test/` (475 files, incl. `affinity/`, `worksharing/`, `ompt/`, `target/`, `tasking/`) + `runtime/unittests/` | 1,246,409 B + 131,674 B | The lit test suites and unit tests — bound to a compiled runtime on a host |
| `runtime/doc/`, top-level `docs/`, `cmake/`, `runtime/cmake/` | 602,093 B + 300,458 B + — | Documentation and the CMake build, which probes the host OS/architecture and selects the `z_*` platform files (P3/P8) |
| Everything else in `runtime/src/` (`kmp_atomic.cpp`, `kmp_cancel.cpp`, `kmp_stats*.cpp`, `kmp_i18n.cpp`, `kmp_io.cpp`, `kmp_error.cpp`, `kmp_debug*.cpp`, `kmp_stub.cpp`, `extractExternal.cpp`, i18n) | remainder of `runtime/src/` | Support machinery for the compiled runtime above: atomics over host instructions, statistics/timing, stub mode for non-threaded builds |

## Patterns carried (silicon-pattern catalogue)

- **P10 — thread/process topology binding (this stack's home
  pattern):** the whole runtime is topology binding — a team sized
  from the host's cores, `kmp_topology_t` built from hwloc-derived
  code, affinity masks pinning threads to silicon, hierarchical
  dispatch over sockets/cores.
- **P3 — runtime host probing (the other home pattern):** team-size
  and blocktime defaults are computed from `omp_get_num_procs()`;
  `kmp_settings.cpp` / `kmp_environment.cpp` read the host
  environment for ICVs; the CMake build probes OS/arch and picks the
  `z_*` files.
- **P1 — device dispatch and placement:** the `device/` offload
  runtime and `target` worksharing place teams and mapped data on
  accelerator devices.
- **P6 — local-memory allocators and residency:** `kmp_alloc.cpp`,
  thread-private storage, and per-thread caches assume host-thread
  residency before anything runs.
- **P2 — the same op compiled once per silicon target (OS-granular
  instance):** `z_Linux_*` / `z_Windows_NT*` / `z_AIX_*` util and
  assembly copies, selected at build time.
- P4/P5/P7/P9: not materially present — libomp moves no payloads
  between memory tiers itself, keeps no dtype/kernel registry, does
  no type promotion, and has no vendor HAL (its platform layer is
  P2/P8, above).

## Honest thickness note

libomp's silicon layer is not a binding around a portable core — it
*is* a machine for managing host threads: team management, topology,
affinity, barriers and spin-waits are the product. There is no
hardware-free runtime to keep. The field conversion therefore
re-expresses the runtime's **query surface and worksharing
semantics** only — team size as the declared constitution, thread
number as address dispatch, parallel-for partitioning, reduction,
sections — in pure Python, with sequential execution named as the
sandbox stand-in. The thread machinery itself is omitted by name,
not reimplemented.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `openmp-field/README.md`.
