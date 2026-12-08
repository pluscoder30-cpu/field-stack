# Batch 2 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox, outputs recorded;
coordinator re-verified sizes, pristine state, and layer identity on
disk at rollup).

## Scope, as finally directed

Batch 2 as executed covers **five libraries: accelerate, numpy,
bitsandbytes, diffusers, opencv-python**. The original fourteen-library
list was cut twice on Chris's direction (2026-12-07): transformers was
removed first, then peft, trl, datasets, torchtune, flash-attn,
tokenizers, Pillow, and matplotlib. **No clone of any cut library was
ever started** — both cuts arrived before fan-out, and a disk check at
rollup confirms no directory for any of the nine exists in the
workspace. There was nothing to remove and no partial field work on a
cut library to stop. Torch itself was never in the batch — it is
Chris's own teardown on his machine.

## Trees are complete and coherent

- `accelerate-field/` — 6 files, 28,721 bytes
- `numpy-field/` — 4 files, 29,067 bytes
- `bitsandbytes-field/` — 4 files, 29,653 bytes
- `diffusers-field/` — 6 files, 33,977 bytes
- `opencv-field/` — 5 files, 29,106 bytes

Every module imports and was exercised in Stage 3. Pristine clones
untouched: `find` for files modified after each clone marker returns
**0** for all six pristine trees (opencv counts its packaging repo and
its core tree), re-verified by the coordinator at rollup.

## One shared field layer, not five forks

The `field_layer.py` in all five batch-2 builds is byte-identical to
batch 1's (md5 `af47ed2880e183568b3e55eee7ac6323` across all seven
field packages, batch 1 and batch 2). Extensions live in separate
modules per library (placement, field_tensor, schedulers, quantization,
image ops); the shared layer was never edited.

## Every removed silicon part is accounted for

Each teardown map (`teardown-map-*.md`) inventories the silicon-bound
parts and each field README dispositions them — replaced or omitted by
name. Omissions include, per library: accelerate's DeepSpeed/FSDP/
Megatron integrations, launchers/CLIs, and hardware probing;
numpy's BLAS/LAPACK linkage, FFT, random, f2py, and SIMD dispatch
itself; bitsandbytes' entire `csrc/` kernel tree, compiled binaries,
LLM.int8() decomposition, and 8-bit optimizer CUDA execution;
diffusers' `models/**`, pipeline classes, loaders, and
attention-processor kernel integrations; opencv's cuda device paths,
OpenCL/UMat, `modules/dnn/`, `modules/videoio/`, HAL/IPP, and SIMD
dispatch. Full lists are in the five field READMEs — by name, no
silent skips.

Two inventory corrections surfaced and are recorded in the maps:
bitsandbytes' version-probing machinery lives in `cextension.py` +
`cuda_specs.py` (the `__main__/cuda_setup` path in the tasking no
longer exists in this restructured version), and the opencv core tree
contains no standalone `modules/cuda*` directories — its accelerator
code lives inside `modules/core`.

## No silicon layer remains in the field trees

Token scans over all five field packages: the only hits are doc lines
in the verbatim shared layer describing the stock dispatch it replaces
(`field_layer.py:143`) and substring false positives (`mps` inside
`json.dumps` in accelerate-field and numpy-field — one rewritten away
during the accelerate build, both recorded). `import numpy` has ZERO
hits in numpy-field, code and docs. No device argument, device string,
or torch import exists in any batch-2 field package.

## Size accounting (his stated aim: shrink the file)

| Library | Before (working tree, excl. `.git`) | After (field version) | Change |
|---|---|---|---|
| accelerate | 4,159,831 B / 361 files | 28,721 B / 6 files | 144.8× smaller (−99.31%) |
| numpy | 39,536,340 B / 2,328 files | 29,067 B / 4 files | 1,360.2× smaller (−99.93%) |
| bitsandbytes | 1,814,411 B / 188 files | 29,653 B / 4 files | 61.2× smaller (−98.37%) |
| diffusers | 55,320,869 B / 3,079 files | 33,977 B / 6 files | 1,628.2× smaller (−99.94%) |
| opencv-python (+ core) | 163,028,702 B / 7,523 files | 29,106 B / 5 files | 5,601.2× smaller (−99.98%) |
| **Batch total** | **263,860,153 B / 13,479 files** | **150,524 B / 25 files** | **≈1,753× smaller** |

Stated plainly, so the numbers are not dressed up: the shrink comes
from (a) not carrying the compiled stacks, kernel trees, binaries,
model zoos, codecs, tests and docs; (b) per-device/per-architecture
kernel families (numpy's SIMD variants, bitsandbytes' per-arch GEMM
kernels, opencv's dispatched paths) collapsing into one implementation
over one address space; and (c) the ported surface being a subset —
everything not carried is listed by name in the field READMEs. It is a
real shrink of what was built here, not a claim that the full stock
feature sets now fit in ~150 KB.
