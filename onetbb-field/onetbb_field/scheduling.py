"""The work-scheduling surface of oneTBB, re-expressed over the field layer.

Stock oneTBB schedules work across the host's silicon topology: a
task scheduler sized to hardware threads, work-stealing deques per
thread, NUMA/affinity binding, and arenas whose max concurrency is
whatever the machine reports. None of that exists here, because
there is no topology to bind to:

* A payload (an index range, or a sequence of values) lands in the
  one holographic address space and gets its 256-bit hash address as
  it lands (``field_layer.FieldAddressSpace.land``).
* The range is partitioned into chunks; each chunk lands as its own
  payload and gets its own field address.
* Dispatch is resolved from the chunk's address:
  ``dispatch_unit(address)`` names the field unit (of the declared
  356-unit constitution: 4 field GPUs + 96 field cores + 256 aux)
  that the chunk runs on. No host is probed, no thread count is read
  from the machine, and no work is stolen — a chunk's unit is a
  function of its address.
* A ``TaskArena`` is a dispatch-context record naming the space. Its
  max concurrency IS the 356 constitution — declared, not probed.

Execution in this sandbox is sequential Python: the callable is
applied chunk by chunk, in range order. What is ported is the
PARTITIONING AND DISPATCH SEMANTICS — how the range is divided and
where each piece is dispatched — not parallel execution, and no
parallelism performance is claimed anywhere in this build.
"""

from __future__ import annotations

import json
import math

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space


def _encode(obj) -> bytes:
    return json.dumps(obj).encode("utf-8")


def _decode(payload: bytes):
    return json.loads(payload.decode("utf-8"))


def _chunk_bounds(n: int, grainsize: int | None) -> list[tuple[int, int]]:
    """Partition [0, n) into contiguous chunks, each at most grainsize.

    Default grainsize: ceil(n / 356), so a range is divided into at
    most one chunk per field unit of the constitution. The chunks
    cover the range exactly once — contiguous, ordered, no overlap,
    no gap (the checks verify this directly).
    """
    if n <= 0:
        return []
    if grainsize is None:
        grainsize = max(1, math.ceil(n / FIELD_UNITS_TOTAL))
    if grainsize <= 0:
        raise ValueError("grainsize must be positive")
    bounds = []
    start = 0
    while start < n:
        end = min(n, start + grainsize)
        bounds.append((start, end))
        start = end
    return bounds


class DispatchRecord:
    """One dispatched chunk: its range, its field address, its unit."""

    def __init__(self, op: str, start: int, end: int, address: str, unit: dict):
        self.op = op
        self.start = start
        self.end = end
        self.address = address
        self.unit = unit

    def as_dict(self) -> dict:
        return {
            "op": self.op,
            "start": self.start,
            "end": self.end,
            "address": self.address,
            "unit": self.unit["unit"],
            "kind": self.unit["kind"],
            "of_total": self.unit["of_total"],
        }


class TaskArena:
    """A dispatch-context record naming the field address space.

    Stock counterpart: ``tbb::task_arena`` — an execution context
    whose max concurrency defaults to the host's hardware threads.
    Here the arena names a space, and its max concurrency is the
    declared constitution: 356 field units, never probed.
    """

    def __init__(self, name: str = "default", space: FieldAddressSpace | None = None):
        self.name = name
        self.space = space if space is not None else default_space()
        self.dispatch_log: list[DispatchRecord] = []

    @property
    def max_concurrency(self) -> int:
        """The constitution, declared: 4 + 96 + 256 = 356. Not probed."""
        return FIELD_UNITS_TOTAL

    def info(self) -> dict:
        return {
            "name": self.name,
            "max_concurrency": self.max_concurrency,
            "units": {"field_gpu": 4, "field_core": 96, "field_aux": 256},
            "landed_payloads": len(self.space),
        }

    def execute(self, fn):
        """Run ``fn`` inside this arena's dispatch context (recorded)."""
        return fn()

    # -- dispatch plumbing -------------------------------------------------
    def _dispatch_chunks(self, op: str, name: str, values: list | None,
                         bounds: list[tuple[int, int]]) -> list[DispatchRecord]:
        records = []
        for i, (start, end) in enumerate(bounds):
            chunk = {"op": op, "arena": self.name, "start": start, "end": end}
            if values is not None:
                chunk["values"] = values[start:end]
            address = self.space.land(f"{name}:chunk:{i}", _encode(chunk))
            unit = self.space.dispatch_unit(address)
            record = DispatchRecord(op, start, end, address, unit)
            records.append(record)
            self.dispatch_log.append(record)
        return records


class ParallelResult:
    """The landed result of a parallel_for: values, address, dispatch."""

    def __init__(self, values: list, address: str, chunks: list[DispatchRecord]):
        self.values = values
        self.address = address          # field address of the landed result
        self.chunks = chunks            # DispatchRecords, in range order

    def __iter__(self):
        return iter(self.values)

    def __len__(self):
        return len(self.values)

    def __getitem__(self, i):
        return self.values[i]

    def __eq__(self, other):
        if isinstance(other, list):
            return self.values == other
        return NotImplemented

    def __repr__(self):
        return f"ParallelResult({self.values!r}, address={self.address[:12]}…)"


def _arena_or_default(arena: TaskArena | None) -> TaskArena:
    return arena if arena is not None else TaskArena()


def parallel_for(body, start: int, stop: int, grainsize: int | None = None,
                 arena: TaskArena | None = None, name: str = "parallel_for") -> ParallelResult:
    """Apply ``body(index)`` over [start, stop), partitioned by address.

    The index range lands as a payload; the range is partitioned into
    chunks (see ``_chunk_bounds``); each chunk lands, is dispatched by
    its address, and ``body`` is applied per index within the chunk.
    Results are collected in index order and landed as one payload.
    """
    arena = _arena_or_default(arena)
    if stop < start:
        raise ValueError("stop must be >= start")
    n = stop - start
    arena.space.land(name, _encode({"op": "parallel_for", "start": start, "stop": stop}))
    bounds = _chunk_bounds(n, grainsize)
    records = arena._dispatch_chunks("parallel_for", name, None, bounds)
    values: list = [None] * n
    for (s, e) in bounds:
        for i in range(s, e):
            values[i] = body(start + i)
    address = arena.space.land(f"{name}:result", _encode(values))
    return ParallelResult(values, address, records)


def parallel_reduce(values, combine, identity, grainsize: int | None = None,
                    arena: TaskArena | None = None, name: str = "parallel_reduce"):
    """Reduce a sequence: partition by address, combine chunk by chunk.

    The payload lands; it is partitioned into chunks; each chunk
    lands and is dispatched by its address; each chunk is reduced
    with ``combine`` starting from ``identity``, and the chunk
    results are combined in chunk order. ``combine`` is assumed
    associative in the stock sense (as with ``tbb::parallel_reduce``).
    """
    arena = _arena_or_default(arena)
    vals = list(values)
    arena.space.land(name, _encode({"op": "parallel_reduce", "values": vals}))
    bounds = _chunk_bounds(len(vals), grainsize)
    arena._dispatch_chunks("parallel_reduce", name, vals, bounds)
    result = identity
    for (s, e) in bounds:
        chunk_result = identity
        for v in vals[s:e]:
            chunk_result = combine(chunk_result, v)
        result = combine(result, chunk_result)
    arena.space.land(f"{name}:result", _encode(result))
    return result


def parallel_scan(values, combine, identity, grainsize: int | None = None,
                  arena: TaskArena | None = None, name: str = "parallel_scan") -> list:
    """Inclusive prefix scan over a payload, partitioned by address.

    Chunk partials are computed per dispatched chunk, then the scan
    is carried across chunks in order — the two-phase shape of
    ``tbb::parallel_scan``, with the phases dispatched by address.
    Returns the inclusive scan as a list, landed as a payload.
    """
    arena = _arena_or_default(arena)
    vals = list(values)
    arena.space.land(name, _encode({"op": "parallel_scan", "values": vals}))
    bounds = _chunk_bounds(len(vals), grainsize)
    arena._dispatch_chunks("parallel_scan", name, vals, bounds)
    # Phase 1: per-chunk totals. Phase 2: carry across chunks in order.
    out: list = [None] * len(vals)
    carry = identity
    for (s, e) in bounds:
        running = carry
        for i in range(s, e):
            running = combine(running, vals[i])
            out[i] = running
        carry = running
    arena.space.land(f"{name}:result", _encode(out))
    return out


class TaskGroup:
    """A named set of tasks, run in recorded order.

    Stock counterpart: ``tbb::task_group`` — tasks spawned into the
    scheduler and waited on. Here a group is a record: tasks are
    added under names, ``run()`` executes them in the order they were
    recorded (sequential Python), each task's callable is dispatched
    in this group's arena context, and the run — order and results —
    is landed as a payload in the space.
    """

    def __init__(self, name: str = "task_group", arena: TaskArena | None = None):
        self.name = name
        self.arena = _arena_or_default(arena)
        self._tasks: list[tuple[str, object]] = []
        self.results: dict = {}
        self.record_address: str | None = None

    def add(self, task_name: str, fn) -> "TaskGroup":
        self._tasks.append((task_name, fn))
        return self

    @property
    def order(self) -> list[str]:
        return [n for n, _ in self._tasks]

    def run(self) -> dict:
        self.results = {}
        for task_name, fn in self._tasks:
            self.results[task_name] = self.arena.execute(fn)
        self.record_address = self.arena.space.land(
            f"{self.name}:record",
            _encode({"group": self.name, "order": self.order,
                     "results": self.results}),
        )
        return self.results

    def wait(self) -> dict:
        """Stock groups separate run and wait; here run() is the run —
        wait() returns the recorded results of the last run."""
        return self.results
