"""The Gallium context, fences, and draws — as records.

Stock Mesa: a `pipe_context` is one driver's command stream.
`draw_vbo` builds hardware command buffers in the driver's winsys,
submits them to a GPU engine, and fences (`pipe_fence_handle`) are
handles onto that engine's hardware timeline (P10). Shaders arrive
as NIR and leave as per-vendor ISA (P2).

Field version: a context is a record in the one space. A "draw" is
a **dispatch record**: it names a registered Python operation, the
input resource's address, and the landed output resource's address,
and records which of the 356 field units the dispatch resolves to.
The registered operation is applied over the resolved payload in
this sandbox — that application is the sandbox stand-in for field
execution, and **no rasterization or rendering output of any kind
is claimed**: a draw produces a payload and a record, never pixels
on a screen. Fences are ordering records: each fence lands with a
monotonic sequence number from its context, so ordering is read
from the records, not waited on from hardware.
"""
from __future__ import annotations

import json

from .field_layer import default_space
from .resources import Resource, _encode


class Fence:
    """An ordering record. `seq` is its context's monotonic order."""

    def __init__(self, address, space=None):
        self._space = space or default_space()
        self.address = address
        self.handle = address
        record = json.loads(self._space.resolve(address))
        self.seq = record["seq"]
        self.context_address = record["context"]

    def signaled(self):
        """A landed ordering record is complete by construction —
        there is no hardware timeline to wait on."""
        return True

    def is_after(self, other):
        return self.seq > other.seq


class DrawRecord:
    """The record of one dispatch: op, in-address, out-address, unit."""

    def __init__(self, address, space=None):
        self._space = space or default_space()
        self.address = address
        record = json.loads(self._space.resolve(address))
        self.op = record["op"]
        self.input_address = record["input"]
        self.output_address = record["output"]
        self.input_format = record["input_format"]
        self.dispatch = record["dispatch"]

    def output(self):
        return Resource.from_address(self.output_address, space=self._space)


class FieldContext:
    """One context record; draws and fences land as records under it."""

    def __init__(self, screen, space=None):
        self._space = space or (screen._space if screen is not None
                                else default_space())
        self.screen = screen
        self._ops = {}
        self._fence_seq = 0
        record = json.dumps(
            {"kind": "context",
             "screen": screen.address if screen is not None else None},
            sort_keys=True,
        ).encode()
        self.address = self._space.land("mesa-field-context", record)
        self.handle = self.address

    # -- registered operations ------------------------------------------
    def register_op(self, name, fn):
        """Register a Python operation bytes -> bytes under `name`.
        One implementation per op — there is no per-driver copy (P2)."""
        if not callable(fn):
            raise TypeError("op must be callable")
        self._ops[name] = fn

    def registered_ops(self):
        return sorted(self._ops)

    # -- draw = dispatch record -------------------------------------------
    def draw(self, resource, op_name):
        """Dispatch `op_name` over `resource`: resolve its payload,
        apply the registered operation, land the result as a new
        resource (same recorded format — never promoted), and land
        the draw record. Returns the DrawRecord."""
        if op_name not in self._ops:
            raise KeyError(f"no operation registered as {op_name!r}")
        result = bytes(self._ops[op_name](resource.read()))
        if len(result) != resource.size:
            raise ValueError("operation changed the payload size; "
                             "draws land same-size results")
        meta = {"name": resource.name + ":draw", "kind": resource.kind,
                "format": resource.format, "size": resource.size,
                "width": resource.width, "height": resource.height,
                "depth": resource.depth, "usage": resource.usage}
        out_addr = self._space.land(meta["name"], _encode(meta, result))
        record = json.dumps(
            {"kind": "draw", "op": op_name, "context": self.address,
             "input": resource.address, "output": out_addr,
             "input_format": resource.format,
             "dispatch": self._space.dispatch_unit(out_addr)},
            sort_keys=True,
        ).encode()
        rec_addr = self._space.land("mesa-field-draw", record)
        return DrawRecord(rec_addr, space=self._space)

    # -- fences = ordering records -----------------------------------------
    def create_fence(self):
        """Land the next ordering record for this context."""
        self._fence_seq += 1
        record = json.dumps(
            {"kind": "fence", "context": self.address,
             "seq": self._fence_seq},
            sort_keys=True,
        ).encode()
        return Fence(self._space.land("mesa-field-fence", record),
                     space=self._space)

    def flush(self):
        """Flush = land an ordering record marking everything
        dispatched so far; returns that fence."""
        return self.create_fence()

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)


def create_context(screen, space=None):
    return FieldContext(screen, space=space)
