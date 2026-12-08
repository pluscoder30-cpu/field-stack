"""Booster, field-converted — the initramfs image model only.

Stock booster is a Go initramfs generator plus a Go /init binary:
it interrogates the host (kernel modules, aliases, crypttab, host
config), assembles a cpio image, and the image boots the machine.
This field version ports the image MODEL only: the early-userspace
file set, the module list, and the boot config as landed payloads in
one holographic address space (field layer v2: phi walk, dynamic
256-bit addressing, wave carrier, coherence vs 0.5618, zero does not
exist), plus the cpio newc archive format as portable format math.
No Go machinery, no module binaries, no LUKS, no booting.
"""
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .image import (
    TYPE_BLOCK,
    TYPE_CHAR,
    TYPE_DIR,
    TYPE_FIFO,
    TYPE_REG,
    TYPE_SYMLINK,
    ImageManifest,
    newc_decode,
    newc_encode,
)

__all__ = [
    "ImageManifest",
    "newc_encode",
    "newc_decode",
    "TYPE_REG",
    "TYPE_DIR",
    "TYPE_SYMLINK",
    "TYPE_FIFO",
    "TYPE_CHAR",
    "TYPE_BLOCK",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
