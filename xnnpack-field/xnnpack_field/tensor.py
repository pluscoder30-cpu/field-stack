"""FieldTensor — a tensor landed as a field payload.

Stock XNNPACK tensors are raw pointers into host/workspace memory:
dtype exists only in which operator/microkernel family you called
(the ``f32-`` / ``f16-`` / ``qs8-`` directory prefix), and the buffer
must be resident in workspace memory allocated by XNNPACK's allocator
before any kernel touches it.

This field version gives the tensor an existence of its own: the
payload is a small header recording dtype name + shape, then the raw
element bytes (row-major), and it lands in the one holographic address
space at construction, assigned its 256-bit field address as it lands.
Every operator resolves operands by address, reads the header —
dtype is carried as payload header encoding, never promoted —
computes, and lands the result as a new payload.

PURE PYTHON STDLIB ONLY. Ported dtype: float32 only — XNNPACK's fp32
surface, ported honestly. The fp16 / bf16 / qs8 / qu8 / qd8 (and other
quantized) families keep their own encodings in stock XNNPACK; they
are NOT unified into fp32 here and are omitted by name in the README.
Requesting another dtype is an error, not a promotion.

The arithmetic in ``ops.py`` is plain Python executed in this sandbox;
it is the sandbox stand-in for field execution, named as such in the
README.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "float32": ("f", 4),
}


def _numel(shape) -> int:
    n = 1
    for d in shape:
        n *= d
    return n


def _encode(dtype: str, shape, flat) -> bytes:
    typecode, _ = _DTYPES[dtype]
    header = json.dumps({"dtype": dtype, "shape": list(shape)}).encode("utf-8")
    body = _py_array(typecode, [float(v) for v in flat]).tobytes()
    return struct.pack("<Q", len(header)) + header + body


def _decode(payload: bytes):
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8 : 8 + hlen].decode("utf-8"))
    dtype, shape = header["dtype"], tuple(header["shape"])
    typecode, _ = _DTYPES[dtype]
    vals = _py_array(typecode)
    vals.frombytes(payload[8 + hlen :])
    return dtype, shape, list(vals)


def _flatten(nested):
    """Return (shape, flat) for a nested list/tuple, or ((), [v]) for a scalar."""
    if isinstance(nested, (list, tuple)):
        if not nested:
            raise ValueError("tensor() needs at least one element")
        child_shapes = []
        flat = []
        for item in nested:
            s, f = _flatten(item)
            child_shapes.append(s)
            flat.extend(f)
        if any(s != child_shapes[0] for s in child_shapes):
            raise ValueError("tensor() rows must all have the same shape (ragged)")
        return (len(nested),) + child_shapes[0], flat
    if isinstance(nested, (int, float)):
        return (), [float(nested)]
    raise ValueError(f"tensor() elements must be numbers, got {type(nested).__name__}")


def _nest(flat, shape):
    if len(shape) == 1:
        return list(flat)
    step = _numel(shape[1:])
    return [_nest(flat[i * step : (i + 1) * step], shape[1:]) for i in range(shape[0])]


class FieldTensor:
    """An n-dimensional float32 tensor at a field address."""

    def __init__(self, flat, shape, dtype="float32", space=None):
        shape = tuple(int(d) for d in shape)
        if not shape:
            raise ValueError("FieldTensor needs at least one dimension")
        if any(d <= 0 for d in shape):
            raise ValueError(f"tensor dimensions must be positive, got shape {shape}")
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form tensor of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(
                f"unsupported dtype: {dtype!r} (ported subset: float32 only; "
                "fp16/qs8/etc. keep their own encodings and are not promoted)"
            )
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self.address = self._space.land(
            f"FieldTensor{dtype}{list(shape)}", _encode(dtype, shape, flat)
        )

    @classmethod
    def from_address(cls, address, space=None):
        """Rebuild a tensor view of an already-landed payload (no re-landing)."""
        sp = space if space is not None else default_space()
        dtype, shape, _flat = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space = sp
        obj._shape = shape
        obj._dtype = dtype
        obj.address = address
        return obj

    @property
    def shape(self):
        return self._shape

    @property
    def dtype(self):
        return self._dtype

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
        dtype, shape, flat = _decode(self._space.resolve(self.address))
        if shape != self._shape or dtype != self._dtype:
            raise ValueError("field payload does not match this tensor's header")
        return flat

    def tolist(self):
        return _nest(self._flat(), self._shape)

    def __repr__(self):
        return f"FieldTensor({self.tolist()!r}, dtype={self._dtype!r}, address={self.address[:12]}…)"


def tensor(nested, dtype="float32", space=None):
    """Land a tensor from nested lists (shape inferred)."""
    shape, flat = _flatten(nested)
    if not shape:
        raise ValueError("tensor() needs at least one dimension (no scalars)")
    return FieldTensor(flat, shape, dtype, space=space)


def zeros(shape, dtype="float32", space=None):
    if isinstance(shape, int):
        shape = (shape,)
    shape = tuple(shape)
    return FieldTensor([0.0] * _numel(shape), shape, dtype, space=space)
