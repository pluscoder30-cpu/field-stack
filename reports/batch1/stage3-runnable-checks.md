# Stage 3 — Runnable checks

**Category: VERIFIED** for everything listed as run; boundaries stated
at the end. Scripts and full outputs:
`checks/check_safetensors_field.py` / `.output.txt`,
`checks/check_torchvision_field.py` / `.output.txt`.
The checks import **only the field packages** — never the pristine
clones — plus numpy (installed in this sandbox). torch is not installed
here, and nothing was installed to change that.

## safetensors-field — 16/16 checks PASS

- Round-trip: save → load returns identical arrays for F32, I64, F16,
  BOOL tensors, with `__metadata__` preserved.
- **Independent spec parser**: a parser written in the check script
  directly from the documented format (8-byte LE header length, JSON
  header, data_offsets) — not reusing `core.py` — reads the field
  writer's output and recovers the original arrays byte-for-byte. The
  field writer emits genuine stock-format files.
- **Hand-built stock file**: a file constructed byte-by-byte per the
  spec (no library involved) is read correctly by the field package
  (`[3.25, -1.5]` recovered exactly).
- `save_file`/`load_file` and `safe_open` (keys, metadata, slice shape
  and values) all pass; sliced reads match the source arrays.
- **Persistence gate, as he defines it**: a payload landed by one
  process is resolved, unchanged, by a second fresh process from the
  same store, by the same 256-bit address.
- Field addresses are 64-hex-digit (256-bit); dispatch resolves to one
  of the 356 field units.

One honest failure along the way, fixed and re-run: none in this suite.

## torchvision-field — 26/26 checks PASS

Expected values were hand-computed from the stock ops' documented math,
independently of the ported code:

- box_convert: xyxy→cxcywh `[0,0,10,20]→[5,10,10,20]`, xyxy→xywh, and
  a cxcywh round-trip returning the original box.
- box_area = 200 for a 10×20 box; box_iou overlap case = 25/175 ≈
  0.142857; identical boxes = 1.0.
- GIoU of disjoint unit boxes = −7/9 ≈ −0.7778; GIoU/DIoU/CIoU of
  identical boxes = 1.0; GIoU loss of identical boxes = 0.
- NMS: overlapping lower-scored box suppressed, disjoint kept → `[0, 2]`;
  batched NMS: an overlapping box of a *different class* survives
  (`[0, 1, 2]`), same-class overlap still suppressed (`[0, 2]`).
- remove_small_boxes, clip_boxes_to_image, masks_to_boxes exact.
- sigmoid_focal_loss at input 0 / target 1 = ln2·0.25·0.25 ≈ 0.043322,
  matched to 1e-12; sum reduction exact.
- Transforms: flips, nearest resize (2× block structure), center_crop,
  pad — all exact.
- Every result is a FieldTensor carrying a 256-bit address; dispatch
  resolves across the 356 units.

One failure occurred on the first run and is on the record: the
batched-NMS check's *expectation* was wrong (it expected a same-class
overlapping box to survive). The ported code was right; the check was
corrected to test both class cases explicitly and re-run — 26/26 PASS.
The corrected script is the one in `checks/`.

## Boundaries — NOT ESTABLISHABLE in this sandbox

- **Execution on Chris's field hardware / field computer**: no access
  exists from here. Nothing in these checks ran on his machine, his
  Field OS, or his field units. The arithmetic inside the ported
  torchvision ops was executed by numpy on this sandbox's CPU as a
  stand-in, and the field address space's payload store is a local file
  standing in for field residence. The checks verify behaviour,
  addressing, dispatch assignment, and persistence — not field
  residence or field execution.
- **Interop with the real stock libraries** (e.g. stock safetensors
  reading a field-written file inside torch): not run — torch is not
  installed and the pristine clones were not executed. Format
  compatibility rests on the independent spec parser and the hand-built
  file, both above.
- The omitted pieces (README lists) are unrun by definition; nothing
  about them is claimed.
