"""libdrm, field-converted.

The stock userspace DRM library is an ioctl channel to a kernel DRM
device: open /dev/dri/cardN, issue DRM_IOCTL_* calls, manage GEM
handles resident in VRAM, and link per-vendor wrappers. This field
version replaces that channel with Chris Ayotte's field layer — one
holographic address space, payloads landing and resolving by their
256-bit field address — and re-expresses the buffer-object surface
and the display-plane enumeration surface as records in that space,
in pure Python stdlib. See field_layer.py for the pattern sources in
his own documents, and the package README for replaced/omitted.
"""
from .buffers import BufferObject, create_buffer, import_prime
from .display import DEFAULT_DISPLAY, DisplayRecord, declare_display
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = ["BufferObject", "create_buffer", "import_prime",
           "DisplayRecord", "declare_display", "DEFAULT_DISPLAY",
           "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space"]
