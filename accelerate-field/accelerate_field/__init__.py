"""accelerate, field-converted.

accelerate's placement core — named payloads, their sizes, tied-payload
grouping, and a placement map — with the silicon device layer removed
and replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as payloads land, placement resolved by
256-bit field address across his 356 field units. There is no device
argument anywhere. See field_layer.py for the pattern sources in his
own documents, and the README for what was omitted by name (most of
stock accelerate: the distributed runtimes and launchers).
"""

from .accelerator import FieldAccelerator
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .payloads import array_to_payload, payload_to_array
from .placement import (
    FieldPlacement,
    PlacedPayload,
    compute_payload_sizes,
    find_tied_payloads,
    infer_field_placement,
)

__all__ = [
    "FieldAccelerator",
    "FieldPlacement",
    "PlacedPayload",
    "compute_payload_sizes",
    "find_tied_payloads",
    "infer_field_placement",
    "array_to_payload",
    "payload_to_array",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
