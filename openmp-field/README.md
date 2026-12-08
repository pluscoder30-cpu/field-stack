# openmp (libomp) — field conversion

The stock OpenMP runtime — the `openmp/` subproject of llvm-project
only; LLVM itself is a separate stack — with its silicon substrate
removed and replaced by Chris Ayotte's field layer: one holographic
address space, addresses assigned as payloads land, payloads resolved
by their 256-bit field address (see `openmp_field/field_layer.py` for
the pattern sources in his own documents: the stock-engine conversion
brief and the combined discipline, 2026-12-02/03, and the holographic
VRAM stick table, 2026-11-18).

## Honest starting point

Stock libomp is a machine for managing host threads: it sizes a
thread team from the host's cores, builds a machine topology
(hwloc-derived code in `kmp_affinity.cpp`), pins threads to silicon
with affinity masks, reads ICVs from the host environment, and
synchronises threads with barrier / spin-wait machinery tuned to
cache behaviour. There is no hardware-free runtime core to keep.
So this conversion does not port the thread machinery: it
re-expresses the runtime's **query surface and worksharing
semantics** over the field layer, in **pure Python stdlib**.

What is ported:

- `omp_get_num_threads()` = **356** — the declared constitution
  (4 field GPUs + 96 field cores + 256 aux units), never the host.
  `omp_get_max_threads()` and `omp_get_num_procs()` return the same
  356: no host is probed, ever.
- `omp_get_thread_num(payload)` = the dispatch unit resolved from
  the payload's 256-bit address (`dispatch_unit`), with
  `omp_get_thread_kind()` / `omp_dispatch_unit()` giving its kind.
- A **parallel-for** construct over a landed payload:
  `parallel_for(payload, func)` partitions the indices by address
  dispatch — the payload's dispatch unit is the base, index `i`
  goes to unit `(base + i) % 356` — applies `func(index, value)`,
  and lands the results as a new payload. `partition_indices()` /
  `assignment_for_index()` expose the partition itself; a partition
  is exact (every index exactly once, no overlap, no gap).
- A **reduction** clause over a payload: `reduction(payload, op)`
  for `sum` / `prod` / `min` / `max`, or a `(callable, identity)`
  pair.
- **Sections** as named task records: `sections({...})` runs each
  named callable, lands its result as its own payload, and returns
  `TaskRecord`s carrying name, result, address and dispatch unit.

**Execution is sequential Python in this sandbox.** What is ported
is the partitioning / dispatch semantics and the runtime's query
surface — not parallel execution itself. That is stated here, not
implied otherwise.

## Replaced

| Stock piece (pristine subtree) | Field replacement |
|---|---|
| Thread team sized from the host (`kmp_runtime.cpp`, `OMP_NUM_THREADS` / `omp_get_num_procs()` defaults in `kmp_settings.cpp`) | The declared constitution: `omp_get_num_threads()` = 356 (4 + 96 + 256), a constant, with no host probing anywhere |
| Affinity + topology detection (`kmp_affinity.cpp`, `kmp_topology_t`, affinity masks) | Nothing to detect or pin: `omp_get_thread_num(payload)` resolves the unit from the payload's address across the 356 units |
| Worksharing loop dispatch (`kmp_dispatch.cpp`, `kmp_sched.cpp`) | `partition_indices` / `parallel_for`: indices partitioned by address dispatch from the payload's base unit, exact coverage |
| Barrier / spin-wait synchronisation (`kmp_barrier.cpp`, `kmp_wait_release.*`, `KMP_BLOCKTIME`) | No threads, no waits: work is an ordering of address-dispatch assignments over landed payloads; a construct completes when its partition has been applied and its result landed |
| ICV / environment handling (`kmp_environment.cpp`, most of `kmp_settings.cpp`) | No environment is read: the only "settings" are the declared constitution constants in `field_layer.py` |
| Host-RAM thread residency (`kmp_alloc.cpp`, thread-private storage) | Field landing/resolution (`FieldAddressSpace.land/resolve`) with the persistence gate: what is written in one process is read back, unchanged, in the next |

## Omitted by name (no silent skips)

- **The KMP thread machinery itself** — team creation, thread
  lifecycle, thread-private storage, master/serial handling
  (`kmp_runtime.cpp`, `kmp_global.cpp`, `kmp_threadprivate.cpp`,
  `kmp_invoke_microtask.cpp`, …): there are no host threads in a
  field build.
- **Affinity and topology detection** — `kmp_affinity.cpp/.h`, the
  hwloc-derived topology code, affinity masks, `KMP_AFFINITY` /
  `OMP_PROC_BIND` / places handling. No probing, no affinity, by
  design.
- **Barrier / spin implementations** — `kmp_barrier.cpp`,
  `kmp_wait_release.cpp/.h`, `kmp_lock.cpp`, the spin/yield/sleep
  tuning and `KMP_BLOCKTIME`. No spin waits.
- **The device-offload surface in this subtree** — `device/` (the
  device-side runtime: `Parallelism.cpp`, `Workshare.cpp`,
  `Mapping.cpp`, `Synchronization.cpp`, …) and `kmp_device_env.*`.
  (The host-side libomptarget plugin library lives outside the
  `openmp/` subtree and was never in this stack's scope.)
- **OMPT tooling interface** — `ompt-*.cpp/.h`, `omp-tools.h.var`,
  and `tools/` (Archer, OMPT multiplex, omptest).
- **OMPD** — `libompd/` and `ompd-specific.*`, the debugger support.
- **The Fortran and full C/C++ bindings beyond the ported surface**
  — `kmp_ftn_*.cpp`, `module/` (`omp_lib.F90.var`), and every
  `omp_*` routine not listed under "What is ported" (locks, timers,
  nested parallelism, teams/taskloop constructs, affinity queries,
  memory allocators, …), plus the compiler-facing `__kmpc_*`
  support routines in `kmp_csupport.cpp` and the tasking engine
  (`kmp_tasking.cpp`, `kmp_taskdeps.cpp`) behind them — sections
  are ported as named task *records*, not as a task scheduler.
- **Per-OS/per-arch platform layer** — `z_Linux_*`, `z_Windows_NT*`,
  `z_AIX_*` util and assembly files, `kmp_platform.h` selection,
  and the CMake host probing that picks them: the field build is
  source-only pure Python and loads identically everywhere.
- **Vendored ITT notify** (`runtime/src/thirdparty/ittnotify/`),
  runtime statistics/timing (`kmp_stats*.cpp`), stub mode
  (`kmp_stub.cpp`), and the clone's **tests** (`runtime/test/`,
  `runtime/unittests/`, `libompd/test/`), docs and build trees —
  not part of the ported runtime surface; not carried.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/stacks/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. The sequential pure-Python execution here is the sandbox
stand-in for field execution, named as such. This build does not
interoperate with stock libomp (no compiled ABI, no `__kmpc_*`
surface, no link compatibility), and **no speedup claim** is made:
nothing here runs in parallel, and performance parity with the
compiled stock runtime is neither achieved nor claimed.
