"""FieldOperand — a vector or matrix landed as a field payload.

Stock OpenBLAS operands are raw pointers into host RAM: the caller owns
a contiguous buffer in a specific local memory, the library's allocator
(`driver/others/memory.c`) manages residency, and a per-dtype,
per-architecture kernel reads the buffer. There is no operand object
and no encoding on the data itself — dtype exists only in which
symbol you called (`sgemm_` vs `dgemm_`).

This field version gives the operand an existence of its own: the
payload is a small header recording dtype name + shape, then the raw
element bytes (row-major), and it lands in the one holographic address
space at construction, assigned its 256-bit field address as it lands.
Every BLAS routine resolves operands by address, reads the header —
dtype is carried as payload header encoding, never promoted — computes,
and lands the result as a new payload.

PURE PYTHON STDLIB ONLY. This package *replaces* the stock BLAS
library's surface, so it must not import it — and it does not. The
arithmetic in `blas.py` is plain Python executed in this sandbox; it
is the sandbox stand-in for field execution, named as such in the
README.

Ported dtypes: float64 and float32 only.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "float64": ("d", 8),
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


class FieldOperand:
    """A vector (shape (n,)) or matrix (shape (m, n)) at a field address."""

    def __init__(self, flat, shape, dtype, space=None):
        shape = tuple(int(d) for d in shape)
        if len(shape) not in (1, 2):
            raise ValueError(f"BLAS operands are vectors or matrices, got shape {shape}")
        if any(d <= 0 for d in shape):
            raise ValueError(f"operand dimensions must be positive, got shape {shape}")
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form operand of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported dtype: {dtype!r} (ported subset: float64, float32)")
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self.address = self._space.land(
            f"FieldOperand{dtype}{list(shape)}", _encode(dtype, shape, flat)
        )

    # -- construction ---------------------------------------------------------
    @classmethod
    def from_address(cls, address, space=None):
        """Rebuild an operand view of an already-landed payload (no re-landing)."""
        sp = space if space is not None else default_space()
        dtype, shape, _flat = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space = sp
        obj._shape = shape
        obj._dtype = dtype
        obj.address = address
        return obj

    # -- attributes -------------------------------------------------------------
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

    # -- payload access -----------------------------------------------------------
    def _flat(self):
        dtype, shape, flat = _decode(self._space.resolve(self.address))
        if shape != self._shape or dtype != self._dtype:
            raise ValueError("field payload does not match this operand's header")
        return flat

    def tolist(self):
        flat = self._flat()
        if self.ndim == 1:
            return list(flat)
        m, n = self._shape
        return [flat[i * n : (i + 1) * n] for i in range(m)]

    def __repr__(self):
        return f"FieldOperand({self.tolist()!r}, dtype={self._dtype!r}, address={self.address[:12]}…)"


# --- construction helpers -------------------------------------------------------


def vector(values, dtype="float64", space=None):
    """Land a 1-D operand from a flat list of numbers."""
    vals = list(values)
    if not vals:
        raise ValueError("vector() needs at least one element")
    return FieldOperand(vals, (len(vals),), dtype, space=space)


def matrix(rows, dtype="float64", space=None):
    """Land a 2-D operand from nested lists (rows)."""
    rows = [list(r) for r in rows]
    if not rows or not rows[0]:
        raise ValueError("matrix() needs at least one non-empty row")
    n = len(rows[0])
    if any(len(r) != n for r in rows):
        raise ValueError("matrix() rows must all have the same length")
    flat = [v for r in rows for v in r]
    return FieldOperand(flat, (len(rows), n), dtype, space=space)


def zeros(shape, dtype="float64", space=None):
    if isinstance(shape, int):
        shape = (shape,)
    shape = tuple(shape)
    return FieldOperand([0.0] * _numel(shape), shape, dtype, space=space)
