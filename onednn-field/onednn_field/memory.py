"""Engine, stream, descriptors, and reorder — as field records.

Stock oneDNN:
  * an *engine* is a silicon device (CPU engine, GPU engine over
    OpenCL/SYCL/Level Zero) with its own allocator and ISA dispatch;
  * a *stream* is a device command queue bound to that engine;
  * a *primitive descriptor* is created by querying an implementation
    registry — the engine walks its per-primitive impl lists
    (``cpu_*_list.cpp`` / ``gpu_*_list.cpp``) and picks the first
    implementation whose ISA, dtype, and format constraints match;
  * a *memory descriptor* carries a format tag naming a silicon layout,
    and *reorder* is a primitive (often itself JIT-compiled) that
    copies values into the layout the chosen kernel demands.

Field version:
  * ``Engine`` is the space record — a named handle over the one
    holographic address space. There is one kind of engine because
    there is one space.
  * ``Stream`` is an ordering record — it logs the primitive
    executions submitted to it, in order, and that log can itself be
    landed. No device queue exists to bind to.
  * ``PrimitiveDescriptor`` is a landed record naming op, shapes, and
    dtypes. Creating one does not select an implementation: there is
    exactly one implementation per ported primitive.
  * ``reorder`` is a record: a payload's layout is its own header
    property, so reordering between two declared layouts of the same
    values is a landed copy carrying the new header with the values
    unchanged — and a landed record saying so. That IS the honest
    field semantics; no kernel demanded the new layout.
"""

from __future__ import annotations

import json

from .field_layer import default_space
from .tensor import FieldTensor


class Engine:
    """The space record: a named handle over the one address space."""

    kind = "field"

    def __init__(self, space=None, name="field-engine"):
        self._space = space if space is not None else default_space()
        self.name = name

    @property
    def space(self):
        return self._space

    def __repr__(self):
        return f"Engine(kind='field', name={self.name!r}, landed={len(self._space)})"


class Stream:
    """An ordering record over an engine: executions logged in order."""

    def __init__(self, engine=None):
        self.engine = engine if engine is not None else Engine()
        self._space = self.engine.space
        self.log: list[dict] = []

    def record(self, op: str, inputs, output) -> dict:
        entry = {
            "seq": len(self.log),
            "op": op,
            "inputs": [t.address for t in inputs],
            "output": output.address,
            "dispatch": self._space.dispatch_unit(output.address),
        }
        self.log.append(entry)
        return entry

    def wait(self):
        """Ordering is the record itself; there is no device queue to drain."""
        return list(self.log)

    def land_log(self) -> str:
        payload = json.dumps({"stream_log": self.log}).encode("utf-8")
        return self._space.land("StreamLog", payload)


def load_stream_log(address, space=None) -> dict:
    sp = space if space is not None else default_space()
    return json.loads(sp.resolve(address).decode("utf-8"))


class PrimitiveDescriptor:
    """A landed record naming op, shapes, and dtypes — no impl selection."""

    def __init__(self, op: str, shapes: dict, dtypes: dict, params=None, space=None):
        self._space = space if space is not None else default_space()
        self.record = {
            "op": op,
            "shapes": {k: list(v) for k, v in shapes.items()},
            "dtypes": dict(dtypes),
            "params": params or {},
            "implementation": "field-single",  # one primitive, one implementation
        }
        payload = json.dumps(self.record).encode("utf-8")
        self.address = self._space.land(f"PrimitiveDescriptor:{op}", payload)

    @property
    def op(self):
        return self.record["op"]

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)

    def __repr__(self):
        return f"PrimitiveDescriptor(op={self.op!r}, address={self.address[:12]}…)"


def load_descriptor(address, space=None) -> dict:
    sp = space if space is not None else default_space()
    return json.loads(sp.resolve(address).decode("utf-8"))


def reorder(src: FieldTensor, new_layout: str) -> FieldTensor:
    """Land a copy of ``src`` under a new declared layout; values unchanged.

    Also lands a reorder record (source address, destination address,
    from/to layouts, values-unchanged) and attaches its address to the
    result as ``reorder_record_address``. Layouts are payload
    properties in the field; no values move between silicon layouts
    because there are no silicon layouts.
    """
    if not isinstance(src, FieldTensor):
        raise ValueError("reorder source must be a FieldTensor")
    out = FieldTensor(
        src._flat(), src.shape, src.dtype, layout=str(new_layout), space=src._space
    )
    record = {
        "op": "reorder",
        "src": src.address,
        "dst": out.address,
        "from_layout": src.layout,
        "to_layout": str(new_layout),
        "shape": list(src.shape),
        "dtype": src.dtype,
        "values_unchanged": out._flat() == src._flat(),
    }
    rec_addr = src._space.land("ReorderRecord", json.dumps(record).encode("utf-8"))
    out.reorder_record_address = rec_addr
    return out


def load_reorder_record(address, space=None) -> dict:
    sp = space if space is not None else default_space()
    return json.loads(sp.resolve(address).decode("utf-8"))
