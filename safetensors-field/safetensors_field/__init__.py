"""safetensors, field-converted.

The stock format, byte for byte. The silicon device layer — CUDA and
Metal transfer engines, DLPack device exchange, per-framework device
placement — is removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as tensors land, tensors
resolved by their 256-bit field address. See field_layer.py for the
pattern sources in his own documents.
"""

from .core import SafeTensorError, SafeTensors, deserialize, serialize, serialize_to_file
from .field_layer import (
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .numpy_api import load, load_file, safe_open, save, save_file

__all__ = [
    "SafeTensorError",
    "SafeTensors",
    "deserialize",
    "serialize",
    "serialize_to_file",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
    "save",
    "save_file",
    "load",
    "load_file",
    "safe_open",
]
