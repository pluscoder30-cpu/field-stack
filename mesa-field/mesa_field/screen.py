"""The Gallium screen, re-expressed once over the field layer.

Stock Mesa: a `pipe_screen` is created per silicon driver (iris,
radeonsi, panfrost, freedreno, …). Frontends interrogate it at
runtime — `get_param` / `get_shader_param` caps, `is_format_supported`
— and the answers are whatever the probed hardware and its driver
report (P3). Each driver answers differently because each chip is
different.

Field version: there is one screen. Its caps are not probed from
anything — they ARE the declared constitution (356 field units:
4 field GPUs + 96 field cores + 256 aux units; 256-bit addressing;
24 KB of address spacing per TB), returned as declared. A format is
"supported" when it can be recorded as a payload's own encoding;
formats are never translated or promoted (no P7), so support is a
property of the recording, not of a chip.
"""
from __future__ import annotations

import json
import struct

from .field_layer import (
    ADDRESS_BITS,
    ADDRESS_SPACING_BYTES_PER_TB,
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    default_space,
)

# Formats this build records as payload encodings, with their plain
# byte widths. The names are pipe_format names kept as labels; the
# encoding is the payload's own and is never converted to another.
FORMAT_BPP = {
    "R8_UNORM": 1,
    "R8G8_UNORM": 2,
    "R8G8B8A8_UNORM": 4,
    "B8G8R8A8_UNORM": 4,
    "R16G16_FLOAT": 4,
    "R32_FLOAT": 4,
    "R32G32B32A32_FLOAT": 16,
}
DECLARED_FORMATS = tuple(FORMAT_BPP)

_DECLARED_CAPS = {
    "field_units_total": FIELD_UNITS_TOTAL,
    "field_gpu_units": FIELD_GPU_UNITS,
    "field_core_units": FIELD_CORE_UNITS,
    "field_aux_units": FIELD_AUX_UNITS,
    "address_bits": ADDRESS_BITS,
    "address_spacing_bytes_per_tb": ADDRESS_SPACING_BYTES_PER_TB,
}


class FieldScreen:
    """One screen over the one address space. No driver under it."""

    def __init__(self, space=None):
        self._space = space or default_space()
        record = json.dumps(
            {"kind": "screen", "caps": _DECLARED_CAPS,
             "formats": list(DECLARED_FORMATS)},
            sort_keys=True,
        ).encode()
        self.address = self._space.land("mesa-field-screen", record)
        self.handle = self.address

    # -- caps / queries: declared constitution, never probed ------------
    def get_param(self, name):
        """A screen cap query. Returns the declared value; unknown
        caps raise KeyError — nothing is probed or guessed."""
        return _DECLARED_CAPS[name]

    def caps(self):
        return dict(_DECLARED_CAPS)

    def is_format_supported(self, fmt):
        """True when `fmt` can be recorded as a payload encoding."""
        return fmt in FORMAT_BPP

    def supported_formats(self):
        return list(DECLARED_FORMATS)

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)


def create_screen(space=None):
    return FieldScreen(space=space)
