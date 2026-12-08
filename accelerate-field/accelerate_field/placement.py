"""Field placement — accelerate's placement core, converted.

Stock accelerate's placement core (utils/modeling.py, big_modeling.py,
hooks.py) answers one question: given a model's named modules and their
sizes, which silicon device does each one go on? Its answers are a
device map (module name -> device), built under per-device memory
budgets probed from real GPUs, with tied parameters kept together, and
executed by hooks that move tensors between devices at run time.

The field conversion keeps the question and the API shape, and replaces
the answer's substrate, using only Chris Ayotte's documented elements
(see field_layer.py for the sources in his documents):

* There is no device argument anywhere. A named payload lands in the
  one holographic address space and is assigned a 256-bit address as it
  lands.
* The "device map" becomes the placement map: name -> field address,
  and each address resolves to its dispatch unit across the 356 units
  (0-3 field_gpu, 4-99 field_core, 100-355 field_aux).
* There are no per-device memory budgets to balance against: dispatch
  is the address resolution itself, so `infer_auto_device_map`'s field
  counterpart is landing + resolution, not a budget solver.
* Tied parameters: stock ties are parameters sharing one storage. The
  field counterpart groups names whose payloads are byte-identical
  (same payload digest in the registry) — they resolve to the same
  bytes, so they are placed as one.
"""

from __future__ import annotations

import hashlib
from typing import Dict, Iterable, List, Optional

import numpy as np

from .field_layer import FieldAddressSpace, default_space
from .payloads import array_to_payload, payload_nbytes, payload_to_array


class PlacedPayload:
    """One named payload, landed in the field address space."""

    def __init__(self, space: FieldAddressSpace, name: str, address: str):
        self._space = space
        self.name = name
        self.address = address

    @property
    def entry(self) -> dict:
        return self._space.entry(self.address)

    @property
    def nbytes(self) -> int:
        return self.entry["length"]

    def dispatch_unit(self) -> dict:
        """Which of the 356 field units this payload's address runs on."""
        return self._space.dispatch_unit(self.address)

    def resolve(self) -> np.ndarray:
        """Resolve the address back to the array that landed."""
        return payload_to_array(self._space.resolve(self.address))

    def __repr__(self) -> str:
        unit = self.dispatch_unit()
        return (
            f"PlacedPayload(name={self.name!r}, address={self.address[:16]}…, "
            f"unit={unit['unit']} {unit['kind']})"
        )


class FieldPlacement:
    """A placement map: named payloads -> field addresses -> units.

    The field counterpart of a stock device map plus the dispatched
    model it describes. Built by landing; read by resolving.
    """

    def __init__(self, space: Optional[FieldAddressSpace] = None):
        self.space = space if space is not None else default_space()
        self._placed: Dict[str, PlacedPayload] = {}

    # -- landing (stock: prepare / dispatch) ----------------------------------
    def place(self, name: str, array: np.ndarray) -> PlacedPayload:
        """Land one named payload; returns its placement. No device exists
        to name — the address is assigned as the payload lands."""
        address = self.space.land(name, array_to_payload(array))
        placed = PlacedPayload(self.space, name, address)
        self._placed[name] = placed
        return placed

    def place_state_dict(self, state_dict: Dict[str, np.ndarray]) -> "FieldPlacement":
        """Land every named payload of a state dict (stock: preparing a
        model's weights for dispatch). Returns self for chaining."""
        for name, array in state_dict.items():
            self.place(name, array)
        return self

    # -- resolution -------------------------------------------------------------
    def resolve(self, name: str) -> np.ndarray:
        return self._placed[name].resolve()

    def resolve_address(self, address: str) -> np.ndarray:
        return payload_to_array(self.space.resolve(address))

    def __getitem__(self, name: str) -> PlacedPayload:
        return self._placed[name]

    def __contains__(self, name: str) -> bool:
        return name in self._placed

    def __len__(self) -> int:
        return len(self._placed)

    def names(self) -> List[str]:
        return list(self._placed.keys())

    # -- the placement map (stock: device_map) ----------------------------------
    def placement_map(self) -> Dict[str, dict]:
        """name -> {address, unit, kind, nbytes} for every placed payload.

        This is the device map's field replacement: instead of a silicon
        device per name, each name carries its 256-bit field address and
        the field unit that address dispatches to.
        """
        out = {}
        for name, placed in self._placed.items():
            unit = placed.dispatch_unit()
            out[name] = {
                "address": placed.address,
                "unit": unit["unit"],
                "kind": unit["kind"],
                "nbytes": placed.nbytes,
            }
        return out

    def dispatch_map(self) -> Dict[str, dict]:
        """name -> dispatch unit record (unit, kind, of_total)."""
        return {name: p.dispatch_unit() for name, p in self._placed.items()}

    def group_by_unit(self) -> Dict[int, List[str]]:
        """Names grouped by the field unit they dispatch to — the field
        counterpart of cleaning a device map by grouping the submodules
        that share a destination."""
        groups: Dict[int, List[str]] = {}
        for name, placed in self._placed.items():
            groups.setdefault(placed.dispatch_unit()["unit"], []).append(name)
        return groups

    def total_payload_bytes(self) -> int:
        return sum(p.nbytes for p in self._placed.values())


def compute_payload_sizes(state_dict: Dict[str, np.ndarray]) -> Dict[str, int]:
    """Named payload sizes in bytes — the field counterpart of stock
    `compute_module_sizes`: the size half of the placement problem,
    with no module tree and no device."""
    return {name: payload_nbytes(array) for name, array in state_dict.items()}


def find_tied_payloads(state_dict: Dict[str, np.ndarray]) -> List[List[str]]:
    """Groups of names whose payloads are byte-identical.

    Stock `find_tied_parameters` groups parameters that share one
    storage so a device map keeps them on the same device. Here the
    grouping key is the payload's own SHA-256 digest: identical bytes
    are one payload, wherever they land.
    """
    by_digest: Dict[str, List[str]] = {}
    for name, array in state_dict.items():
        digest = hashlib.sha256(array_to_payload(array)).hexdigest()
        by_digest.setdefault(digest, []).append(name)
    return [names for names in by_digest.values() if len(names) > 1]


def infer_field_placement(
    state_dict: Dict[str, np.ndarray],
    space: Optional[FieldAddressSpace] = None,
) -> FieldPlacement:
    """The field counterpart of `infer_auto_device_map`.

    Stock inference solves a budget problem: fit modules onto numbered
    GPUs under per-device memory caps, splitting nothing in
    `no_split_module_classes`. The field has no per-device caps to solve
    against — a payload lands, its address is assigned at landing, and
    dispatch is that address's resolution across the 356 units. So
    inference here is landing every named payload and reading the
    resulting placement map; nothing is split because nothing needs to
    be moved between devices to run.
    """
    placement = FieldPlacement(space)
    placement.place_state_dict(state_dict)
    return placement
