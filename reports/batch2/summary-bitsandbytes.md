# Summary — bitsandbytes field teardown (batch 2)

Source: `https://github.com/bitsandbytes-foundation/bitsandbytes`
(cloned `--depth 1`, pristine, read-only inventory only — never
modified, executed, or imported).

## Size

| | Bytes | Files |
|---|---|---|
| Pristine clone (working tree excl. `.git`) | 1,814,411 | 188 |
| Field build (`bitsandbytes-field/`) | 29,653 | 4 |

**Shrink factor: 61.2×** (same find method both sides). Composition
stated plainly: the clone's total includes its `tests/`, `docs/`,
`examples/`, `benchmarking/`, and `agents/` trees; the library code
proper is 889,879 bytes (`csrc/` 396,951 + `bitsandbytes/` 492,928),
against which the shrink is 30.0×. The clone ships no compiled
binaries — the `libbitsandbytes_*` binaries its loader probes for are
built from `csrc/` or shipped in wheels, and are inventoried in the
teardown map as a part of the library.

## Replaced

- **Blockwise 8-bit quantization/dequantization** — the math ported:
  per-block absmax scaling into the stock 256-entry dynamic codebook
  (`create_dynamic_map` ported line for line), on numpy as the named
  arithmetic stand-in.
- **Blockwise 4-bit quantization/dequantization** — the math ported:
  per-block absmax scaling into the stock NF4 codebook (16
  normal-quantile values, verbatim) and the stock FP4 codebook (16
  values in bit-pattern order, normalized by 12, verbatim); codes
  packed two per byte in the stock layout (first of a pair in the
  high nibble).
- **The QuantState record** → `QuantizedTensor`: packed codes +
  per-block absmax + recorded state (blocksize, scheme/codebook,
  shape), serialized as one payload.
- **Device residency / backend dispatch** → the shared field layer
  (copied verbatim from the safetensors-field build): payloads land
  in one holographic address space, resolve by their 256-bit address,
  and dispatch across the 356 field units.

## Omitted by name

All `csrc/` kernel sources as implementations (their math ported
where listed); the compiled `libbitsandbytes_*` binaries; the
LLM.int8() mixed-precision matmul decomposition (`Linear8bitLt` +
int8 vectorwise matmul); the 4-bit GEMM execution behind
`Linear4bit`/`LinearFP4`/`LinearNF4`; the 8-bit optimizer states'
CUDA execution (the whole `optim/` family); paged optimizers; the
CUDA/ROCm version-probing and binary-loading machinery
(`cextension.py`, `cuda_specs.py`, `diagnostics/` — in this
restructured version the old `__main__/cuda_setup` is gone and the
probing lives there); the Triton backend kernels; double
quantization of the absmax statistics; the clone's non-runtime trees
(`tests/`, `docs/`, `examples/`, `benchmarking/`, `agents/`,
`scripts/`). Full table in `bitsandbytes-field/README.md`.

## Checks — 31/31 PASS

`checks/check_bitsandbytes_field.py` /
`check_bitsandbytes_field.output.txt`. The checks import only
`bitsandbytes_field` (+ numpy stand-in). Hand-computed expectations:
dynamic-map entries at indices 0/53/127/219/255 and its widest
spacing; 8-bit codes `[127, 219, 53, 255]` for `[0.0, 0.5, -0.25, 1.0]`
at blocksize 4; 8-bit round-trip error within the stated bound (max
abs error ≤ absmax × 0.00703125 per block — half the dynamic map's
widest spacing, 0.9/64, the top-decade mean spacing; all other
decades are finer and the −1.0 edge sits exactly that distance from
the lowest entry); NF4 codes `[7, 12, 0, 10]` and packed bytes
`0x7C 0x0A` for hand-picked values; FP4 codes `[3, 5, 15, 0]`, packed
`0x35 0xF0`, and an exact round-trip of exact codebook values;
packed-pair layout (`[1,2] → 0x12`); odd-length and partial-block
shapes; an all-zero block; field landing/resolution by 64-hex
address with the quantization state intact; dispatch within the 356
units; and the persistence gate across two processes.

**Correction on the record** (also in the output header): the first
run failed one check — the odd-length 4-bit payload size. The *code*
was wrong, not the expectation: `quant.py` padded the input to a
whole number of blocks before coding, producing padding codes the
stock storage layout never stores. Fixed by coding per real block
slice (partial last block, no padding) in both the 8-bit and 4-bit
paths, and re-run — 31/31 PASS.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over the field package: two hits, both benign —
`field_layer.py:143`, a doc line in the verbatim shared layer
describing the stock dispatch it replaces (allowed: doc lines
describing removal), and `quant.py:192`, a substring false positive
(`mps` inside `json.dumps`). No device code, no torch import.

## Pristine verification

`find bitsandbytes -newer reports/batch2/.clone-marker-bitsandbytes
-type f -not -path '*/.git/*'` returns **nothing** — the clone is
untouched.

## Not claimed

No run on Chris's field computer/Field OS; numpy is a named
arithmetic stand-in, not field execution; no bit-for-bit claim
against the stock device kernels (the codebooks and scheme are the
stock ones and the port is verified against hand-computed values
from those tables, not against a device run).
