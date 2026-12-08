"""Transform functionals, field-converted (tensor path subset).

Behaviour follows the stock torchvision/transforms/functional.py tensor
path in the pristine clone for the ops ported here. Stock tensors ride
torch's device dispatch (and PIL for the PIL path); here the ops run on
FieldTensors in CHW layout and land their results in the field address
space. The PIL path and the antialias machinery of the compiled resize
are omitted by name in the package README.
"""

from __future__ import annotations

import numpy as np

from ..field_tensor import FieldTensor, land_result, to_array


def _as_chw(x) -> np.ndarray:
    arr = to_array(x).astype(np.float64)
    if arr.ndim == 2:
        arr = arr[None, :, :]
    if arr.ndim != 3:
        raise ValueError("expected a CHW (or HW) image tensor")
    return arr


def horizontal_flip(img) -> FieldTensor:
    arr = _as_chw(img)
    out = np.ascontiguousarray(arr[:, :, ::-1])
    return land_result(out, like=img if isinstance(img, FieldTensor) else None)


def vertical_flip(img) -> FieldTensor:
    arr = _as_chw(img)
    out = np.ascontiguousarray(arr[:, ::-1, :])
    return land_result(out, like=img if isinstance(img, FieldTensor) else None)


def center_crop(img, output_size) -> FieldTensor:
    arr = _as_chw(img)
    if isinstance(output_size, int):
        output_size = (output_size, output_size)
    out_h, out_w = output_size
    _, h, w = arr.shape
    top = int(round((h - out_h) / 2.0))
    left = int(round((w - out_w) / 2.0))
    out = arr[:, top : top + out_h, left : left + out_w]
    return land_result(np.ascontiguousarray(out),
                       like=img if isinstance(img, FieldTensor) else None)


def pad(img, padding, fill: float = 0.0) -> FieldTensor:
    """padding: int or (left, top, right, bottom), stock ordering."""
    arr = _as_chw(img)
    if isinstance(padding, int):
        left = top = right = bottom = padding
    else:
        left, top, right, bottom = padding
    out = np.pad(arr, ((0, 0), (top, bottom), (left, right)),
                 mode="constant", constant_values=fill)
    return land_result(out, like=img if isinstance(img, FieldTensor) else None)


def crop(img, top: int, left: int, height: int, width: int) -> FieldTensor:
    arr = _as_chw(img)
    out = arr[:, top : top + height, left : left + width]
    return land_result(np.ascontiguousarray(out),
                       like=img if isinstance(img, FieldTensor) else None)


def resize(img, size, interpolation: str = "nearest") -> FieldTensor:
    """size is (height, width). Nearest and bilinear, CHW layout."""
    arr = _as_chw(img)
    out_h, out_w = size
    _, h, w = arr.shape
    if interpolation == "nearest":
        ys = np.minimum((np.arange(out_h) * h / out_h).astype(int), h - 1)
        xs = np.minimum((np.arange(out_w) * w / out_w).astype(int), w - 1)
        out = arr[:, ys][:, :, xs]
    elif interpolation == "bilinear":
        ys = (np.arange(out_h) + 0.5) * h / out_h - 0.5
        xs = (np.arange(out_w) + 0.5) * w / out_w - 0.5
        y0 = np.floor(ys).astype(int)
        x0 = np.floor(xs).astype(int)
        wy = (ys - y0)[:, None]
        wx = (xs - x0)[None, :]
        y0c = np.clip(y0, 0, h - 1)
        y1c = np.clip(y0 + 1, 0, h - 1)
        x0c = np.clip(x0, 0, w - 1)
        x1c = np.clip(x0 + 1, 0, w - 1)
        top = arr[:, y0c][:, :, x0c] * (1 - wy) * (1 - wx) \
            + arr[:, y0c][:, :, x1c] * (1 - wy) * wx
        bot = arr[:, y1c][:, :, x0c] * wy * (1 - wx) \
            + arr[:, y1c][:, :, x1c] * wy * wx
        out = top + bot
    else:
        raise ValueError(f"unsupported interpolation {interpolation!r}")
    return land_result(np.ascontiguousarray(out),
                       like=img if isinstance(img, FieldTensor) else None)
