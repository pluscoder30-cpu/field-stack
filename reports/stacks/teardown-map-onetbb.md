# Teardown map — oneTBB (pristine clone, read-only inventory)

Clone source: `https://github.com/uxlfoundation/oneTBB` (shallow
clone, `--depth 1`)
Clone: `onetbb/` — 19,402,467 bytes / 1,709 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

oneTBB is the purest P10 stack in the programme: it has no file
format, no model, no data of its own — its entire reason to exist is
binding work to the host's silicon topology. The task scheduler is
sized to the machine's hardware threads, tasks are stolen between
per-thread deques, arenas are pinned to NUMA nodes, and its allocator
exists to manage cache-line residency. Every one of those mechanisms
answers a question the field does not ask: there is no topology to
bind to, because ranges partition by address and dispatch resolves
the unit from the address.

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `src/tbb/` — the task scheduler core (87 files) | 1,123,890 B | `governor.cpp` sizes the scheduler from the host: `default_num_threads()` / `default_num_threads` drive arena slot counts; `market.cpp`/`arena.cpp` run the worker market; `task_dispatcher.cpp` implements work stealing (`set_stealing_threshold`, `can_steal()`); `arena_slot.h` is the per-thread ready-task deque (head/tail over a task pool) that other threads steal from; `thread_dispatcher*`, `threading_control*`, `private_server.cpp` manage the actual OS thread pool |
| `src/tbb/` NUMA / affinity / topology machinery | (inside `src/tbb` above) | `numa_allocation.cpp`, `tcm.h`/`tcm_adaptor.cpp` (Thread Composability Manager), `load_tbbbind.h` + `cgroup_info.h`: the scheduler interrogates the machine's NUMA topology, core types and cgroup limits and binds arenas/threads to them (P3 probing in service of P10 binding) |
| `src/tbbbind/` | 38,660 B | The topology-binding library loaded at runtime (`tbb_bind.cpp`): queries hwloc-style topology and applies thread affinity masks — the literal silicon-topology binding layer |
| `src/tbbmalloc/` — the scalable allocator (22 files) | 331,819 B | A malloc replacement whose design centre is cache-line residency and false-sharing avoidance: `shared_utils.h` ("Best estimate of cache line size, for the purpose of avoiding false sharing"), `large_objects.h` bins moved across cache lines, per-thread block pools so allocations stay on the allocating core's caches (P6 residency, managed at cache-line granularity) |
| `src/tbbmalloc_proxy/` | 74,645 B | Interposition layer that reroutes the process's global `malloc`/`new` through tbbmalloc — residency management imposed on code that never asked for it |
| `include/oneapi/tbb/` — the public API surface (96 files) | 1,445,292 B | The declared surface: `task_arena.h` (an execution context whose `max_concurrency` defaults to the host's hardware threads), `task.h`/`task_group.h`, the parallel algorithms (`parallel_for.h` 23,505 B, `parallel_reduce.h`, `parallel_scan.h`, `parallel_sort.h`, `parallel_invoke.h`, `parallel_pipeline.h`, `parallel_for_each.h`), `partitioner.h` (grain-size / stealing policy objects), `flow_graph.h` (126,724 B — the dataflow graph), the concurrent containers (`concurrent_hash_map.h`, `concurrent_queue.h`, `concurrent_vector.h`, …), `scalable_allocator.h` / `cache_aligned_allocator.h` (`cache_line_size()` is part of the public API), `numa_allocation.h`, `info.h` (topology queries: `info::numa_nodes()`, core types), `global_control.h` (caps on parallelism/thread counts) |
| `include/oneapi/tbb/detail/` | 654,326 B | The implementation headers behind the surface: scheduler interfaces, `_task.h`, machine-specific atomics and pause/yield intrinsics per architecture |
| `test/` + `examples/` + `doc/` | 3,511,962 B + 3,535,473 B + 3,155,460 B | Conformance tests, examples and docs for the above; not runtime, not carried |
| `python/` | 113,816 B | Python bindings that wrap the same native scheduler (used downstream e.g. by numba) — a binding onto the silicon scheduler, not a separate surface |
| Build system (CMake/Bazel trees, `cmake/`, `integration/`) | remainder | Probes the host (compiler, architecture, hwloc availability, thread model) and compiles per-target binaries; versioned shared libraries per platform (P8) |

## Patterns carried (silicon-pattern catalogue)

- **P10 — Thread/process topology binding (this stack's home
  pattern).** The whole library: scheduler sized to hardware threads
  (`governor.cpp`), work-stealing deques per thread (`arena_slot.h`,
  `task_dispatcher.cpp`), NUMA/affinity binding (`src/tbbbind/`,
  `numa_allocation.cpp`, `tcm_adaptor.cpp`), thread-pool market
  (`market.cpp`). Field disposition: ranges partition by the field
  addresses of their landed chunks; `dispatch_unit(address)` resolves
  the unit from the address across the declared 356-unit constitution.
  No ranks, no topology, no stealing — there is nothing to steal
  from, because a chunk's unit is a function of its address.
- **P6 — Local-memory allocators and residency.** `src/tbbmalloc/` +
  `tbbmalloc_proxy/`: per-thread pools and cache-line placement so
  data is resident in the right core's cache before it is touched.
  Field disposition: payloads land in the one address space;
  resolution is the read. No allocator, no residency model.
- **P3 — Runtime host probing.** `governor` thread counts, cgroup
  limits (`cgroup_info.h`), core-type/NUMA queries behind
  `info.h`, tbbbind's topology load. Field disposition: nothing is
  probed; the constitution (356) is declared, and an arena's max
  concurrency *is* that declaration.
- **P2 — The same op compiled once per silicon target** (weaker
  here): per-architecture atomics/intrinsics in `detail/` and the
  per-platform compiled scheduler binaries. Field disposition: one
  pure-Python implementation.
- **P8 — Build-time silicon interrogation and per-arch packaging.**
  CMake/Bazel host probing, per-platform versioned libraries. Field
  disposition: no build step; source-only pure Python.

## Honest thickness note

oneTBB's silicon layer is not a binding around something portable —
it *is* the library. The scheduler, the stealing deques, the NUMA
machinery and the allocator are the product; what sits above them
(the algorithm surface: `parallel_for` / `parallel_reduce` /
`parallel_scan`, the arena as a named execution context, the task
group as a named set of tasks) is a *semantics* — partition a range,
dispatch the pieces, combine the results — and that semantics is
exactly what survives conversion, re-expressed over field addresses.
The field build therefore ports the partitioning and dispatch
semantics and names everything else as omitted. Execution in this
sandbox is sequential Python; no parallelism, and no performance of
any kind, is claimed — what is ported is *where work is dispatched
to and how the range is divided*, which in the field build is a
function of addresses, not of the host.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `onetbb-field/README.md`.
