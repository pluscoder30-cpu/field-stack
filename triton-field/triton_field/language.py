"""The ported `tl` surface — portable kernel-language semantics in Python.

Stock Triton's language (`python/triton/language/core.py`, 3,922
lines, plus `semantic.py`) is spelled in Python but exists only to be
traced into MLIR: every `tl.load` / `tl.store` / `tl.program_id`
becomes an op in the Triton dialect, then TritonGPU, then LLVM IR,
then PTX or HSACO for one vendor's SM/warp machine. The *portable
semantics* of the language — a kernel runs once per program id over a
grid; a program works on a block of offsets; loads and stores go
through offset masks so edge programs do not touch out-of-range
elements — do not need that machine. This module executes those
semantics directly, in pure Python, over payloads resolved from the
field address space.

Ported subset: `program_id`, `num_programs`, `arange`, `load`,
`store`, block arithmetic (+ - * / // %, scalar broadcast and
same-length blocks), block comparisons (the mask producers), and the
`sum` / `max` / `min` block reductions. Everything else in stock
`tl` is omitted by name in the README.

Encodings are never promoted (P7): a Block loaded from an int64
payload carries int64 values; a store writes into the target
payload's own encoding.
"""

from __future__ import annotations

from .payload import FieldPayload

# --- launch context -----------------------------------------------------------
_context = {"pid": (0, 0, 0), "grid": (1, 1, 1)}


def _set_context(pid, grid):
    _context["pid"] = tuple(pid) + (0,) * (3 - len(pid))
    _context["grid"] = tuple(grid) + (1,) * (3 - len(grid))


def program_id(axis):
    """The current program's id along `axis` (0, 1, or 2)."""
    if axis not in (0, 1, 2):
        raise ValueError(f"program_id axis must be 0, 1 or 2, got {axis!r}")
    return _context["pid"][axis]


def num_programs(axis):
    """The grid size along `axis`."""
    if axis not in (0, 1, 2):
        raise ValueError(f"num_programs axis must be 0, 1 or 2, got {axis!r}")
    return _context["grid"][axis]


# --- blocks ---------------------------------------------------------------------
class Block:
    """A block of values — the unit a Triton program computes on."""

    def __init__(self, values, dtype=None):
        self.values = list(values)
        self.dtype = dtype

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def tolist(self):
        return list(self.values)

    def _coerce(self, other):
        if isinstance(other, Block):
            if len(other.values) != len(self.values):
                raise ValueError(
                    f"block length mismatch: {len(self.values)} vs {len(other.values)}"
                )
            return other.values
        return [other] * len(self.values)

    def _binop(self, other, op):
        rhs = self._coerce(other)
        return Block([op(a, b) for a, b in zip(self.values, rhs)], dtype=self.dtype)

    def _rbinop(self, other, op):
        rhs = self._coerce(other)
        return Block([op(b, a) for a, b in zip(self.values, rhs)], dtype=self.dtype)

    def __add__(self, other):
        return self._binop(other, lambda a, b: a + b)

    def __radd__(self, other):
        return self._rbinop(other, lambda a, b: a + b)

    def __sub__(self, other):
        return self._binop(other, lambda a, b: a - b)

    def __rsub__(self, other):
        return self._rbinop(other, lambda a, b: a - b)

    def __mul__(self, other):
        return self._binop(other, lambda a, b: a * b)

    def __rmul__(self, other):
        return self._rbinop(other, lambda a, b: a * b)

    def __truediv__(self, other):
        return self._binop(other, lambda a, b: a / b)

    def __floordiv__(self, other):
        return self._binop(other, lambda a, b: a // b)

    def __mod__(self, other):
        return self._binop(other, lambda a, b: a % b)

    def __neg__(self):
        return Block([-a for a in self.values], dtype=self.dtype)

    # comparisons produce mask blocks (booleans), as in tl
    def __lt__(self, other):
        return Block([a < b for a, b in zip(self.values, self._coerce(other))])

    def __le__(self, other):
        return Block([a <= b for a, b in zip(self.values, self._coerce(other))])

    def __gt__(self, other):
        return Block([a > b for a, b in zip(self.values, self._coerce(other))])

    def __ge__(self, other):
        return Block([a >= b for a, b in zip(self.values, self._coerce(other))])

    def __eq__(self, other):
        return Block([a == b for a, b in zip(self.values, self._coerce(other))])

    def __ne__(self, other):
        return Block([a != b for a, b in zip(self.values, self._coerce(other))])

    def __repr__(self):
        return f"Block({self.values!r}, dtype={self.dtype!r})"


class PointerBlock:
    """A payload plus a block of offsets — stock tl's `ptr + offs`."""

    def __init__(self, target: FieldPayload, offsets):
        self.target = target
        self.offsets = list(offsets)

    def __add__(self, other):
        if isinstance(other, Block):
            if len(other.values) != len(self.offsets):
                raise ValueError("pointer offset block length mismatch")
            return PointerBlock(self.target, [o + v for o, v in zip(self.offsets, other.values)])
        return PointerBlock(self.target, [o + other for o in self.offsets])

    __radd__ = __add__


def arange(start, end):
    """tl.arange: a block of consecutive ints [start, end)."""
    return Block(list(range(int(start), int(end))), dtype="int64")


# --- load / store -----------------------------------------------------------------
def _mask_list(mask, n):
    if mask is None:
        return None
    if isinstance(mask, Block):
        vals = list(mask.values)
    else:
        vals = list(mask)
    if len(vals) != n:
        raise ValueError(f"mask length {len(vals)} does not match block length {n}")
    return [bool(v) for v in vals]


def load(pointer, mask=None, other=0):
    """tl.load: read a block through a PointerBlock, honouring the mask.

    Masked-off lanes return `other` and are never read — that is what
    makes an edge program (offsets running past the payload end) safe,
    exactly as in the stock language's portable semantics.
    """
    if isinstance(pointer, FieldPayload):
        pointer = PointerBlock(pointer, [0])
    if not isinstance(pointer, PointerBlock):
        raise TypeError("tl.load expects a PointerBlock (payload + offsets)")
    n = len(pointer.offsets)
    mask_vals = _mask_list(mask, n)
    values = pointer.target.tolist()
    out = []
    for i, off in enumerate(pointer.offsets):
        if mask_vals is not None and not mask_vals[i]:
            out.append(other)
        else:
            if not 0 <= off < len(values):
                raise IndexError(
                    f"load offset {off} out of bounds for length {len(values)} "
                    "(mask the edge lanes, as in tl)"
                )
            out.append(values[off])
    return Block(out, dtype=pointer.target.dtype)


def store(pointer, value, mask=None):
    """tl.store: write a block through a PointerBlock, honouring the mask."""
    if isinstance(pointer, FieldPayload):
        pointer = PointerBlock(pointer, [0])
    if not isinstance(pointer, PointerBlock):
        raise TypeError("tl.store expects a PointerBlock (payload + offsets)")
    if isinstance(value, Block):
        vals = list(value.values)
    else:
        vals = [value] * len(pointer.offsets)
    if len(vals) != len(pointer.offsets):
        raise ValueError("store value block length does not match offset block length")
    mask_vals = _mask_list(mask, len(pointer.offsets))
    pointer.target.write_block(pointer.offsets, vals, mask=mask_vals)


# --- reductions ---------------------------------------------------------------------
def _reduce(block, fn, name):
    if not isinstance(block, Block):
        raise TypeError(f"tl.{name} expects a Block")
    if not block.values:
        raise ValueError(f"tl.{name} of an empty block")
    return fn(block.values)


def sum(block, axis=0):  # noqa: A001 - mirrors tl.sum's name
    """tl.sum over a 1-D block (axis accepted for spelling parity)."""
    import builtins

    return _reduce(block, builtins.sum, "sum")


def max(block, axis=0):  # noqa: A001
    import builtins

    return _reduce(block, builtins.max, "max")


def min(block, axis=0):  # noqa: A001
    import builtins

    return _reduce(block, builtins.min, "min")
