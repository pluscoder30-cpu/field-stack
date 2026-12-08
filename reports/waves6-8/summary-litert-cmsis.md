# Summary — LiteRT Micro + CMSIS-NN field teardown (wave 7, ONE combined item)

Sources (two pristine trees, shallow clones `--depth 1`,
read-only — never executed, imported, or built):

- `https://github.com/tensorflow/tflite-micro` → `tflite-micro/`,
  HEAD `c30ea54c20a5ca2c0ac5d43280c61ceef78e7fb0`
- `https://github.com/ARM-software/CMSIS-NN` → `cmsis-nn/`,
  HEAD `8c66eb18f672647588ddb72c0185f94f4f895bea`

(HEADs read from the clones' `.git/HEAD` ref files as text; no git
command was run inside either tree.)

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `tflite-micro/` (working tree excl. `.git`) | 28,391,735 | 1,822 |
| Stock clone `cmsis-nn/` (working tree excl. `.git`) | 35,941,831 | 4,306 |
| **Combined before** | **64,333,566** | **6,128** |
| Field build `litert-cmsis-field/` | 44,235 | 4 |

Shrink factor: **1,454×** — stated plainly: most of the combined
weight was never the inference model. CMSIS-NN's `Tests/` alone is
33,226,261 B of its 35,941,831 B; TFLM carries per-target kernel
trees (xtensa 615,172 B, cmsis_nn 217,924 B, hexagon, ceva,
arc_mli, ethos_u), ~100 reference kernels, examples, and the
flatbuffer runtime. What the field build carries is the shared
portable core: the requantization arithmetic both trees are built
on, one int8 kernel, and the tensor/model model with the arena
removed.

## The headline replacement — the tensor arena

TFLite Micro's whole memory model is one static arena carved up
at `AllocateTensors()` time by a greedy lifetime planner: a tensor
IS its offset, and non-overlapping lifetimes share the same bytes
(P6 in its purest shipped form; the teardown map argues it as
**candidate P-new: the planned static arena** — placement computed
once as an init-time plan, with no runtime allocation left in the
tensor path at all — and gives the "P6, purest form" fallback
filing if the coordinator disagrees). CMSIS-NN adds a second
arena of the same kind, the `cmsis_nn_context.buf` scratch
buffer. In the field build there is no arena: tensors are landed
payloads resolved by address, ops name addresses, results land as
new payloads, and there is no allocation step to size or fail.

## Ported surface

- `quantize_multiplier` — TFLM `QuantizeMultiplier`: the real
  multiplier decomposed to a Q0.31 quantized multiplier in
  [2^30, 2^31) (significand in [0.5, 1)) plus shift, frexp path,
  including the stock (0, 0) flush for a zero/tiny multiplier,
  kept as a payload value.
- `doubling_high_mul` (TFLM `SaturatingRoundingDoublingHighMul`,
  incl. the INT32_MIN×INT32_MIN → INT32_MAX saturation),
  `doubling_high_mul_no_sat` (CMSIS-NN's twin, the one its
  requantize calls), `rounding_divide_by_power_of_two`
  (CMSIS-NN `arm_nn_divide_by_power_of_two` = TFLM
  `RoundingDivideByPOT`).
- Both composed signatures: CMSIS-NN `requantize`
  (`arm_nn_requantize`, default double-rounding branch) and TFLM
  `multiply_by_quantized_multiplier_smaller_than_one_exp` —
  checked to agree digit for digit (100 → 38 through the worked
  0.375 decomposition; −13 → −5).
- One kernel: int8 fully-connected (`arm_fully_connected_s8` /
  `arm_nn_vec_mat_mult_t_s8` scalar semantics) over tensor
  addresses, plus a standalone requantize op, and models as
  landed op records (`land_model` / `run_model`).

## Omitted by name (headline)

Per-MCU/per-core code (Xtensa, Ethos-U, Hexagon, CEVA, ARC,
Cortex-M target trees; CMSIS-NN MVE/DSP variants and the inline-
assembly requantize path); the flatbuffer model format runtime
(FlatBuffers is wave 8's own item — cross-referenced, not
duplicated; consequence: no stock `.tflite` model can be loaded);
the reference kernels beyond the ported subset (TFLM's ~100 ops;
CMSIS-NN's convolution, pooling, activation, softmax, LSTM, SVDF,
concatenation, pad, reshape, transpose families); all DSP/SIMD
intrinsics; per-channel / int16 / int4 / float quantization paths
and single-rounding builds. Full list in
`litert-cmsis-field/README.md`.

## Checks — 30/30 PASS

`reports/waves6-8/checks/check_litert_cmsis_field.py`
(+ `.output.txt`) — pure stdlib + `litert_cmsis_field` only,
hand-computed expectations with the requantization example worked
digit by digit in the comments (0.375 → (1610612736, −1);
requantize(100) through stages 75 → 38 against the real-number
37.5 → 38). Covers the decomposition, both doubling-high forms
and their one saturation corner, the rounding divide, both
requantize signatures agreeing, tensor landing with no arena
offset in the record, the fully-connected kernel ([5, 24] and the
127 clamp), a two-op model record run over addresses, dynamic
addressing (`verify_address`), dispatch in the 356, waveform
round-trip with no zero phase, coherence 1.0 ≥ 0.5618, and the
cross-process persistence gate.

Correction on the record: first run passed all 22 checks it
reached, then the CHECK script itself crashed — it fed the model
record's sequencing token `"prev"` to `verify_address` as if it
were an address. Fixed in the check script (the token is skipped;
every real address in the record is still verified); no
expectation changed, no field code changed. Re-run: 30/30,
recorded in the check script's docstring.

## Process notes

- An execution-risk notice fired on the clone results in this
  session. Per the task's recorded authorization (Chris Ayotte's
  direct go, 2026-12-07 18:23 MST, plus prior tree-wide
  approvals), work proceeded READ-ONLY on the pristine trees, as
  waves 1–6 did: text reads, directory listings, and byte/file
  counts only — nothing executed, imported, built, or run from
  either clone, and no git command run inside them (HEADs were
  read from `.git/HEAD` ref files as text).
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `litert-cmsis-field/litert_cmsis_field/field_layer.py`.
- `__pycache__` / `.field_store` from the check runs were
  removed; the field build as measured is the 4 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock interop; **no model is executed** —
no `.tflite` flatbuffer is parsed and no stock model runs;
`run_model` executes only this build's own op records over its
own landed tensors, and the README says so in those words.
