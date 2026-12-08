# Wave 2 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox by the coordinator at
rollup; sizes re-measured on disk, layer identity re-hashed, pristine
state taken from each child's end-of-run verification).

## Scope, as locked in the approved plan

Wave 2 covers **six stacks: BLIS, oneMKL (closed — surface rebuild),
XNNPACK, FFTW, oneTBB, OpenMP runtime (llvm-project's openmp
subproject only)**. No additions, no cuts, no mid-flight changes. The
two scoped "before" trees are labelled wherever their numbers appear:
oneMKL's is the public oneAPI specification tree (the product is
closed; no product source exists to clone), and OpenMP's is the
`openmp/` subtree of a sparse llvm-project checkout (LLVM itself is
wave 5, unmeasured here).

## Trees are complete and coherent

| Field build | Bytes | Files |
|---|---:|---:|
| `blis-field/` | 29,162 | 4 |
| `onemkl-field/` | 23,125 | 4 |
| `xnnpack-field/` | 35,557 | 6 |
| `fftw-field/` | 27,416 | 4 |
| `onetbb-field/` | 27,404 | 4 |
| `openmp-field/` | 25,747 | 4 |

Coordinator re-measurement matches every child's reported numbers
exactly, pristine and field alike (BLIS 38,488,633/2,354; oneAPI-spec
9,749,484/1,058; XNNPACK 173,167,841/13,269; FFTW 2,484,156/589;
oneTBB 19,402,467/1,709; openmp subtree 7,879,025/919 — all working
tree excl. `.git`).

Pristine trees untouched: each child verified 0 modifications after
its clone marker (XNNPACK used `git status --porcelain`, its marker
having predated the clone; stated in its summary). No pristine tree
was executed, imported, or built. The oneMKL child inventoried only
public material — the oneAPI specification repo and Intel's public
Developer Reference pages, cited in its summary; no proprietary code
was sought or obtained.

## One shared field layer, still not forked

`field_layer.py` is byte-identical (md5
`af47ed2880e183568b3e55eee7ac6323`) in all **nineteen** field packages
now on disk (7 batch 1–2 + 6 wave 1 + 6 wave 2).

## The shared-surface efficiency, verified in structure

BLIS is a true delta build: `blis_field` re-exports the wave-1
OpenBLAS routines under BLIS's object and typed names and adds only
the BLIS delta (flag vocabulary, init/finalize lifecycle records) —
no BLAS math was re-implemented. oneMKL's BLAS domain likewise rides
`openblas_field`. The plan's efficiency #4 is doing measurable work:
two of this wave's six builds are surfaces over wave 1's conversion.

## Every removed silicon part is accounted for

Headline omissions: XNNPACK's per-ISA × per-datatype microkernel
forest (134 MB across 220 `src/` subdirs) and its in-tree second
library `ynnpack/`; BLIS's per-family kernel sets and `config/`
selection machinery; oneMKL's DFT/RNG/LAPACK/VM/sparse domains
(omitted by name from a surface whose BLAS domain was ported); FFTW's
planner/wisdom machinery and genfft codelet families; oneTBB's
work-stealing scheduler, tbbmalloc, and tbbbind topology layer;
libomp's KMP thread machinery and hwloc-derived topology detection.
