# diffusers — field conversion

Stock diffusers rides on torch: that is the structural fact of this
teardown (as torchvision did in batch 1). Its models are `torch.nn`
definitions, its pipelines place those models on silicon devices with
`.to(device)` and CPU-offload hooks, its attention processors dispatch
to external accelerator attention kernels, and its schedulers compute
on torch tensors on a device. The torch substrate is removed here.
What is ported runs on `FieldTensor`s: payloads land in Chris Ayotte's
one holographic address space, are resolved by their 256-bit field
address, and dispatch resolves across his 356 field units (4 field
GPUs + 96 field cores + 256 aux; conversion brief, 2026-12-03). There
is no device argument anywhere.

Physics sources, cited as in batch 1: the stock-engine conversion brief
(2026-12-03), the combined discipline — holographic memory in the file
manager (2026-12-02), and the holographic VRAM stick table (2026-11-18),
all in `~/workspace/goals/field-os-field-intelligence/files/`. The field
layer uses only his documented elements: one holographic address space,
landing-assigned 256-bit addresses, 24 KB/TB address spacing, 356-unit
dispatch, and the persistence gate. `field_layer.py` is the shared
batch-1 layer, copied verbatim, never edited.

## Honest starting point

diffusers' own silicon layer is the torch substrate plus the placement
and attention-dispatch machinery built on it; there is almost no
substrate-free code in the library except the scheduler math and the
pure-Python config system. The ported surface is therefore the
scheduler math for a named subset (DDPM + DDIM) and the placement
concept — everything else is omitted by name below, not faked.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `schedulers/scheduling_ddpm.py` — DDPM step on torch tensors, noise drawn on the model's device | `diffusers_field/schedulers.py` `DDPMScheduler`: same documented update equations (DDPM paper formulas (6)/(7)/(15), as cited in the stock code) on FieldTensors; step noise supplied by the caller or a numpy generator (stand-in, named below) |
| `schedulers/scheduling_ddim.py` — DDIM step on torch tensors | `diffusers_field/schedulers.py` `DDIMScheduler`: formulas (12)/(16) of the DDIM paper, as cited in the stock code, on FieldTensors, incl. the eta-weighted sigma |
| Beta schedules in both schedulers (linear / scaled_linear / squaredcos_cap_v2 / sigmoid) | `schedulers.make_betas` / `betas_for_alpha_bar` on numpy arrays |
| `pipelines/pipeline_utils.py` — `DiffusionPipeline.to(device)`, `enable_model_cpu_offload`, `enable_sequential_cpu_offload` (device placement and host↔accelerator shuttling of whole models) | `diffusers_field/placement.py` `FieldPlacement`: named model payloads land in the address space and resolve by their 256-bit address. There is no device argument — placement is landing, retrieval is resolution |
| torch tensor as the schedulers' data type | `diffusers_field/field_tensor.py` `FieldTensor` (batch-1 pattern): numpy-backed payload landed in the address space, 256-bit address carried |

## Omitted by name (no silent skips)

- `models/**` — every model definition (UNets, transformers,
  autoencoders/VAEs, ControlNets, adapters): definitions over
  `torch.nn`. Torch is a separate teardown (Chris's own); his corpus
  holds no field equivalent for another framework's module system.
- The pipeline classes in `pipelines/**` — they execute the torch
  models above; only their placement concept was ported.
- `models/attention_processor.py` and `models/attention_dispatch.py` —
  attention-processor dispatch to external accelerator attention
  (flash-attention, xformers memory-efficient attention, torch SDPA
  and its NPU/XLA variants). External-kernel integrations; no field
  equivalent in his corpus.
- `loaders/**` — the loaders that fetch weights and place torch
  tensors (LoRA, IP-Adapter, textual inversion, single-file, PEFT
  bridges).
- `image_processor.py` / `video_processor.py` — VAE image/video
  postprocessing on device tensors (PIL/numpy conversion of torch
  tensors on a device).
- `quantizers/**` — torch quantization backends.
- `configuration_utils.py` — the config system (`ConfigMixin` /
  `FrozenDict`) is pure Python in stock diffusers and is **not**
  ported in this pass; omitted by name, not because it is
  silicon-bound but because it was out of this pass's named subset.
- Scheduler pieces not ported: every scheduler in `schedulers/` other
  than DDPM and DDIM; inside the two ported ones, dynamic thresholding
  (`_threshold_sample`), the learned / learned_range variance types,
  and the zero-terminal-SNR beta rescaling.
- Stock diffusers' references to **transformers** (577 files under
  `src/diffusers` reference it — text encoders / tokenizers borrowed
  from that library): recorded here and in the teardown map;
  transformers is a separate library, out of this batch, and was not
  pulled in.
- The clone's `tests/`, `examples/`, `docs/`, `utils/` trees — not
  part of the ported runtime surface; not carried.

## What is NOT claimed

- No run on Chris's field computer or Field OS; payload residence in
  his actual field is not establishable here and is not claimed.
- Stand-ins, named: in this sandbox the arithmetic inside the ported
  schedulers is executed by **numpy** on a local CPU, and step noise
  not supplied by the caller is drawn from a numpy generator — both
  stand-ins so the behaviour can be exercised and checked (see
  `../reports/batch2/`). The field address space's payload store is a
  local file standing in for field residence.
- Torch is not imported anywhere in this package, and the pristine
  clone was never executed or imported.
