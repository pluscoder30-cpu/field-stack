"""Mesa (the Gallium core), field-converted.

Stock Mesa routes every graphics API through Gallium state trackers
into a per-vendor pipe driver — iris, radeonsi, panfrost, freedreno,
and a dozen more — each with its own shader compiler (NIR→ISA per
vendor), its own winsys binding to its kernel driver, its own
VRAM/GTT residency layer, and its own format-translation tables.

This field version re-expresses the Gallium surface **once** over
Chris Ayotte's field layer — one holographic address space, payloads
landing and resolving by their 256-bit field address: a screen whose
caps are the declared constitution (never probed), resources whose
handle is their address with the pipe_format recorded as the
payload's own encoding (never translated or promoted), transfers as
resolve/land, fences as ordering records, and draws as dispatch
records applying a registered Python operation over a landed
resource. No per-driver anything, no winsys, no compiler stack, and
no rendering output of any kind is claimed. See field_layer.py for
the pattern sources in his own documents, and the package README
for replaced/omitted.
"""
from .context import DrawRecord, Fence, FieldContext, create_context
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .resources import (
    Resource,
    Transfer,
    create_buffer,
    create_texture,
    transfer_map,
    transfer_unmap,
)
from .screen import DECLARED_FORMATS, FORMAT_BPP, FieldScreen, create_screen

__all__ = [
    "FieldScreen", "create_screen", "DECLARED_FORMATS", "FORMAT_BPP",
    "Resource", "Transfer", "create_buffer", "create_texture",
    "transfer_map", "transfer_unmap",
    "FieldContext", "create_context", "DrawRecord", "Fence",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space",
]
