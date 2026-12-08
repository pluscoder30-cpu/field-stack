"""st, field-converted — the terminal model only.

Stock st is a simple X terminal: st.c holds the terminal model and
x.c (48,365 B) is the X11/fontconfig rendering half. This field
version ports the model only: the character grid, cursor, and
scrollback land as a new screen payload per state change in one
holographic address space (field layer v2), resolved by address.
No glyph is rasterised and no window exists.
"""
from .core import Terminal
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
__all__ = ["Terminal","FieldAddressSpace","FIELD_UNITS_TOTAL","COHERENCE_THRESHOLD","default_space"]
