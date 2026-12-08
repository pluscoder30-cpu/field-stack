"""Operators — ONE implementation per op, over resolved field payloads.

Stock XNNPACK carries the same operator as dozens of per-ISA
microkernels (``src/f32-vbinary/``, ``src/f32-gemm/``, ... fanned out
over NEON / AVX / AVX-512 / SSE / RVV / WASM / scalar variants, chosen
at runtime from cpuinfo probing through the datatype-specialized
registries in ``src/configs/``). Here each ported operator exists
exactly once: operands are resolved by their field address, the
dtype+shape header is read, the math is done in plain Python (the
sandbox stand-in for field execution), and the result lands as a new
field payload.

Ported fp32 surface:
  binary elementwise — add, subtract, multiply, divide, maximum, minimum
  unary              — clamp, sigmoid, tanh
  fully_connected    — as GEMM over payloads (NHWC-style NC layout:
                       input (batch, in), weights (out, in), bias (out))
  pooling (NHWC)     — average_pooling_2d, max_pooling_2d,
                       global_average_pooling

No unified-type promotion: every operand must carry float32, the one
ported encoding; anything else was already refused at landing.
Binary operands must share one shape exactly (no broadcasting faked).
"""

from __future__ import annotations

import math

from .tensor import FieldTensor


def _check_binary(a, b):
    if not isinstance(a, FieldTensor) or not isinstance(b, FieldTensor):
        raise ValueError("binary operands must be FieldTensors")
    if a.dtype != b.dtype:
        raise ValueError(f"dtype mismatch (no promotion): {a.dtype} vs {b.dtype}")
    if a.shape != b.shape:
        raise ValueError(f"shape mismatch: {a.shape} vs {b.shape}")


def _binary(a, b, fn):
    _check_binary(a, b)
    out = [fn(x, y) for x, y in zip(a._flat(), b._flat())]
    return FieldTensor(out, a.shape, a.dtype, space=a._space)


def add(a, b):
    return _binary(a, b, lambda x, y: x + y)


def subtract(a, b):
    return _binary(a, b, lambda x, y: x - y)


def multiply(a, b):
    return _binary(a, b, lambda x, y: x * y)


def divide(a, b):
    return _binary(a, b, lambda x, y: x / y)


def maximum(a, b):
    return _binary(a, b, lambda x, y: x if x >= y else y)


def minimum(a, b):
    return _binary(a, b, lambda x, y: x if x <= y else y)


def _unary(x, fn):
    if not isinstance(x, FieldTensor):
        raise ValueError("unary operand must be a FieldTensor")
    return FieldTensor([fn(v) for v in x._flat()], x.shape, x.dtype, space=x._space)


def clamp(x, minimum_value, maximum_value):
    if minimum_value > maximum_value:
        raise ValueError("clamp: minimum_value must be <= maximum_value")
    lo, hi = float(minimum_value), float(maximum_value)
    return _unary(x, lambda v: min(hi, max(lo, v)))


def sigmoid(x):
    def _s(v):
        if v >= 0:
            return 1.0 / (1.0 + math.exp(-v))
        e = math.exp(v)
        return e / (1.0 + e)

    return _unary(x, _s)


def tanh(x):
    return _unary(x, math.tanh)


def fully_connected(input_tensor, weights, bias=None):
    """input (batch, in_features) @ weights^T + bias.

    weights shape is (output_features, in_features) — the XNNPACK
    fully-connected layout — so this is a GEMM over payloads:
    out[b, o] = sum_i input[b, i] * weights[o, i] (+ bias[o]).
    """
    if input_tensor.ndim != 2:
        raise ValueError(f"fully_connected input must be 2-D (batch, in), got {input_tensor.shape}")
    if weights.ndim != 2:
        raise ValueError(f"fully_connected weights must be 2-D (out, in), got {weights.shape}")
    batch, in_f = input_tensor.shape
    out_f, w_in = weights.shape
    if w_in != in_f:
        raise ValueError(f"fully_connected inner mismatch: input in={in_f}, weights in={w_in}")
    if input_tensor.dtype != weights.dtype:
        raise ValueError("dtype mismatch (no promotion)")
    bias_flat = None
    if bias is not None:
        if bias.shape != (out_f,):
            raise ValueError(f"fully_connected bias must be shape ({out_f},), got {bias.shape}")
        if bias.dtype != input_tensor.dtype:
            raise ValueError("dtype mismatch (no promotion)")
        bias_flat = bias._flat()
    a = input_tensor._flat()
    w = weights._flat()
    out = []
    for b in range(batch):
        for o in range(out_f):
            s = bias_flat[o] if bias_flat is not None else 0.0
            base_a = b * in_f
            base_w = o * in_f
            for i in range(in_f):
                s += a[base_a + i] * w[base_w + i]
            out.append(s)
    return FieldTensor(out, (batch, out_f), input_tensor.dtype, space=input_tensor._space)


def _pool2d(x, pooling_height, pooling_width, stride_height, stride_width, mode):
    if x.ndim != 4:
        raise ValueError(f"pooling input must be 4-D NHWC, got {x.shape}")
    kh, kw = int(pooling_height), int(pooling_width)
    sh, sw = int(stride_height), int(stride_width)
    if kh <= 0 or kw <= 0 or sh <= 0 or sw <= 0:
        raise ValueError("pooling kernel/stride must be positive")
    n, h, w, c = x.shape
    if kh > h or kw > w:
        raise ValueError(f"pooling kernel {(kh, kw)} larger than input {(h, w)}")
    oh = (h - kh) // sh + 1
    ow = (w - kw) // sw + 1
    flat = x._flat()

    def at(nn, hh, ww, cc):
        return flat[((nn * h + hh) * w + ww) * c + cc]

    out = []
    for nn in range(n):
        for i in range(oh):
            for j in range(ow):
                for cc in range(c):
                    vals = [
                        at(nn, i * sh + di, j * sw + dj, cc)
                        for di in range(kh)
                        for dj in range(kw)
                    ]
                    out.append(sum(vals) / len(vals) if mode == "avg" else max(vals))
    return FieldTensor(out, (n, oh, ow, c), x.dtype, space=x._space)


def average_pooling_2d(x, pooling_height, pooling_width,
                       stride_height=None, stride_width=None):
    """NHWC average pooling, no padding (padding omitted by name)."""
    return _pool2d(x, pooling_height, pooling_width,
                   pooling_height if stride_height is None else stride_height,
                   pooling_width if stride_width is None else stride_width, "avg")


def max_pooling_2d(x, pooling_height, pooling_width,
                   stride_height=None, stride_width=None):
    """NHWC max pooling, no padding (padding omitted by name)."""
    return _pool2d(x, pooling_height, pooling_width,
                   pooling_height if stride_height is None else stride_height,
                   pooling_width if stride_width is None else stride_width, "max")


def global_average_pooling(x):
    """NHWC -> (N, 1, 1, C): mean over H and W per channel."""
    if x.ndim != 4:
        raise ValueError(f"global_average_pooling input must be 4-D NHWC, got {x.shape}")
    n, h, w, c = x.shape
    flat = x._flat()
    out = []
    for nn in range(n):
        for cc in range(c):
            s = 0.0
            for hh in range(h):
                for ww in range(w):
                    s += flat[((nn * h + hh) * w + ww) * c + cc]
            out.append(s / (h * w))
    return FieldTensor(out, (n, 1, 1, c), x.dtype, space=x._space)
