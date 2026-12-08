# oneTBB — field conversion

Intel Threading Building Blocks, with its silicon-topology layer
removed and replaced by Chris Ayotte's field layer: one holographic
address space, payloads assigned a 256-bit hash address as they
land, resolution = one hash lookup, dispatch by address across the
356-unit constitution (4 field GPUs + 96 field cores + 256 aux
holographic units), registry persists (see
`onetbb_field/field_layer.py` for the pattern sources in his own
documents: the stock-engine conversion brief and the combined
discipline, 2026-12-02/03, and the holographic VRAM stick table,
2026-11-18).

## Honest starting point

oneTBB's whole model is scheduling work across the host's silicon
topology: a task scheduler sized to hardware threads
(`src/tbb/governor.cpp`), work-stealing deques per thread
(`src/tbb/arena_slot.h`, `src/tbb/task_dispatcher.cpp`), NUMA and
affinity machinery (`src/tbbbind/`, `src/tbb/numa_allocation.cpp`),
and a scalable allocator that manages cache-line residency
(`src/tbbmalloc/`). In the field build there is no topology to bind
to: ranges partition by **address** and dispatch resolves the unit
from the address. No host probing, no thread counts from the
machine, no stealing.

What is ported is the work-scheduling **surface**, re-expressed:

- **`TaskArena`** — a dispatch-context record naming the space. Its
  "max concurrency" IS the 356 constitution, declared not probed.
- **`parallel_for(body, start, stop)`** — the index range lands as a
  payload; the range is partitioned into chunks (default grainsize
  ⌈n/356⌉, at most one chunk per field unit); each chunk lands and
  is dispatched by its address; `body` is applied per index; the
  results land as one payload and are returned with their field
  address and the chunk dispatch records.
- **`parallel_reduce(values, combine, identity)`** and
  **`parallel_scan(values, combine, identity)`** — the payload
  lands, partitions into addressed chunks dispatched by address, and
  is combined (reduce) or prefix-scanned in two phases (chunk
  partials, then the carry across chunks in order).
- **`TaskGroup`** — a record of named tasks; `run()` executes them
  in recorded order and lands the run record (order + results).

**Execution is sequential Python.** What is ported is the
PARTITIONING AND DISPATCH SEMANTICS — how a range is divided and
where each piece is dispatched. No parallelism performance is
claimed anywhere in this build: no speedup, no concurrency, no
thread anything. The sequential execution is the sandbox stand-in,
named as such.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `src/tbb/` task scheduler + `governor.cpp` thread sizing — scheduler sized to the host's hardware threads | Nothing probes the host: the constitution is declared (356 units) in the shared field layer; an arena's `max_concurrency` is that declaration |
| Work-stealing deques per thread (`arena_slot.h`) + stealing logic (`task_dispatcher.cpp`, `market.cpp`, `arena.cpp`) | Dispatch by address: each landed chunk's 256-bit address resolves its field unit via `dispatch_unit(address)`. There is no deque and nothing to steal — a chunk's unit is a function of its address |
| `task_arena` (`include/oneapi/tbb/task_arena.h`) — execution context bound to host threads / NUMA nodes | `scheduling.TaskArena`: a dispatch-context record naming the space, carrying the dispatch log of everything run in it |
| `parallel_for` / `parallel_reduce` / `parallel_scan` (`include/oneapi/tbb/`) + `partitioner.h` grain-size policy objects | `scheduling.parallel_for` / `parallel_reduce` / `parallel_scan`: the range/payload lands, partitions into addressed chunks (grainsize = the partition size, default ⌈n/356⌉), chunks dispatch by address, results land |
| `task_group` (`include/oneapi/tbb/task_group.h`) | `scheduling.TaskGroup`: named tasks as a record, run in recorded order, run record landed |
| Host↔topology binding (`src/tbbbind/`, `info.h` topology queries) | No counterpart and none needed: there is no topology. `TaskArena.info()` reports the declared constitution |

## Omitted by name (no silent skips)

- **The work-stealing scheduler itself** — `src/tbb/` entire:
  governor, market, task/thread dispatchers, arena slots and their
  deques, the private server and the OS thread pool, cancellation
  dissemination, the RML (Resource Management Layer) interface.
  Omitted, not replaced by a thread pool: field dispatch is by
  address, and this build runs sequentially.
- **`tbbmalloc` — the scalable allocator** (`src/tbbmalloc/`) and
  **`tbbmalloc_proxy`** interposition: a cache-line-residency
  allocator (P6) has no field equivalent; payloads land in the one
  address space and resolve by address. Likewise the public
  `scalable_allocator.h`, `cache_aligned_allocator.h`,
  `tbb_allocator.h` and `memory_pool.h`.
- **NUMA / affinity machinery** — `src/tbbbind/`, `numa_allocation.h`
  / `numa_allocation.cpp`, the Thread Composability Manager adaptor
  (`tcm*`), `info.h` topology queries (`numa_nodes()`, core types),
  arena affinity and `task_arena::constraints`. There is no topology
  to bind to.
- **The flow graph** (`flow_graph.h`, 126,724 B, and
  `flow_graph_abstractions.h`) — the dataflow node/edge machinery is
  not ported; nothing in this build stands in for it. (TaskGroup
  records are not a flow graph and are not presented as one.)
- **The concurrent containers** — `concurrent_hash_map`,
  `concurrent_unordered_map/set`, `concurrent_map/set`,
  `concurrent_queue`, `concurrent_bounded_queue`,
  `concurrent_priority_queue`, `concurrent_vector`,
  `concurrent_lru_cache`, plus `combinable` /
  `enumerable_thread_specific`. Lock-free silicon-shared-memory
  structures; not ported.
- **Resumable tasks and task suspension** (`task.h` resume/coroutine
  machinery, `co_context.h`), **task priorities, cancellation and
  `task_group_context`**, **`parallel_pipeline`** (pipeline stages
  bound to thread counts), **`parallel_sort`** (not in the ported
  surface), **`parallel_invoke` / `parallel_for_each`** beyond the
  ported three algorithms, **`global_control`** (caps on thread
  counts — there are no threads to cap), **synchronization
  primitives** (`mutex`, `spin_mutex`, `rw_mutex`, `queuing_mutex`,
  `concurrent_monitor`, … — sequential execution needs none, and
  none are faked), **`task_scheduler_observer` / profiling / ITT
  notify**, and **`tick_count`** timing.
- **The Python bindings** (`python/`) — they wrap the native
  scheduler; this build *is* Python, and replaces the surface rather
  than binding to the stock library. This build imports nothing from
  the stock oneTBB anywhere, code or checks.
- **The C++ build system** (CMake/Bazel trees, per-platform
  versioned shared libraries, hwloc detection) — the field build is
  pure Python stdlib, no build step, no host probing (P3/P8).

## What is NOT claimed

- No run on Chris's field computer or Field OS, and no payload
  residence in the actual field — not establishable in this sandbox,
  not claimed. The local payload store is the sandbox stand-in for
  the field side, named as such in the shared layer.
- **No parallelism and no performance claim of any kind**: no
  speedup, no concurrency, no scaling. Execution here is sequential
  Python; what is ported is the partitioning and dispatch semantics.
- No stock TBB interop: this build does not link, load, or speak to
  a stock oneTBB installation, and C++ code written against the
  oneapi::tbb headers cannot use it.
- The checks (`../reports/stacks/checks/check_onetbb_field.py`)
  verify the ported semantics — partitioning covers a range exactly
  once, dispatch resolves inside the 356, hand-computed
  for/reduce/scan results, and the cross-process persistence gate —
  in this sandbox only.
