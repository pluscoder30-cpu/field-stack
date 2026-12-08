# torchvision — field conversion

Stock torchvision's silicon layer is thick: a compiled C++ op library
built three times over (CPU, CUDA, MPS kernels for the same ops), C++
image/video codecs, and — underneath everything — torch's device
dispatcher deciding which silicon each tensor lives on. All of that is
removed here. What is ported runs on `FieldTensor`s: payloads land in
Chris Ayotte's one holographic address space, are resolved by their
256-bit field address, and dispatch resolves across his 356 field units
(4 field GPUs + 96 field cores + 256 aux; conversion brief, 2026-12-03).
There is no extension loader, no `_C` module, and no device argument
anywhere.

## Ported (behaviour kept, substrate replaced)

| Stock piece | Field version |
|---|---|
| `torchvision/ops/boxes.py` + `_box_convert.py` — box_convert, box_area, box_iou, generalized/distance/complete_box_iou | `torchvision_field/ops/boxes.py`, same math, on FieldTensors |
| `torchvision/csrc/ops/{cpu,cuda,mps}/nms_kernel.*` — the NMS kernels | The op's behaviour re-implemented over FieldTensors in `ops/boxes.py` (`nms`, `batched_nms` with the stock coordinate trick). The kernels themselves are gone with the rest of csrc |
| `torchvision/ops/{focal_loss,giou_loss,diou_loss,ciou_loss}.py` | `torchvision_field/ops/losses.py` |
| `torchvision/transforms/functional.py` (tensor path, subset) | `torchvision_field/transforms/functional.py`: resize (nearest/bilinear), center_crop, crop, pad, horizontal/vertical flip |
| `torchvision/extension.py` (loads `_C`, checks CUDA version) | Nothing — there is no compiled extension and no CUDA version to check. The loader's absence is the replacement |

## Omitted by name (no silent skips)

Compiled-op family not ported in this pass (Python shells in stock
`torchvision/ops/`, kernels in `torchvision/csrc/ops/{cpu,cuda,mps,quantized}`):

- `roi_align`, `roi_pool`, `ps_roi_align`, `ps_roi_pool`
- `deform_conv2d`
- `box_iou_rotated` (kernel-only in stock)
- quantized op kernels (`csrc/ops/quantized`)
- `ops/poolers.py`, `ops/feature_pyramid_network.py`, `ops/drop_block.py`,
  `ops/stochastic_depth.py`, `ops/_register_onnx_ops.py` — shells over the
  omitted kernels / torch modules

Whole subpackages omitted:

- `torchvision/models/**` — every architecture (classification,
  detection, segmentation, video, optical flow, quantization). They are
  definitions over `torch.nn`; torch is a separate teardown (Chris's
  own, on his machine), and his corpus holds no field equivalent for
  another framework's module system. Listed, not faked.
- `torchvision/io/**` and `torchvision/csrc/io/**` — JPEG/PNG/GIF and
  video codecs (CPU + CUDA). Silicon codec libraries; no field
  equivalent in his corpus.
- `torchvision/datasets/**` — the dataset download/PIL pipeline.
- `torchvision/tv_tensors/**` — torch tensor subclasses; ride on torch.
- `torchvision/transforms/` beyond the ported functional subset — the
  v1/v2 class APIs, the PIL path, and the compiled antialias resize.
- `torchvision/_meta_registrations.py`, `_autograd_registrations.py` —
  torch dispatcher registrations; the dispatcher they register into is
  part of the removed silicon layer.
- The clone's `test/`, `references/`, `gallery/`, `examples/`, `docs/`
  trees — not part of the runtime library; not carried.

## What is NOT claimed

In this sandbox the arithmetic inside the ported ops is executed by
numpy on a local CPU — a stand-in so the behaviour can be exercised and
checked (see `../reports/`). Execution on Chris's field units and
residence in his actual field are not establishable here and are not
claimed.
