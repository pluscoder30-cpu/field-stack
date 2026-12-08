# Teardown map — oneDNN (pristine clone, read-only inventory)

Clone source: `https://github.com/uxlfoundation/oneDNN`
(cloned `--depth 1` into `onednn/`). Size: **96,781,881 bytes /
5,707 files** (working tree excl. `.git`). Read-only inventory only —
never executed, imported, built, or modified. (End-of-task pristine
confirmation note: a runtime security notice barred running `git`
commands inside the cloned tree, so the usual `git status --porcelain`
check was not run; the clone was only ever read / measured with
`du`/`find`/`ls` and plain file viewing — see summary.)

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `include/oneapi/dnnl/` (45 files) | part of `include/` 1,299,668 B | The public surface: `dnnl.h/.hpp` (engine, stream, memory, primitive descriptors), plus silicon-specific headers — `dnnl_ocl.*` (OpenCL), `dnnl_sycl.*` (SYCL), `dnnl_ze.*` (Level Zero), `dnnl_graph_ocl/sycl.*`, `dnnl_threadpool.*`, `dnnl_ukernel.*` |
| `src/cpu/` (979 files) | 17,760,073 B | The CPU engine: `cpu_engine.cpp`, per-primitive impl lists (`cpu_convolution_list.cpp`, `cpu_matmul_list`-family, `cpu_*_list.cpp` / `cpu_*_pd.hpp` for every primitive), `ref_*` reference kernels, `gemm/` + `gemm_*` fallbacks, `reorder/`, `rnn/`, `matmul/`, and the per-ISA trees below |
| `src/cpu/x64/` (447 files) | 10,310,117 B | The x86 JIT forest: `jit_avx2_*`, `jit_avx512_common_*`, `jit_avx512_core_amx_*`, `jit_avx512_core_bf16_*`, `jit_*_dw_conv_*`, `brgemm/`, `gemm/` (per-ISA GEMM kernels), `injectors/` (post-op/binary/eltwise code injectors), `cpu_isa_traits.*` (ISA probing), `amx_tile_configure.*` — kernels generated per ISA (SSE41/AVX2/AVX-512/AMX) and emitted at runtime |
| `third_party/xbyak/`, `xbyak_aarch64/`, `xbyak_riscv/` | in-tree | The JIT assemblers: header libraries that emit x86 / AArch64 / RISC-V machine code at runtime. This is P2 in its most literal form — the kernels do not exist as compiled code in the binary at all; they are manufactured per host at run time |
| `src/cpu/aarch64/` (plus `ppc64/`, `rv64/`, `s390x/`, `sycl/` under `src/cpu/`) | 3,386,518 B (aarch64) | The same primitive set again per architecture: NEON/SVE JIT trees (via xbyak_aarch64 / Arm Compute Library paths), plus Power/RISC-V/S390 and SYCL-CPU variants |
| `src/gpu/` (1,142 files) | 17,197,790 B | The GPU engine: `gpu_engine.hpp`, `gpu_impl_list.*`, per-primitive `gpu_*_list.cpp` registries, and vendor trees — `intel/` 15,281,221 B (OpenCL kernels `.cl`, `jit/` codegen, `gemmstone/`, `ocl/`), `amd/`, `nvidia/`, `generic/` (SYCL) |
| `src/common/` | 1,819,263 B | The shared machinery: `engine.*` / `engine_impl.*`, `impl_list_item.*` + `impl_registration.hpp` (the implementation-registry core), per-primitive `*_pd.hpp` descriptor bases, memory descriptor / format machinery, cache-blob machinery (`cache_blob*`, `cache_utils.hpp` — compiled-kernel caching), `dnnl_thread*` threading |
| `src/graph/` (257 files) | 2,809,280 B | The graph API: `interface/` 554,026 B (graph, logical tensor, op, partition), `backend/` 2,052,640 B — the DNNL backend with its fusion-pattern passes (`backend/dnnl/patterns/`: `conv_post_ops.cpp`, `matmul_post_ops.cpp`, `eltwise_fusion.cpp`, `bn_fusion.cpp`, `quantize_fusion.cpp`, `sdp.cpp`, `mlp.cpp`, …) that rewrite operator graphs into fused partitions for the primitive registry |
| Memory format machinery — `src/common/memory_desc*` / format tags throughout, `src/cpu/reorder/`, JIT reorder kernels | spread across `common/` + `cpu/` | Layouts (`abcd`, `acdb`, blocked `aBcd16b`, `Abcd16a`, …) chosen per ISA cache blocking; reorder primitives (many JIT-generated) copy payloads between layouts so the selected kernel can consume them. The layout exists to please silicon |
| Primitive-attr / post-ops / scales machinery — `src/cpu/primitive_attr_postops.*`, `scale_utils.*`, `zero_point_utils.*`, quantization + sparsity support throughout | spread across `cpu/` + `common/` | Fused post-op injection into JIT kernels, per-tensor/per-channel scales and zero-points for int8, sparse encoding support — bookkeeping whose execution terminates in the per-ISA kernels |
| `tests/` (incl. `benchdnn/` 23,343,855 B) | 28,287,418 B | benchdnn (the benchmark/validation harness) + gtests + api tests — not runtime surface |
| `doc/`, `examples/` | 5,742,283 B + 915,340 B | Documentation and examples — not runtime surface |

## Patterns carried (catalogue numbers)

- **P1 — Device dispatch and placement.** Two engine kinds (CPU, GPU)
  plus OpenCL/SYCL/Level Zero headers; every primitive is created
  against an engine and executed on an engine-bound stream.
- **P2 — The same op compiled once per silicon target — in its most
  literal form.** Per-ISA JIT kernel trees (`src/cpu/x64/` AVX2 /
  AVX-512 / AMX / bf16 variants of the same convolution) whose machine
  code is *emitted at runtime* by the bundled Xbyak assemblers, plus
  per-architecture trees (aarch64/ppc64/rv64/s390x) and a second,
  OpenCL/SYCL implementation set on the GPU side.
- **P3 — Runtime host probing.** `cpu_isa_traits.*`, platform/cpuinfo
  probing (`src/cpu/platform.cpp`), GPU device enumeration — the
  library interrogates the host and only then knows which kernels it
  may generate.
- **P5 — Dtype and kernel registries.** The defining pattern of this
  library: per-primitive implementation lists
  (`cpu_*_list.cpp` / `gpu_*_list.cpp`) keyed by engine, dtype,
  format, and attributes; descriptor creation *is* registry selection
  (`impl_list_item.*`, `impl_registration.hpp`).
- **P6 — Local-memory allocators and residency.** Engine-owned memory
  storage (`cpu_memory_storage.hpp`, GPU resource machinery),
  cache-blob persistence of compiled kernels.
- **P7-adjacent — format machinery.** Not type promotion, but its
  layout cousin: payloads are reordered into silicon-pleasing blocked
  formats before kernels will touch them, and "any" format defers the
  choice to the registry. (Named P6/P7-adjacent per the task brief;
  the field disposition is that layout is a payload property.)
- **P10 — Thread/process topology binding.** `dnnl_threadpool.*`,
  the threadpool interface headers, per-engine threading runtimes.

## Cross-reference: XNNPACK

oneDNN is XNNPACK's shape at industrial scale, and the summary says
so plainly. Both are operator libraries whose core is the same op
rewritten per ISA and selected by runtime probing through a registry
(P2/P3/P5). The differences are of degree and mechanism, not kind:
XNNPACK's variants are precompiled microkernels in a 220-directory
forest; oneDNN's are largely *generated at runtime* by an in-tree
assembler, its registry is per-engine × per-primitive × per-format,
and it adds a graph-fusion layer and a GPU engine on top. The field
disposition is identical: one primitive, one implementation, over
resolved payloads.

## Honest thickness note

oneDNN is thick — genuinely, not as a rhetorical device. Of the
96.8 MB clone, `src/` is 40.0 MB and the overwhelming majority of it
is per-ISA kernel code, per-engine registries, and the machinery to
choose between them; the portable part — the primitive mathematics
(matmul, convolution, pooling, softmax, eltwise, reductions) — is a
small fraction, visible most cleanly in the `ref_*` reference kernels
that the registry treats as the fallback of last resort. The field
build ports that mathematics once, at the `ref_*` level of ambition,
and names everything else as omitted. It does not pretend the JIT
kernels' performance, the graph compiler, or the GPU engine have
field equivalents in a few hundred lines of Python.

## Disposition

Every part above is either replaced in `onednn-field/` or omitted by
name there — full table in `onednn-field/README.md`.
