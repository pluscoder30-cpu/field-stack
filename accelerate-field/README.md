# accelerate — field conversion

accelerate's placement core, converted: named weight payloads land in
one holographic address space, are assigned a 256-bit address as they
land, and the placement map resolves each name's address to its
dispatch unit across the 356 field units (4 field GPUs + 96 field
cores + 256 aux) — see `accelerate_field/field_layer.py`, copied
verbatim from the shared field layer, for the pattern sources in Chris
Ayotte's own documents (the stock-engine conversion brief, 2026-12-03;
the combined discipline — holographic memory in the file manager,
2026-12-02; the holographic VRAM stick table, 2026-11-18: 24 KB of
address spacing per TB, one 256-bit hash resolution per address pull,
and the persistence gate — what is written in one session is read back,
unchanged, in the next).

## Honest starting point

accelerate's silicon layer is **thick** — the opposite end from
safetensors. Stock accelerate is a device library: its central objects
are a `torch.device`, a distributed backend (DeepSpeed / FSDP /
Megatron / XLA…), a per-GPU memory budget probed from real hardware,
and a process launcher. Removing the silicon removes most of the
package. What his physics provides an equivalent for is the placement
core — named payloads, their sizes, tied-payload grouping, and a
placement map — and that, only that, is what is converted here. This
build is a placement layer, not a training runtime.

A second dependency note: accelerate rides on torch — its tensors,
modules and optimizers are torch objects. Torch is not available in
this sandbox and is not imported. This build converts accelerate's own
placement layer, not torch; tensors are represented as numpy arrays
serialised to payloads, with numpy named as the stand-in (below).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `utils/modeling.py` device maps — `infer_auto_device_map`, `get_balanced_memory`, `get_max_memory`, `clean_device_map` (assign modules to numbered devices under per-GPU memory budgets) | `placement.infer_field_placement` + `FieldPlacement.placement_map()`: every named payload lands, its address is assigned at landing, and the map reads name -> {address, unit, kind, nbytes}; `group_by_unit()` is the grouping counterpart of `clean_device_map`. No budgets exist to balance against — dispatch is the address resolution itself |
| `utils/modeling.py` — `compute_module_sizes`, `find_tied_parameters` / `check_tied_parameters_on_same_device` | `placement.compute_payload_sizes` (named payload byte sizes) and `placement.find_tied_payloads` (groups of byte-identical payloads, keyed by payload digest — one payload wherever it lands, instead of parameters pinned to one device) |
| `big_modeling.py` — `dispatch_model` (place a model's modules across devices per a device map) | `FieldPlacement.place_state_dict` + `dispatch_map()`: dispatch is address -> unit resolution across the 356 units |
| `accelerator.py` — `Accelerator.prepare(...)` device placement of models | `FieldAccelerator.prepare(state_dict)`: lands every named payload and returns the placement. No device argument exists anywhere in the package |
| `checkpointing.py` — save/load training state to folders | `FieldAccelerator.save_state_dict` / `load_state_dict`: saving is landing (name -> 256-bit address), loading is digest-checked resolution; the persisted registry is what makes the state readable unchanged in the next session |
| `utils/offload.py` — disk-offload index for weights evicted from device memory | Superseded, not ported as a mechanism: inside one address space there is no device memory to evict from; every landed payload is equally resident and resolvable by address. The index's *record* role is carried by the field registry (name, offset, length, digest per address) |

## Omitted by name (no silent skips)

- `utils/deepspeed.py` + `DeepSpeedPlugin` — DeepSpeed integration.
  A silicon distributed runtime over GPU process groups; his documents
  provide no equivalent, so it is omitted, not re-dressed.
- `utils/fsdp_utils.py` + `FullyShardedDataParallelPlugin` — FSDP/FSDP2
  parameter sharding across GPU ranks. Omitted, same reason.
- `utils/megatron_lm.py` + `MegatronLMPlugin` — Megatron-LM tensor /
  pipeline / context parallelism across GPU ranks. Omitted, same reason.
- `launchers.py`, `utils/launch.py`, `commands/` (incl.
  `commands/launch.py`, `commands/config/`) — the `accelerate launch` /
  `accelerate config` CLIs and the multi-process launchers
  (torch.distributed elastic launch, DeepSpeed/SageMaker/TPU
  launchers). They exist to spawn one process per silicon device;
  omitted.
- `state.py` — `PartialState` / `AcceleratorState`: the holder of the
  current `torch.device` and distributed-environment detection
  (multi-GPU/MLU/SDAA/MUSA/NPU/XPU probing, per-accelerator
  `set_device`). There is no device or rank state in the field build.
- `hooks.py` — `AlignDevicesHook` and the attach/remove hook family:
  forward hooks that move tensors between devices at execution time so
  each module runs on its assigned device. Nothing moves between
  devices here; omitted.
- `big_modeling.py` remainder — `cpu_offload`, `disk_offload`,
  `init_on_device`, `init_empty_weights` (meta device): host↔device↔
  disk shuttling and device construction. Omitted; landing replaces
  the placement half (above) and no construction-on-a-device concept
  remains.
- `utils/imports.py`, `utils/environment.py` — hardware detection
  (CUDA/ROCm/HIP/MPS/XPU availability, `nvidia-smi` queries, CUDA
  P2P/FP8 capability checks). Omitted: there is no silicon to detect.
- `utils/memory.py`, `memory_utils.py` — GPU memory release and
  peak-memory tracking. Omitted.
- `data_loader.py` — distributed dataloader sharding across ranks and
  batch device placement. Omitted (no ranks, no devices).
- `parallelism_config.py` — tensor/pipeline/context/data parallelism
  layouts across devices. Omitted.
- `utils/operations.py`, `utils/bnb.py`, `utils/ao.py`,
  `utils/transformer_engine.py`, `utils/torch_xla.py` — cross-rank
  gather/scatter and device-kernel integrations (bitsandbytes, AO,
  TransformerEngine, XLA/TPU). Omitted.
- `optimizer.py`, `scheduler.py`, `local_sgd.py`, `tracking.py`,
  `logging.py`, `memory_utils.py`, and the rest of `accelerator.py`
  (`gather`, `unwrap_model`, mixed-precision autocast / grad scaling,
  `save_model` wrappers) — training-loop machinery bound to torch
  objects and distributed execution. Omitted; accelerate rides on
  torch, and torch is a separate teardown.
- The clone's `tests/`, `examples/`, `docs/`, `benchmarks/`, `docker/`
  trees — not part of the runtime library; not carried.

## What is NOT claimed

- No run on Chris's field computer or Field OS, and no payload
  residence in his actual field, is claimed or establishable in this
  sandbox. The field layer's addressing, dispatch and persistence
  behaviour run and are checked here (see `../reports/batch2/`).
- numpy is a stand-in: it provides the array arithmetic/serialisation
  inside this build so placement behaviour can be exercised. It is not
  presented as a field component.
- Torch is not imported and not converted. Stock accelerate cannot run
  without it; this build converts accelerate's placement layer only,
  and the training runtime stock accelerate wraps is omitted by name
  above, not replaced.
