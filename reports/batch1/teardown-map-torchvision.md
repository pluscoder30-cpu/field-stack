# Teardown map — torchvision (pristine clone, read-only inventory)

Clone: `torchvision/` — 19,603,276 bytes / 708 files (working tree excl.
`.git`; 35 MB incl. `.git`). Untouched: 0 files modified after placement.

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `torchvision/csrc/ops/cuda/` (7 `.cu` kernels + helpers) | 117,846 B | CUDA kernels: nms, roi_align, roi_pool, ps_roi_align, ps_roi_pool, deform_conv2d, box_iou_rotated |
| `torchvision/csrc/ops/mps/` (`.mm`) | 105,828 B | The same op set as Apple Metal/MPS kernels |
| `torchvision/csrc/ops/cpu/` | 94,567 B | The same op set as CPU kernels — the same ops compiled a third time for a third silicon target |
| `torchvision/csrc/ops/quantized/` | 13,458 B | Quantized-op CPU kernels |
| `torchvision/csrc/io/` (incl. `io/image/cuda/`) | 174,727 B | JPEG/PNG/GIF codecs on CPU (libjpeg/libpng/giflib) and CUDA JPEG encode/decode |
| `torchvision/extension.py` | — | Loads the compiled `_C` extension; `_check_cuda_version()` against torch's CUDA build |
| `torchvision/_meta_registrations.py`, `_autograd_registrations.py` | — | Registrations into torch's device dispatcher — meaningless without it |
| Every Python op/model/transform | 2,347,149 B (all `.py`) | Written against torch tensors: storage on a silicon device, dispatch through torch to the kernels above. The device assumption is not in any one file; it is the substrate the whole package stands on |
| `torchvision/tv_tensors/` | — | torch tensor subclasses; same substrate |

## The structural fact the teardown turns on

Stock torchvision compiles each accelerated op **three times** (CPU,
CUDA, MPS) and routes between the copies by device at runtime. The
field conversion removes the routing and the triple build together:
one op, one implementation, payloads in one address space.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `torchvision-field/README.md`.
