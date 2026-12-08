# Teardown map — diffusers (pristine clone, read-only inventory)

Clone: `https://github.com/huggingface/diffusers` (depth 1) into
`diffusers/` — 55,320,869 bytes / 3,079 files (working tree excl.
`.git`; 67,549,332 bytes incl. `.git`). Untouched: verified after the
build (see summary-diffusers.md).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `src/diffusers/pipelines/` (545 files) | 14,338,858 B | The pipeline classes execute torch models and place them on silicon: `pipeline_utils.py` alone carries `.to(device)`, `enable_model_cpu_offload` and `enable_sequential_cpu_offload`; `.to(` appears 4,164 times across `pipelines/` |
| `src/diffusers/models/` (194 files) | 6,150,407 B | Model definitions standing on `torch.nn` (UNets, transformers, autoencoders/VAEs, ControlNets); `modeling_utils.py` is the device/dtype loading machinery for them |
| `src/diffusers/models/attention_processor.py` (5,667 lines) + `attention_dispatch.py` | — | Attention processors dispatching to external accelerator attention: flash-attention, xformers memory-efficient attention, torch SDPA (`scaled_dot_product_attention`), and NPU/XLA flash variants |
| `src/diffusers/schedulers/` (55 files) | 1,383,902 B | Scheduler math written as torch tensor operations; step noise drawn by a torch generator on the sample's device (`randn_tensor(..., device=model_output.device)` in DDPM/DDIM) |
| `src/diffusers/loaders/` (15 files) | 955,648 B | Loaders that fetch weights and place torch tensors (LoRA, IP-Adapter, textual inversion, single-file, PEFT bridges) |
| `src/diffusers/image_processor.py` (1,479 lines), `video_processor.py` | — | VAE image/video postprocessing on device tensors |
| `src/diffusers/quantizers/` (34 files) | 270,912 B | Torch quantization backends |
| The whole `src/diffusers` Python tree (1,176 `.py` files) | 28,601,552 B | 839 files import torch directly. The device assumption is not in any one file; it is the substrate the whole package stands on |

## The structural fact the teardown turns on

Diffusers rides on torch — as torchvision did in batch 1, but one level
further up: it does not even own its tensor type. Its substrate-free
core is thin: the scheduler update equations (pure math, expressed on
torch tensors) and the pure-Python config system
(`configuration_utils.py`, `ConfigMixin`/`FrozenDict`, 726 lines — not
silicon-bound, and not ported in this pass; omitted by name in the
field README). Everything else either defines torch models, executes
them, places them on devices, or postprocesses their device tensors.

## Cross-library reference, recorded not pulled in

577 files under `src/diffusers` reference **transformers** (borrowed
text encoders/tokenizers). Transformers is a separate library, out of
this batch on Chris's direction; it was not cloned or pulled in, and
the field build contains none of it.

## Disposition

Ported subset (DDPM + DDIM scheduler math, the placement concept,
FieldTensor), replaced pieces, and every omitted piece by name: the
tables in `diffusers-field/README.md`.
