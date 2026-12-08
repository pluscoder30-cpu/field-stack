"""Core image ops, field-converted (ported subset of stock cv2).

Behaviour follows stock cv2 for the ops ported here, on uint8 images in
stock layout (HxW single channel, HxWx3 in BGR order):

* cvtColor BGR->grayscale uses stock's fixed-point form of the standard
  coefficients 0.299 R + 0.587 G + 0.114 B:
  Y = (4899*R + 9617*G + 1868*B + 8192) >> 14.
* resize supports nearest and bilinear, size given as (width, height)
  as in cv2. Bilinear uses the centre-aligned mapping
  src = (dst + 0.5) * (src_size / dst_size) - 0.5.
* GaussianBlur uses a FIXED binomial kernel — ksize 3: [1, 2, 1] / 4,
  ksize 5: [1, 4, 6, 4, 1] / 16 — applied separably, with the stock
  default border (reflect-101). (Stock cv2 derives its kernel from
  sigma when sigma is given; the fixed binomial kernel is the stated
  choice here, exact for the checks in the batch-2 report.)
* threshold implements THRESH_BINARY: dst = maxval if src > thresh
  else 0 — strictly greater, so src == thresh gives 0, as in stock.
* Sobel is the 3x3 operator; for uint8 input the result is signed
  16-bit (the stock CV_16S depth), so negative gradients survive.
* add / subtract / absdiff saturate to [0, 255] for uint8, as stock.

Every op resolves its input payload from the field address space,
computes, and lands its result — the result is a new FieldImage with a
new 256-bit address. The arithmetic itself is executed by numpy in
this sandbox, a stand-in named as such in the package README.
"""

from __future__ import annotations

import numpy as np

from .field_tensor import FieldImage, FieldTensor, land_result, to_array

COLOR_BGR2GRAY = "BGR2GRAY"
INTER_NEAREST = "nearest"
INTER_LINEAR = "bilinear"
THRESH_BINARY = "binary"


def _finish(out: np.ndarray, like, dtype=None) -> FieldImage:
    if dtype is not None:
        out = out.astype(dtype)
    return land_result(np.ascontiguousarray(out),
                       like=like if isinstance(like, FieldTensor) else None)


def _saturate_u8(values: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


# -- colour conversion ---------------------------------------------------------

def cvtColor(img, code: str) -> FieldImage:
    """BGR (HxWx3, uint8) -> grayscale (HxW, uint8). Only BGR2GRAY ported."""
    arr = to_array(img)
    if code != COLOR_BGR2GRAY:
        raise ValueError(f"conversion not ported: {code!r}")
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError("BGR2GRAY expects an HxWx3 image")
    b = arr[:, :, 0].astype(np.int32)
    g = arr[:, :, 1].astype(np.int32)
    r = arr[:, :, 2].astype(np.int32)
    gray = ((4899 * r + 9617 * g + 1868 * b + 8192) >> 14).astype(np.uint8)
    return _finish(gray, img)


# -- resize ----------------------------------------------------------------------

def resize(img, size, interpolation: str = INTER_NEAREST) -> FieldImage:
    """size is (width, height), as in cv2. Nearest and bilinear."""
    arr = to_array(img)
    out_w, out_h = int(size[0]), int(size[1])
    h, w = arr.shape[:2]
    src = arr.astype(np.float64)
    if interpolation == INTER_NEAREST:
        ys = np.minimum((np.arange(out_h) * h / out_h).astype(int), h - 1)
        xs = np.minimum((np.arange(out_w) * w / out_w).astype(int), w - 1)
        out = src[ys][:, xs] if arr.ndim == 2 else src[ys][:, xs, :]
    elif interpolation == INTER_LINEAR:
        ys = (np.arange(out_h) + 0.5) * h / out_h - 0.5
        xs = (np.arange(out_w) + 0.5) * w / out_w - 0.5
        y0 = np.floor(ys).astype(int)
        x0 = np.floor(xs).astype(int)
        wy = ys - y0
        wx = xs - x0
        y0c = np.clip(y0, 0, h - 1)
        y1c = np.clip(y0 + 1, 0, h - 1)
        x0c = np.clip(x0, 0, w - 1)
        x1c = np.clip(x0 + 1, 0, w - 1)
        if arr.ndim == 2:
            top = src[y0c][:, x0c] * (1 - wy)[:, None] * (1 - wx)[None, :] \
                + src[y0c][:, x1c] * (1 - wy)[:, None] * wx[None, :]
            bot = src[y1c][:, x0c] * wy[:, None] * (1 - wx)[None, :] \
                + src[y1c][:, x1c] * wy[:, None] * wx[None, :]
        else:
            top = src[y0c][:, x0c, :] * (1 - wy)[:, None, None] * (1 - wx)[None, :, None] \
                + src[y0c][:, x1c, :] * (1 - wy)[:, None, None] * wx[None, :, None]
            bot = src[y1c][:, x0c, :] * wy[:, None, None] * (1 - wx)[None, :, None] \
                + src[y1c][:, x1c, :] * wy[:, None, None] * wx[None, :, None]
        out = top + bot
    else:
        raise ValueError(f"interpolation not ported: {interpolation!r}")
    if arr.dtype == np.uint8:
        out = _saturate_u8(out)
    else:
        out = out.astype(arr.dtype)
    return _finish(out, img)


# -- blur -------------------------------------------------------------------------

_KERNELS = {
    3: np.array([1.0, 2.0, 1.0]) / 4.0,
    5: np.array([1.0, 4.0, 6.0, 4.0, 1.0]) / 16.0,
}


def _convolve_axis_reflect101(arr: np.ndarray, kernel: np.ndarray, axis: int) -> np.ndarray:
    pad = len(kernel) // 2
    pad_width = [(0, 0)] * arr.ndim
    pad_width[axis] = (pad, pad)
    padded = np.pad(arr, pad_width, mode="reflect")
    out = np.zeros_like(arr)
    for i, k in enumerate(kernel):
        sl = [slice(None)] * arr.ndim
        sl[axis] = slice(i, i + arr.shape[axis])
        out += k * padded[tuple(sl)]
    return out


def GaussianBlur(img, ksize) -> FieldImage:
    """Separable fixed binomial kernel (see module docstring), ksize 3 or 5."""
    if isinstance(ksize, (tuple, list)):
        if ksize[0] != ksize[1]:
            raise ValueError("only square kernels are ported")
        k = int(ksize[0])
    else:
        k = int(ksize)
    if k not in _KERNELS:
        raise ValueError(f"kernel size not ported: {k}")
    arr = to_array(img).astype(np.float64)
    kernel = _KERNELS[k]
    out = _convolve_axis_reflect101(arr, kernel, axis=1)
    out = _convolve_axis_reflect101(out, kernel, axis=0)
    src_dtype = to_array(img).dtype
    if src_dtype == np.uint8:
        out = _saturate_u8(out)
    else:
        out = out.astype(src_dtype)
    return _finish(out, img)


# -- threshold ----------------------------------------------------------------------

def threshold(img, thresh: float, maxval: float, type: str = THRESH_BINARY):
    """THRESH_BINARY only. Returns (thresh, FieldImage), as cv2 does."""
    if type != THRESH_BINARY:
        raise ValueError(f"threshold type not ported: {type!r}")
    arr = to_array(img)
    out = np.where(arr.astype(np.float64) > thresh, maxval, 0)
    if arr.dtype == np.uint8:
        out = _saturate_u8(out)
    else:
        out = out.astype(arr.dtype)
    return float(thresh), _finish(out, img)


# -- Sobel ---------------------------------------------------------------------------

_GX = np.array([[-1.0, 0.0, 1.0], [-2.0, 0.0, 2.0], [-1.0, 0.0, 1.0]])
_GY = np.array([[-1.0, -2.0, -1.0], [0.0, 0.0, 0.0], [1.0, 2.0, 1.0]])


def Sobel(img, dx: int, dy: int) -> FieldImage:
    """3x3 Sobel. Exactly one of dx/dy must be 1, the other 0.

    uint8 input -> int16 output (stock CV_16S depth); other inputs keep
    a float64 result. Border is reflect-101, the stock default.
    """
    if (dx, dy) not in ((1, 0), (0, 1)):
        raise ValueError("only first-order 3x3 Sobel is ported")
    arr = to_array(img)
    if arr.ndim != 2:
        raise ValueError("Sobel is ported for single-channel images")
    kernel = _GX if dx == 1 else _GY
    src = arr.astype(np.float64)
    padded = np.pad(src, 1, mode="reflect")
    out = np.zeros_like(src)
    for i in range(3):
        for j in range(3):
            out += kernel[i, j] * padded[i:i + src.shape[0], j:j + src.shape[1]]
    if arr.dtype == np.uint8:
        out = np.clip(out, -32768, 32767).astype(np.int16)
    return _finish(out, img)


# -- arithmetic (saturating for uint8, as stock) ---------------------------------------

def _binary_op(a, b, fn) -> FieldImage:
    aa = to_array(a)
    bb = to_array(b)
    if aa.shape != bb.shape:
        raise ValueError("operand shapes must match")
    out = fn(aa.astype(np.float64), bb.astype(np.float64))
    if aa.dtype == np.uint8:
        out = _saturate_u8(out)
    else:
        out = out.astype(aa.dtype)
    return _finish(out, a if isinstance(a, FieldTensor) else b)


def add(a, b) -> FieldImage:
    return _binary_op(a, b, lambda x, y: x + y)


def subtract(a, b) -> FieldImage:
    return _binary_op(a, b, lambda x, y: x - y)


def absdiff(a, b) -> FieldImage:
    return _binary_op(a, b, lambda x, y: np.abs(x - y))
