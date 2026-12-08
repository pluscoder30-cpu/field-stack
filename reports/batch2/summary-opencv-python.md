# Summary — opencv-python field teardown (batch 2)

## Sources

- Packaging repo: `https://github.com/opencv/opencv-python` →
  `opencv-python/` (shallow clone, pristine, read-only).
- Core source (the packaging repo's `opencv` submodule source, per its
  `.gitmodules`): `https://github.com/opencv/opencv` →
  `opencv-python-core/` (shallow clone, pristine, read-only).
  Both clones succeeded; the core clone was not too large/slow to use.

## Sizes (working tree excl. `.git`, batch-1 `find` method)

| Tree | Before | After |
|---|---|---|
| `opencv-python/` (packaging) | 1,390,321 B / 43 files | — |
| `opencv-python-core/` (core) | 161,638,381 B / 7,480 files | — |
| **Combined before** | **163,028,702 B / 7,523 files** | — |
| `opencv-field/` | — | **29,106 B / 5 files** |

**Shrink factor: 5,601.2× smaller (−99.98%) against the combined
before**, stated as such. Composition of the shrink, plainly: the
ported surface is a core subset; the C++ core, its per-target compiled
paths, codecs, module tree, docs/samples, and the wheel build
machinery are not carried — everything not carried is listed by name
in the field README. (Runtime artifacts from the check run —
`__pycache__`, `.field_store` — were removed before counting, matching
batch 1's source-tree accounting.)

## Replaced

`cv::Mat` storage + core dispatch (SIMD-dispatched CPU paths, HAL/IPP
swaps, parallel backends) → `FieldImage`/`FieldTensor` over the shared
field layer (`field_layer.py` copied **verbatim** from batch 1's
safetensors-field — md5 `af47ed2880e183568b3e55eee7ac6323`, identical):
payloads land in the one holographic address space, carried by
256-bit addresses, dispatch across the 356 field units. Ported ops,
stock behaviour preserved: cvtColor BGR->grayscale (stock fixed-point
coefficients), resize (nearest + bilinear), GaussianBlur (fixed
binomial kernel 3x3/5x5, stated in the README), threshold (binary,
strictly-greater), Sobel 3x3 (uint8 -> int16), add/subtract/absdiff
with uint8 saturation. The wheel build machinery is replaced by its
absence — no compiled binary exists to build per architecture.

## Omitted by name

The accelerator module family (cudaarithm, cudafilters, cudaimgproc,
cudawarping, cudafeatures2d, cudaoptflow, cudastereo, cudev, …) and
the core's own device paths (GpuMat, `modules/core` cuda/hip paths);
the OpenCL/UMat paths; `modules/dnn/` entire; `modules/videoio/` +
`modules/video/` and every capture/codec backend; the rest of the
module tree (calib, features, flann, geometry, highgui, imgcodecs,
objdetect, photo, ptcloud, stereo, stitching, ts, world, language
bindings); the rest of imgproc/core beyond the ported subset; the C++
core as an implementation; HAL + IPP-ICV; SIMD runtime dispatch;
TBB/OpenMP parallel backends; the packaging repo's build/test/sample
trees. Full list in `opencv-field/README.md`.

**Inventory correction recorded in the teardown map:** the cloned core
tree contains **no standalone `modules/cuda*` directories** — in this
tree accelerator support lives inside `modules/core`. The map records
where the silicon actually sits in the cloned tree.

## Checks — 22/22 PASS, no corrections

`reports/batch2/checks/check_opencv_field.py` (imports only
`opencv_field` + numpy stand-in); full output in
`check_opencv_field.output.txt`. Hand-computed expectations: grayscale
blue/green/red (BGR) = 29/150/76 per the stated fixed-point formula,
white/black = 255/0; nearest 2x block structure; bilinear midpoint
138.75 -> 139; threshold boundary (== thresh -> 0, thresh+1 -> 255);
Sobel Gx on a 0->255 step = [0, 1020, 1020, 0] per row, Gy = 0; add
saturation at 255, subtract at 0, absdiff; blur of a constant image
returns the constant (3x3 and 5x5); blur impulse block
[[1,2,1],[2,4,2],[1,2,1]]; payload round-trip by address; addresses
64-hex; dispatch within 356; persistence gate via subprocess. No
expectation failed, so no correction was needed — recorded in the
output header.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch|opencl'`
over `opencv-field/opencv_field/`: **1 hit** —
`field_layer.py:143`, a doc line in the verbatim batch-1 field layer
describing the stock dispatch it replaces ("Stock dispatch picks a
silicon device (cuda:0, mps, cpu)"). Allowed class only: a doc line
describing removal. No device argument, device string in code, or
torch import exists in the package.

## Pristine verification

`find` over both `opencv-python/` and `opencv-python-core/` for files
newer than `reports/batch2/.clone-marker-opencv-python` (excluding
`.git`): **0 files in both trees**. The clones were inventoried
read-only and never modified, executed, or imported.

## Not claimed

No run on Chris's field computer/Field OS; numpy is the named
arithmetic stand-in in this sandbox; stock cv2 was not executed for
comparison — fidelity rests on the documented stock formulas stated
in the README and `image_ops.py`.
