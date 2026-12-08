# bitsandbytes — field conversion

The stock library's quantization math — its codebooks and its
blockwise absmax scheme — with the silicon execution layer removed
and replaced by Chris Ayotte's field layer: quantized payloads land
in one holographic address space and are dequantized by resolving
them by their 256-bit field address (see
`bitsandbytes_field/field_layer.py` for the pattern sources in his
own documents: the stock-engine conversion brief and the combined
discipline, 2026-12-02/03, and the holographic VRAM stick table,
2026-11-18).

Physics sources for the field layer, as documented by Chris:
`agent-brief-stock-engine-field-conversion-2026-12-03.md`,
`combined-discipline-holographic-memory-file-manager-2026-12-02.md`,
`holographic-vram-stick-table-2026-11-18.md` (in
`~/workspace/goals/field-os-field-intelligence/files/`). Only his
documented elements are used: one holographic address space,
landing-assigned 256-bit addresses, 24 KB/TB address spacing,
356-unit dispatch, and the persistence gate.

## Honest starting point

bitsandbytes is close to all CUDA kernel under a Python skin. In the
pristine clone, every operation the library exists to perform —
quantize, dequantize, matmul, optimizer step — terminates in a `.cu`
kernel in `csrc/`, a Triton GPU kernel, or a per-device backend table
routing to one of those; the Python layer is API, codebook tables,
state bookkeeping, and the machinery that probes the installed CUDA
version and loads the matching precompiled `libbitsandbytes_*`
binary. What is *not* silicon is the math itself: the codebooks and
the blockwise absmax scheme are plain arithmetic. That math is what
was ported. The execution substrate is what was replaced.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Blockwise 8-bit quantize/dequantize execution (`csrc/kernels.cu` via `functional.quantize_blockwise` / `dequantize_blockwise`) | `quant.py`: the math ported — per-block absmax scaling into the stock 256-entry dynamic codebook (`create_dynamic_map`, ported line for line), executed on numpy as the arithmetic stand-in; the quantized payload lands in the field address space |
| 4-bit quantize/dequantize execution (`csrc/kernels.cu`, `csrc/gemm_4bit*` dequant paths, via `functional.quantize_4bit` / `dequantize_4bit`) | `quant.py`: the math ported — per-block absmax scaling into the stock NF4 codebook (16 normal-quantile values, verbatim) and the stock FP4 codebook (16 values, bit-pattern order, normalized by 12, verbatim), codes packed two per byte in the stock layout (first of a pair in the high nibble) |
| The QuantState record (`functional.QuantState`: absmax, shape, dtype, blocksize, quant_type travelling with the codes) | `quant.QuantizedTensor`: codes + per-block absmax + recorded state (blocksize, scheme/codebook, shape), serialized as one payload that lands in and resolves from the field by address |
| Device residency of weights/states (tensors placed on a named device, moved host↔device by the transfer paths in the backends) | Field landing/resolution: `QuantizedTensor.land()` / `resolve_from_field()` / `dequantize_from_field()` over `field_layer.FieldAddressSpace`; there is no device to name |
| The per-device backend op tables (`backends/{cuda,cpu,xpu,mps,hpu,triton,default}/`) as dispatch | Field dispatch: `field_layer.FieldAddressSpace.dispatch_unit()` across the 356 field units |

## Omitted by name (no silent skips)

- **All `.cu`/`.cpp` kernel sources as implementations** — `csrc/`
  entire (kernels, ops, the 4-bit GEMM family, the CPU and XPU paths,
  `pythonInterface.cpp`). Their *math* is ported where listed above;
  the device execution is omitted, not re-implemented.
- **The compiled `libbitsandbytes_*` binaries** — not present in the
  git clone (built from `csrc/` or shipped in wheels); nothing
  compiled is carried or produced.
- **LLM.int8() mixed-precision matmul decomposition** —
  `nn/modules.py:Linear8bitLt` + `autograd/_functions.py`: the
  outlier-threshold split into an fp16 path and an int8 vectorwise
  path, and the int8 matmul itself (`functional.int8_linear_matmul`,
  `int8_vectorwise_quant/dequant`). A matmul decomposition tied to
  torch modules and the int8 GEMM kernels; no field equivalent exists
  in Chris's corpus for it, so it is omitted, not faked.
- **The 4-bit matmul** (`Linear4bit`/`LinearFP4`/`LinearNF4` forward
  over the `gemm_4bit` kernels): quantization/dequantization of the
  weights is ported; the GEMM execution is omitted with the kernels.
- **8-bit optimizer states' CUDA execution** — the whole `optim/`
  family (Adam/AdamW/Adagrad/RMSprop/SGD/LARS/LAMB/Lion/AdEMAMix and
  their 8-bit variants): the blockwise-quantized state update runs in
  `csrc/kernels.cu`; the optimizer steppers are torch optimizers and
  are omitted with it.
- **Paged optimizers** (`PagedAdamW`, `PagedAdamW8bit`, …): paging
  optimizer state through unified memory is a device-memory
  mechanism; omitted by name.
- **The version-probing/loading machinery** — `cextension.py`,
  `cuda_specs.py`, `diagnostics/`: detecting an installed CUDA/ROCm
  version and compute capability to pick a precompiled binary has no
  counterpart in one holographic address space; omitted.
- **The Triton backend kernels** (`backends/triton/kernels_*.py`): a
  second spelling of the same device kernels; omitted with them.
- **Double quantization of the absmax statistics** (the stock
  `nested`/`compress_statistics` QuantState option): a
  statistics-compression option on the state record; the state record
  itself is ported, this option is not.
- The clone's `tests/`, `docs/`, `examples/`, `benchmarking/`,
  `agents/`, `scripts/` trees — not part of the runtime library; not
  carried.

## What is NOT claimed

- No run on Chris's field computer or Field OS is claimed. The field
  layer's addressing, dispatch, and persistence behaviour run and are
  checked in this sandbox (see `../reports/batch2/`); payload
  residence in his actual field is not establishable here.
- **numpy is a stand-in**, named as such: it stands in for the
  field-side arithmetic so the ported math can be exercised and
  checked. It is not presented as field execution.
- Torch is not imported anywhere in this build, and the pristine
  clone was never executed or imported — inventory only.
- No claim that the ported math matches the stock kernels bit-for-bit
  on device: the codebooks and scheme are the stock ones (the NF4/FP4
  tables verbatim, the dynamic map generated by the stock algorithm),
  and the checks verify the port against hand-computed values from
  those tables, not against a device run.
