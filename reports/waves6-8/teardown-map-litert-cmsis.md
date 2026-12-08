# Teardown map — LiteRT Micro + CMSIS-NN (wave 7, field layer v2)

ONE combined item, TWO pristine sources:

- `tflite-micro/` — shallow clone of
  `https://github.com/tensorflow/tflite-micro`, HEAD
  `c30ea54c20a5ca2c0ac5d43280c61ceef78e7fb0`.
  28,391,735 bytes / 1,822 files excluding `.git`.
- `cmsis-nn/` — shallow clone of
  `https://github.com/ARM-software/CMSIS-NN`, HEAD
  `8c66eb18f672647588ddb72c0185f94f4f895bea`.
  35,941,831 bytes / 4,306 files excluding `.git`.
- **Combined before: 64,333,566 bytes / 6,128 files.**

Read-only: never executed, imported, or built (an execution-risk
notice fired on the clone results; work proceeded read-only on
Chris's recorded authorization, 2026-12-07 18:23 MST — see the
summary's process notes). Patterns from
`reports/stacks/silicon-pattern-catalogue.md` (P1–P10 + P11–P24).

## The headline pattern — the tensor arena

- **P6 — local-memory allocators and residency, in its purest
  shipped form.** File-level evidence (all TFLM):
  - `tensorflow/lite/micro/micro_interpreter.h` — the interpreter
    is constructed over a caller-supplied `uint8_t* tensor_arena`
    + `tensor_arena_size`; `AllocateTensors()` carves it;
    `arena_used_bytes()` reports the carve.
  - `tensorflow/lite/micro/micro_allocator.cc` — persistent vs
    non-persistent allocations out of the one block; tensors get
    `allocation_type = kTfLiteArenaRw` and a data pointer INTO the
    arena.
  - `tensorflow/lite/micro/arena_allocator/` —
    `single_arena_buffer_allocator.*`,
    `persistent_arena_buffer_allocator.*`,
    `non_persistent_arena_buffer_allocator.*`,
    `recording_single_arena_buffer_allocator.*`: one block, a head
    and a tail, bump allocation, no general free.
  - `tensorflow/lite/micro/memory_planner/greedy_memory_planner.*`
    — `AddBuffer(size, first_time_used, last_time_used)`: every
    buffer's placement is decided at init from its lifetime
    interval, so non-overlapping lifetimes REUSE the same bytes.
  - `tensorflow/lite/micro/micro_arena_constants.h` — the whole
    arena aligned to 16 bytes for SIMD.
  - CMSIS-NN's second arena: `cmsis_nn_context.buf`, the scratch
    buffer kernels require (e.g.
    `Source/FullyConnectedFunctions/arm_fully_connected_s8.c`
    reads its `kernel_sum` out of `ctx->buf`), sized by the
    `*_get_buffer_size` family in `Include/arm_nnfunctions.h`.
  **Field disposition:** replaced head-on. There is no arena:
  tensors land as payloads and are resolved by address; a tensor's
  identity is its 256-bit address, never an offset; lifetimes
  cannot share memory because there is no block to share; there
  is no scratch residency to size. See
  `litert-cmsis-field/README.md` and `litert_cmsis_field/core.py`.

- **Candidate P-new: the planned static arena (placement as an
  init-time plan).** Argued DISTINCT from P6, for the coordinator
  to judge. P6 as catalogued covers allocators and residency —
  machinery that still *allocates*: musl's malloc, OpenBLAS's
  `memory.c`, and the waves 1–5 stacks' buffer managers all decide
  placement at runtime, per request. The arena abolishes that:
  placement is computed ONCE, before the first inference, by a
  lifetime planner over the whole model; at runtime there is no
  allocation call in the tensor path at all, and a tensor is not
  a thing that was allocated — it is a (offset, size, lifetime)
  triple in a plan, with its data living wherever the plan put
  it. The failure mode is also the plan's: a model that doesn't
  fit fails at `AllocateTensors()`, not at a malloc. That is a
  different data model from P6's runtime residency, in the same
  way P21 (length-by-terminator) was a different data model from
  the allocator it rode on. If the coordinator disagrees, the
  fallback filing is "P6, purest form" — the evidence above stands
  either way, and the field disposition (no arena at all) is the
  same under both filings.

## Other patterns carried

- **P2 — same op per silicon target.** TFLM
  `tensorflow/lite/micro/kernels/{cmsis_nn,xtensa,hexagon,ceva,
  arc_mli,ethos_u}/` — the same kernels re-implemented per target
  (xtensa alone 615,172 B, cmsis_nn 217,924 B); CMSIS-NN keeps
  MVE / DSP / scalar variants of single kernels inside one file
  behind `#if defined(ARM_MATH_MVEI)` / `ARM_MATH_DSP` (e.g.
  `Source/NNSupportFunctions/arm_nn_vec_mat_mult_t_s8.c`, three
  bodies for one function). **Disposition:** one implementation
  of the ported arithmetic and kernel, over resolved payloads.
- **P9 — vendor HAL swapping.** TFLM's `kernels/cmsis_nn/` is a
  delegate layer: the same op surface re-pointed at Arm's library
  (and likewise `ethos_u/` at the Ethos-U driver). **Disposition:**
  omitted by name; there is no vendor layer under the field build.
- **P5 — dtype/kernel registries.** `micro_mutable_op_resolver.h`
  + the `Register_*` tables (op → init/prepare/invoke function
  pointers, per dtype); CMSIS-NN's per-dtype function families
  (`*_s8`, `*_s16`, `*_s4`, `*_f16`, `*_f32` as separate symbols).
  **Disposition:** the ported ops are named functions in
  `core.py`; dtype lives in each tensor's header record.
- **P3 / P8 — host probing & per-arch packaging.** CMSIS-NN's
  preprocessor capability probes (`ARM_MATH_MVEI`, `ARM_MATH_DSP`,
  compiler guards) choose kernel bodies at build time; TFLM's
  per-target `Makefile.inc` / Bazel target trees and third-party
  download scripts do the same at packaging time. **Disposition:**
  no build step; pure Python, identical everywhere; the
  constitution is declared (356 units) in the shared layer.
- **P1 — placement (weak form).** No device dispatch — there is
  only the one MCU — but the arena IS a placement regime: every
  tensor's execution locality is its arena offset, and CMSIS-NN
  kernels are placed by core capability. **Disposition:** field
  dispatch is by address across the 356 units.
- **P7 — inverted, and worth recording as such.** Stock ML stacks
  promote types; this pair does the opposite as a design rule:
  everything is pinned to int8/int32 by the quantization record
  and NO promotion is permitted anywhere in the kernel path (that
  is the point of the requantization pipeline). The field port
  keeps the pin: dtype is in the header, the arithmetic is int32
  throughout, and a dtype mismatch is an error.
- **P4 / P10 — not carried in any material form.** No host↔device
  transfer engine (the model and its arena are already on the one
  device; model *delivery* is the flatbuffer file, cross-referenced
  to wave 8), and no thread topology (both trees are
  single-threaded by design). Recorded as absent, not forced.

## Ported surface (evidence → field)

| Stock source | Field |
|---|---|
| TFLM `tensorflow/lite/micro/kernels/internal/quantization_util.cc` `QuantizeMultiplier` (frexp path) | `core.py` `quantize_multiplier` / `quantize_multiplier_smaller_than_one_exp` |
| TFLM `tensorflow/lite/micro/kernels/internal/fixedpoint.h` `SaturatingRoundingDoublingHighMul` (int32 form, lines 328–338) | `core.py` `doubling_high_mul` |
| CMSIS-NN `Include/arm_nnsupportfunctions.h` `arm_nn_doubling_high_mult_no_sat`, `arm_nn_divide_by_power_of_two`, `arm_nn_requantize` (default branch), `LEFT_SHIFT`/`RIGHT_SHIFT` macros | `core.py` `doubling_high_mul_no_sat`, `rounding_divide_by_power_of_two`, `requantize` |
| TFLM `tensorflow/lite/micro/kernels/internal/common.h` `MultiplyByQuantizedMultiplierSmallerThanOneExp` (double-rounding form) | `core.py` `multiply_by_quantized_multiplier_smaller_than_one_exp` — checked to agree with `requantize` digit for digit |
| CMSIS-NN `Source/FullyConnectedFunctions/arm_fully_connected_s8.c` + `Source/NNSupportFunctions/arm_nn_vec_mat_mult_t_s8.c` (scalar semantics, rhs_offset = 0) | `core.py` `fully_connected` over tensor addresses |
| TFLM's interpreter model (tensors + ops; `micro_interpreter.*`, `micro_allocator.*`) minus the arena and the flatbuffer runtime | `core.py` `land_tensor` / `land_bias` / `land_model` / `run_model`: ops over addresses, results landed as new payloads |

## Omitted by name (headline)

Per-MCU/per-core code (Xtensa, Ethos-U, Hexagon, CEVA, ARC,
Cortex-M target trees and MVE/DSP kernel variants beyond naming);
the flatbuffer model format runtime (wave-8 FlatBuffers
cross-reference); the reference kernels beyond the ported subset
(TFLM's ~100 ops; CMSIS-NN's convolution, pooling, activation,
softmax, LSTM, SVDF, concatenation, pad, reshape, transpose
families beyond naming); all DSP/SIMD intrinsics and inline
assembly; per-channel / int16 / int4 / float quantization paths;
both trees' examples, benchmarks, tooling, and test suites. Full
list in `litert-cmsis-field/README.md`.
