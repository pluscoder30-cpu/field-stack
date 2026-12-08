"""Tensor — a named numeric payload landed in the field address space.

Stock TensorRT tensors have no existence of their own outside an
engine: they are raw device buffers whose address is a CUDA pointer
into a specific GPU's VRAM, allocated against an execution context
(P1/P4/P6), with dtype fixed by the network's precision mode (FP32 /
FP16 / INT8 — P5/P7 adjacent). This field version gives a tensor an
existence of its own: a small header recording dtype name + shape,
then the raw element bytes (row-major), landed in the one holographic
address space and assigned its 256-bit field address as it lands.

Dtype is carried in the payload header and never promoted: the
ported surface is float64 only, stated plainly rather than imitating
TensorRT's FP16/INT8 precision machinery (see README, omitted by
name).

PURE PYTHON STDLIB ONLY.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {"float64": ("d", 8)}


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


def _flatten(values):
    """Nested lists -> (shape, flat). Scalars are not tensors here."""
    if not isinstance(values, (list, tuple)) or not values:
        raise ValueError("tensor() needs a non-empty list of numbers or rows")
    if all(isinstance(v, (int, float)) for v in values):
        return (len(values),), [float(v) for v in values]
    rows = [list(r) for r in values]
    if any(not isinstance(r, (list, tuple)) for r in rows):
        raise ValueError("tensor() takes a flat list or a list of rows")
    n = len(rows[0])
    if n == 0 or any(len(r) != n for r in rows):
        raise ValueError("tensor() rows must all have the same non-zero length")
    if any(not isinstance(v, (int, float)) for r in rows for v in r):
        raise ValueError("tensor() elements must be numbers (rank > 2 not ported)")
    return (len(rows), n), [float(v) for r in rows for v in r]


class Tensor:
    """A vector (shape (n,)) or matrix (shape (m, n)) at a field address."""

    def __init__(self, flat, shape, dtype="float64", space=None):
        shape = tuple(int(d) for d in shape)
        if len(shape) not in (1, 2):
            raise ValueError(f"tensors are vectors or matrices, got shape {shape}")
        if any(d <= 0 for d in shape):
            raise ValueError(f"tensor dimensions must be positive, got shape {shape}")
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form tensor of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported dtype: {dtype!r} (ported subset: float64)")
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self.address = self._space.land(
            f"Tensor{dtype}{list(shape)}", _encode(dtype, shape, flat)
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

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)

    def flat(self):
        dtype, shape, flat = _decode(self._space.resolve(self.address))
        if shape != self._shape or dtype != self._dtype:
            raise ValueError("field payload does not match this tensor's header")
        return flat

    def tolist(self):
        flat = self.flat()
        if self.ndim == 1:
            return list(flat)
        m, n = self._shape
        return [flat[i * n : (i + 1) * n] for i in range(m)]

    def __repr__(self):
        return f"Tensor({self.tolist()!r}, dtype={self._dtype!r}, address={self.address[:12]}…)"


def tensor(values, dtype="float64", space=None):
    """Land a tensor from a flat list (vector) or list of rows (matrix)."""
    shape, flat = _flatten(values)
    return Tensor(flat, shape, dtype, space=space)
