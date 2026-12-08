"""Primitives — ONE implementation each, over resolved field payloads.

Stock oneDNN carries each primitive as a registry of implementations:
for convolution alone the CPU engine walks ref / gemm / JIT AVX2 /
JIT AVX-512 / JIT AVX-512+AMX / JIT bf16 / Winograd / ... variants
(``src/cpu/cpu_convolution_list.cpp`` over the per-ISA trees in
``src/cpu/x64/``, ``src/cpu/aarch64/``, ...), picks one by ISA probing,
dtype, and format, and the JIT variants emit machine code at runtime
through the bundled Xbyak assembler. The GPU engine carries a second
registry over OpenCL/SYCL kernels.

Here each ported primitive exists exactly once: operands are resolved
by their field address, dtype+shape+layout headers are read, the math
is done in plain Python (the sandbox stand-in for field execution),
and the result lands as a new field payload. No ISA probing, no
implementation selection, no format promotion: a payload's layout is
its own, operands must share dtype, and layouts are carried through
(the result inherits the first operand's layout declaration).

Ported surface:
  matmul          — 2-D and batched 3-D, optional bias-free plain form
  inner_product   — (batch, in) @ (out, in)^T + optional bias
  eltwise         — relu / tanh / sigmoid via ``eltwise`` or helpers
  convolution     — NCHW direct, OIHW weights, optional bias,
                    stride + zero padding parameters
  pooling         — NCHW max / avg, kernel + stride, no padding
  softmax         — over one axis (default last)
  sum_tensors     — the oneDNN sum primitive (elementwise, scaled sum)
  reduction_sum   — sum over all elements or one axis
"""

from __future__ import annotations

import math

from .tensor import FieldTensor


def _require(t, name):
    if not isinstance(t, FieldTensor):
        raise ValueError(f"{name} must be a FieldTensor")


def _same_dtype(*ts):
    d = ts[0].dtype
    if any(t.dtype != d for t in ts):
        raise ValueError(f"dtype mismatch (no promotion): {[t.dtype for t in ts]}")
    return d


def _out(flat, shape, like, layout=None):
    return FieldTensor(flat, shape, like.dtype,
                       layout=like.layout if layout is None else layout,
                       space=like._space)


# ---------------------------------------------------------------- matmul
def matmul(a, b):
    """2-D (M,K)@(K,N) or batched 3-D (B,M,K)@(B,K,N). Plain Python."""
    _require(a, "matmul lhs"); _require(b, "matmul rhs")
    _same_dtype(a, b)
    if a.dtype != "float32":
        raise ValueError("matmul ported for float32 only (int32 keeps its encoding, not promoted)")
    if a.ndim == 2 and b.ndim == 2:
        m, k = a.shape; k2, n = b.shape
        if k != k2:
            raise ValueError(f"matmul inner mismatch: {a.shape} vs {b.shape}")
        af, bf = a._flat(), b._flat()
        out = [sum(af[i * k + t] * bf[t * n + j] for t in range(k))
               for i in range(m) for j in range(n)]
        return _out(out, (m, n), a)
    if a.ndim == 3 and b.ndim == 3:
        ba, m, k = a.shape; bb, k2, n = b.shape
        if ba != bb or k != k2:
            raise ValueError(f"batched matmul mismatch: {a.shape} vs {b.shape}")
        af, bf = a._flat(), b._flat()
        out = []
        for batch in range(ba):
            ao, bo = batch * m * k, batch * k * n
            out.extend(sum(af[ao + i * k + t] * bf[bo + t * n + j] for t in range(k))
                       for i in range(m) for j in range(n))
        return _out(out, (ba, m, n), a)
    raise ValueError(f"matmul supports 2-D or batched 3-D, got {a.shape} and {b.shape}")


def inner_product(x, weights, bias=None):
    """out[b, o] = sum_i x[b, i] * W[o, i] (+ bias[o]); W is (out, in)."""
    _require(x, "inner_product input"); _require(weights, "inner_product weights")
    _same_dtype(x, weights)
    if x.ndim != 2 or weights.ndim != 2:
        raise ValueError(f"inner_product needs 2-D input and weights, got {x.shape}, {weights.shape}")
    batch, in_f = x.shape; out_f, w_in = weights.shape
    if w_in != in_f:
        raise ValueError(f"inner_product inner mismatch: input in={in_f}, weights in={w_in}")
    bias_flat = None
    if bias is not None:
        _require(bias, "inner_product bias"); _same_dtype(x, bias)
        if bias.shape != (out_f,):
            raise ValueError(f"inner_product bias must be ({out_f},), got {bias.shape}")
        bias_flat = bias._flat()
    xf, wf = x._flat(), weights._flat()
    out = []
    for b in range(batch):
        for o in range(out_f):
            s = bias_flat[o] if bias_flat is not None else 0.0
            for i in range(in_f):
                s += xf[b * in_f + i] * wf[o * in_f + i]
            out.append(s)
    return _out(out, (batch, out_f), x)


# ---------------------------------------------------------------- eltwise
_ELTWISE = {
    "relu": lambda v: v if v > 0.0 else 0.0,
    "tanh": math.tanh,
    "sigmoid": lambda v: (1.0 / (1.0 + math.exp(-v))) if v >= 0
    else (math.exp(v) / (1.0 + math.exp(v))),
}


def eltwise(x, alg: str):
    _require(x, "eltwise input")
    if alg not in _ELTWISE:
        raise ValueError(f"unsupported eltwise alg: {alg!r} (ported: {sorted(_ELTWISE)})")
    if x.dtype != "float32":
        raise ValueError("eltwise ported for float32 only")
    fn = _ELTWISE[alg]
    return _out([fn(v) for v in x._flat()], x.shape, x)


def relu(x):
    return eltwise(x, "relu")


def tanh(x):
    return eltwise(x, "tanh")


def sigmoid(x):
    return eltwise(x, "sigmoid")


# ---------------------------------------------------------------- convolution
def convolution(x, weights, bias=None, strides=(1, 1), padding=(0, 0)):
    """Direct NCHW convolution. x (N,CI,H,W), weights (CO,CI,KH,KW)."""
    _require(x, "convolution input"); _require(weights, "convolution weights")
    _same_dtype(x, weights)
    if x.ndim != 4 or weights.ndim != 4:
        raise ValueError(f"convolution needs 4-D NCHW input and OIHW weights, got {x.shape}, {weights.shape}")
    n, ci, h, w = x.shape
    co, wci, kh, kw = weights.shape
    if wci != ci:
        raise ValueError(f"convolution channel mismatch: input CI={ci}, weights CI={wci}")
    sh, sw = (int(strides[0]), int(strides[1])) if isinstance(strides, (list, tuple)) else (int(strides), int(strides))
    ph, pw = (int(padding[0]), int(padding[1])) if isinstance(padding, (list, tuple)) else (int(padding), int(padding))
    if sh <= 0 or sw <= 0 or ph < 0 or pw < 0:
        raise ValueError("convolution strides must be positive, padding non-negative")
    oh = (h + 2 * ph - kh) // sh + 1
    ow = (w + 2 * pw - kw) // sw + 1
    if oh <= 0 or ow <= 0:
        raise ValueError("convolution kernel/stride/padding produce no output")
    bias_flat = None
    if bias is not None:
        _require(bias, "convolution bias"); _same_dtype(x, bias)
        if bias.shape != (co,):
            raise ValueError(f"convolution bias must be ({co},), got {bias.shape}")
        bias_flat = bias._flat()
    xf, wf = x._flat(), weights._flat()

    def xv(nn, cc, hh, ww):
        if hh < 0 or hh >= h or ww < 0 or ww >= w:
            return 0.0
        return xf[((nn * ci + cc) * h + hh) * w + ww]

    out = []
    for nn in range(n):
        for oc in range(co):
            for i in range(oh):
                for j in range(ow):
                    s = bias_flat[oc] if bias_flat is not None else 0.0
                    for cc in range(ci):
                        for di in range(kh):
                            for dj in range(kw):
                                s += xv(nn, cc, i * sh + di - ph, j * sw + dj - pw) * \
                                    wf[((oc * ci + cc) * kh + di) * kw + dj]
                    out.append(s)
    return _out(out, (n, co, oh, ow), x)


# ---------------------------------------------------------------- pooling
def _pool(x, kernel, strides, mode):
    _require(x, "pooling input")
    if x.ndim != 4:
        raise ValueError(f"pooling input must be 4-D NCHW, got {x.shape}")
    kh, kw = (int(kernel[0]), int(kernel[1])) if isinstance(kernel, (list, tuple)) else (int(kernel), int(kernel))
    if strides is None:
        sh, sw = kh, kw
    else:
        sh, sw = (int(strides[0]), int(strides[1])) if isinstance(strides, (list, tuple)) else (int(strides), int(strides))
    if kh <= 0 or kw <= 0 or sh <= 0 or sw <= 0:
        raise ValueError("pooling kernel/stride must be positive")
    n, c, h, w = x.shape
    if kh > h or kw > w:
        raise ValueError(f"pooling kernel {(kh, kw)} larger than input {(h, w)}")
    oh = (h - kh) // sh + 1
    ow = (w - kw) // sw + 1
    xf = x._flat()

    def at(nn, cc, hh, ww):
        return xf[((nn * c + cc) * h + hh) * w + ww]

    out = []
    for nn in range(n):
        for cc in range(c):
            for i in range(oh):
                for j in range(ow):
                    vals = [at(nn, cc, i * sh + di, j * sw + dj)
                            for di in range(kh) for dj in range(kw)]
                    out.append(sum(vals) / len(vals) if mode == "avg" else max(vals))
    return _out(out, (n, c, oh, ow), x)


def max_pooling(x, kernel, strides=None):
    return _pool(x, kernel, strides, "max")


def avg_pooling(x, kernel, strides=None):
    return _pool(x, kernel, strides, "avg")


# ---------------------------------------------------------------- softmax
def softmax(x, axis=-1):
    _require(x, "softmax input")
    if x.dtype != "float32":
        raise ValueError("softmax ported for float32 only")
    ax = axis if axis >= 0 else x.ndim + axis
    if not (0 <= ax < x.ndim):
        raise ValueError(f"softmax axis {axis} out of range for shape {x.shape}")
    shape = x.shape
    flat = x._flat()
    # strides in row-major flat order
    strides = []
    s = 1
    for d in reversed(shape):
        strides.append(s); s *= d
    strides.reverse()
    out = [0.0] * len(flat)
    outer = 1
    for d in shape[:ax]:
        outer *= d
    inner = strides[ax]
    dim = shape[ax]
    for o in range(outer):
        for i in range(inner):
            base = o * dim * inner + i
            idx = [base + t * inner for t in range(dim)]
            vals = [flat[k] for k in idx]
            mx = max(vals)
            exps = [math.exp(v - mx) for v in vals]
            total = sum(exps)
            for k, e in zip(idx, exps):
                out[k] = e / total
    return _out(out, shape, x)


# ---------------------------------------------------------------- sum / reduction
def sum_tensors(a, b, scale_a=1.0, scale_b=1.0):
    """The oneDNN sum primitive: scale_a*a + scale_b*b, same shape."""
    _require(a, "sum lhs"); _require(b, "sum rhs")
    _same_dtype(a, b)
    if a.shape != b.shape:
        raise ValueError(f"sum shape mismatch: {a.shape} vs {b.shape}")
    if a.layout != b.layout:
        raise ValueError(f"sum layout mismatch (no silent reorder): {a.layout} vs {b.layout}")
    out = [scale_a * x + scale_b * y for x, y in zip(a._flat(), b._flat())]
    return _out(out, a.shape, a)


def reduction_sum(x, axis=None):
    """Sum over all elements (scalar-shaped (1,)) or over one axis (axis dropped)."""
    _require(x, "reduction input")
    flat = x._flat()
    if axis is None:
        return _out([sum(flat)], (1,), x)
    ax = axis if axis >= 0 else x.ndim + axis
    if not (0 <= ax < x.ndim):
        raise ValueError(f"reduction axis {axis} out of range for shape {x.shape}")
    shape = x.shape
    out_shape = shape[:ax] + shape[ax + 1:]
    if not out_shape:
        out_shape = (1,)
    strides = []
    s = 1
    for d in reversed(shape):
        strides.append(s); s *= d
    strides.reverse()
    out = [0.0] * (1 if out_shape == (1,) and x.ndim == 1 else _numel(out_shape))
    for idx, v in enumerate(flat):
        # decompose idx, drop ax, recompose
        coords = []
        rem = idx
        for st in strides:
            coords.append(rem // st); rem %= st
        ocoords = coords[:ax] + coords[ax + 1:]
        if not ocoords:
            out[0] += v
            continue
        oidx = 0; ostr = 1
        for d, cc in zip(reversed(out_shape), reversed(ocoords)):
            oidx += cc * ostr; ostr *= d
        out[oidx] += v
    return _out(out, out_shape, x)


def _numel(shape):
    n = 1
    for d in shape:
        n *= d
    return n
