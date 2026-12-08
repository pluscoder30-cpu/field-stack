"""FieldPayload — a 1-D payload landed in the field address space.

Stock Triton kernels take raw device pointers: a pointer is an address
into a specific GPU's VRAM, valid only while the buffer is resident
there, and typed by the pointer's element dtype. This field version
keeps the portable part of that contract — a typed, flat sequence a
kernel can load from and store to by offset — and replaces the
substrate: the payload (a small header recording its own dtype name +
length, then the raw element bytes) lands in the one holographic
address space at construction, is assigned its 256-bit field address
as it lands, and resolves by that address on every access.

The payload keeps its own encoding end to end (int64 or float64 in
the ported subset). Nothing promotes it to a unified type: a load
returns values in the payload's encoding, and a store writes into the
target payload's encoding (P7).

PURE PYTHON STDLIB ONLY. This package replaces the stock kernel
language's execution substrate, so it imports nothing from it.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "int64": ("q", 8, int),
    "float64": ("d", 8, float),
}


def _encode(dtype: str, values) -> bytes:
    typecode, _, cast = _DTYPES[dtype]
    header = json.dumps({"dtype": dtype, "length": len(values)}).encode("utf-8")
    body = _py_array(typecode, [cast(v) for v in values]).tobytes()
    return struct.pack("<Q", len(header)) + header + body


def _decode(payload: bytes):
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8 : 8 + hlen].decode("utf-8"))
    dtype = header["dtype"]
    typecode, _, _ = _DTYPES[dtype]
    vals = _py_array(typecode)
    vals.frombytes(payload[8 + hlen :])
    if len(vals) != header["length"]:
        raise ValueError("field payload length does not match its header")
    return dtype, list(vals)


class FieldPayload:
    """A flat typed payload at a field address — the field pointer's target."""

    def __init__(self, values, dtype=None, space=None):
        values = list(values)
        if dtype is None:
            dtype = "float64" if any(isinstance(v, float) for v in values) else "int64"
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported dtype: {dtype!r} (ported subset: int64, float64)")
        self._space = space if space is not None else default_space()
        self._dtype = dtype
        self._length = len(values)
        self.address = self._space.land(
            f"FieldPayload{dtype}[{len(values)}]", _encode(dtype, values)
        )

    @classmethod
    def from_address(cls, address, space=None):
        """Rebuild a view of an already-landed payload (no re-landing)."""
        sp = space if space is not None else default_space()
        dtype, values = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space = sp
        obj._dtype = dtype
        obj._length = len(values)
        obj.address = address
        return obj

    # -- attributes ---------------------------------------------------------
    @property
    def dtype(self):
        return self._dtype

    def __len__(self):
        return self._length

    @property
    def field_address(self):
        return self.address

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)

    # -- payload access -------------------------------------------------------
    def tolist(self):
        dtype, values = _decode(self._space.resolve(self.address))
        if dtype != self._dtype or len(values) != self._length:
            raise ValueError("field payload does not match this payload's header")
        return values

    def read(self, offset):
        """One element by offset (bounds-checked; kernels mask instead)."""
        if not 0 <= offset < self._length:
            raise IndexError(f"offset {offset} out of bounds for length {self._length}")
        return self.tolist()[offset]

    def write_block(self, offsets, values, mask=None):
        """Store values at offsets, honouring an optional boolean mask.

        The write lands as a new payload at a new field address (the
        space is append-only, as in the shared layer); this object's
        address is updated to the newly landed payload so later loads
        through the same handle see the store.
        """
        current = self.tolist()
        cast = _DTYPES[self._dtype][2]
        for i, off in enumerate(offsets):
            if mask is not None and not mask[i]:
                continue
            if not 0 <= off < self._length:
                raise IndexError(f"store offset {off} out of bounds for length {self._length}")
            current[off] = cast(values[i])
        self.address = self._space.land(
            f"FieldPayload{self._dtype}[{self._length}]", _encode(self._dtype, current)
        )
        return self.address

    # -- pointer arithmetic (the tl.load / tl.store surface) -------------------
    def __add__(self, offsets):
        from .language import Block, PointerBlock

        if isinstance(offsets, Block):
            return PointerBlock(self, list(offsets.values))
        if isinstance(offsets, int):
            return PointerBlock(self, [offsets])
        return NotImplemented

    __radd__ = __add__

    def __repr__(self):
        return f"FieldPayload({self.tolist()!r}, dtype={self._dtype!r}, address={self.address[:12]}…)"


def payload(values, dtype=None, space=None):
    """Land a flat list as a FieldPayload (the field `tensor argument`)."""
    return FieldPayload(values, dtype=dtype, space=space)
