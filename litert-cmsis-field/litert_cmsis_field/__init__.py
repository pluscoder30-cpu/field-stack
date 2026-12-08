"""LiteRT Micro + CMSIS-NN, field-converted — micro-inference over payloads.

Stock, the two pristine trees run quantized neural networks on
bare silicon: TFLite Micro carves every tensor out of one static
arena at AllocateTensors() time (a tensor IS its arena offset),
and CMSIS-NN computes on those tensors with per-core quantized
kernels plus a scratch-buffer arena of its own. This field version
keeps the one portable core the two trees share — the
requantization arithmetic (QuantizeMultiplier's multiplier/shift
decomposition, the doubling-high multiply, the rounding divide by
a power of two) and one int8 fully-connected kernel — and rebuilds
the model around it: tensors land as payloads and are resolved by
their 256-bit field address, models land as op records over
addresses, and there is no arena, no planner, no scratch buffer.

Pure Python stdlib over the field layer v2 (phi walk, dynamic
256-bit addressing, wave carrier, coherence vs 0.5618, zero does
not exist). It is NOT an inference runtime for stock models: no
flatbuffer is parsed and no stock model is executed. See
../README.md for what is omitted by name.
"""
from .core import (
    INT8_MAX, INT8_MIN, INT32_MAX, INT32_MIN,
    doubling_high_mul, doubling_high_mul_no_sat, fully_connected,
    land_bias, land_model, land_tensor, multiply_by_quantized_multiplier_smaller_than_one_exp,
    quantize_multiplier, quantize_multiplier_smaller_than_one_exp,
    requantize, requantize_tensor, resolve_tensor,
    rounding_divide_by_power_of_two, run_model,
)
from .field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    default_space, waveform_bits, waveform_phases,
)

__all__ = [n for n in dir() if not n.startswith("_")]
