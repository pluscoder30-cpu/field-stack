"""bitsandbytes, field-converted.

The stock library is a set of compiled device kernels under a Python
skin: quantize, dequantize, matmul, and optimizer steps all execute in
those kernels, loaded per-version by a probing loader. The field
conversion keeps the part that is portable — the quantization math:
the codebooks and the blockwise absmax scheme — ported to run on
numpy as the arithmetic stand-in, and lands the quantized payloads in
Chris Ayotte's field layer: one holographic address space, addresses
assigned as payloads land, payloads resolved by their 256-bit field
address. See field_layer.py for the pattern sources in his own
documents, and the package README for what was replaced and what was
omitted by name.
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .quant import (
    DYNAMIC_MAP_8BIT,
    FP4_CODEBOOK,
    NF4_CODEBOOK,
    QuantizedTensor,
    create_dynamic_map,
    dequantize_4bit,
    dequantize_blockwise_8bit,
    dequantize_from_field,
    pack_4bit,
    quantize_4bit,
    quantize_and_land,
    quantize_blockwise_8bit,
    unpack_4bit,
)

__all__ = [
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
    "NF4_CODEBOOK",
    "FP4_CODEBOOK",
    "DYNAMIC_MAP_8BIT",
    "create_dynamic_map",
    "QuantizedTensor",
    "quantize_blockwise_8bit",
    "dequantize_blockwise_8bit",
    "quantize_4bit",
    "dequantize_4bit",
    "pack_4bit",
    "unpack_4bit",
    "quantize_and_land",
    "dequantize_from_field",
]
