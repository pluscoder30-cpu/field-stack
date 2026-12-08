# LiteRT Micro + CMSIS-NN — field conversion

TFLite Micro and CMSIS-NN, the two halves of one shipped
micro-inference stack, with their silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as operands land, operands resolved by
their 256-bit field address (see
`litert_cmsis_field/field_layer.py` for the pattern sources in his
own documents: the stock-engine conversion brief and the combined
discipline, 2026-12-02/03, and the holographic VRAM stick table,
2026-11-18; layer v2 adds his 2026-12-07 physics: the phi walk, the
dynamic binary waveform — zero does not exist — dynamic hash
addressing, the wave carrier, and coherence against 0.5618).

## Honest starting point

The two clones together are 64,333,566 bytes, and almost none of
it is the inference model. The model itself is small: tensors,
ops, and one piece of arithmetic — the requantization pipeline
that turns an int32 accumulator back into an int8 output. What
fills the trees is where the tensors are allowed to *live* and
how many times the same kernel is rewritten per silicon target.

The headline is the **tensor arena**. TFLite Micro has no heap:
the caller hands `MicroInterpreter` one static byte array
(`tensorflow/lite/micro/micro_interpreter.h`), and
`AllocateTensors()` carves every tensor in the model into it as an
**offset**, planned at init by a greedy lifetime planner
(`memory_planner/greedy_memory_planner.*`) over each buffer's
first/last use, through the arena allocator family
(`arena_allocator/*arena_buffer_allocator.*`), 16-byte aligned
(`micro_arena_constants.h`). A tensor has no identity apart from
its offset in the arena; two tensors whose lifetimes don't overlap
are *the same memory*. CMSIS-NN carries a second, smaller arena
of the same kind: the scratch buffer handed to kernels as
`cmsis_nn_context.buf`, sized per kernel by the
`*_get_buffer_size` functions. This is local-memory residency
(P6) in its purest shipped form — and, argued in the teardown
map, a candidate pattern of its own: placement decided as one
init-time plan, with no runtime allocation left at all.

In the field build there is no arena. A tensor **lands** as a
payload — header record (dtype, shape, zero point, and the scale
already decomposed into quantized multiplier + shift) plus the
element bytes — and is resolved by its field address. A model
lands as a record whose ops name tensor addresses. Results land
as new payloads. No offsets, no planner, no scratch buffer, no
`AllocateTensors()` to size or fail.

What is ported, for real, in **pure Python stdlib**:

- **The requantization arithmetic both trees share**, faithful to
  the digit: `quantize_multiplier` (TFLM
  `kernels/internal/quantization_util.cc` — a real multiplier in
  (0.5, 1) significand form, decomposed to a Q0.31 multiplier and
  a shift), `doubling_high_mul` (TFLM
  `SaturatingRoundingDoublingHighMul`, `fixedpoint.h`),
  `doubling_high_mul_no_sat` (CMSIS-NN
  `arm_nn_doubling_high_mult_no_sat`, `arm_nnsupportfunctions.h`),
  `rounding_divide_by_power_of_two` (CMSIS-NN
  `arm_nn_divide_by_power_of_two` = TFLM `RoundingDivideByPOT`),
  and both composed signatures — CMSIS-NN `requantize`
  (`arm_nn_requantize`, default double-rounding branch) and TFLM
  `multiply_by_quantized_multiplier_smaller_than_one_exp`
  (`common.h`) — checked to agree digit for digit on the worked
  examples, including the double rounding landing on 37.5 → 38.
- **One small quantized kernel**: the int8 fully-connected
  accumulation of CMSIS-NN `arm_fully_connected_s8.c` /
  `arm_nn_vec_mat_mult_t_s8.c` (scalar semantics, rhs_offset = 0):
  `acc = bias + Σ (in_j + input_offset) · w_j` in int32, then
  requantize, add the output offset, clamp to the activation
  range. Plus a standalone requantize op.
- **The model form**: tensors and models as landed payloads, ops
  sequenced over addresses (`"prev"` takes the previous op's
  output — sequencing by landing, not by arena reuse).

## Replaced

| Stock piece (pristine clones) | Field replacement |
|---|---|
| The tensor arena: `micro_interpreter.h`'s caller-supplied `tensor_arena`, `micro_allocator.cc`, `arena_allocator/` (single / persistent / non-persistent / recording arena allocators), `memory_planner/` (greedy + linear planners over first/last-use lifetimes), 16-byte arena alignment (P6, purest form; candidate P-new) | Field landing/resolution (`field_layer.FieldAddressSpace.land/resolve`); a tensor is its address, never an offset; lifetimes don't share memory because there is no shared block to carve; the persistence gate: what is written in one process is read back, unchanged, in the next |
| CMSIS-NN's scratch arena: `cmsis_nn_context.buf` + every `*_get_buffer_size` function (P6) | Nothing to size: kernels compute over resolved payloads and land results; there is no scratch residency |
| The op-resolver registry: `micro_mutable_op_resolver.h`, the `Register_*` kernel registrations, per-op prepare/init function tables (P5) | The ported ops themselves in `core.py`, named in the model record; an op not in the ported subset is an error, not a registry miss |
| Per-target kernel trees: TFLM `kernels/{cmsis_nn,xtensa,hexagon,ceva,arc_mli,ethos_u}/`, CMSIS-NN's MVE / DSP / scalar variants of every kernel selected by `ARM_MATH_MVEI` / `ARM_MATH_DSP` preprocessor probes (P2, P3, P9) | One implementation of the ported arithmetic and kernel, over resolved payloads; field dispatch is by address across the 356 units, not by host capability |
| The flatbuffer model format runtime: `flatbuffer_conversions.cc`, the generated schema headers, model parsing in `micro_interpreter_graph.cc` (cross-reference: FlatBuffers is wave 8's own item) | The model record: a landed payload whose ops name addresses; no binary model format is parsed |
| The Make/CMake/Bazel build systems, per-target `Makefile.inc`, third-party download scripts (P8) | Nothing to build: source-only pure Python, loads identically everywhere |

## Omitted by name (no silent skips)

- **Per-MCU / per-core code, all of it** — TFLM's target trees
  (`tensorflow/lite/micro/{cortex_m_generic, cortex_m_corstone_300,
  arc_custom, arc_emsdp, ceva, chre, hexagon, xtensa, ethos_u…}`),
  its per-target kernel specialisations (`kernels/cmsis_nn/`,
  `kernels/xtensa/`, `kernels/hexagon/`, `kernels/ceva/`,
  `kernels/arc_mli/`, `kernels/ethos_u/`), and CMSIS-NN's
  MVE (Helium) and DSP-extension variants of every kernel,
  including the inline-assembly requantize path
  (`CMSIS_NN_USE_REQUANTIZE_INLINE_ASSEMBLY`). Named, not ported:
  field dispatch is by address, not by core.
- **The flatbuffer model format runtime** — model loading,
  `flatbuffer_conversions.*`, `flatbuffer_utils.*`, the generated
  schema, and TFLM's whole `micro_interpreter*` / `micro_graph`
  execution machinery built on it. FlatBuffers is wave 8's own
  conversion item; it is cross-referenced here, not duplicated.
  Consequence, stated plainly: **no stock `.tflite` model can be
  loaded by this build** (see "What is NOT claimed").
- **The reference kernels beyond the ported subset** — TFLM's
  ~100 registered ops (`kernels/*.cc`: conv, depthwise conv,
  pooling, softmax, LSTM, SVDF, elementwise, …) and CMSIS-NN's
  kernel families beyond fully-connected: `ConvolutionFunctions`
  (beyond naming), `PoolingFunctions`, `ActivationFunctions`,
  `SoftmaxFunctions`, `LSTMFunctions`, `SVDFunctions`,
  `ConcatenationFunctions`, `PadFunctions`, `ReshapeFunctions`,
  `TransposeFunctions`, and the rest of `NNSupportFunctions`. The
  requantization arithmetic they all share *is* ported; their
  accumulation loops are not, beyond the one named kernel.
- **All DSP/SIMD intrinsics** — NEON/MVE intrinsics in
  `common.h` and throughout CMSIS-NN, `__arm_*` builtins, and
  every `#pragma GCC optimize` / inline-asm block. The scalar
  integer semantics are what is ported.
- **The other quantization paths** — per-channel quantization
  beyond naming, int16 / int4 / float kernel variants
  (CMSIS-NN `*_s16`, `*_s4`, `*_f16`, `*_f32` families; TFLM's
  16x8 quantization), `TFLITE_SINGLE_ROUNDING` builds (the ported
  form is the default double-rounding branch both trees ship
  without that define), and the softmax-scaling helpers
  (`PreprocessSoftmaxScaling` and kin) that belong to the omitted
  softmax kernel.
- **Everything around the runtime** — TFLM's examples, benchmarks,
  `memory_arena_threshold_test` tooling, Python tooling
  (`python/`), signal-processing tree (`signal/`), compression
  (`compression/`), profiler, and both trees' test suites
  (CMSIS-NN's `Tests/` alone is 33,226,261 B of its clone). The
  field build carries its own checks (see
  `../reports/waves6-8/checks/check_litert_cmsis_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are
not claimed. The arithmetic in the ported routines is executed by
pure Python in this sandbox — that is the sandbox stand-in for
field execution, named as such. **No model is executed** in the
stock sense: no `.tflite` flatbuffer is parsed, no stock model
runs; `run_model` executes only this build's own op records over
this build's own landed tensors. This build does not import or
link stock TFLite Micro or CMSIS-NN anywhere, is not ABI- or
API-compatible with either (no C ABI, no `TfLiteTensor`, no
`arm_*` symbols), and performance parity with hand-tuned
per-core kernels is neither achieved nor claimed.
