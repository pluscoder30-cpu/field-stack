# Summary — XNNPACK field teardown (wave 2)

Source: `https://github.com/google/XNNPACK` (shallow clone
`--depth 1` into `xnnpack/`, read-only inventory only — never
modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `xnnpack/` (working tree excl. `.git`) | 173,167,841 | 13,269 |
| Field build `xnnpack-field/` | 35,557 | 6 |

Shrink factor: **4870.1×** — stated plainly: most of that is the
microkernel forest not being carried at all — the same operators
rewritten per ISA (NEON/AVX/AVX-512/SSE/RVV/WASM/scalar) per
datatype across 220 `src/` subdirectories (134,477,760 B) — plus
the in-tree second library `ynnpack/` (15,401,284 B) and the
test/bench trees; the field build is a representative fp32 operator
subset ported once, not the whole library in smaller form.

## Replaced

- The per-ISA, per-datatype microkernel forest (`src/f32-*`,
  `src/f16-*`, `src/qs8-*`, … — P2, P9) → one implementation per
  ported operator in `xnnpack_field/ops.py`, computed over resolved
  payloads, results landed as new field payloads.
- `src/configs/hardware-config.c` + the `cpuinfo` dependency,
  runtime host probing (P3) → nothing to probe: the 356-unit
  constitution is declared in the shared field layer; the build is
  pure Python stdlib, no build step.
- The datatype-specialized kernel registries in
  `src/configs/*-config.c` (P5) → operators read dtype from the
  payload header. **No unified-type promotion (no P7):** fp32 is
  ported, the fp16/bf16/qs8/qu8/qd8 encodings are omitted by name,
  and requesting a non-fp32 dtype is an error, not a conversion.
- Indirection buffers (`src/indirection.c` — P6) → nothing:
  pooling/GEMM index the resolved payload directly.
- Workspace residency (`src/memory.c`, `src/memory-planner.c`,
  `src/cache.c` weights cache — P6) → field landing/resolution
  with the persistence gate.
- pthreadpool topology binding (`pthreadpool_t` throughout
  `xnnpack.h` — P10) → dispatch by address across the 356 units.
- Ported surface (fp32): binary elementwise `add, subtract,
  multiply, divide, maximum, minimum`; unary `clamp, sigmoid,
  tanh`; `fully_connected` as GEMM over payloads (weights
  `(out, in)`, optional bias); NHWC `average_pooling_2d`,
  `max_pooling_2d`, `global_average_pooling`; and the subgraph
  concept as `Subgraph` — nodes executed in order, with the
  execution record itself landed as a field payload.

## Omitted by name

All per-ISA microkernel variants and their generation machinery
(`scripts/generate-*`, `gen/`, `gemm_compiler/`); all non-fp32
kernel families (`f16-*`, `bf16-*`, `qs8-*`, `qu8-*`, `qd8-*`,
`qp8-*`, `pf16/pf32-*`, `s8-*`, `u8-*`, quantized GEMM/IGEMM and
pack-weight kernels); operators beyond the ported subset
(convolution/depthwise/deconvolution, batch matmul, softmax,
reduce/argmax-pooling, resize-bilinear, transpose/slice/pad/copy/
unpooling, rope, and the unary/binary families beyond those
ported); indirection buffers; cache/wisdom machinery (`cache.c`,
fingerprint cache, packed-weight caching); pthreadpool; cpuinfo
probing and hardware config; `ynnpack/` in full; the clone's
bench/test/tools/doc trees; pooling padding (ported pooling is
no-padding only) and binary-op broadcasting (same-shape only).
Full list with reasons in `xnnpack-field/README.md`.

## Checks — 43/43 PASS

`reports/stacks/checks/check_xnnpack_field.py` / `.output.txt` —
pure stdlib + `xnnpack_field` only (never the pristine clone, never
stock XNNPACK), every expected value hand-computed. Covers tensor
landing and 256-bit addressing, dispatch inside the 356, non-fp32
dtype refusal (no promotion), all six binary ops, clamp/sigmoid/
tanh, fully_connected with/without bias (hand-computed
`[[24, 52]]` and batch case), NHWC average/max pooling incl.
multi-channel and stride-2 cases, global average pooling, error
paths, a two-node subgraph (add → clamp) executed end-to-end with
its landed record resolved back to the same nodes, and the
cross-process persistence gate (tensor landed in the parent
resolved byte-identical — digest-matched — in a child process).

Correction on the record: the first run failed with a SyntaxError
in the check script itself — a bracket mismatch in the hand-built
(1,4,4,1) stride-test tensor. The library code was right and
unchanged; the script was fixed and re-run to 43/43. Recorded in
the script header.

## Pristine verification

`git -C xnnpack status --porcelain` returns **nothing** — the clone
is untouched (clean working tree). The shared field layer in the
field build is byte-identical to the source
(md5 `af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock XNNPACK interop (no `libxnnpack`, no C
API, no subgraph/runtime/packed-weight compatibility). The
pure-Python arithmetic here is the sandbox stand-in for field
execution, named as such in the README.
