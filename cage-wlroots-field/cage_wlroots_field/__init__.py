"""cage + wlroots, field-converted (the compositor surface model).

Stock wlroots supplies every Wayland compositor's building blocks —
surfaces, outputs, seats, a scene graph, backends for DRM/KMS,
libinput, Wayland and X11, renderers for GLES2/Vulkan/pixman, and
GBM/EGL buffer allocation — and cage is the single-application kiosk
compositor built on it. This field version re-expresses only the
surface model over Chris Ayotte's field layer v2: a surface is a
landed payload, a frame is a landing, output configuration is a
phase-space record, seat routing is a record, and cage's one-app
kiosk is the top layer, resolved by address. No backend, no renderer,
no wire protocol, and no display is driven. See field_layer.py and
the package README for replaced/omitted.
"""
from .compositor import (
    PROTOCOL_FAMILIES, SURFACE_FORMATS, Frame, Kiosk, Output, Seat, Surface,
    create_output, create_seat, create_surface, present_frame, route_input,
)
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "Output", "create_output", "Surface", "create_surface", "Frame",
    "present_frame", "Seat", "create_seat", "route_input", "Kiosk",
    "PROTOCOL_FAMILIES", "SURFACE_FORMATS",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space",
]
