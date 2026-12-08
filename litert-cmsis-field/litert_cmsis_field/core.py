"""Micro-inference, field-converted — tensors and ops as landed payloads.

The two pristine trees share one model of inference, and this module
ports that model once:

* TFLite Micro (tflite-micro/): a model is tensors + ops; at
  AllocateTensors() time every tensor is assigned an OFFSET inside
  one caller-supplied static byte array — the tensor arena
  (tensorflow/lite/micro/micro_interpreter.h,
  arena_allocator/single_arena_buffer_allocator.*, the greedy
  lifetime planner in memory_planner/greedy_memory_planner.*).
  A tensor has no identity apart from its arena offset.
* CMSIS-NN (cmsis-nn/): the same tensors, computed by quantized
  kernels whose arithmetic is the requantization pipeline in
  Include/arm_nnsupportfunctions.h, plus a second, smaller arena —
  the scratch buffer handed in as cmsis_nn_context.buf, sized by
  the *_get_buffer_size functions.

Field form: there is no arena. A tensor LANDS as a payload (header
record: dtype, shape, zero point, and the tensor's scale already
decomposed into quantized multiplier + shift) and is resolved by
its 256-bit field address. A model lands as a payload whose ops
name tensor ADDRESSES. Running a model resolves, computes, and
lands new payloads. No offsets, no planner, no scratch buffer, no
AllocateTensors step.

PORTED FOR REAL (integer math, faithful to the digit):
the requantization arithmetic both trees share. TFLite Micro's
QuantizeMultiplier (kernels/internal/quantization_util.cc) and
MultiplyByQuantizedMultiplierSmallerThanOneExp
(kernels/internal/common.h, double-rounding form) are built on
SaturatingRoundingDoublingHighMul + RoundingDivideByPOT
(kernels/internal/fixedpoint.h); CMSIS-NN's arm_nn_requantize
(Include/arm_nnsupportfunctions.h, default branch) is built on
arm_nn_doubling_high_mult_no_sat + arm_nn_divide_by_power_of_two.
Same lineage, same digits — the checks prove the two signatures
agree on the worked examples. On top of it, one small kernel:
the int8 fully-connected accumulation of
cmsis-nn/Source/FullyConnectedFunctions/arm_fully_connected_s8.c
(via arm_nn_vec_mat_mult_t_s8's scalar semantics, rhs_offset = 0):
acc = bias + sum_j (in_j + input_offset) * w_j, then requantize,
add output_offset, clamp to the activation range.

Everything else in the two trees is omitted BY NAME in the README.
No model file is parsed and no stock model is executed: the model
payload here is this build's own record of ops over addresses.
"""

from __future__ import annotations

import json
import math
import struct

from .field_layer import default_space

INT8_MIN, INT8_MAX = -128, 127
INT32_MIN, INT32_MAX = -(1 << 31), (1 << 31) - 1


def _i32(v: int) -> int:
    """Wrap to C int32 (two's complement), as the stock types do."""
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= (1 << 31) else v


def _trunc_div(a: int, b: int) -> int:
    """C integer division (truncation toward zero); Python // floors."""
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _round_half_away(x: float) -> int:
    """TfLiteRound: round half away from zero."""
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


def _clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


# ---------------------------------------------------------------------------
# The shared requantization arithmetic (ported from both trees)
# ---------------------------------------------------------------------------

def quantize_multiplier(double_multiplier: float):
    """TFLite Micro QuantizeMultiplier (quantization_util.cc, frexp path).

    Decomposes a real multiplier into (quantized_multiplier, shift)
    with the quantized multiplier in [2^30, 2^31), i.e. the real
    value is quantized_multiplier * 2^(shift - 31), the significand
    lying in [0.5, 1). The stock special case double_multiplier == 0
    returns (0, 0) — stock's flush-to-zero, kept here as a PAYLOAD
    VALUE (a number a tensor record may hold); the field layer
    itself has no zero state. Shifts below -31 flush the same way,
    exactly as the source does.
    """
    if double_multiplier == 0.0:
        return 0, 0
    q, shift = math.frexp(double_multiplier)
    q_fixed = _round_half_away(q * (1 << 31))
    if q_fixed == (1 << 31):
        q_fixed //= 2
        shift += 1
    if shift < -31:
        return 0, 0
    return _i32(q_fixed), shift


def quantize_multiplier_smaller_than_one_exp(double_multiplier: float):
    """QuantizeMultiplierSmallerThanOneExp: returns (multiplier, left_shift<=0)."""
    if not 0.0 < double_multiplier < 1.0:
        raise ValueError("smaller-than-one decomposition needs 0 < m < 1")
    qm, shift = quantize_multiplier(double_multiplier)
    return qm, shift


def doubling_high_mul(a: int, b: int) -> int:
    """TFLite SaturatingRoundingDoublingHighMul (fixedpoint.h, int32 form).

    round(2*a*b / 2^32) taken as the high word, with the one
    saturation: a == b == INT32_MIN returns INT32_MAX. The nudge is
    sign-aware: +(1<<30) for a non-negative product, 1-(1<<30) for
    a negative one, and the division truncates toward zero (C).
    CMSIS-NN's arm_nn_doubling_high_mult is the same function.
    """
    a, b = _i32(a), _i32(b)
    if a == b == INT32_MIN:
        return INT32_MAX
    ab = a * b
    nudge = (1 << 30) if ab >= 0 else 1 - (1 << 30)
    return _trunc_div(ab + nudge, 1 << 31)


def doubling_high_mul_no_sat(a: int, b: int) -> int:
    """CMSIS-NN arm_nn_doubling_high_mult_no_sat (arm_nnsupportfunctions.h).

    The twin CMSIS-NN's requantize actually calls: the rounding
    offset (1<<30) is added unconditionally and the shift is the
    arithmetic (floor) shift of the int64 sum — and the
    INT32_MIN x INT32_MIN saturation is NOT handled (the header
    says so). Agrees with doubling_high_mul off that one corner.
    """
    a, b = _i32(a), _i32(b)
    return (a * b + (1 << 30)) >> 31


def rounding_divide_by_power_of_two(dividend: int, exponent: int) -> int:
    """Rounding divide by 2^exponent, midpoint away from zero.

    CMSIS-NN arm_nn_divide_by_power_of_two (C path) and TFLite's
    RoundingDivideByPOT (fixedpoint.h) are this same function:
    remainder = dividend & ((1<<exponent)-1); result = dividend >>
    exponent (arithmetic); threshold = ((1<<exponent)-1) >> 1,
    plus one when the result is negative; bump result by one when
    remainder > threshold.
    """
    if exponent < 0:
        raise ValueError("exponent must be >= 0")
    if exponent == 0:
        return _i32(dividend)
    mask = (1 << exponent) - 1
    remainder = dividend & mask
    result = dividend >> exponent
    threshold = mask >> 1
    if result < 0:
        threshold += 1
    if remainder > threshold:
        result += 1
    return _i32(result)


def requantize(val: int, multiplier: int, shift: int) -> int:
    """CMSIS-NN arm_nn_requantize, default (double-rounding) branch.

    shift > 0 pre-shifts the value left; shift < 0 post-shifts the
    doubling-high product right, with rounding at both stages.
    LEFT_SHIFT/RIGHT_SHIFT are the header's own macros.
    """
    left = shift if shift > 0 else 0
    right = -shift if shift < 0 else 0
    pre = _i32(_i32(val) * (1 << left)) if left else _i32(val)
    return rounding_divide_by_power_of_two(
        doubling_high_mul_no_sat(pre, multiplier), right)


def multiply_by_quantized_multiplier_smaller_than_one_exp(
        x: int, quantized_multiplier: int, left_shift: int) -> int:
    """TFLite Micro MultiplyByQuantizedMultiplierSmallerThanOneExp
    (common.h, double-rounding form): RoundingDivideByPOT(
    SaturatingRoundingDoublingHighMul(x, m), -left_shift).
    The same computation as requantize(x, m, left_shift) — checked.
    """
    if left_shift > 0:
        raise ValueError("smaller-than-one form needs left_shift <= 0")
    return rounding_divide_by_power_of_two(
        doubling_high_mul(x, quantized_multiplier), -left_shift)


# ---------------------------------------------------------------------------
# Tensors as landed payloads (no arena, no offsets)
# ---------------------------------------------------------------------------

def _land_record(name: str, header: dict, body: bytes) -> str:
    head = json.dumps(header, separators=(",", ":"), sort_keys=True).encode()
    return default_space().land(name, head + b"\n" + body)


def _resolve_record(address: str):
    raw = default_space().resolve(address)
    head, body = raw.split(b"\n", 1)
    return json.loads(head.decode()), body


def land_tensor(name, values, shape, zero_point=0, multiplier=None, shift=None):
    """Land an int8 tensor. values are data — 0 is a value, not a state.

    The header carries the tensor's quantization record the way a
    TfLiteTensor's params do, except the scale is stored already
    decomposed (multiplier, shift) by quantize_multiplier — the
    decomposition is part of the record, not recomputed per call.
    """
    vals = [int(v) for v in values]
    if any(v < INT8_MIN or v > INT8_MAX for v in vals):
        raise ValueError("int8 tensor value out of range")
    count = 1
    for d in shape:
        count *= d
    if count != len(vals):
        raise ValueError("shape does not match value count")
    header = {"kind": "tensor", "dtype": "int8", "shape": list(shape),
              "zero_point": int(zero_point),
              "multiplier": multiplier, "shift": shift}
    body = bytes(v & 0xFF for v in vals)
    return _land_record(name, header, body)


def land_bias(name, values):
    """Land an int32 bias tensor (the accumulator's starting payload)."""
    vals = [int(v) for v in values]
    header = {"kind": "tensor", "dtype": "int32", "shape": [len(vals)],
              "zero_point": 0, "multiplier": None, "shift": None}
    body = b"".join(struct.pack("<i", _i32(v)) for v in vals)
    return _land_record(name, header, body)


def resolve_tensor(address: str) -> dict:
    """Resolve a tensor address to its header + values (one lookup)."""
    header, body = _resolve_record(address)
    if header.get("kind") != "tensor":
        raise ValueError("address does not hold a tensor")
    if header["dtype"] == "int8":
        values = [b - 256 if b >= 128 else b for b in body]
    elif header["dtype"] == "int32":
        values = [struct.unpack_from("<i", body, 4 * i)[0]
                  for i in range(len(body) // 4)]
    else:
        raise ValueError("unsupported dtype in record: %r" % header["dtype"])
    out = dict(header)
    out["values"] = values
    return out


# ---------------------------------------------------------------------------
# One ported kernel: int8 fully-connected (CMSIS-NN arm_fully_connected_s8)
# ---------------------------------------------------------------------------

def fully_connected(input_addr, kernel_addr, bias_addr, *,
                    input_offset=0, output_offset=0,
                    multiplier, shift,
                    activation_min=INT8_MIN, activation_max=INT8_MAX,
                    out_name="fc:out"):
    """The ported kernel, over addresses. Returns the output address.

    Per output row r (scalar semantics of arm_nn_vec_mat_mult_t_s8
    with rhs_offset = 0, filter_offset = 0):
        acc = bias[r] + sum_j (in[j] + input_offset) * kernel[r][j]
        out[r] = clamp(requantize(acc, multiplier, shift)
                       + output_offset, activation_min, activation_max)
    The accumulator is int32, as in both trees. The result LANDS as
    a new tensor payload; nothing is written into an arena slot.
    """
    inp = resolve_tensor(input_addr)
    ker = resolve_tensor(kernel_addr)
    bias = resolve_tensor(bias_addr)
    if inp["dtype"] != "int8" or ker["dtype"] != "int8":
        raise ValueError("fully_connected_s8 takes int8 input and kernel")
    rows, cols = ker["shape"]
    if len(inp["values"]) != cols or len(bias["values"]) != rows:
        raise ValueError("shape mismatch across input/kernel/bias records")
    out = []
    for r in range(rows):
        acc = bias["values"][r]
        base = r * cols
        for j in range(cols):
            acc = _i32(acc + (inp["values"][j] + input_offset)
                       * ker["values"][base + j])
        out.append(_clamp(requantize(acc, multiplier, shift) + output_offset,
                          activation_min, activation_max))
    return land_tensor(out_name, out, [rows], zero_point=output_offset,
                       multiplier=multiplier, shift=shift)


def requantize_tensor(input_addr, *, multiplier, shift, output_offset=0,
                      activation_min=INT8_MIN, activation_max=INT8_MAX,
                      out_name="rq:out"):
    """A standalone requantize op over a landed int8 tensor."""
    inp = resolve_tensor(input_addr)
    out = [_clamp(requantize(v, multiplier, shift) + output_offset,
                  activation_min, activation_max)
           for v in inp["values"]]
    return land_tensor(out_name, out, inp["shape"],
                       zero_point=output_offset,
                       multiplier=multiplier, shift=shift)


# ---------------------------------------------------------------------------
# Models as landed payloads: ops over addresses (no AllocateTensors)
# ---------------------------------------------------------------------------

def land_model(name, ops):
    """Land a model record: a list of ops naming tensor ADDRESSES.

    Stock: the interpreter walks a flatbuffer, the allocator carves
    the arena, tensors become offsets. Here the record itself holds
    the addresses; there is no allocation step to run, fail, or
    size. Op forms:
      {"op": "fully_connected", "input": addr, "kernel": addr,
       "bias": addr, "multiplier": m, "shift": s, ...fc kwargs...}
      {"op": "requantize", "input": addr, "multiplier": m,
       "shift": s, ...}
    An op's "input" may be the string "prev" to take the previous
    op's output — sequencing by landing order, not by arena reuse.
    """
    header = {"kind": "model", "ops": ops}
    return _land_record(name, header, b"")


def run_model(model_addr):
    """Execute a landed model record; returns the final output address.

    No model is parsed from any stock format and no stock model is
    executed — this runs THIS build's own op records over THIS
    build's landed tensors, in pure Python (the sandbox stand-in
    for field execution, named as such in the README).
    """
    header, _ = _resolve_record(model_addr)
    if header.get("kind") != "model":
        raise ValueError("address does not hold a model record")
    prev = None
    for i, op in enumerate(header["ops"]):
        src = prev if op.get("input") == "prev" else op["input"]
        if op["op"] == "fully_connected":
            prev = fully_connected(
                src, op["kernel"], op["bias"],
                input_offset=op.get("input_offset", 0),
                output_offset=op.get("output_offset", 0),
                multiplier=op["multiplier"], shift=op["shift"],
                activation_min=op.get("activation_min", INT8_MIN),
                activation_max=op.get("activation_max", INT8_MAX),
                out_name="model:op%d:out" % i)
        elif op["op"] == "requantize":
            prev = requantize_tensor(
                src, multiplier=op["multiplier"], shift=op["shift"],
                output_offset=op.get("output_offset", 0),
                activation_min=op.get("activation_min", INT8_MIN),
                activation_max=op.get("activation_max", INT8_MAX),
                out_name="model:op%d:out" % i)
        else:
            raise ValueError("op not in the ported subset: %r" % op["op"])
    return prev
