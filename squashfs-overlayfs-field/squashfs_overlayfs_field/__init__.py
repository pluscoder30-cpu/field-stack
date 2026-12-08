"""squashfs + overlayfs, field-converted — filesystem models only.

Stock squashfs is a read-only compressed filesystem and overlayfs a
union filesystem, both living in the kernel on top of block devices,
the page cache and the VFS. This field version ports their models
only: files land as payloads in one holographic address space (field
layer v2: phi walk, dynamic 256-bit addressing, wave carrier,
coherence vs 0.5618, zero does not exist — no null inode, no zero
block), registry records ARE the metadata, a frozen manifest is the
read-only image view, and overlay resolution is layered resolution
through phase-space layers where a later landing supersedes — the
honest field mapping of the whiteout.
"""
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)
from .fs import Layer, OverlayView, SquashImage

__all__ = [
    "Layer", "OverlayView", "SquashImage",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "COHERENCE_THRESHOLD",
    "default_space", "phase_at", "waveform_bits", "waveform_phases",
]
