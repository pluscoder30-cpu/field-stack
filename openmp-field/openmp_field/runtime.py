"""The OpenMP runtime surface, re-expressed over the field layer.

Stock libomp sizes a thread team from the host's cores, binds threads
to silicon with affinity masks, and synchronises them with barrier /
spin-wait machinery tuned to cache behaviour. This module ports none
of that machinery. What is ported is the runtime's *query surface*
and its *worksharing semantics*, re-expressed in Chris Ayotte's terms:

* the team size is the declared constitution — 356 units
  (4 field GPUs + 96 field cores + 256 aux) — never the host;
* a payload lands in the one holographic address space and gets a
  256-bit hash address as it lands; resolution is one hash lookup;
* ``omp_get_thread_num()`` is the dispatch unit resolved from the
  payload's address (``field_layer.FieldAddressSpace.dispatch_unit``);
* a parallel-for partitions its indices by address dispatch: the
  payload's own dispatch unit is the base unit, and index ``i`` is
  assigned to unit ``(base + i) % 356``, in order — so a partition is
  exact (every index exactly once, no overlap, no gap) and the unit
  kinds (field_gpu / field_core / field_aux) are all reachable;
* a reduction folds a landed payload with a named operator;
* sections are named task records: each section's result lands as
  its own payload, with its name, address and dispatch unit recorded.

Execution is sequential Python in this sandbox — that is the sandbox
stand-in for field execution, named as such in the README. What is
ported is the partitioning / dispatch semantics and the query
surface, not parallel execution itself.
"""

from __future__ import annotations

import json
import operator
from functools import reduce as _fold

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    default_space,
)

_HEADER = b"OMPF1\n"


def _kind_for_unit(unit: int) -> str:
    if unit < FIELD_GPU_UNITS:
        return "field_gpu"
    if unit < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
        return "field_core"
    return "field_aux"


def _encode(values, dtype: str) -> bytes:
    header = json.dumps({"dtype": dtype, "length": len(values)}).encode("utf-8")
    return _HEADER + header + b"\n" + json.dumps(list(values)).encode("utf-8")


def _decode(payload: bytes):
    if not payload.startswith(_HEADER):
        raise ValueError("not an openmp-field payload")
    header, _, body = payload[len(_HEADER):].partition(b"\n")
    meta = json.loads(header.decode("utf-8"))
    values = json.loads(body.decode("utf-8"))
    if len(values) != meta["length"]:
        raise ValueError("payload length does not match its header")
    return values, meta["dtype"]


def _infer_dtype(values) -> str:
    if any(isinstance(v, float) for v in values):
        return "float64"
    return "int64"


class FieldPayload:
    """A flat list payload landed in the field address space."""

    def __init__(self, values, name="payload", space=None):
        values = list(values)
        for v in values:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise TypeError("payload elements must be int or float")
        self._space = space or default_space()
        self._dtype = _infer_dtype(values)
        self.address = self._space.land(name, _encode(values, self._dtype))
        self.name = name

    @classmethod
    def from_address(cls, address, space=None):
        obj = cls.__new__(cls)
        obj._space = space or default_space()
        obj.address = address
        values, dtype = _decode(obj._space.resolve(address))
        obj._dtype = dtype
        obj.name = obj._space.entry(address)["name"]
        return obj

    def values(self):
        values, _ = _decode(self._space.resolve(self.address))
        return values

    def __len__(self):
        return len(self.values())

    @property
    def dtype(self):
        return self._dtype

    def dispatch_unit(self):
        """The unit this payload's address resolves to."""
        return self._space.dispatch_unit(self.address)


def land_payload(values, name="payload", space=None) -> FieldPayload:
    return FieldPayload(values, name=name, space=space)


def _as_payload(payload, name="payload") -> FieldPayload:
    if isinstance(payload, FieldPayload):
        return payload
    return FieldPayload(list(payload), name=name)


def _address_of(payload) -> str:
    return _as_payload(payload).address


# --- the query surface --------------------------------------------------------

def omp_get_num_threads() -> int:
    """The team size: the declared constitution, 356 — never the host."""
    return FIELD_UNITS_TOTAL


def omp_get_max_threads() -> int:
    return FIELD_UNITS_TOTAL


def omp_get_num_procs() -> int:
    """No host processors are probed; the constitution is the count."""
    return FIELD_UNITS_TOTAL


def omp_get_thread_num(payload) -> int:
    """The dispatch unit (0..355) resolved from the payload's address."""
    return default_space().dispatch_unit(_address_of(payload))["unit"]


def omp_get_thread_kind(payload) -> str:
    return default_space().dispatch_unit(_address_of(payload))["kind"]


def omp_dispatch_unit(payload) -> dict:
    return default_space().dispatch_unit(_address_of(payload))


# --- worksharing: partition, parallel-for, reduction, sections -----------------

def partition_indices(num_items: int, payload) -> list[dict]:
    """Partition ``range(num_items)`` by address dispatch.

    The payload's dispatch unit is the base; index ``i`` goes to unit
    ``(base + i) % 356``. Returns one record per used unit, in unit
    order of first assignment: ``{"unit", "kind", "indices"}``.
    The union of all ``indices`` is exactly ``range(num_items)`` —
    no overlap, no gap.
    """
    if num_items < 0:
        raise ValueError("num_items must be >= 0")
    base = omp_get_thread_num(payload)
    groups: dict[int, list[int]] = {}
    order: list[int] = []
    for i in range(num_items):
        unit = (base + i) % FIELD_UNITS_TOTAL
        if unit not in groups:
            groups[unit] = []
            order.append(unit)
        groups[unit].append(i)
    return [
        {"unit": u, "kind": _kind_for_unit(u), "indices": groups[u]}
        for u in order
    ]


def assignment_for_index(index: int, payload) -> dict:
    base = omp_get_thread_num(payload)
    unit = (base + index) % FIELD_UNITS_TOTAL
    return {"index": index, "unit": unit, "kind": _kind_for_unit(unit)}


def parallel_for(payload, func, name="parallel_for_result"):
    """A parallel-for construct over a landed payload.

    Partitions the payload's indices by address dispatch (see
    ``partition_indices``), applies ``func(index, value)`` to each
    element in index order (sequential Python execution — the sandbox
    stand-in), lands the results as a new payload, and returns
    ``(result_payload, partition_records)``.
    """
    src = _as_payload(payload)
    values = src.values()
    partition = partition_indices(len(values), src)
    out = [None] * len(values)
    for record in partition:
        for i in record["indices"]:
            out[i] = func(i, values[i])
    result = FieldPayload(out, name=name)
    return result, partition


_REDUCTIONS = {
    "sum": (operator.add, 0),
    "prod": (operator.mul, 1),
    "min": (lambda a, b: a if a <= b else b, None),
    "max": (lambda a, b: a if a >= b else b, None),
}


def reduction(payload, op="sum"):
    """A reduction clause over a landed payload.

    ``op`` is one of ``"sum"`` / ``"prod"`` / ``"min"`` / ``"max"``,
    or a callable folded with an explicit ``(callable, identity)``
    tuple. Empty payloads return the identity for sum/prod and raise
    for min/max.
    """
    src = _as_payload(payload)
    values = src.values()
    if isinstance(op, tuple):
        fn, identity = op
        return _fold(fn, values, identity)
    if op not in _REDUCTIONS:
        raise ValueError(f"unknown reduction operator: {op!r}")
    fn, identity = _REDUCTIONS[op]
    if identity is None:
        if not values:
            raise ValueError(f"reduction {op!r} of an empty payload")
        return _fold(fn, values)
    return _fold(fn, values, identity)


class TaskRecord:
    """A named section, recorded as a task: name, result, address, unit."""

    def __init__(self, name, result, payload: FieldPayload):
        self.name = name
        self.result = result
        self.address = payload.address
        self.dispatch = payload.dispatch_unit()

    def as_dict(self):
        return {
            "name": self.name,
            "result": self.result,
            "address": self.address,
            "unit": self.dispatch["unit"],
            "kind": self.dispatch["kind"],
        }


def sections(named_callables: dict) -> list[TaskRecord]:
    """Sections as named task records.

    Each named callable runs (sequentially, the sandbox stand-in);
    its return value must be an int/float or a flat list of them,
    which lands as that section's own payload. Returns the task
    records in the mapping's order.
    """
    records = []
    for name, fn in named_callables.items():
        result = fn()
        values = list(result) if isinstance(result, (list, tuple)) else [result]
        payload = FieldPayload(values, name=f"section:{name}")
        records.append(TaskRecord(name, result, payload))
    return records
