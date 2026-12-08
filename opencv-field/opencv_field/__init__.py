"""opencv-python, field-converted (core image subset).

The silicon layer of stock OpenCV — the accelerator module paths and
device-memory types in the C++ core, its vendor HAL/IPP paths, the CPU
SIMD runtime dispatch inside the core itself, its parallel backends,
its hardware video backends, and the packaging repo's per-architecture
wheel build machinery — is removed. What is ported here runs on
FieldImages: image payloads land in Chris Ayotte's one holographic
address space and are resolved by 256-bit field address; dispatch
resolves across his 356 field units. There is no compiled extension,
no native library, and no device argument anywhere.

Ported: cvtColor (BGR->grayscale), resize (nearest / bilinear),
GaussianBlur (fixed binomial kernel, 3x3 / 5x5), threshold (binary),
Sobel (3x3), and saturating add / subtract / absdiff. Everything not
ported is listed by name in this package's README — no silent skips.
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .field_tensor import FieldImage, FieldTensor
from .image_ops import (
    COLOR_BGR2GRAY,
    INTER_LINEAR,
    INTER_NEAREST,
    THRESH_BINARY,
    GaussianBlur,
    Sobel,
    absdiff,
    add,
    cvtColor,
    resize,
    subtract,
    threshold,
)

__all__ = [
    "FieldImage",
    "FieldTensor",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
    "COLOR_BGR2GRAY",
    "INTER_NEAREST",
    "INTER_LINEAR",
    "THRESH_BINARY",
    "cvtColor",
    "resize",
    "GaussianBlur",
    "threshold",
    "Sobel",
    "add",
    "subtract",
    "absdiff",
]
