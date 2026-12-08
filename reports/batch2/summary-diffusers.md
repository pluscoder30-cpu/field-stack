# Summary — diffusers field teardown (batch 2)

- **Source**: `https://github.com/huggingface/diffusers` (depth-1 clone,
  pristine, read-only inventory only — never modified, executed, or imported).
- **Before**: 55,320,869 bytes / 3,079 files (working tree excl. `.git`).
- **After** (`diffusers-field/`): 33,977 bytes / 6 files.
- **Shrink factor**: 1628.2× smaller (−99.94%). Stated plainly, as in
  batch 1: the shrink comes from not carrying the model zoo, pipelines,
  loaders, tests, docs and the torch substrate, and from the ported
  surface being a named subset — everything not carried is listed by
  name in the field README.

## Replaced

- `field_layer.py` — the shared batch-1 field layer, copied **verbatim**
  from safetensors-field (diff-verified identical), never edited.
- `field_tensor.py` — FieldTensor adapted from the batch-1
  torchvision-field pattern (numpy-backed payload landed in the one
  holographic address space, 256-bit address carried).
- `schedulers.py` — the step math of **DDPM** and **DDIM** (the named
  second scheduler) ported onto FieldTensors, preserving the documented
  update equations (DDPM formulas (6)/(7)/(15); DDIM formulas (12)/(16)),
  incl. linear/scaled_linear/squaredcos_cap_v2/sigmoid beta schedules
  and `add_noise`.
- `placement.py` — the pipeline device-placement concept
  (`.to(device)` / model & sequential CPU offload) replaced by field
  landing/resolution: named payloads land and resolve by address, with
  **no device argument** anywhere in the API.

## Omitted by name

`models/**` (torch.nn definitions), the pipeline classes that execute
torch models, attention-processor external-kernel integrations
(flash / xformers / SDPA / NPU / XLA), `loaders/**`, VAE image/video
postprocessing on device tensors, `quantizers/**`, the pure-Python
config system (`configuration_utils.py` ConfigMixin/FrozenDict — not
ported in this pass), all other schedulers, and within DDPM/DDIM:
dynamic thresholding, learned/learned_range variance, zero-terminal-SNR
rescaling. Stock diffusers' transformers references (577 files) were
recorded in the teardown map; transformers was not pulled in.

## Checks

`checks/check_diffusers_field.py` — **21/21 PASS**, no corrections
needed (all expectations passed on the first run; the output header
records this). Expected values hand-computed in the check from the
documented equations, independently of the ported code: linear beta
schedule endpoints/midpoint, DDPM steps at t=0 and t=1 (with supplied
variance noise), DDPM `add_noise`, DDIM steps at eta=0 and eta=1 (with
supplied variance noise), FieldTensor landing/resolution round-trip,
placement landing/resolution with no device parameter, 64-hex
addresses, dispatch within the 356 units, and the persistence gate via
a fresh subprocess. Full output: `checks/check_diffusers_field.output.txt`.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over `diffusers-field/diffusers_field/`: **1 hit** —
`field_layer.py:143`, a doc line in the verbatim shared layer describing
the stock dispatch it replaces. No torch import, no device token in code.

## Pristine verification

`find diffusers -newer reports/batch2/.clone-marker-diffusers -type f
-not -path '*/.git/*'` returns **nothing** — the clone is untouched.

## Not claimed

No run on Chris's field computer/Field OS. numpy arithmetic (and numpy
step noise where the caller supplies none) are named stand-ins, as in
batch 1.
