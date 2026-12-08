"""Box ops, field-converted.

Behaviour follows the stock torchvision/ops/boxes.py (and
_box_convert.py) in the pristine clone. In stock, these Python functions
are thin shells: the real work dispatches through torch to compiled
silicon kernels — nms to torchvision/csrc/ops/{cpu,cuda,mps}/nms_kernel,
the rest to torch's device kernels. Here every op runs on FieldTensors:
payloads resolve from the holographic address space, results land back
in it with their own field addresses. No device argument exists.
"""

from __future__ import annotations

import numpy as np

from ..field_tensor import FieldTensor, land_result, to_array

# --------------------------------------------------------------------------
# format conversion (stock: ops/_box_convert.py + ops/boxes.py box_convert)
# --------------------------------------------------------------------------


def _box_cxcywh_to_xyxy(boxes: np.ndarray) -> np.ndarray:
    cx, cy, w, h = np.moveaxis(boxes, -1, 0)
    half_w, half_h = w / 2.0, h / 2.0
    return np.stack([cx - half_w, cy - half_h, cx + half_w, cy + half_h], axis=-1)


def _box_xyxy_to_cxcywh(boxes: np.ndarray) -> np.ndarray:
    x1, y1, x2, y2 = np.moveaxis(boxes, -1, 0)
    return np.stack([(x1 + x2) / 2.0, (y1 + y2) / 2.0, x2 - x1, y2 - y1], axis=-1)


def _box_xywh_to_xyxy(boxes: np.ndarray) -> np.ndarray:
    x, y, w, h = np.moveaxis(boxes, -1, 0)
    return np.stack([x, y, x + w, y + h], axis=-1)


def _box_xyxy_to_xywh(boxes: np.ndarray) -> np.ndarray:
    x1, y1, x2, y2 = np.moveaxis(boxes, -1, 0)
    return np.stack([x1, y1, x2 - x1, y2 - y1], axis=-1)


def box_convert(boxes, in_fmt: str, out_fmt: str) -> FieldTensor:
    """Convert boxes between "xyxy", "xywh" and "cxcywh" (stock formats)."""
    supported = ("xyxy", "xywh", "cxcywh")
    if in_fmt not in supported or out_fmt not in supported:
        raise ValueError(f"Unsupported box format: {in_fmt} -> {out_fmt}")
    arr = to_array(boxes).astype(np.float64, copy=False)
    if in_fmt == out_fmt:
        out = arr.copy()
    elif in_fmt == "xyxy" and out_fmt == "cxcywh":
        out = _box_xyxy_to_cxcywh(arr)
    elif in_fmt == "xyxy" and out_fmt == "xywh":
        out = _box_xyxy_to_xywh(arr)
    elif in_fmt == "xywh" and out_fmt == "xyxy":
        out = _box_xywh_to_xyxy(arr)
    elif in_fmt == "cxcywh" and out_fmt == "xyxy":
        out = _box_cxcywh_to_xyxy(arr)
    elif in_fmt == "xywh" and out_fmt == "cxcywh":
        out = _box_xyxy_to_cxcywh(_box_xywh_to_xyxy(arr))
    else:  # cxcywh -> xywh
        out = _box_xyxy_to_xywh(_box_cxcywh_to_xyxy(arr))
    return land_result(out, like=boxes if isinstance(boxes, FieldTensor) else None)


# --------------------------------------------------------------------------
# area / intersection / IoU family (stock: ops/boxes.py)
# --------------------------------------------------------------------------


def box_area(boxes, fmt: str = "xyxy") -> FieldTensor:
    arr = to_array(boxes)
    if fmt != "xyxy":
        arr = to_array(box_convert(boxes, fmt, "xyxy"))
    arr = arr.astype(np.float64, copy=False)
    area = (arr[:, 2] - arr[:, 0]) * (arr[:, 3] - arr[:, 1])
    return land_result(area, like=boxes if isinstance(boxes, FieldTensor) else None)


def _box_inter_union(boxes1: np.ndarray, boxes2: np.ndarray):
    area1 = (boxes1[:, 2] - boxes1[:, 0]) * (boxes1[:, 3] - boxes1[:, 1])
    area2 = (boxes2[:, 2] - boxes2[:, 0]) * (boxes2[:, 3] - boxes2[:, 1])
    lt = np.maximum(boxes1[:, None, :2], boxes2[:, :2])
    rb = np.minimum(boxes1[:, None, 2:], boxes2[:, 2:])
    wh = (rb - lt).clip(min=0)
    inter = wh[:, :, 0] * wh[:, :, 1]
    union = area1[:, None] + area2 - inter
    return inter, union


def box_iou(boxes1, boxes2, fmt: str = "xyxy") -> FieldTensor:
    a = to_array(boxes1)
    b = to_array(boxes2)
    if fmt != "xyxy":
        a = to_array(box_convert(boxes1, fmt, "xyxy"))
        b = to_array(box_convert(boxes2, fmt, "xyxy"))
    inter, union = _box_inter_union(a.astype(np.float64), b.astype(np.float64))
    iou = np.where(union > 0, inter / np.where(union > 0, union, 1.0), 0.0)
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return land_result(iou, like=like)


def _enclosing_box(boxes1: np.ndarray, boxes2: np.ndarray):
    lt = np.minimum(boxes1[:, None, :2], boxes2[:, :2])
    rb = np.maximum(boxes1[:, None, 2:], boxes2[:, 2:])
    wh = (rb - lt).clip(min=0)
    return wh[:, :, 0] * wh[:, :, 1], lt, rb


def generalized_box_iou(boxes1, boxes2) -> FieldTensor:
    """GIoU for xyxy boxes (stock: ops/boxes.py generalized_box_iou)."""
    a = to_array(boxes1).astype(np.float64)
    b = to_array(boxes2).astype(np.float64)
    inter, union = _box_inter_union(a, b)
    iou = np.where(union > 0, inter / np.where(union > 0, union, 1.0), 0.0)
    area_c, _, _ = _enclosing_box(a, b)
    giou = iou - (area_c - union) / np.where(area_c > 0, area_c, 1.0)
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return land_result(giou, like=like)


def _box_diou_iou(boxes1: np.ndarray, boxes2: np.ndarray, eps: float):
    inter, union = _box_inter_union(boxes1, boxes2)
    iou = inter / np.maximum(union, eps)
    _, lt, rb = _enclosing_box(boxes1, boxes2)
    diag = np.sum((rb - lt) ** 2, axis=-1)
    centers1 = (boxes1[:, :2] + boxes1[:, 2:]) / 2.0
    centers2 = (boxes2[:, :2] + boxes2[:, 2:]) / 2.0
    rho2 = np.sum((centers1[:, None, :] - centers2) ** 2, axis=-1)
    diou = iou - rho2 / np.maximum(diag, eps)
    return diou, iou


def distance_box_iou(boxes1, boxes2, eps: float = 1e-7) -> FieldTensor:
    a = to_array(boxes1).astype(np.float64)
    b = to_array(boxes2).astype(np.float64)
    diou, _ = _box_diou_iou(a, b, eps)
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return land_result(diou, like=like)


def complete_box_iou(boxes1, boxes2, eps: float = 1e-7) -> FieldTensor:
    a = to_array(boxes1).astype(np.float64)
    b = to_array(boxes2).astype(np.float64)
    diou, iou = _box_diou_iou(a, b, eps)
    w1 = a[:, 2] - a[:, 0]
    h1 = a[:, 3] - a[:, 1]
    w2 = b[:, 2] - b[:, 0]
    h2 = b[:, 3] - b[:, 1]
    v = (4.0 / (np.pi**2)) * (np.arctan(w2 / np.maximum(h2, eps))[None, :]
                               - np.arctan(w1 / np.maximum(h1, eps))[:, None]) ** 2
    with np.errstate(invalid="ignore", divide="ignore"):
        alpha = v / np.maximum(1.0 - iou + v, eps)
    alpha = np.where(v > 0, alpha, 0.0)
    ciou = diou - alpha * v
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return land_result(ciou, like=like)


# --------------------------------------------------------------------------
# nms (stock dispatches to csrc nms kernels; here the op behaviour is
# re-implemented over field tensors — the kernels themselves are omitted,
# see the package README's omitted list)
# --------------------------------------------------------------------------


def nms(boxes, scores, iou_threshold: float) -> FieldTensor:
    """Greedy non-maximum suppression; returns kept indices, score order."""
    b = to_array(boxes).astype(np.float64)
    s = to_array(scores).astype(np.float64).reshape(-1)
    if b.shape[0] == 0:
        return land_result(np.empty((0,), dtype=np.int64),
                           like=boxes if isinstance(boxes, FieldTensor) else None)
    order = np.argsort(-s, kind="stable")
    areas = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    keep: list[int] = []
    suppressed = np.zeros(b.shape[0], dtype=bool)
    for idx in order:
        if suppressed[idx]:
            continue
        keep.append(int(idx))
        xx1 = np.maximum(b[idx, 0], b[:, 0])
        yy1 = np.maximum(b[idx, 1], b[:, 1])
        xx2 = np.minimum(b[idx, 2], b[:, 2])
        yy2 = np.minimum(b[idx, 3], b[:, 3])
        inter = (xx2 - xx1).clip(min=0) * (yy2 - yy1).clip(min=0)
        union = areas[idx] + areas - inter
        iou = np.where(union > 0, inter / np.where(union > 0, union, 1.0), 0.0)
        suppressed |= iou > iou_threshold
        suppressed[idx] = False
    out = np.array(sorted(keep, key=lambda i: -s[i]), dtype=np.int64)
    return land_result(out, like=boxes if isinstance(boxes, FieldTensor) else None)


def batched_nms(boxes, scores, idxs, iou_threshold: float) -> FieldTensor:
    """Stock coordinate-trick batched NMS (ops/boxes.py)."""
    b = to_array(boxes).astype(np.float64)
    s = to_array(scores).astype(np.float64).reshape(-1)
    classes = to_array(idxs).astype(np.float64).reshape(-1)
    if b.shape[0] == 0:
        return land_result(np.empty((0,), dtype=np.int64),
                           like=boxes if isinstance(boxes, FieldTensor) else None)
    max_coordinate = float(b.max()) if b.size else 0.0
    offsets = classes * (max_coordinate + 1.0)
    shifted = b + offsets[:, None]
    return nms(shifted, s, iou_threshold)


# --------------------------------------------------------------------------
# small box utilities (stock: ops/boxes.py)
# --------------------------------------------------------------------------


def remove_small_boxes(boxes, min_size: float) -> FieldTensor:
    arr = to_array(boxes).astype(np.float64, copy=False)
    ws = arr[:, 2] - arr[:, 0]
    hs = arr[:, 3] - arr[:, 1]
    keep = (ws >= min_size) & (hs >= min_size)
    out = np.nonzero(keep)[0].astype(np.int64)
    return land_result(out, like=boxes if isinstance(boxes, FieldTensor) else None)


def clip_boxes_to_image(boxes, size) -> FieldTensor:
    """size is (height, width), as in stock."""
    arr = to_array(boxes).astype(np.float64).copy()
    height, width = size
    arr[:, 0] = arr[:, 0].clip(0, width)
    arr[:, 1] = arr[:, 1].clip(0, height)
    arr[:, 2] = arr[:, 2].clip(0, width)
    arr[:, 3] = arr[:, 3].clip(0, height)
    return land_result(arr, like=boxes if isinstance(boxes, FieldTensor) else None)


def masks_to_boxes(masks) -> FieldTensor:
    """Bounding boxes of binary masks (stock: ops/boxes.py masks_to_boxes)."""
    m = to_array(masks)
    if m.ndim != 3:
        raise ValueError("masks must have shape (N, H, W)")
    out = np.zeros((m.shape[0], 4), dtype=np.float64)
    for i, mask in enumerate(m):
        ys, xs = np.nonzero(mask)
        if xs.size == 0:
            continue
        out[i] = [xs.min(), ys.min(), xs.max(), ys.max()]
    return land_result(out, like=masks if isinstance(masks, FieldTensor) else None)
