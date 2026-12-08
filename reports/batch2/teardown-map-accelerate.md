# Teardown map — accelerate (pristine clone, read-only inventory)

Clone: `accelerate/` — source https://github.com/huggingface/accelerate —
4,159,831 bytes / 361 files (working tree excl. `.git`). Read-only
inventory only: never modified, executed, or imported.

## Silicon-bound parts, inventoried

All sizes are bytes of the file in `src/accelerate/` unless noted.

| Part | Size | What binds it to silicon |
|---|---|---|
| `accelerator.py` — the `Accelerator` class | 193,011 | `prepare()`/`prepare_model()` move torch models, optimizers and dataloaders onto a `torch.device`; wraps models in DDP / DeepSpeed / FSDP / Megatron engines; `gather`, mixed-precision autocast and grad-scaling are all device/distributed operations |
| `state.py` — `PartialState` / `AcceleratorState` | 56,979 | Holds `self.device` (a `torch.device`, settable via `ACCELERATE_TORCH_DEVICE`); detects the distributed environment (multi-GPU / MLU / SDAA / MUSA / NPU / XPU / CPU) and calls per-accelerator `set_device` |
| `utils/dataclasses.py` — `DistributedType` and the plugin configs | 152,879 | The enum of silicon distributed backends (MULTI_GPU, MULTI_CPU, XLA/TPU, DeepSpeed, FSDP, Megatron-LM, SageMaker…) plus `DeepSpeedPlugin`, `FullyShardedDataParallelPlugin`, `MegatronLMPlugin`, `TorchDynamoPlugin` etc. — configuration for device-parallel runtimes |
| `utils/modeling.py` — device maps | 95,244 | `infer_auto_device_map`, `get_balanced_memory`, `get_max_memory`, `clean_device_map`, `check_tied_parameters_on_same_device`, `set_module_tensor_to_device`: assigns each module to a numbered/named torch device under per-GPU memory budgets, probing free GPU memory (`get_accelerator_free_memory`) |
| `big_modeling.py` — `dispatch_model`, offload, meta-device init | 39,519 | `dispatch_model` places a model's modules across devices per a device map; `cpu_offload` / `disk_offload` shuttle weights host RAM ↔ GPU ↔ disk; `init_on_device` / `init_empty_weights` build tensors on a named device or the meta device |
| `hooks.py` — `AlignDevicesHook` and friends | 34,802 | Forward hooks whose job is moving inputs/weights between devices at execution time so each module runs on its assigned device (`attach_align_device_hook`, `_onload_weights` / `_offload_weights`) |
| `utils/offload.py` — offloaded-weight index | 8,351 | The disk-offload index: weights evicted from GPU/host to a folder on disk and reloaded per module — a hierarchy-of-silicon-memory mechanism |
| `utils/deepspeed.py` | 14,796 | DeepSpeed integration: builds DeepSpeed configs/engines over torch.distributed process groups on GPUs |
| `utils/fsdp_utils.py` | 50,855 | FSDP / FSDP2 integration: sharding parameters across GPU ranks, mixed-precision and CPU-offload policies per rank |
| `utils/megatron_lm.py` | 50,456 | Megatron-LM integration: tensor/pipeline/context parallelism across GPU ranks |
| `utils/launch.py` + `launchers.py` + `commands/launch.py` (+ the rest of `commands/`, 188,779 total) | 37,577 + 15,000 + 56,667 | The launchers: spawn one process per GPU/process group (`torch.distributed` elastic launch, DeepSpeed launcher, SageMaker, TPU), set `CUDA_VISIBLE_DEVICES`-style environment, and run `accelerate launch` / `accelerate config` CLIs that interrogate the machine's accelerators |
| `utils/imports.py` + `utils/environment.py` | 18,851 + 17,851 | Hardware detection: CUDA/ROCm/HIP/MPS/XPU/MLU/NPU availability probes, `nvidia-smi` GPU count/name/driver queries, CUDA P2P/IB and FP8 capability checks |
| `utils/memory.py` + `memory_utils.py` | 5,832 + 862 | GPU memory release/measurement (`torch.cuda` memory clearing and peak-memory tracking) |
| `data_loader.py` | 66,785 | Distributed dataloader sharding: splits batches across process ranks, device placement of batches, RNG synchronisation across ranks |
| `parallelism_config.py` | 17,751 | Tensor/pipeline/context/data parallelism layouts across devices and ranks |
| `checkpointing.py` | 14,324 | Saves/loads per-rank training state (model, optimizer, RNG per device) into checkpoint folders |
| `utils/operations.py`, `utils/bnb.py`, `utils/ao.py`, `utils/transformer_engine.py`, `utils/torch_xla.py`, `tracking.py`, `optimizer.py`, `scheduler.py`, `local_sgd.py` | ~36,127 + small modules | Gather/scatter across ranks, bitsandbytes/AO/TransformerEngine device kernels, XLA/TPU device handling, experiment tracking, device-aware optimizer/scheduler wrappers |

## Not silicon-bound (the portable core)

Very little. The genuinely hardware-free logic is the *shape* of the
placement problem inside `utils/modeling.py`: given named modules and
their sizes, decide where each one goes, keep tied parameters together,
and clean a placement map by grouping submodules that share a
destination. Everything that executes that decision — devices, budgets
probed from real GPUs, hooks moving tensors — is silicon.

## Honest note on thickness

**accelerate's silicon layer is thick — the opposite end from
safetensors.** safetensors was a file format with device bindings around
it; accelerate *is* a device library: its central objects are a
`torch.device`, a distributed backend, a per-GPU memory budget, and a
process launcher. Strip the silicon and most of the package goes with
it. What survives conversion is its placement core — named payloads,
their sizes, tied-payload grouping, and a placement map — re-expressed
as field addresses and dispatch across the 356 units. The field build
is therefore a placement layer, not a training runtime, and its README
says so.

## Disposition

Every part above is either replaced in `accelerate-field/` or omitted
by name there — full table in `accelerate-field/README.md`.
