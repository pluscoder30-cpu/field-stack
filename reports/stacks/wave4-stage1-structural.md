# Wave 4 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox by the coordinator at
rollup; sizes re-measured on disk, layer identity re-hashed, pristine
state taken from each child's end-of-run verification).

## Scope, as locked in the approved plan

Wave 4 covers **five stacks: CUDA (closed — surface rebuild), TensorRT
(closed core — surface from the public components repo), Intel NEO +
Level Zero, VA-API (libva + Intel media driver), HSA/ROCR**. The two
closed stacks' "before" numbers carry their labels everywhere: CUDA's
is the public documentation surface inventoried (`cuda-docs/`, 9
fetched NVIDIA doc pages — no CUDA source tree exists to measure);
TensorRT's is the public open-source components repo (the libnvinfer
core is closed, was never in the repo, and was never seen).

## Trees are complete and coherent

| Field build | Bytes | Files |
|---|---:|---:|
| `cuda-field/` | 39,761 | 5 |
| `tensorrt-field/` | 86,508 | 9 |
| `intel-neo-field/` | 33,054 | 4 |
| `vaapi-field/` | 23,546 | 5 |
| `hsa-field/` | 28,180 | 4 |

Coordinator re-measurement matches every child's numbers exactly:
cuda-docs 4,313,667/9; tensorrt 270,318,591/1,919; level-zero
25,301,681/303 + intel-neo 80,541,429/7,654 (combined 105,843,110/
7,957); libva 1,589,830/127 + intel-media-driver 246,609,227/8,019
(combined 248,199,057/8,146); rocr-runtime 13,491,010/664 — all
working tree excl. `.git`.

Pristine trees untouched: verified per child by clone marker or
`git status` (Intel NEO by a filesystem check — 0 clone files newer
than the field build's first files — because a security notice
barred git commands inside that clone; the substitution is stated
in its summary). No pristine tree was executed, imported, or built.
No proprietary CUDA or TensorRT material was sought or obtained;
the CUDA inventory is NVIDIA's public documentation plus wave 1's
HIP mapping table.

## One shared field layer, still not forked

`field_layer.py` is byte-identical (md5
`af47ed2880e183568b3e55eee7ac6323`) in all **twenty-six** field
packages now on disk.

## The cross-wave structure the plan promised

CUDA rides HIP exactly as planned: `cuda_field` re-exports the wave-1
HIP dispositions under CUDA names and the cuBLAS domain rides
`openblas_field` — the HIP map's 25-row mapping table is the skeleton
of the CUDA map. HSA converts the layer HIP's map had named and
omitted (ROCr beneath HIP), closing that pair. TensorRT stands alone
(its matmul is local to the package, stated in its report).

## Every removed silicon part is accounted for

Headline omissions: CUDA's cuDNN and NCCL domains entire (NCCL's
reason named in the field's terms — its collectives presuppose
multiple devices), the nvcc/NVRTC/fatbin toolchain and per-SM code
objects; TensorRT's tactic selection entire and its closed core;
NEO's implementation entire incl. per-generation trees and the
SPIR-V path; the Intel media driver entire as an implementation
(246.6 MB of the VA-API "before"); HSA's KFD thunk, per-arch code
objects, and doorbell mechanics.
