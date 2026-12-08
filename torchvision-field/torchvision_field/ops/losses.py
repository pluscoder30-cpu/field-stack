"""Loss ops, field-converted.

Behaviour follows the stock torchvision/ops/focal_loss.py,
giou_loss.py, diou_loss.py and ciou_loss.py in the pristine clone —
pure-Python shells over torch ops in stock; over FieldTensors here.
Reductions are "none" / "mean" / "sum", as in stock.
"""

from __future__ import annotations

import numpy as np

from ..field_tensor import FieldTensor, land_result, to_array
from .boxes import complete_box_iou, distance_box_iou, generalized_box_iou


def _reduce(loss: np.ndarray, reduction: str):
    if reduction == "none":
        return loss
    if reduction == "mean":
        return loss.mean()
    if reduction == "sum":
        return loss.sum()
    raise ValueError(f"unknown reduction {reduction!r}")


def sigmoid_focal_loss(inputs, targets, alpha: float = 0.25, gamma: float = 2.0,
                       reduction: str = "none") -> FieldTensor:
    """Stock: ops/focal_loss.py sigmoid_focal_loss."""
    x = to_array(inputs).astype(np.float64)
    t = to_array(targets).astype(np.float64)
    p = 1.0 / (1.0 + np.exp(-x))
    # binary cross entropy with logits, in stable form
    ce = np.maximum(x, 0) - x * t + np.log1p(np.exp(-np.abs(x)))
    p_t = p * t + (1.0 - p) * (1.0 - t)
    loss = ce * (1.0 - p_t) ** gamma
    if alpha >= 0:
        alpha_t = alpha * t + (1.0 - alpha) * (1.0 - t)
        loss = alpha_t * loss
    out = _reduce(loss, reduction)
    like = inputs if isinstance(inputs, FieldTensor) else None
    return land_result(np.asarray(out), like=like)


def _iou_loss(iou_tensor, reduction: str, like) -> FieldTensor:
    iou = to_array(iou_tensor).astype(np.float64)
    # stock losses pair boxes element-wise: diagonal of the pairwise matrix
    paired = np.diag(iou) if iou.ndim == 2 else iou
    out = _reduce(1.0 - paired, reduction)
    return land_result(np.asarray(out), like=like)


def generalized_box_iou_loss(boxes1, boxes2, reduction: str = "none") -> FieldTensor:
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return _iou_loss(generalized_box_iou(boxes1, boxes2), reduction, like)


def distance_box_iou_loss(boxes1, boxes2, reduction: str = "none") -> FieldTensor:
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return _iou_loss(distance_box_iou(boxes1, boxes2), reduction, like)


def complete_box_iou_loss(boxes1, boxes2, reduction: str = "none") -> FieldTensor:
    like = boxes1 if isinstance(boxes1, FieldTensor) else None
    return _iou_loss(complete_box_iou(boxes1, boxes2), reduction, like)
