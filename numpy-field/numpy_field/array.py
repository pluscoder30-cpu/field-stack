"""FieldArray — an n-dimensional array on the field address space.

The stock array library's array is a compiled C object: its storage,
strides and elementwise loops are native code, dispatched by dtype and
by the host CPU's SIMD capabilities. This field version keeps the
public behaviour of a core subset and replaces the substrate: the
array's payload (a small header recording dtype name + shape, then the
raw element bytes) lands in the one holographic address space at
construction, is assigned its 256-bit field address as it lands, and is
resolved by that address on every access.

PURE PYTHON STDLIB ONLY. This package *replaces* the stock array
library, so it must not import it — and it does not. The arithmetic
below is plain Python executed in this sandbox; it is the sandbox
stand-in for field execution, named as such in the README.
"""

from __future__ import annotations

import json
import struct
from array import array as _py_array

from .field_layer import default_space

_DTYPES = {
    "int64": ("q", 8),
    "float64": ("d", 8),
}


def _numel(shape) -> int:
    n = 1
    for d in shape:
        n *= d
    return n


def _strides(shape):
    out = []
    acc = 1
    for d in reversed(shape):
        out.append(acc)
        acc *= d
    return list(reversed(out))


def _encode(dtype: str, shape, flat) -> bytes:
    typecode, _ = _DTYPES[dtype]
    header = json.dumps({"dtype": dtype, "shape": list(shape)}).encode("utf-8")
    body = _py_array(typecode, flat).tobytes()
    return struct.pack("<Q", len(header)) + header + body


def _decode(payload: bytes):
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8 : 8 + hlen].decode("utf-8"))
    dtype, shape = header["dtype"], tuple(header["shape"])
    typecode, _ = _DTYPES[dtype]
    vals = _py_array(typecode)
    vals.frombytes(payload[8 + hlen :])
    return dtype, shape, list(vals)


def _infer_nested(obj):
    """Return (shape, flat list, saw_float) for nested lists/tuples."""
    if isinstance(obj, (list, tuple)):
        if len(obj) == 0:
            return (0,), [], False
        child_shape = None
        flat = []
        saw_float = False
        for item in obj:
            s, f, sf = _infer_nested(item)
            if child_shape is None:
                child_shape = s
            elif s != child_shape:
                raise ValueError("setting an array element with a sequence: ragged nested lists")
            flat.extend(f)
            saw_float = saw_float or sf
        return (len(obj),) + child_shape, flat, saw_float
    if isinstance(obj, bool) or not isinstance(obj, (int, float)):
        raise TypeError(f"unsupported element type: {type(obj).__name__}")
    return (), [obj], isinstance(obj, float)


class FieldArray:
    """An n-dimensional array whose payload lives at a field address."""

    def __init__(self, flat, shape, dtype, space=None):
        shape = tuple(int(d) for d in shape)
        if _numel(shape) != len(flat):
            raise ValueError(f"cannot form array of shape {shape} from {len(flat)} elements")
        if dtype not in _DTYPES:
            raise ValueError(f"unsupported dtype: {dtype!r} (ported subset: int64, float64)")
        cast = float if dtype == "float64" else int
        flat = [cast(v) for v in flat]
        self._space = space if space is not None else default_space()
        self._shape = shape
        self._dtype = dtype
        self.address = self._space.land(
            f"FieldArray{dtype}{list(shape)}", _encode(dtype, shape, flat)
        )

    # -- construction helpers -------------------------------------------------
    @classmethod
    def _from_flat(cls, flat, shape, dtype, space=None):
        return cls(flat, shape, dtype, space=space)

    @classmethod
    def from_address(cls, address, space=None):
        """Rebuild a FieldArray view of an already-landed payload (no re-landing)."""
        sp = space if space is not None else default_space()
        dtype, shape, flat = _decode(sp.resolve(address))
        obj = cls.__new__(cls)
        obj._space = sp
        obj._shape = shape
        obj._dtype = dtype
        obj.address = address
        return obj

    # -- basic attributes -------------------------------------------------------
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
            raise ValueError("field payload does not match this array's header")
        return flat

    def tolist(self):
        flat = self._flat()

        def build(shape, offset):
            if not shape:
                return flat[offset]
            if len(shape) == 1:
                return flat[offset : offset + shape[0]]
            step = _numel(shape[1:])
            return [build(shape[1:], offset + i * step) for i in range(shape[0])]

        return build(self._shape, 0)

    def __repr__(self):
        return f"FieldArray({self.tolist()!r}, dtype={self._dtype!r}, address={self.address[:12]}…)"

    # -- shape manipulation -----------------------------------------------------
    def reshape(self, *shape):
        if len(shape) == 1 and isinstance(shape[0], (list, tuple)):
            shape = tuple(shape[0])
        shape = tuple(int(d) for d in shape)
        neg = [i for i, d in enumerate(shape) if d == -1]
        if len(neg) > 1:
            raise ValueError("can only specify one unknown dimension")
        if neg:
            known = _numel([d for d in shape if d != -1])
            if known == 0 or self.size % known != 0:
                raise ValueError(f"cannot reshape array of size {self.size} into shape {shape}")
            shape = tuple(self.size // known if d == -1 else d for d in shape)
        if _numel(shape) != self.size:
            raise ValueError(f"cannot reshape array of size {self.size} into shape {shape}")
        return FieldArray._from_flat(self._flat(), shape, self._dtype, space=self._space)

    @property
    def T(self):
        return self.transpose()

    def transpose(self):
        if self.ndim <= 1:
            return FieldArray._from_flat(self._flat(), self._shape, self._dtype, space=self._space)
        new_shape = tuple(reversed(self._shape))
        old_strides = _strides(self._shape)
        new_strides = _strides(new_shape)
        flat = self._flat()
        out = [None] * self.size
        # walk every old multi-index, place at the reversed index
        idx = [0] * self.ndim
        for linear in range(self.size):
            rem = linear
            for ax in range(self.ndim):
                idx[ax] = rem // old_strides[ax]
                rem %= old_strides[ax]
            new_linear = sum(idx[self.ndim - 1 - ax] * new_strides[ax] for ax in range(self.ndim))
            out[new_linear] = flat[linear]
        return FieldArray._from_flat(out, new_shape, self._dtype, space=self._space)

    # -- elementwise arithmetic ---------------------------------------------------
    def _elementwise(self, other, op, op_name):
        if isinstance(other, FieldArray):
            if other.shape != self.shape:
                raise ValueError(
                    f"operands could not be broadcast together with shapes {self.shape} {other.shape}"
                )
            others = other._flat()
            dtype = "float64" if "float64" in (self._dtype, other._dtype) or op_name == "div" else "int64"
            vals = [op(a, b) for a, b in zip(self._flat(), others)]
        elif isinstance(other, (int, float)) and not isinstance(other, bool):
            dtype = "float64" if self._dtype == "float64" or isinstance(other, float) or op_name == "div" else "int64"
            vals = [op(a, other) for a in self._flat()]
        else:
            return NotImplemented
        return FieldArray._from_flat(vals, self._shape, dtype, space=self._space)

    def __add__(self, other):
        return self._elementwise(other, lambda a, b: a + b, "add")

    def __radd__(self, other):
        return self._elementwise(other, lambda a, b: b + a, "add")

    def __sub__(self, other):
        return self._elementwise(other, lambda a, b: a - b, "sub")

    def __rsub__(self, other):
        return self._elementwise(other, lambda a, b: b - a, "sub")

    def __mul__(self, other):
        return self._elementwise(other, lambda a, b: a * b, "mul")

    def __rmul__(self, other):
        return self._elementwise(other, lambda a, b: b * a, "mul")

    def __truediv__(self, other):
        return self._elementwise(other, lambda a, b: a / b, "div")

    def __rtruediv__(self, other):
        return self._elementwise(other, lambda a, b: b / a, "div")

    # -- matmul (2-D) ---------------------------------------------------------------
    def matmul(self, other):
        if not isinstance(other, FieldArray):
            raise TypeError("matmul operand must be a FieldArray")
        if self.ndim != 2 or other.ndim != 2:
            raise ValueError("matmul is ported for 2-D arrays only")
        m, k = self.shape
        k2, n = other.shape
        if k != k2:
            raise ValueError(f"matmul: Input operand shapes {self.shape} and {other.shape} cannot be multiplied")
        a, b = self.tolist(), other.tolist()
        dtype = "float64" if "float64" in (self._dtype, other._dtype) else "int64"
        out = [[sum(a[i][t] * b[t][j] for t in range(k)) for j in range(n)] for i in range(m)]
        flat = [v for row in out for v in row]
        return FieldArray._from_flat(flat, (m, n), dtype, space=self._space)

    __matmul__ = matmul

    # -- reductions -------------------------------------------------------------------
    def _reduce(self, axis, fn, dtype_override=None):
        if axis is None:
            return fn(self._flat())
        if not isinstance(axis, int):
            raise TypeError("axis must be an int or None in the ported subset")
        ax = axis + self.ndim if axis < 0 else axis
        if ax < 0 or ax >= self.ndim:
            raise IndexError(f"axis {axis} is out of bounds for array of dimension {self.ndim}")
        out_shape = self._shape[:ax] + self._shape[ax + 1 :]
        strides = _strides(self._shape)
        flat = self._flat()
        out = []
        for out_linear in range(_numel(out_shape)):
            # expand out_linear into a multi-index over out_shape, insert axis slot
            out_strides = _strides(out_shape)
            rem = out_linear
            base = 0
            oi = 0
            for a in range(self.ndim):
                if a == ax:
                    continue
                coord = rem // out_strides[oi] if out_shape else 0
                rem %= out_strides[oi] if out_shape else 1
                base += coord * strides[a]
                oi += 1
            vals = [flat[base + t * strides[ax]] for t in range(self._shape[ax])]
            out.append(fn(vals))
        if not out_shape:
            return out[0]
        return FieldArray._from_flat(
            out, out_shape, dtype_override or self._dtype, space=self._space
        )

    def sum(self, axis=None):
        return self._reduce(axis, lambda v: sum(v))

    def mean(self, axis=None):
        return self._reduce(axis, lambda v: sum(v) / len(v), dtype_override="float64")

    def max(self, axis=None):
        return self._reduce(axis, lambda v: max(v))

    def min(self, axis=None):
        return self._reduce(axis, lambda v: min(v))

    # -- indexing (1-D and 2-D; int and slice per axis) --------------------------------
    def __getitem__(self, key):
        if not isinstance(key, tuple):
            key = (key,)
        if len(key) > self.ndim:
            raise IndexError(f"too many indices for array: array is {self.ndim}-dimensional")
        key = key + (slice(None),) * (self.ndim - len(key))
        per_axis = []
        out_shape = []
        for ax, k in enumerate(key):
            n = self._shape[ax]
            if isinstance(k, int):
                i = k + n if k < 0 else k
                if i < 0 or i >= n:
                    raise IndexError(f"index {k} is out of bounds for axis {ax} with size {n}")
                per_axis.append([i])
            elif isinstance(k, slice):
                rng = list(range(*k.indices(n)))
                per_axis.append(rng)
                out_shape.append(len(rng))
            else:
                raise IndexError("only int and slice indices are ported")
        strides = _strides(self._shape)
        flat = self._flat()
        out = []

        def walk(ax, base):
            if ax == self.ndim:
                out.append(flat[base])
                return
            for i in per_axis[ax]:
                walk(ax + 1, base + i * strides[ax])

        walk(0, 0)
        if not out_shape:
            return out[0]
        return FieldArray._from_flat(out, tuple(out_shape), self._dtype, space=self._space)


# --- creation functions -----------------------------------------------------------


def array(obj, dtype=None):
    """Create a FieldArray from nested lists (shape/dtype inferred)."""
    if isinstance(obj, FieldArray):
        flat, shape = obj._flat(), obj.shape
        return FieldArray._from_flat(flat, shape, dtype or obj.dtype)
    shape, flat, saw_float = _infer_nested(obj)
    if shape == ():
        raise TypeError("array() of a bare scalar is outside the ported subset; use a list")
    dt = dtype or ("float64" if saw_float else "int64")
    return FieldArray._from_flat(flat, shape, dt)


def _shape_tuple(shape):
    if isinstance(shape, int):
        return (shape,)
    return tuple(int(d) for d in shape)


def zeros(shape, dtype="float64"):
    shape = _shape_tuple(shape)
    return FieldArray._from_flat([0] * _numel(shape), shape, dtype)


def ones(shape, dtype="float64"):
    shape = _shape_tuple(shape)
    return FieldArray._from_flat([1] * _numel(shape), shape, dtype)


def full(shape, fill_value, dtype=None):
    shape = _shape_tuple(shape)
    dt = dtype or ("float64" if isinstance(fill_value, float) else "int64")
    return FieldArray._from_flat([fill_value] * _numel(shape), shape, dt)
