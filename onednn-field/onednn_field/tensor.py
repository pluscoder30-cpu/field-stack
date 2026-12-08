"""FieldTensor — a tensor landed as a field payload.

Stock oneDNN memory is a descriptor (dims, dtype, format tag / strides)
bound to a silicon memory object: the format tag names a layout chosen
to please a specific ISA's cache blocking (``aBcd16b``, ``Abcd16a``,
...), and a reorder primitive copies values between layouts so the
chosen kernel can run. The tensor has no existence apart from the
engine's memory storage and the layout the kernel demanded.

This field version gives the tensor an existence of its own: the
payload is a header recording dtype + shape + layout (the layout is
the payload's own declared property, carried in its header — never
imposed by a kernel, never promoted), then the raw element bytes
(row-major in its declared layout's logical order), and it lands in
the one holographic address space at construction, assigned its
256-bit field address as it lands. Every primitive resolves operands
by address, reads the header, computes, and lands the result.

PURE PYTHON STDLIB ONLY. Ported dtypes: float32 and int32 — each
keeps its own encoding end to end; ops require matching dtypes and
never promote (no P7). Requesting another dtype is an error.

The arithmetic in ``primitives.py`` is plain Python executed in this
sandbox; it is the sandbox stand-in for field execution, named as
such in the README. This build does NOT import openblas_field; its
matmul is plain Python (small representative surface, named as such).
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "float32": ("f", float),
    "int32": ("i", int),
}


def _numel(shape) -> int:
    n = 1
    for d in shape:
        n *= d
    return n


def _encode(dtype: str, shape, layout: str, flat) -> bytes:
    typecode, conv = _DTYPES[dtype]
    header = json.dumps(
        {"dtype": dtype, "shape": list(shape), "layout": layout}
    ).encode("utf-8")
    body = _py_array(typecode, [conv(v) for v in flat]).tobytes()
    return struct.pack("<Q", len(header)) + header + body


def _decode(payload: bytes):
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8 : 8 + hlen].decode("utf-8"))
    dtype, shape, layout = header["dtype"], tuple(header["shape"]), header["layout"]
    typecode, _ = _DTYPES[dtype]
    vals = _py_array(typecode)
    vals.frombytes(payload[8 + hlen :])
    return dtype, shape, layout, list(vals)


def _flatten(nested):
    if isinstance(nested, (list, tuple)):
        if not nested:
            raise ValueError("tensor() needs at least one element")
        child_shapes, flat = [], []
        for item in nested:
            s, f = _flatten(item)
            child_shapes.append(s)
            flat.extend(f)
        if any(s != child_shapes[0] for s in child_shapes):
            raise ValueError("tensor() rows must all have the same shape (ragged)")
        return (len(nested),) + child_shapes[0], flat
    if isinstance(nested, (int, float)):
        return (), [nested]
    raise ValueError(f"tensor() elements must be numbers, got {type(nested).__name__}")


def _nest(flat, shape):
    if len(shape) == 1:
        return list(flat)
    step = _numel(shape[1:])
    return [_nest(flat[i * step : (i + 1) * step], shape[1:]) for i in range(shape[0])]


class FieldTensor:
    """An n-dimensional tensor at a field address, with its own layout."""

    def __init__(self, flat, shape, dtype="float32", layout="row_major", space=None):
        shape = tuple(int(d) for d in shape)
        if not shape:
            raise ValueError("FieldTensor needs at least one dimension")
        if any(d <= 0 for d in shape):
            raise ValueError(f"tensor dimensions must be positive, got shape {shape}")
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form tensor of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(
                f"unsupported dtype: {dtype!r} (ported subset: float32, int32; "
                "other encodings keep their own and are not promoted)"
            )
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self._layout = str(layout)
        self.address = self._space.land(
            f"FieldTensor{dtype}{list(shape)}:{self._layout}",
            _encode(dtype, shape, self._layout, flat),
        )

    @classmethod
    def from_address(cls, address, space=None):
        sp = space if space is not None else default_space()
        dtype, shape, layout, _flat = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space, obj._shape, obj._dtype, obj._layout = sp, shape, dtype, layout
        obj.address = address
        return obj

    @property
    def shape(self):
        return self._shape

    @property
    def dtype(self):
        return self._dtype

    @property
    def layout(self):
        return self._layout

    @property
    def ndim(self):
        return len(self._shape)

    @property
    def size(self):
        return _numel(self._shape)

    @property
    def field_address(self):
        return self.address

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)

    def _flat(self):
        dtype, shape, layout, flat = _decode(self._space.resolve(self.address))
        if shape != self._shape or dtype != self._dtype or layout != self._layout:
            raise ValueError("field payload does not match this tensor's header")
        return flat

    def tolist(self):
        return _nest(self._flat(), self._shape)

    def __repr__(self):
        return (
            f"FieldTensor({self.tolist()!r}, dtype={self._dtype!r}, "
            f"layout={self._layout!r}, address={self.address[:12]}…)"
        )


def tensor(nested, dtype="float32", layout="row_major", space=None):
    """Land a tensor from nested lists (shape inferred)."""
    shape, flat = _flatten(nested)
    if not shape:
        raise ValueError("tensor() needs at least one dimension (no scalars)")
    return FieldTensor(flat, shape, dtype, layout=layout, space=space)


def zeros(shape, dtype="float32", layout="row_major", space=None):
    if isinstance(shape, int):
        shape = (shape,)
    shape = tuple(shape)
    return FieldTensor([0] * _numel(shape), shape, dtype, layout=layout, space=space)
