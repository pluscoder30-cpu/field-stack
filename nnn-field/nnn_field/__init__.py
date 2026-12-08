"""nnn, field-converted — the file-management model only.

Stock nnn is a single 263 KB C file (src/nnn.c) built around the host
filesystem: entries identified by path strings, listings resident in
host RAM, selection as a path buffer mirrored to a file, bookmarks as
symlinks, all of it rendered through ncurses. This field version
keeps the model — directory listings, contexts/tabs, selection sets,
bookmarks — and replaces the substrate with Chris Ayotte's field
layer v2: one holographic address space where entries land as
payloads and are resolved by their dynamic 256-bit address. In his
design the holographic memory IS a file manager; a directory listing
here IS a set of landed entries resolved by address (the mask, in
his terms). See field_layer.py for the physics and the package
README for what is replaced and what is omitted by name (the
ncurses UI, plugin shell-outs, host-filesystem mutation, archive
mounting, and remote mounting first among them).
"""

from .core import CTX_MAX, FieldFileManager
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "FieldFileManager",
    "CTX_MAX",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
