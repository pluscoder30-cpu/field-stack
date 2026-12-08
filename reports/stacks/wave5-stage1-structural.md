# Wave 5 — Stage 1 — Structural review

**Category: VERIFIED** (checked in this sandbox by the coordinator at
rollup; sizes re-measured on disk, layer identity re-hashed, pristine
state verified — including the one check a child was barred from
running, completed by the coordinator below).

## Scope, as locked in the approved plan

Wave 5 covers **two stacks: oneDNN and LLVM, scoped**. The LLVM scope
lock held verbatim: the sparse-checkout set `llvm/include/llvm`,
`llvm/lib/CodeGen`, `llvm/lib/Target`, `llvm/lib/MC`,
`compiler-rt/lib/builtins` — the codegen target machinery and the
runtime pieces a Field OS stack touches. clang, lld, MLIR, libc,
libcxx, polly, bolt and everything else were never in scope and are
named as out-of-scope in its map, not as omissions.

## Trees are complete and coherent

| Field build | Bytes | Files |
|---|---:|---:|
| `onednn-field/` | 43,104 | 6 |
| `llvm-field/` | 26,308 | 4 |

Coordinator re-measurement matches both children's numbers exactly:
oneDNN pristine 96,781,881/5,707; the LLVM scoped set 130,096,725/
6,375 in its five areas (include/llvm 30,103,934/2,394; lib/CodeGen
15,268,488/377; lib/Target 81,359,252/2,949; lib/MC 1,900,552/100;
compiler-rt builtins 1,464,499/555) — all working tree excl. `.git`.

Pristine state: LLVM verified by its child both ways (`find -newer`
marker and clean `git status`). oneDNN's child was barred mid-task
by a security notice from running git inside its clone and asserted
pristine on its read-only method, naming the caveat; **the
coordinator ran the check at rollup: `git -C onednn status
--porcelain` returns 0 lines — pristine confirmed.** No pristine
tree was executed, imported, or built by anyone.

## One shared field layer, still not forked

`field_layer.py` is byte-identical (md5
`af47ed2880e183568b3e55eee7ac6323`) in all **twenty-eight** field
packages now on disk — batches 1–2 and all five waves.

## Every removed silicon part is accounted for

oneDNN: the Xbyak JIT assembler and all per-ISA kernel trees
(`src/cpu/x64` alone 10,310,117 B / 447 files), the implementation
registry as a selection mechanism, the GPU engine entire (17,197,790 B),
the graph API's fusion machinery. LLVM: all 27 per-vendor target
backends by family (AArch64 12,015,150 B, AMDGPU 11,721,044 B, X86
11,500,417 B the largest), instruction selection / register
allocation / scheduling as machinery, the MC layer and object
emission entire, JIT/ORC.
