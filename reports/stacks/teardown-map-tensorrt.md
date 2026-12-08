# Teardown map — TensorRT (pristine clone, read-only inventory)

Clone source: `https://github.com/NVIDIA/TensorRT` (shallow clone,
`--depth 1`), version `11.5.0.63` (repo `VERSION` file).
Clone: `tensorrt/` — 270,318,591 bytes / 1,919 files (working tree
excl. `.git`). Untouched: verified at the end of the wave (see
summary).

**The label, attached to every number above and below: this repo is
TensorRT's open-source components only.** The repo's own README
says so: "This repository contains the Open Source Software (OSS)
components of NVIDIA TensorRT." The core engine library —
**libnvinfer, the builder/optimizer/runtime itself — is closed, is
not in this repo, and was never seen, fetched, or measured.** What
the repo declares of the core is its public API surface in
`include/`; everything else here (plugins, samples, tools) is code
that runs *against* that closed core.

## Inventory

| Part | Size | Files | What it is |
|---|---|---|---|
| `include/` | 877,513 B | 14 | The declared API of the closed core: `NvInfer.h` (builder `IBuilder`/`IBuilderConfig`, `INetworkDefinition` with 60+ `add*` layer methods, `ICudaEngine`), `NvInferRuntime.h` (`createInferRuntime`, `IExecutionContext`, `enqueueV3`), `NvInferPlugin*.h` (plugin interfaces/registry), `NvOnnxParser.h` / `NvOnnxConfig.h` (ONNX parser surface), `NvInferVersion.h`, `include/impl/` |
| `plugin/` | 246,941,240 B | 483 | The open-source plugin library: per-plugin CUDA sources (BERT fused attention, EfficientNMS, deformable conv, FasterRCNN, normalizations, …). Dominated by `bertQKVToContextPlugin` (244,691,919 B) — fused-attention kernels written out per SM generation (`.sm87/.sm90/.sm100/.sm120.cpp`) |
| `tools/` | 14,879,409 B | 997 | Polygraphy (11,473,860 B), onnx-graphsurgeon, pytorch-/tensorflow-quantization — tooling around engines and quantized models |
| `samples/` | 2,754,674 B | 231 | Samples against the closed core: `trtexec` (the benchmarking CLI), `sampleOnnxMNIST`, `sampleEditableTimingCache`, `sampleCudla` (DLA), safety samples (`trtSafeExec`, `sampleSafeMNIST`), Python samples |
| `demo/` | 1,294,431 B | 10 | Demo applications |
| `python/` | 1,130,423 B | 57 | Python bindings (pybind) over the closed core |
| `quickstart/` | 836,729 B | 27 | Intro notebooks/scripts |
| `documents/` | 226,494 B | 5 | Import-workflow and supported-model docs |
| `parsers/` | 155,191 B | 5 | Parser common code only — `parsers/onnx` is a git **submodule** (onnx-tensorrt), empty in this clone; the parser's declared surface is `include/NvOnnxParser.h` |
| `cmake/`, `scripts/`, `shared/`, `third_party/` | ~266 KB | 36 | Build machinery; `third_party/protobuf` and `third_party/cub` are also uninitialised submodules |

## Silicon assumptions, with file-level evidence

- **Tactic benchmarking (the signature assumption).** The builder
  does not pick kernels from a table: it *runs* candidate kernels
  ("tactics") on the actual GPU, times them, caches the winners
  (`ITimingCache`; `samples/sampleEditableTimingCache`), and bakes
  them into the plan. `IBuilderConfig` (51 mentions in `NvInfer.h`
  alone) is largely the surface for steering that search. This is
  **P3 in its purest industrial form** — host probing by execution.
- **Per-GPU serialized engines.** `buildSerializedNetwork` /
  `ICudaEngine::serialize()` produce a plan bound to the GPU
  generation and TensorRT version that built it (**P2/P8**); the
  plugin tree shows the same assumption at source level — one fused
  attention kernel per SM generation (sm87/sm90/sm100/sm120).
- **CUDA execution.** `IExecutionContext::enqueueV3`, tensors bound
  by device-buffer address, CUDA streams/allocators in the runtime
  headers (**P1/P4/P6**).
- **Precision machinery.** FP16/BF16 modes and INT8 with a
  calibration step (`IInt8Calibrator` in `NvInfer.h`; quantization
  tools under `tools/`) — precision is a build-time property imposed
  on the network (**P5, P7-adjacent**: heterogeneous payloads forced
  into the network's chosen precision; named honestly as adjacent —
  the field build does no promotion and no calibration, it omits
  the machinery).
- **DLA as a second silicon target**, with its own core selection
  and GPU-fallback rules (`DLACore` across the runtime headers;
  `samples/sampleCudla`) (**P1/P2**).
- **Plugin registry dispatch** — layer behaviour resolved through a
  registry of compiled CUDA plugins keyed by name/version
  (**P5/P9**).
- **Topology/process binding** in the distributed surface
  (`addDistCollective`, `sampleDistCollective`) (**P10**).

## Honest thickness note

This is the inverse of the oneMKL situation and thicker than numpy:
the thing being converted is **not in the room**. The repo is a
declared API (877 KB of headers), a plugin library written against
it, and samples/tools around it — the engine those all serve is
closed. So the field conversion cannot port TensorRT's internals
and does not pretend to: it re-expresses the *declared inference
surface* — network definition as a landed record, build as a
dispatch record with **no tactic search**, execution as registered
ops over resolved payloads — and omits the closed core by name as
its first omission. Thickness of what *is* converted is the surface
itself: five layer types of the 60+ declared, float64 only.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `tensorrt-field/README.md`.
