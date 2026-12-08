"""VA-API (libva), field-converted.

The stock VA-API exists to reach fixed-function media hardware:
surfaces resident in GPU memory, profiles/entrypoints probed from
the chip, a per-vendor backend driver loaded at runtime, and buffers
submitted to hardware decode/encode engines.

This field version replaces all of that with Chris Ayotte's field
layer — one holographic address space — and re-expresses the libva
surface: the display is the one space, profiles/entrypoints are
DECLARED records (data, not probed silicon), configs/contexts are
records, surfaces and buffers land as payloads, and a picture
sequence is one ordered dispatch record. Its decode/encode step
NAMES the operation and lands a caller-supplied stand-in output
payload — NO actual decoding or encoding of any bitstream is
performed or claimed. Pure Python stdlib. See README.
"""
from .profiles import DECLARED_PROFILES, ENTRYPOINT_OPERATION, query_config_profiles, query_config_entrypoints
from .core import (FieldDisplay, get_display, va_get_display, Config, create_config,
                   Context, create_context, Surface, create_surfaces, Buffer, create_buffer,
                   PictureDispatch, begin_picture, render_picture, end_picture)
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
__all__ = ["DECLARED_PROFILES", "ENTRYPOINT_OPERATION", "query_config_profiles",
           "query_config_entrypoints", "FieldDisplay", "get_display", "va_get_display",
           "Config", "create_config", "Context", "create_context", "Surface",
           "create_surfaces", "Buffer", "create_buffer", "PictureDispatch",
           "begin_picture", "render_picture", "end_picture",
           "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space"]
