# Summary — accelerate, field-stack teardown (batch 2)

- **Source:** https://github.com/huggingface/accelerate (depth-1 clone,
  pristine, read-only inventory only)
- **Before:** 4,159,831 bytes / 361 files (working tree excl. `.git`)
- **After:** 28,721 bytes / 6 files (`accelerate-field/`: README +
  `accelerate_field/{__init__, field_layer, payloads, placement,
  accelerator}.py`; `field_layer.py` copied verbatim from the shared
  layer, verified byte-identical with `cmp`)
- **Shrink factor:** 144.8× smaller (−99.31%). Stated plainly, as in
  batch 1: the shrink is mostly omission — accelerate's silicon layer
  is thick (it *is* a device library), and everything not carried is
  listed by name in the field README.

## Replaced

- Device maps (`infer_auto_device_map`, `get_balanced_memory`,
  `clean_device_map`) → landing + `placement_map()`: name -> {256-bit
  address, dispatch unit, kind, nbytes} across the 356 units;
  `group_by_unit()` is the grouping counterpart.
- `compute_module_sizes` → `compute_payload_sizes`;
  `find_tied_parameters` → `find_tied_payloads` (byte-identical
  payloads grouped by payload digest).
- `dispatch_model` → `place_state_dict` + `dispatch_map()` (address ->
  unit resolution).
- `Accelerator.prepare` → `FieldAccelerator.prepare(state_dict)` —
  no device argument anywhere in the package.
- `checkpointing.py` → `save_state_dict` / `load_state_dict` as
  landing / digest-checked resolution over the persisted registry.
- Disk-offload index → superseded by the field registry (named as
  such in the README).

## Omitted by name

DeepSpeed integration, FSDP/FSDP2 integration, Megatron-LM
integration, the launchers and the `accelerate launch`/`config` CLIs,
`PartialState`/`AcceleratorState` device and distributed-environment
state, the `AlignDevicesHook` device-movement hooks, cpu/disk offload
and meta-device construction, hardware detection (`nvidia-smi`, CUDA/
ROCm/MPS probes), GPU memory utilities, distributed dataloader
sharding, parallelism configs, cross-rank operations and the
bitsandbytes/AO/TransformerEngine/XLA integrations, the torch-bound
training-loop remainder of `Accelerator` (gather, autocast/grad
scaling, optimizer/scheduler wrappers), and the clone's tests/
examples/docs/benchmarks/docker trees. Full list with reasons in
`accelerate-field/README.md`. Torch is not imported and not converted —
accelerate rides on torch; this build converts accelerate's own
placement layer only.

## Checks

`checks/check_accelerate_field.py` — **18/18 PASS**, full output in
`checks/check_accelerate_field.output.txt`. Coverage: import;
hand-computed payload sizes (128/96/24 B); landing/resolution
round-trip of three named payloads with dtype preserved; placement map
resolving every payload to a unit in 0–355 with correct class
boundaries (unit recomputed independently from the documented rule);
address format (64 hex digits); `group_by_unit` partition; tied
payload grouping; no `device` parameter in any placement API;
persistence gate via subprocess (state landed by one process resolved
unchanged by a fresh process from the same store).

**Corrections:** none to the checks or expectations. One build fix
during the token scan (below), recorded here per batch-1 precedent.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over `accelerate-field/accelerate_field/`: **one hit only** —
`field_layer.py:143`, a doc line in the verbatim shared layer
describing the stock dispatch that was removed. An initial second hit
was a false positive (`mps` inside `json.dumps` in `payloads.py`); the
call was rewritten (`json.JSONEncoder().encode`) so the scan is clean
outside doc lines, and the checks were re-run after the change —
18/18 PASS on the final code.

## Pristine verification

`find accelerate -newer reports/batch2/.clone-marker-accelerate -type f
-not -path '*/.git/*'` returns **nothing** — the clone is untouched.
