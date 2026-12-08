# Wave 1 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox by the coordinator at
rollup; sizes re-measured on disk, layer identity re-hashed, pristine
state taken from each child's end-of-run verification).

## Scope, as locked in the approved plan

Wave 1 covers **six stacks: OpenBLAS, POCL/OpenCL, HIP, Triton,
Vulkan-Loader, libdrm** — the open, pullable set on the
terminal-on-Linux path. No additions, no cuts, no mid-flight changes.

## Trees are complete and coherent

| Field build | Bytes | Files |
|---|---:|---:|
| `openblas-field/` | 36,075 | 5 |
| `pocl-field/` | 24,306 | 4 |
| `hip-field/` | 22,990 | 4 |
| `triton-field/` | 36,327 | 6 |
| `vulkan-loader-field/` | 25,476 | 4 |
| `libdrm-field/` | 20,213 | 5 |

Coordinator re-measurement matches every child's reported numbers
exactly, for both the field builds and the pristine clones (OpenBLAS
173,544,555/12,893; POCL 49,249,874/2,599; HIP 9,187,554/327; Triton
32,869,505/1,840; Vulkan-Loader 9,750,581/300; libdrm 2,804,336/290 —
all working tree excl. `.git`).

Pristine clones untouched: each child verified 0 files modified after
its clone marker (Triton used a `-newermt` timestamp equivalent, its
marker having been touched before the clone; the substitution is
stated in its summary). No pristine clone was executed, imported, or
built by anyone — inventory was read-only; one child (Vulkan-Loader)
flagged a system security notice on a clone exec result and proceeded
read-only after the clone itself.

## One shared field layer, not six forks

`field_layer.py` is byte-identical (md5
`af47ed2880e183568b3e55eee7ac6323`) in all **thirteen** field packages
now on disk — the seven from batches 1–2 and the six from this wave.
Extensions live in per-stack modules; the shared layer was never
edited.

## Every removed silicon part is accounted for

Each teardown map (`teardown-map-*.md`) inventories the silicon-bound
parts with the catalogue patterns they carry (P1–P10, built once for
this programme in `silicon-pattern-catalogue.md`), and each field
README dispositions them — replaced or omitted by name. Headline
omissions: OpenBLAS's vendored LAPACK (114 MB, named as not-BLAS) and
per-microarchitecture kernel trees; POCL's LLVM kernel compiler and
per-device drivers; HIP's hipcc path, per-arch code objects, and the
ROCr/HSA layer beneath it (HSA is wave 4's own conversion); Triton's
entire MLIR→PTX/HSACO compiler backend and vendor backends; the
Vulkan loader's ICD/driver loading and vk.xml codegen; libdrm's ioctl
core, UAPI headers, and nine vendor wrappers.
