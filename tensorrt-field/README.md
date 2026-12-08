# TensorRT — field conversion

NVIDIA's inference engine, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as payloads land, payloads resolved by
their 256-bit field address (see `tensorrt_field/field_layer.py` for
the pattern sources in his own documents: the stock-engine
conversion brief and the combined discipline, 2026-12-02/03, and the
holographic VRAM stick table, 2026-11-18).

## The label, first

**TensorRT's core engine library (libnvinfer) is closed.** It is not
in the public repository and was never seen, fetched, or measured
here. The public repo (`NVIDIA/TensorRT`, v11.5.0.63) carries only
the open-source components: the public headers that *declare* the
closed core's API (`include/`), the ONNX parser (an uninitialised
submodule in a shallow clone — its declared surface is
`include/NvOnnxParser.h`), the plugin library (`plugin/`), samples,
Python bindings, and tools. This conversion is a **surface
conversion from that public repo + public documentation**: it
re-expresses the declared inference surface (network definition →
build → execution context) and claims nothing about the closed
core's internals.

## Honest starting point

TensorRT's signature silicon assumption is the **tactic search**:
`IBuilder` benchmarks candidate kernels ("tactics") on the actual
GPU, keeps the winners in a timing cache, and serializes them into
an engine bound to that GPU generation — the same network rebuilt on
a different GPU is a different artifact. Execution then runs through
a CUDA context over device buffers whose addresses are GPU pointers.
Around that sit the precision machinery (FP16, and INT8 with a
calibration step that runs representative data through the network)
and the DLA surface for NVIDIA's deep-learning accelerators.

The field conversion keeps the flow's shape and removes the silicon
from every step, in **pure Python stdlib**:

- A **network definition is a landed record of named layer nodes**.
  Each node lands as its own payload as it is added; the network
  record lands last, naming the nodes in order. Ported layer set:
  input, constant, elementwise (add/subtract/multiply/divide),
  matrix-multiply, activation (relu/sigmoid/tanh/identity).
- **"Build" validates the record and lands a build record** naming
  the dispatch unit set — one dispatch resolution per layer address
  across the 356-unit constitution. **There is no tactic search:
  nothing is benchmarked, timed, fused, or selected.** The build
  record says so in its own fields (`"tactics": "none — …"`,
  `"serialization": "none — …"`), and the checks assert it.
- An **execution context** resolves input payloads by address,
  applies the layers in record order, and lands the outputs as new
  payloads. The engine is the build record plus the network record:
  it is not bound to any device, and a fresh process can resolve it
  by address and run it (the checks' persistence gate does exactly
  that).

The matrix-multiply math is done **locally in this package** (plain
Python loops in `tensorrt_field/network.py`) — deliberately *not*
imported from `openblas_field`, so this package stands alone and the
checks import only `tensorrt_field`.

## Replaced

| Stock piece (declared in `include/`, OSS repo) | Field replacement |
|---|---|
| `IBuilder` / `IBuilderConfig` tactic benchmarking + timing cache — candidate kernels timed on the actual GPU, winners cached per device (P3, purest industrial form) | `Builder.build()`: validates the landed network record and lands a build record naming the dispatch unit set. No candidates, no timing, no cache — there is nothing to select between, one implementation per op |
| `ICudaEngine` — the serialized plan, bound to the GPU generation it was built on (P2, P8) | `Engine`: the build record + network record in the one address space, resolvable and runnable from any process; no per-device artifact exists |
| Per-SM compiled kernel copies the tactics choose among — e.g. `plugin/bertQKVToContextPlugin`'s fused-attention kernels as separate `.sm87/.sm90/.sm100/.sm120.cpp` sources (P2, P9) | One implementation per layer op in `network.py`, computed over resolved payloads |
| `IExecutionContext` + `enqueueV3` on a CUDA stream, tensors bound by device-buffer address (`setTensorAddress`) (P1, P4, P6) | `ExecutionContext.execute({name: tensor})`: inputs resolved by their 256-bit field address, layers applied in record order, outputs landed as new payloads |
| Host/GPU interrogation at build and load (CUDA version, compute capability, GPU count/name) (P3, P8) | Nothing to probe: the constitution is declared (356 units) in the shared field layer; the field build is pure Python and loads identically everywhere |
| Precision modes FP32/FP16/INT8 selected per network/layer, with type conversion inserted by the builder (P5, P7-adjacent) | No precision modes and **no promotion games**: dtype is carried in each payload's own header (ported subset: float64), read by the ops, never converted or unified. FP16/INT8 calibration machinery is named and omitted below, not imitated |
| `INetworkDefinition` as an in-memory object owned by a builder | `NetworkDefinition`: the definition itself is a landed, persistent record of named layer nodes |

## Omitted by name (no silent skips)

- **The closed libnvinfer core itself** — the builder, optimizer,
  tactic implementations, kernel library, fusion passes, and runtime
  inside the proprietary library. Never seen; nothing about its
  internals is ported, described, or claimed.
- **Tactic selection, entirely** — candidate-kernel benchmarking,
  the timing cache (`ITimingCache`, `sampleEditableTimingCache`),
  builder config tactic sources, and per-device plan reuse. The
  field build has no candidate set to search.
- **INT8 calibration** — `IInt8Calibrator` and the whole calibration
  flow (representative-data passes, calibration cache, entropy/minmax
  calibrators), and with it the quantize/dequantize layer surface in
  the ported set's place (`addQuantize`/`addDequantize`,
  `addDynamicQuantize`). Named and omitted, not imitated.
- **FP16 / BF16 precision surface** — half-precision modes and the
  strongly-typed network precision machinery beyond the ported
  float64 payloads.
- **Per-GPU engine serialization** — `serialize()` /
  `IHostMemory` plans, engine refit (`engine_refit_onnx_bidaf`),
  version-compatible and hardware-compatible plan modes: an engine
  bound to silicon is the thing being replaced, so its formats have
  no field equivalent.
- **The ONNX parser as a parser** — `parsers/` / `NvOnnxParser.h`
  and the onnx-graphsurgeon / Polygraphy tooling under `tools/`.
  In the field build networks are **declared as records** through
  `NetworkDefinition`; no file format is parsed.
- **Plugins beyond the ported layer set** — the whole `plugin/`
  library (483 files, ~247 MB: BERT fused attention, EfficientNMS,
  deformable convolution, FasterRCNN pieces, …) and the plugin
  interfaces (`NvInferPlugin.h`, IPluginV3, the plugin registry and
  its CUDA kernels). A field network uses the registered layer ops;
  there is no plugin ABI.
- **The layer catalogue beyond the ported set** — convolution /
  deconvolution, pooling, normalization, attention, MoE, loops and
  conditionals, gather/scatter, NMS, KV-cache update, and the rest of
  `INetworkDefinition`'s `add*` surface (60+ layer types declared in
  `NvInfer.h`). The ported set (input, constant, elementwise,
  matrix-multiply, activation) is representative, not complete.
- **The DLA surface** — `DLACore`, DLA device types, GPU-fallback
  layer assignment: a second silicon target with its own tactic and
  memory rules; no field equivalent.
- **CUDA execution machinery** — CUDA streams and events, the
  allocator interfaces (`IGpuAllocator`), device-buffer binding,
  enqueue variants, profiling (`IProfiler`, layer-info export),
  and the safety/automotive runtime variants (`trtSafeExec`,
  `sampleSafeMNIST`).
- **The Python bindings and samples as bindings/samples** —
  `python/` (pybind wrappers over the closed core) and `samples/`
  (231 files demonstrating the closed core, incl. `trtexec`): the
  field build is a fresh pure-Python surface, not a wrapper; its own
  checks live in `../reports/stacks/checks/check_tensorrt_field.py`.
- **Multi-device / collective surface** — `addDistCollective`,
  distributed execution samples: dispatch is by address across the
  356 units, not across GPU ranks (P10).

## What is NOT claimed

Nothing about the closed libnvinfer core's internals — it was never
seen, and this build neither replicates nor describes them. The
field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
arithmetic in the ported layers is executed by pure Python in this
sandbox — that is the sandbox stand-in for field execution, named as
such. This build does not import, link, or interoperate with stock
TensorRT (no serialized-plan compatibility, no `tensorrt` Python
module, no plugin ABI), and no performance claim is made against
the closed product — least of all against its tactic-optimized
kernels, whose selection machinery is precisely what was removed.
