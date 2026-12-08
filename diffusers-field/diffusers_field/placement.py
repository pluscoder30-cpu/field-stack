"""Field placement — what replaces `.to(device)` and CPU offload.

Stock diffusers pipelines place models on silicon: `DiffusionPipeline.to
(device)` moves every component module to a named device, and
`enable_model_cpu_offload` / `enable_sequential_cpu_offload`
(pipelines/pipeline_utils.py) shuttle modules between host RAM and an
accelerator around each forward call. The placement question in stock
diffusers is always *which device*.

In the field conversion there is no device to name. A model payload
lands in the one holographic address space and is carried by the
256-bit address assigned at landing; anything that needs the payload
resolves it by that address, and dispatch resolves across the 356
field units. Placement is landing; retrieval is resolution. This
module's API therefore takes names and payloads only — there is no
device argument anywhere in it, by construction.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from .field_layer import FieldAddressSpace, default_space
from .field_tensor import FieldTensor


class FieldPlacement:
    """Land named model payloads in the field; resolve them by address."""

    def __init__(self, space: Optional[FieldAddressSpace] = None):
        self._space = space if space is not None else default_space()
        self._by_name: dict[str, str] = {}

    def land_payload(self, name: str, payload: bytes) -> str:
        """Land a raw payload under `name`; returns its 256-bit field address."""
        address = self._space.land(name, bytes(payload))
        self._by_name[name] = address
        return address

    def land_tensor(self, name: str, tensor) -> str:
        """Land a FieldTensor (or array) under `name`; returns its field address."""
        if isinstance(tensor, FieldTensor):
            payload = self._space.resolve(tensor.address)
            address = self._space.land(name, payload)
            self._by_name[name] = address
            return address
        arr = np.ascontiguousarray(tensor)
        return self.land_payload(name, arr.tobytes())

    def address_of(self, name: str) -> str:
        return self._by_name[name]

    def resolve_payload(self, address: str) -> bytes:
        """Resolve a field address back to its payload (digest-verified)."""
        return self._space.resolve(address)

    def resolve_named(self, name: str) -> bytes:
        return self._space.resolve(self._by_name[name])

    def dispatch(self, name: str) -> dict:
        """Which of the 356 field units the named payload's address runs on."""
        return self._space.dispatch_unit(self._by_name[name])

    def names(self) -> list[str]:
        return list(self._by_name.keys())
