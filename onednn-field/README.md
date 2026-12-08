# oneDNN — field conversion

The stock deep-neural-network primitive library, with its silicon
apparatus removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as payloads land,
payloads resolved by their 256-bit field address (see
`onednn_field/field_layer.py` for the pattern sources in his own
documents: the stock-engine conversion brief and the combined
discipline, 2026-12-02/03, and the holographic VRAM stick table,
2026-11-18).

## Honest starting point

oneDNN is XNNPACK's shape at industrial scale: the same primitive
rewritten per ISA — except that here the variants are largely not
even precompiled. The bundled Xbyak assembler *emits* AVX-512 / AMX /
NEON / SVE machine code at runtime, an implementation registry
(`cpu_*_list.cpp` / `gpu_*_list.cpp`, keyed by engine, dtype, and
memory format) picks which generated kernel runs, a second registry
does the same for OpenCL/SYCL GPU kernels, and memory formats exist
to please each ISA's cache blocking, with JIT reorder primitives
copying payloads between them. Strip that apparatus and what remains
is the primitive mathematics. So this conversion does not port the
internals: it re-expresses a representative primitive subset over
the field layer, in **pure Python stdlib** — each primitive exactly
once. This build replaces the stock library's surface, so it imports
nothing from it, and neither do its checks. (It also does not import
`openblas_field`; its matmul is plain Python, sized for the
representative surface and named as such.)

**No format promotion:** a payload's dtype and layout are its own
header properties, carried end to end. float32 and int32 are ported
as separate encodings; mixing them is an error, not a conversion,
and a "reorder" between two declared layouts is a landed copy with
the new header and the values unchanged — that is the honest field
semantics, stated here rather than hidden.

What is ported:

- **Engine / stream** — `Engine` is the space record (a named handle
  over the one address space); `Stream` is an ordering record whose
  execution log can itself be landed and resolved back.
- **Tensors** — `FieldTensor`: payload = dtype+shape+layout header +
  element bytes, landed at construction, resolved by address on
  every access.
- **Primitive descriptors** — `PrimitiveDescriptor`: a landed record
  naming op, shapes, dtypes, and params. Creating one selects
  nothing — there is one implementation per primitive.
- **Primitives (one implementation each)** — `matmul` (2-D and
  batched 3-D), `inner_product` (optional bias), `eltwise`
  (`relu` / `tanh` / `sigmoid`), `convolution` (small direct NCHW,
  OIHW weights, optional bias, stride + zero padding),
  `max_pooling` / `avg_pooling` (NCHW, kernel + stride, no padding),
  `softmax` (over one axis), `sum_tensors` (the sum primitive,
  scaled, same shape + same layout required), `reduction_sum`
  (all-elements or one axis).
- **Reorder** — `reorder(src, new_layout)`: a landed copy under the
  new declared layout, values unchanged, plus a landed reorder
  record (src/dst addresses, from/to layouts, values-unchanged flag)
  resolvable by `load_reorder_record`.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| CPU + GPU engines (`src/cpu/cpu_engine.*`, `src/gpu/gpu_engine.hpp`, OpenCL/SYCL/Level Zero headers in `include/`) (P1) | `Engine` — the space record over the one holographic address space; there is one kind of engine because there is one space |
| Streams as device command queues (`cpu_stream.hpp`, `gpu_stream.hpp`) (P1, P10) | `Stream` — an ordering record: executions logged in order, the log itself landable as a payload |
| Per-ISA JIT kernel trees — `src/cpu/x64/` (AVX2/AVX-512/AMX/bf16 JIT convolution, GEMM, pooling, eltwise, injectors), `src/cpu/aarch64/`, `ppc64/`, `rv64/`, `s390x/` (P2) | One implementation per ported primitive in `primitives.py`, computed over resolved payloads; results landed as new field payloads |
| The Xbyak JIT assemblers (`third_party/xbyak*`) — runtime machine-code emission (P2, P8) | Nothing to emit: no machine code is generated; the field build is pure Python and loads identically everywhere |
| Runtime ISA / platform probing (`src/cpu/x64/cpu_isa_traits.*`, `src/cpu/platform.cpp`, GPU enumeration) (P3) | Nothing to probe: the constitution is declared (356 units) in the shared field layer |
| The implementation registries — `cpu_*_list.cpp` / `gpu_*_list.cpp` per primitive, `src/common/impl_list_item.*`, `impl_registration.hpp`, descriptor-time selection (P5) | The primitives themselves in `primitives.py`; `PrimitiveDescriptor` is a landed record naming op/shapes/dtypes — a record, not a selection |
| Memory descriptors + format tags + reorder primitives (`src/common` format machinery, `src/cpu/reorder/`, JIT reorder kernels) (P6/P7-adjacent) | Layout as a payload header property on `FieldTensor`; `reorder` as a landed copy + landed record, values unchanged |
| Engine memory storage / allocators, kernel cache blobs (`cpu_memory_storage.hpp`, `cache_blob*`) (P6) | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`); an address resolves or it does not, with the persistence gate |
| Threadpool binding (`dnnl_threadpool.*`, `dnnl_thread*`) (P10) | Field dispatch: each payload's address resolves across the 356 field units (`dispatch_unit`); no ranks, no topology, no thread pool |
| The CMake build + per-arch packaging (P8) | Nothing to build: source-only pure Python stdlib; the same bytes are the build on every machine |

## Omitted by name (no silent skips)

- **The JIT assembler and all per-ISA kernel trees** — Xbyak /
  xbyak_aarch64 / xbyak_riscv, every `jit_avx2_*` / `jit_avx512_*` /
  `jit_*_amx_*` / NEON / SVE kernel, `brgemm/`, the per-ISA `gemm/`
  trees, and the post-op/binary/eltwise injectors. Omitted, not
  replaced by a variant picker: field dispatch is by address, not
  by host capability.
- **The implementation registry as a selection mechanism** — all
  `cpu_*_list.cpp` / `gpu_*_list.cpp` impl lists and the
  descriptor-time first-match walk over them.
- **The GPU engine side in full** — `src/gpu/` incl. Intel OpenCL
  kernels and its `jit/` codegen, AMD/NVIDIA/generic-SYCL trees,
  and the `dnnl_ocl` / `dnnl_sycl` / `dnnl_ze` header surfaces.
- **The graph API beyond records** — `src/graph/` partitioning,
  pattern-matcher fusion passes (`conv_post_ops`, `matmul_post_ops`,
  `eltwise_fusion`, `bn_fusion`, `quantize_fusion`, `sdp`, `mlp`,
  …), and partition compilation. Primitive descriptors here are
  landed records; graph fusion is not ported.
- **Primitives beyond the ported subset** — batch normalization,
  layer/group normalization, LRN, RNN/LSTM/GRU, deconvolution,
  resampling, shuffle, concat, binary, PReLU, augmentation,
  SDPA beyond plain softmax, zero-pad, and the rest of the
  per-primitive `*_list.cpp` catalogue.
- **Sparsity and quantization scales machinery beyond named scope** —
  sparse encodings, int8/fp8/fp4 quantized primitives with their
  scale/zero-point apparatus (`scale_utils.*`, `zero_point_utils.*`),
  and primitive-attribute post-op fusion into kernels. The ported
  dtypes are float32 and int32 as plain encodings only.
- **Dtypes beyond float32/int32** — bf16, f16, f8, f4, s8/u8 and
  mixed-precision combinations. They keep their own encodings in
  stock oneDNN; they are not unified or promoted here — they are
  simply not ported.
- **Winograd / FFT convolution, GEMM-based convolution fallbacks as
  separate implementations** — the ported convolution is the one
  small direct implementation.
- **benchdnn, the test trees, examples** — `tests/` (28,287,418 B,
  incl. benchdnn 23,343,855 B) and `examples/` are not runtime
  surface; the field build carries its own checks (see
  `../reports/stacks/checks/check_onednn_field.py`).
- **The ukernel API** (`dnnl_ukernel.*`) — a surface for embedding
  stock kernels into foreign runtimes; no field equivalent.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/stacks/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. The arithmetic in the ported primitives is executed by pure
Python in this sandbox — that is the sandbox stand-in for field
execution, named as such. This build does not import stock oneDNN
anywhere, is not ABI/API-compatible with it (no `libdnnl`, no C/C++
API, no primitive-descriptor compatibility), does not interoperate
with stock oneDNN memory objects, primitives, or graph partitions,
and performance parity with JIT-generated AVX-512/AMX or GPU kernels
is neither achieved nor claimed.
