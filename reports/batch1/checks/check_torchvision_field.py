"""Stage 3 runnable checks — torchvision-field.

Runs the FIELD package only. Expected values are hand-computed from the
stock ops' documented math, independently of the ported code.
torch is not installed in this sandbox, so no check here touches the
pristine clone or stock torch — that boundary is recorded in the report.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "torchvision-field"))

import numpy as np

from torchvision_field import FieldTensor
from torchvision_field.ops import (
    batched_nms,
    box_area,
    box_convert,
    box_iou,
    clip_boxes_to_image,
    complete_box_iou,
    distance_box_iou,
    generalized_box_iou,
    generalized_box_iou_loss,
    masks_to_boxes,
    nms,
    remove_small_boxes,
    sigmoid_focal_loss,
)
from torchvision_field.transforms import functional as F

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b, tol=1e-9):
    return np.allclose(np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64), atol=tol)


# --- box_convert -------------------------------------------------------------
b = np.array([[0.0, 0.0, 10.0, 20.0]])
check("xyxy->cxcywh", close(box_convert(b, "xyxy", "cxcywh"), [[5, 10, 10, 20]]))
check("xyxy->xywh", close(box_convert(b, "xyxy", "xywh"), [[0, 0, 10, 20]]))
rt = box_convert(box_convert(b, "xyxy", "cxcywh"), "cxcywh", "xyxy")
check("convert round-trip", close(rt, b))
check("result is a FieldTensor with an address",
      isinstance(rt, FieldTensor) and len(rt.address) == 64, rt.address[:16] + "…")

# --- box_area / box_iou -------------------------------------------------------
check("box_area", close(box_area(b), [200.0]))
iou = box_iou(np.array([[0.0, 0.0, 10.0, 10.0]]), np.array([[5.0, 5.0, 15.0, 15.0]]))
check("box_iou overlap = 25/175", close(iou, [[25.0 / 175.0]]), str(np.asarray(iou)))
check("box_iou identical = 1", close(box_iou(b, b), [[1.0]]))

# --- GIoU / DIoU / CIoU --------------------------------------------------------
g = generalized_box_iou(np.array([[0.0, 0.0, 1.0, 1.0]]), np.array([[2.0, 2.0, 3.0, 3.0]]))
check("giou disjoint = -(9-2)/9", close(g, [[-7.0 / 9.0]]), str(np.asarray(g)))
check("giou identical = 1", close(generalized_box_iou(b, b), [[1.0]]))
check("diou identical = 1", close(distance_box_iou(b, b), [[1.0]]))
check("ciou identical = 1", close(complete_box_iou(b, b), [[1.0]]))
loss = generalized_box_iou_loss(b, b, reduction="mean")
check("giou loss identical boxes = 0", close(loss, 0.0), str(np.asarray(loss)))

# --- nms -----------------------------------------------------------------------
boxes = np.array([[0.0, 0.0, 10.0, 10.0],
                  [1.0, 1.0, 11.0, 11.0],
                  [20.0, 20.0, 30.0, 30.0]])
scores = np.array([0.9, 0.8, 0.7])
keep = np.asarray(nms(boxes, scores, 0.5))
check("nms keeps [0, 2]", list(keep) == [0, 2], str(keep))
keep_b = np.asarray(batched_nms(boxes, scores, np.array([0, 1, 0]), 0.5))
check("batched_nms: overlapping box of another class survives", list(keep_b) == [0, 1, 2], str(keep_b))
keep_b2 = np.asarray(batched_nms(boxes, scores, np.array([0, 0, 1]), 0.5))
check("batched_nms: same-class overlap still suppressed", list(keep_b2) == [0, 2], str(keep_b2))

# --- small utilities -------------------------------------------------------------
check("remove_small_boxes", list(np.asarray(remove_small_boxes(
    np.array([[0.0, 0.0, 5.0, 5.0], [0.0, 0.0, 50.0, 50.0]]), 10.0))) == [1])
clipped = clip_boxes_to_image(np.array([[-5.0, -5.0, 250.0, 90.0]]), (100, 200))
check("clip_boxes_to_image", close(clipped, [[0, 0, 200, 90]]))
mask = np.zeros((1, 6, 7), dtype=np.uint8)
mask[0, 2:5, 1:4] = 1
check("masks_to_boxes", close(masks_to_boxes(mask), [[1, 2, 3, 4]]))

# --- focal loss -------------------------------------------------------------------
fl = sigmoid_focal_loss(np.array([0.0]), np.array([1.0]), alpha=0.25, gamma=2.0)
expected = np.log(2) * 0.25 * 0.25  # ce=ln2, (1-p_t)^gamma=0.25, alpha_t=0.25
check("sigmoid_focal_loss value", close(fl, expected, tol=1e-12),
      f"{float(np.asarray(fl)):.6f} vs {expected:.6f}")
fl_sum = sigmoid_focal_loss(np.zeros(4), np.ones(4), reduction="sum")
check("focal loss sum reduction", close(fl_sum, 4 * expected, tol=1e-12))

# --- transforms ---------------------------------------------------------------------
img = np.array([[[1.0, 2.0], [3.0, 4.0]]])  # 1x2x2
check("horizontal_flip", close(F.horizontal_flip(img), [[[2, 1], [4, 3]]]))
check("vertical_flip", close(F.vertical_flip(img), [[[3, 4], [1, 2]]]))
up = F.resize(img, (4, 4), interpolation="nearest")
check("resize nearest 2x blocks",
      close(up, [[[1, 1, 2, 2], [1, 1, 2, 2], [3, 3, 4, 4], [3, 3, 4, 4]]]))
check("center_crop", close(F.center_crop(np.arange(16.0).reshape(1, 4, 4), (2, 2)),
                           [[[5, 6], [9, 10]]]))
padded = F.pad(img, 1, fill=0.0)
check("pad shape+corner", padded.shape == (1, 4, 4) and close(np.asarray(padded)[0, 1:3, 1:3], [[1, 2], [3, 4]]))

# --- field identity -------------------------------------------------------------------
t = FieldTensor.from_numpy(np.ones((2, 2), dtype=np.float32), name="probe")
d = t.dispatch()
check("dispatch across 356 field units", d["of_total"] == 356 and 0 <= d["unit"] < 356, str(d))

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
