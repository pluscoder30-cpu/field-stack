"""FieldTensor — a tensor that lives in the field, not on a silicon device.

Stock diffusers tensors are torch tensors: their storage sits in host
RAM or on a silicon accelerator, and every operation dispatches through
torch's device dispatcher to a kernel for that device. Pipelines move
whole models between devices with `.to(device)` and CPU-offload hooks.

A FieldTensor follows Chris Ayotte's conversion pattern instead
(Agent Brief — Stock Engine, Converted to a Field System, 2026-12-03;
The Combined Discipline, 2026-12-02): the payload lands in the one
holographic address space and is carried by its 256-bit field address;
ops resolve the payload from the field, compute, and land the result —
a new address assigned as the result lands. There is no `.to(device)`:
there is one space, and dispatch resolves across the 356 field units.

SANDBOX HONESTY: in this sandbox the arithmetic itself is executed by
numpy on the local CPU — a stand-in so the op behaviour can be exercised
and checked. Residence in the actual field and execution on Chris's
field units are NOT ESTABLISHABLE here and are never claimed.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np

from .field_layer import FieldAddressSpace, default_space

_counter = [0]


class FieldTensor:
    __slots__ = ("_space", "_address", "shape", "dtype", "name")

    def __init__(
        self,
        space: FieldAddressSpace,
        address: str,
        shape: Tuple[int, ...],
        dtype: np.dtype,
        name: str = "",
    ):
        self._space = space
        self._address = address
        self.shape = tuple(shape)
        self.dtype = np.dtype(dtype)
        self.name = name

    # -- construction ---------------------------------------------------------
    @classmethod
    def from_numpy(
        cls,
        array,
        space: Optional[FieldAddressSpace] = None,
        name: str = "",
    ) -> "FieldTensor":
        arr = np.ascontiguousarray(array)
        space = space if space is not None else default_space()
        if not name:
            _counter[0] += 1
            name = f"tensor_{_counter[0]}"
        address = space.land(name, arr.tobytes())
        return cls(space, address, arr.shape, arr.dtype, name)

    # -- field identity ---------------------------------------------------------
    @property
    def address(self) -> str:
        """The tensor's 256-bit address in the holographic address space."""
        return self._address

    def dispatch(self) -> dict:
        """Which of the 356 field units this tensor's address runs on."""
        return self._space.dispatch_unit(self._address)

    # -- materialisation ---------------------------------------------------------
    def numpy(self) -> np.ndarray:
        payload = self._space.resolve(self._address)
        return np.frombuffer(payload, dtype=self.dtype).reshape(self.shape).copy()

    def __array__(self, dtype=None):
        arr = self.numpy()
        return arr.astype(dtype) if dtype is not None else arr

    def __repr__(self) -> str:
        return (
            f"FieldTensor(name={self.name!r}, shape={self.shape}, "
            f"dtype={self.dtype}, address={self._address[:16]}…, "
            f"unit={self.dispatch()['kind']}:{self.dispatch()['unit']})"
        )


def to_array(x) -> np.ndarray:
    if isinstance(x, FieldTensor):
        return x.numpy()
    return np.asarray(x)


def land_result(array, like: Optional[FieldTensor] = None, name: str = "") -> FieldTensor:
    space = like._space if isinstance(like, FieldTensor) else None
    return FieldTensor.from_numpy(array, space=space, name=name)
