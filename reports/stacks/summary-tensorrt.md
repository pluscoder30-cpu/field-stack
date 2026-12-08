# Summary — TensorRT field teardown (wave 4)

**Closed core — label first.** TensorRT's core engine library
(libnvinfer) is proprietary, is **not** in the public repository,
and was never seen, fetched, or measured. The public repo
(`NVIDIA/TensorRT`, v11.5.0.63, shallow clone `--depth 1` into
`tensorrt/`, read-only inventory) carries the open-source components
only — the repo's own README says so: the public headers declaring
the closed core's API (`include/`), the plugin library, samples,
Python bindings, and tools; the ONNX parser directory is an
uninitialised submodule whose declared surface is
`include/NvOnnxParser.h`. Every "before" number below is a number
about **that public repo**, never about the closed product — that
label travels with the numbers wherever they are quoted.

## Before / after

| | Bytes | Files |
|---|---|---|
| Public OSS repo `tensorrt/` (excl. `.git`) — open-source components only; the closed libnvinfer core is not in it | 270,318,591 | 1,919 |
| — of which `include/` (the declared API surface this conversion re-expresses) | 877,513 | 14 |
| Field build `tensorrt-field/` | 86,508 | 9 |

Shrink factor: **3,124.8×** against the public repo — *with the
label caveat in the same breath:* the repo is 91% one plugin's
per-SM kernel sources (`plugin/bertQKVToContextPlugin`,
244,691,919 B) plus tools and samples around a closed core, so the
factor measures how much public-repo surface the implemented subset
carries, nothing about the proprietary engine, whose size is closed
and unknowable from public material.

## Replaced

- `IBuilder`/`IBuilderConfig` **tactic benchmarking** — candidate
  kernels timed on the actual GPU, winners cached per device (P3 in
  its purest industrial form) → `Builder.build()`: validates the
  landed network record and lands a build record naming the
  dispatch unit set. **No tactic search: nothing is benchmarked,
  timed, fused, or selected**; the build record states that in its
  own `"tactics"` field, and the checks assert it.
- `ICudaEngine` serialized plans bound to a GPU generation (P2/P8)
  → `Engine`: build record + network record in the one address
  space, resolvable and runnable from any process.
- `IExecutionContext`/`enqueueV3` over CUDA device buffers (P1/P4/P6)
  → `ExecutionContext.execute({name: tensor})`: inputs resolved by
  256-bit field address, layers applied in record order, outputs
  landed as new payloads.
- `INetworkDefinition` as a builder-owned in-memory object → a
  landed record of named layer nodes (input, constant, elementwise,
  matrix-multiply, activation). Matrix-multiply math is done
  **locally in `tensorrt_field`** (plain Python, written out in
  `network.py`) — not imported from `openblas_field`; the package
  stands alone and the checks import only `tensorrt_field`.
- Precision modes (P5/P7-adjacent) → no modes, **no promotion
  games**: dtype carried in each payload's header (float64 subset),
  never converted or unified.

## Omitted by name

The closed libnvinfer core itself; tactic selection entirely
(timing cache included); INT8 calibration (`IInt8Calibrator`,
quantize/dequantize surface); FP16/BF16 precision surface; per-GPU
engine serialization and refit; the ONNX parser as a parser
(networks are declared as records); the whole plugin library and
plugin ABI; the layer catalogue beyond the five ported types
(convolution, pooling, attention, MoE, loops, gather, NMS, …); the
DLA surface; CUDA streams/allocators/profiling; Python bindings and
samples as such; the distributed/collective surface. Full list in
`tensorrt-field/README.md`.

## Checks — 24/24 PASS

`reports/stacks/checks/check_tensorrt_field.py` / `.output.txt` —
imports `tensorrt_field` only, every expected value hand-computed.
Covers tensor landing and 256-bit addressing, dispatch inside the
356, the hand-worked network input → matmul ([4, 5]) → bias-add
([-6, 5.5]) → relu (**[0, 5.5]**), a second run of the same context,
build-record contents (layer types in order, dispatch units, the
explicit no-tactics / no-serialization statements), a second network
shape (elementwise add → multiply → subtract → relu chain,
hand-computed **[0, 40, 60]**), sigmoid(0) = 0.5, declaration/build
validation raising (matmul inner-dim mismatch, unmarked output,
unknown tensor, missing/wrong-shape execute inputs), and the
cross-process persistence gate (engine resolved by address in a
child process, output reproduced, digest identical).

Correction on the record: first run crashed in `Builder.build` with
a KeyError — the dispatch list read each layer's address from the
re-read landed layer record, but the address is assigned at landing
and lives in the network record's layer list. Fixed by zipping the
network record's addresses with the re-read records; re-run to
24/24 on the final code. Recorded in the check script's docstring.

## Pristine verification

`find tensorrt -newer reports/stacks/.clone-marker-tensorrt -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched (read-only inventory:
headers first, then parsers/plugin/samples structure; nothing
executed, imported, built, or modified). The shared field layer in
the field build is byte-identical to the source (md5
`af47ed2880e183568b3e55eee7ac6323`).

## Not claimed

Nothing about the closed libnvinfer core's internals, which were
never seen; no field-computer/Field OS run; no actual-field
residence; no stock TensorRT interop (no serialized-plan
compatibility, no `tensorrt` Python module, no plugin ABI); no
performance claim against the closed product.
