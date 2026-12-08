"""FieldOperand — a vector, matrix, or pivot vector landed as a field payload.

Same payload form as the OpenBLAS field conversion (wave 1), which this
package rides: a small header recording dtype name + shape, then the raw
element bytes (row-major). Stock LAPACK operands are raw pointers into
host RAM with a separate leading dimension (LDA) and dtype that exists
only in which symbol you called (`dgetrf_` vs `sgetrf_` vs `zgetrf_`).

Here the operand lands in the one holographic address space at
construction, assigned its 256-bit field address as it lands. Every
LAPACK routine resolves operands by address, reads the header — dtype
is carried as payload header encoding, never promoted — computes, and
lands results as new payloads. Pivot vectors (IPIV) land as int64
payloads of shape (k,); they are data in the space, not a side array
in host memory.

PURE PYTHON STDLIB ONLY. This package *replaces* the stock LAPACK
library's surface on the field layer, so it must not import it — and
it does not. The arithmetic in `core.py` is plain Python executed in
this sandbox; it is the sandbox stand-in for field execution, named
as such in the README.

Ported dtype: float64 only (the `d` surface). The `s`/`c`/`z`
families are omitted by name in the README, not faked.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "float64": ("d", 8),
    "int64": ("q", 8),
}


def _numel(shape) -> int:
    n = 1
    for d in shape:
        n *= d
    return n


def _encode(dtype: str, shape, flat) -> bytes:
    typecode, _ = _DTYPES[dtype]
    header = json.dumps({"dtype": dtype, "shape": list(shape)}).encode("utf-8")
    if dtype == "int64":
        body = _py_array(typecode, [int(v) for v in flat]).tobytes()
    else:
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
    """A vector (shape (n,)), matrix (shape (m, n)), or pivot vector at a field address."""

    def __init__(self, flat, shape, dtype="float64", space=None):
        shape = tuple(int(d) for d in shape)
        if len(shape) not in (1, 2):
            raise ValueError(f"LAPACK operands are vectors or matrices, got shape {shape}")
        if any(d <= 0 for d in shape):
            raise ValueError(f"operand dimensions must be positive, got shape {shape}")
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form operand of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported dtype: {dtype!r} (ported subset: float64, int64 pivots)")
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self.address = self._space.land(
            f"operand:{dtype}:{shape}", _encode(dtype, shape, flat)
        )

    # -- views ---------------------------------------------------------------
    @property
    def shape(self):
        return self._shape

    @property
    def dtype(self):
        return self._dtype

    def flat(self):
        dtype, shape, vals = _decode(self._space.resolve(self.address))
        assert dtype == self._dtype and tuple(shape) == self._shape
        return vals

    def rows(self):
        """Matrix view: a list of row lists. Vector operands give one row."""
        vals = self.flat()
        if len(self._shape) == 1:
            return [vals]
        m, n = self._shape
        return [vals[i * n : (i + 1) * n] for i in range(m)]

    def __repr__(self):
        return f"FieldOperand(shape={self._shape}, dtype={self._dtype}, address={self.address[:12]}…)"


def matrix(rows, space=None) -> FieldOperand:
    rows = [list(r) for r in rows]
    if not rows or not rows[0]:
        raise ValueError("matrix needs at least one row and one column")
    n = len(rows[0])
    if any(len(r) != n for r in rows):
        raise ValueError("ragged matrix")
    return FieldOperand([v for r in rows for v in r], (len(rows), n), "float64", space)


def vector(vals, space=None) -> FieldOperand:
    vals = list(vals)
    return FieldOperand(vals, (len(vals),), "float64", space)


def ipiv_vector(vals, space=None) -> FieldOperand:
    vals = [int(v) for v in vals]
    return FieldOperand(vals, (len(vals),), "int64", space)


def resolve_matrix(address, space=None):
    """Resolve an address to (rows, shape) — the routines' only way in."""
    sp = space if space is not None else default_space()
    dtype, shape, vals = _decode(sp.resolve(address))
    if dtype != "float64":
        raise ValueError(f"expected a float64 operand at {address}, got {dtype}")
    if len(shape) == 1:
        return [vals], shape
    m, n = shape
    return [vals[i * n : (i + 1) * n] for i in range(m)], shape


def resolve_vector(address, space=None):
    sp = space if space is not None else default_space()
    dtype, shape, vals = _decode(sp.resolve(address))
    if len(shape) != 1:
        raise ValueError(f"expected a vector operand at {address}, got shape {shape}")
    return vals, dtype
