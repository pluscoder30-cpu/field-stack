# Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox, outputs recorded).

## Trees are complete and coherent

- `safetensors-field/` — 5 files, 22,547 bytes: `README.md` +
  `safetensors_field/{__init__, field_layer, core, numpy_api}.py`.
  `__init__` exports resolve; every module imports (Stage 3 ran them).
- `torchvision-field/` — 9 files, 33,618 bytes: `README.md` +
  `torchvision_field/{__init__, field_layer, field_tensor}.py`,
  `ops/{__init__, boxes, losses}.py`,
  `transforms/{__init__, functional}.py`. All imported and exercised in
  Stage 3.
- Pristine clones untouched: `find` for files modified after placement
  returns **0** in both clones. All work is in the sibling trees.

## Every removed silicon part is accounted for

- safetensors: teardown map lists 7 silicon-bound part groups; the
  field README's tables disposition all 7 — 5 replaced, DLPack +
  4 framework device modules omitted by name with reasons.
- torchvision: teardown map lists the csrc backend trees (cuda / mps /
  cpu / quantized / io), the extension loader, the dispatcher
  registrations, and the torch-substrate Python package. The field
  README dispositions each: ops ported, NMS behaviour ported, extension
  loader replaced by its absence, and the omitted list names the
  compiled-op family (roi_align, roi_pool, ps_roi_align, ps_roi_pool,
  deform_conv2d, box_iou_rotated, quantized kernels, poolers/FPN/
  drop_block/stochastic_depth/ONNX shells), models/**, io/**,
  datasets/**, tv_tensors/**, and the unported transforms remainder —
  by name, no silent skips.

## No silicon layer remains in the field trees

Token scan over both field packages for `cuda|rocm|hip|mps|metal|
torch.device|.to(|dlpack|libcuda|objc` and for `import torch`: the only
hits are doc lines *describing what was removed*. No device argument,
no device string, no torch import exists in either field package.

## Size accounting (his stated aim: shrink the file)

| Library | Before (working tree, excl. `.git`) | After (field version) | Change |
|---|---|---|---|
| safetensors | 1,692,655 B / 125 files | 22,547 B / 5 files | 75.1× smaller (−98.67%) |
| torchvision | 19,603,276 B / 708 files | 33,618 B / 9 files | 583.1× smaller (−99.83%) |

Stated plainly, so the numbers are not dressed up: the shrink comes from
(a) not carrying the compiled stacks, codecs, model zoo, tests and docs;
(b) torchvision's per-device kernel triplets (CPU+CUDA+MPS for the same
ops) collapsing into one implementation over one address space; and
(c) the ported surface being a subset — everything not carried is listed
by name in the field READMEs. It is a real shrink of what was built
here, not a claim that the full stock feature set now fits in 33 KB.
