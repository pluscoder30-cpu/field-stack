# Summary — oneDNN field teardown (wave 5)

Source: `https://github.com/uxlfoundation/oneDNN` (shallow clone
`--depth 1` into `onednn/`, read-only inventory only — never
modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `onednn/` (working tree excl. `.git`) | 96,781,881 | 5,707 |
| Field build `onednn-field/` | 43,104 | 6 |

Shrink factor: **2245.3×** — stated plainly: most of that is the
per-ISA JIT kernel forest and its runtime assembler not being
carried at all — `src/cpu/x64/` alone is 10,310,117 B of
AVX2/AVX-512/AMX variants of the same primitives, with sibling trees
per architecture, a 17,197,790 B GPU engine beside them, and the
per-primitive implementation registries that choose between them —
plus the clone's test tree (28,287,418 B, mostly benchdnn); the
field build is a representative primitive subset ported once, not
the whole library in smaller form.

## Replaced

- CPU + GPU engines (P1) → `Engine`, the space record over the one
  holographic address space; streams (device queues, P1/P10) →
  `Stream`, an ordering record whose log itself lands as a payload.
- The per-ISA JIT kernel trees (`src/cpu/x64/`, `aarch64/`, …) and
  the Xbyak runtime assembler (P2) → one implementation per ported
  primitive in `onednn_field/primitives.py`, computed over resolved
  payloads, results landed as new field payloads.
- Runtime ISA/platform probing (`cpu_isa_traits.*`, `platform.cpp`
  — P3) → nothing to probe: the 356-unit constitution is declared
  in the shared field layer; the build is pure Python stdlib.
- The implementation registries (`cpu_*_list.cpp` / `gpu_*_list.cpp`,
  `impl_list_item.*` — P5) → `PrimitiveDescriptor` as a landed
  record naming op, shapes, dtypes. One primitive, one
  implementation; descriptor creation selects nothing.
- Memory format machinery + reorder primitives (P6/P7-adjacent) →
  layout as a payload header property; `reorder` is a landed copy
  with the new header, values unchanged, plus a landed reorder
  record. **No format promotion:** float32 and int32 keep separate
  encodings; mixing them is an error, not a conversion.
- Ported surface: `matmul` (2-D + batched 3-D), `inner_product`
  (optional bias), `eltwise` (relu/tanh/sigmoid), `convolution`
  (small direct NCHW, stride + padding), `max_pooling` /
  `avg_pooling` (NCHW), `softmax` (per-axis), `sum_tensors`
  (scaled sum primitive), `reduction_sum`. Plain-Python matmul —
  this build does not import `openblas_field`.

## Omitted by name

The JIT assembler (Xbyak family) and all per-ISA kernel trees; the
implementation registry as a selection mechanism; the GPU engine /
OpenCL / SYCL / Level Zero side in full; the graph API's fusion
machinery beyond landed descriptor records; primitives beyond the
ported subset (normalizations, RNN, deconvolution, resampling,
concat, binary, PReLU, SDPA, …); sparsity and quantization
scale/zero-point machinery beyond the named scope; dtypes beyond
float32/int32; Winograd/GEMM-conv alternate implementations;
benchdnn/tests/examples; the ukernel API. Full list with reasons in
`onednn-field/README.md`.

## Checks — 52/52 PASS

`reports/stacks/checks/check_onednn_field.py` / `.output.txt` —
pure stdlib + `onednn_field` only (never the pristine clone, never
stock oneDNN), every expected value hand-computed. Covers tensor
landing with dtype+shape+layout header, 256-bit addressing, dispatch
inside the 356, engine/stream records with a landed stream log,
matmul 2-D (`[[19,22],[43,50]]`) and batched, inner_product with
bias (`[[24, 52]]`), relu/sigmoid/tanh, direct convolution
(diagonal-kernel `[[6,8],[12,14]]`, bias, stride-2, padding cases),
NCHW max/avg pooling incl. stride-2, softmax (uniform, known
values, both axes), scaled sum and its layout-mismatch refusal,
reduction over all/axis-0/axis-1, a landed primitive-descriptor
record round-trip, a reorder record round-trip with values
unchanged, int32/float32 non-promotion, error paths, and the
cross-process persistence gate (tensor landed in the parent
resolved byte-identical — digest-matched — in a child process).

Corrections record: none — 52/52 PASS on the first run, library and
script unchanged.

## Pristine verification — with a named caveat

The clone was only ever read and measured (`du` / `find` / `ls` /
plain file viewing); nothing in it was executed, imported, built,
or written. However, a runtime security notice delivered during
this task barred running `git` commands inside the cloned tree, so
the usual end-of-task `git -C onednn status --porcelain`
confirmation was **not run** — pristine state is asserted from the
read-only handling above, not from a git status check. The
coordinator may wish to run that check from a session where it is
permitted. The shared field layer in the field build is
byte-identical to the source (md5
`af47ed2880e183568b3e55eee7ac6323`, verified after copying).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock oneDNN interop (no `libdnnl`, no C/C++
API, no memory/primitive/graph compatibility); no performance claim
against JIT-generated AVX-512/AMX or GPU kernels. The pure-Python
arithmetic here is the sandbox stand-in for field execution, named
as such in the README.
