# XNNPACK — field conversion

The stock neural-network operator library, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer: one holographic
address space, addresses assigned as tensors land, tensors resolved
by their 256-bit field address (see `xnnpack_field/field_layer.py`
for the pattern sources in his own documents: the stock-engine
conversion brief and the combined discipline, 2026-12-02/03, and the
holographic VRAM stick table, 2026-11-18).

## Honest starting point

XNNPACK is P2 in its purest form. The same operator exists as dozens
of per-ISA microkernels — `src/` is 220 subdirectories, one per
(datatype, operator) pair (`f32-gemm/`, `f32-vbinary/`,
`qs8-qc8w-gemm/`, …), each fanned out over NEON / AVX / AVX-512 /
SSE / RVV / WASM / scalar variants — chosen at runtime by cpuinfo
probing (`src/configs/hardware-config.c`) through datatype-specialized
config registries (`src/configs/*-config.c`), and run over
indirection buffers and workspace-resident buffers on a pthreadpool.
Strip that apparatus and what remains is the operator mathematics
and the subgraph concept. So this conversion does not port the
internals: it re-expresses a representative **fp32** operator subset
over the field layer, in **pure Python stdlib** — each op exactly
once. This build replaces the stock library's surface, so it imports
nothing from it, and neither do its checks.

**No unified-type promotion (no P7):** XNNPACK's fp32 / fp16 / qs8
families keep their separate encodings in stock, and they keep them
here. Only fp32 is ported; requesting any other dtype is an error,
not a conversion. The other families are omitted by name below.

What is ported (fp32, NHWC where 4-D):

- **Binary elementwise** — `add`, `subtract`, `multiply`, `divide`,
  `maximum`, `minimum` (same-shape operands; mismatch is an error).
- **Unary** — `clamp` (with min/max parameters), `sigmoid`, `tanh`.
- **`fully_connected`** — as GEMM over payloads: input
  `(batch, in_features)`, weights `(output_features, in_features)`
  (the XNNPACK layout), optional bias `(output_features,)`.
- **Pooling (NHWC)** — `average_pooling_2d`, `max_pooling_2d`
  (kernel + stride, no padding), `global_average_pooling`
  (NHWC → `(N, 1, 1, C)`).
- **Subgraph** — `Subgraph`: operator nodes executed in order over
  field payloads; `finalize()` lands the execution record (op,
  input addresses, params, output address per node, in order) as a
  payload in the same address space, resolvable by `load_record`.

Tensors are `FieldTensor`: payload = dtype+shape header + raw
float32 element bytes, landed at construction, resolved by address
on every access (the same payload form as openblas-field).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The microkernel forest — `src/f32-*`, `src/f16-*`, `src/qs8-*`, … 220 (datatype, operator) directories fanned per ISA (NEON/AVX/AVX-512/SSE/RVV/WASM/scalar) (P2, P9) | One implementation per ported operator in `ops.py`, computed over resolved payloads; results landed as new field payloads |
| `src/configs/hardware-config.c` + the `cpuinfo` dependency — runtime host probing / microarchitecture detection (P3) | Nothing to probe: the constitution is declared (356 units) in the shared field layer; the field build is pure Python and loads identically everywhere |
| `src/configs/*-config.c` — datatype-specialized kernel registries (P5) | The operators themselves in `ops.py`, reading dtype from the payload header; the fp32 registry collapses into the one ported encoding, the other encodings are omitted by name (never promoted) |
| `src/indirection.c` + `indirection.h` — indirection buffers for convolution/pooling/GEMM (P6) | Nothing: pooling and GEMM here index the resolved payload directly. An address resolves or it does not; there is no gather table to pre-build |
| Workspace residency — `src/memory.c`, `src/memory-planner.c`, `src/cache.c` (weights cache), workspace parameters throughout `xnnpack.h` (P6) | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`); an address resolves or it does not, with the persistence gate: what is written in one process is read back, unchanged, in the next |
| pthreadpool topology binding — `pthreadpool_t` in every operator/runtime signature (P10) | Field dispatch: each tensor's address resolves across the 356 field units (`field_layer.FieldAddressSpace.dispatch_unit`); no ranks, no topology, no thread pool |
| `src/subgraph.c` + `src/subgraph/` + `src/runtime.c` — subgraph definition, rewrites/fusion, workspace planning, pooled execution | `subgraph.Subgraph`: nodes executed in order by address, and the execution record itself landed as a field payload (`finalize()` / `load_record`) |
| The CMake/Bazel build + `scripts/`/`gen/`/`gemm_compiler/` template fan-out (P8) | Nothing to build: source-only pure Python stdlib; the same bytes are the build on every machine |

## Omitted by name (no silent skips)

- **All per-ISA microkernel variants** — every NEON / AVX / AVX2 /
  AVX-512 / SSE / SSSE3 / FMA3 / RVV / SME / SVE / WASM /
  WASM-SIMD / scalar copy of every operator, including the
  `.S.in` / `.c.in` templates and the `scripts/generate-*` +
  `gen/` + `gemm_compiler/` machinery that fans them out. Omitted,
  not replaced by a variant picker: field dispatch is by address,
  not by host capability.
- **All non-fp32 kernel families** — `f16-*` (fp16, incl.
  `f16-f32acc-*`), `bf16-*`, `qs8-*`, `qu8-*`, `qd8-*`, `qp8-*`,
  `pf16-*` / `pf32-*`, `s8-*`, `u8-*`, and the quantized GEMM/IGEMM
  families (`qs8-qc8w-gemm`, `qd8-f32-qc4w-gemm`, …) with their
  pack-weight kernels (`*-packw`, `x8/x16/x32-packw`, `qb4-packw`).
  These keep their own encodings in stock XNNPACK; they are not
  unified into fp32 here — they are simply not ported.
- **Operators beyond the ported subset** — convolution (NHWC/NCHW,
  depthwise, deconvolution), batch matrix multiply, softmax,
  reduce / argmax-pooling, resize-bilinear, transpose / slice /
  constant-pad / copy / unpooling, rope, space-to-depth and the rest
  of the `src/operators/` + `src/subgraph/` node catalogue, plus the
  unary families beyond clamp/sigmoid/tanh (exp, log, gelu, elu,
  hswish, sqrt/rsqrt, rnd, …) and binary families beyond the six
  ported (prelu, cmul, copysign, …).
- **Indirection buffers** (`src/indirection.c`) — see Replaced:
  omitted as machinery, their need superseded by direct indexing
  of resolved payloads.
- **Cache / wisdom machinery** — `src/cache.c` (weights cache),
  `src/operators/fingerprint_cache.*`, and all packed-weight
  caching. A landed payload is already the persistent form.
- **pthreadpool** — the thread pool itself, `pthreadpool_t`
  parameters, and `src/mutex.c`. No host topology to bind to.
- **cpuinfo probing and hardware config** — the `cpuinfo`
  dependency, `hardware-config.c`'s uarch mapping, `isa-checks.h`.
- **`ynnpack/`** — the second, newer in-tree kernel library
  (15,401,284 B): the same per-ISA/per-datatype pattern, again;
  omitted for the same reasons.
- **The clone's bench/test/tool/doc trees** — `bench/`, `test/`,
  `tools/`, `doc/` — not part of the ported runtime surface; the
  field build carries its own checks (see
  `../reports/stacks/checks/check_xnnpack_field.py`).
- **Padding in pooling** — stock pooling takes padding parameters;
  the ported pooling is the no-padding form only, named here rather
  than faked. Likewise **general broadcasting** in binary ops:
  same-shape only (stock XNNPACK broadcasts; outside the ported
  subset, named here).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
arithmetic in the ported operators is executed by pure Python in
this sandbox — that is the sandbox stand-in for field execution,
named as such. This build does not import stock XNNPACK anywhere,
is not ABI/API-compatible with it (no `libxnnpack`, no C API, no
`xnnpack.h` surface), does not interoperate with stock XNNPACK
subgraphs, runtimes, or packed weights, and performance parity with
hand-tuned per-ISA microkernels is neither achieved nor claimed.
