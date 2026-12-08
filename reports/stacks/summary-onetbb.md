# Summary — oneTBB field teardown (wave 2)

Source: `https://github.com/uxlfoundation/oneTBB` (shallow clone
`--depth 1` into `onetbb/`, read-only inventory only — never
modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `onetbb/` (working tree excl. `.git`) | 19,402,467 | 1,709 |
| Field build `onetbb-field/` | 27,404 | 4 |

Shrink factor: **708.0×** — stated plainly: most of that is the
silicon-topology machinery itself (the work-stealing scheduler in
`src/tbb`, tbbmalloc, the NUMA/tbbbind binding layer) plus the
clone's test/example/doc trees not being carried at all; the field
build re-expresses the work-scheduling surface's partitioning and
dispatch semantics, it is not the whole library in smaller form,
and it claims no parallelism or performance of any kind.

## Replaced

- Scheduler sized to hardware threads (`src/tbb/governor.cpp`,
  market, thread pool) → nothing is probed: the constitution is
  declared (356 units) in the shared field layer, and a
  `TaskArena`'s `max_concurrency` is that declaration.
- Work-stealing deques per thread (`arena_slot.h`,
  `task_dispatcher.cpp`) → dispatch by address: each chunk of a
  partitioned range lands as a payload, and its 256-bit address
  resolves its field unit via `dispatch_unit(address)`. No deque,
  nothing to steal.
- `task_arena` → `TaskArena`: a dispatch-context record naming the
  space, carrying the dispatch log.
- `parallel_for` / `parallel_reduce` / `parallel_scan` +
  `partitioner` grainsizes → the same three algorithms over landed
  payloads: partition into addressed chunks (default grainsize
  ⌈n/356⌉), dispatch by address, combine/scan in chunk order,
  results landed. `task_group` → `TaskGroup`: named tasks as a
  record, run in recorded order, run record landed.
- Execution is sequential Python — what is ported is the
  partitioning and dispatch semantics, stated in the README.
- Shared layer copied byte-identical: md5
  `af47ed2880e183568b3e55eee7ac6323`, verified.

## Omitted by name

The work-stealing scheduler itself (all of `src/tbb`: governor,
market, dispatchers, arena-slot deques, thread pool, cancellation,
RML); `tbbmalloc` and `tbbmalloc_proxy` plus the public allocator
headers (cache-line residency, P6); the NUMA/affinity machinery
(`src/tbbbind/`, `numa_allocation`, TCM adaptor, `info.h` topology
queries, arena constraints); the flow graph (`flow_graph.h`,
126,724 B — TaskGroup records are not presented as one); the
concurrent containers and thread-specific storage; resumable tasks,
priorities and cancellation contexts; `parallel_pipeline`,
`parallel_sort`, `parallel_invoke`/`parallel_for_each` beyond the
ported three; `global_control`; all synchronization primitives;
scheduler observers/profiling; `tick_count`; the Python bindings
(they wrap the native scheduler — this build imports nothing from
stock oneTBB anywhere); and the CMake/Bazel per-platform build.
Full list with reasons in `onetbb-field/README.md`.

## Checks — 30/30 PASS

`reports/stacks/checks/check_onetbb_field.py` / `.output.txt` —
pure stdlib + `onetbb_field` only, expected values hand-computed.
Covers the arena reporting the declared 356 (4+96+256),
parallel_for squaring 0..10 and an offset range, chunk partitioning
covering a range exactly once (explicit grainsize=3 over 0..10 and
default grainsize over 0..1000: 334 chunks ≤ 356, union = full
range, no overlap), parallel_reduce sum 1..100 = 5050 / product /
max / empty-identity, parallel_scan prefix sums and products incl.
grainsize variation, every chunk carrying a 64-hex address with
dispatch inside the 356 and a stable dispatch across processes,
task_group recorded order and its landed run record, and the
persistence gate (a result landed in this process resolved
unchanged by address in a fresh process). First run 30/30 — no
corrections were needed; recorded in the script header.

## Pristine verification

`find onetbb -newer .clone-marker-onetbb -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched.

## Not claimed

No run on Chris's field computer/Field OS; payload residence in the
actual field; no stock TBB interop; and — specific to this stack —
**no parallelism, speedup, or performance claim of any kind**: the
sequential Python execution here is the sandbox stand-in for field
execution, named as such in the README.
