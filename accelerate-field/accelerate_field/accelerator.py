"""FieldAccelerator — the `Accelerator.prepare` shape, field-converted.

Stock `Accelerator.prepare(*args)` takes models, optimizers and
dataloaders and puts them on the current process's device, wrapping
models in whatever distributed engine the environment selected. The
field counterpart keeps the one prepare concept his physics provides
an equivalent for: preparing named weight payloads by landing them in
the one holographic address space, after which they are placed — every
payload has an address, and every address a dispatch unit among the
356. There is no device argument, no process rank, and no distributed
engine; the pieces with no field equivalent are omitted by name in the
README, not faked here.

Checkpointing's field counterpart is the persistence gate itself: a
placement saved by landing is resolved unchanged by any later process
from the same store, so `save_state_dict` / `load_state_dict` are
landing / resolution over the shared address space.
"""

from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from .field_layer import FieldAddressSpace, default_space
from .placement import FieldPlacement


class FieldAccelerator:
    """Prepares named payloads by landing them in the field."""

    def __init__(self, space: Optional[FieldAddressSpace] = None):
        self.space = space if space is not None else default_space()
        self.placement = FieldPlacement(self.space)

    def prepare(self, state_dict: Dict[str, np.ndarray]) -> FieldPlacement:
        """Stock shape: `accelerator.prepare(model)`. Field behaviour:
        land every named payload of the state dict and return the
        placement (the field counterpart of the prepared, dispatched
        model)."""
        self.placement.place_state_dict(state_dict)
        return self.placement

    def place(self, name: str, array: np.ndarray):
        return self.placement.place(name, array)

    def resolve(self, name: str) -> np.ndarray:
        return self.placement.resolve(name)

    def placement_map(self) -> Dict[str, dict]:
        return self.placement.placement_map()

    # -- checkpointing, as landing / resolution -------------------------------
    def save_state_dict(self, state_dict: Dict[str, np.ndarray]) -> Dict[str, str]:
        """Land a state dict; returns name -> 256-bit field address.
        The registry persists, so the saved state is readable unchanged
        in the next session (his persistence gate)."""
        placed = FieldPlacement(self.space)
        placed.place_state_dict(state_dict)
        return {name: placed[name].address for name in placed.names()}

    def load_state_dict(self, addresses: Dict[str, str]) -> Dict[str, np.ndarray]:
        """Resolve a name -> address map back to arrays, digest-checked
        by the field layer on every resolve."""
        probe = FieldPlacement(self.space)
        return {name: probe.resolve_address(addr) for name, addr in addresses.items()}
