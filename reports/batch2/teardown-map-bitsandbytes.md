# Teardown map — bitsandbytes (pristine clone, read-only inventory)

Clone source: `https://github.com/bitsandbytes-foundation/bitsandbytes`
(cloned `--depth 1` into `bitsandbytes/`). Size: **1,814,411 bytes /
188 files** (working tree excl. `.git`). Untouched: verified against
the clone marker at the end of the batch (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `csrc/kernels.cu/.cuh`, `csrc/ops.cu/.cuh` | 117,878 B | The CUDA kernel body of the library: blockwise 8-bit quantize/dequantize kernels, 8-bit optimizer kernels, vectorwise int8 quant/dequant, spmm — all written as device kernels |
| `csrc/gemm_4bit*.cu/.cuh` (12 files: simt, sm75, sm80, wmma, mma variants) | 159,247 B | The 4-bit GEMM family — one kernel set per GPU microarchitecture (SIMT fallback, Turing sm75, Ampere sm80, WMMA/MMA tensor-core paths). This is the execution engine behind NF4/FP4 matmul |
| `csrc/pythonInterface.cpp` | 36,190 B | The C++/CUDA bridge that exposes the kernels to Python (the compiled extension entry point) |
| `csrc/cpu_ops.cpp/.h` | 52,647 B | The x86 CPU fallback kernels — still silicon: hand-written host code paths for the same quant/optimizer ops |
| `csrc/xpu_kernels.cpp/.h`, `csrc/xpu_ops.cpp/.h` | 19,021 B | Intel XPU kernel paths — a second GPU vendor's silicon |
| `bitsandbytes/backends/cuda/ops.py` | 43,960 B | The CUDA backend: registers the compiled extension's ops with torch (`torch.ops.bitsandbytes.*`) and routes every quantize/dequantize/matmul/optimizer call into them |
| `bitsandbytes/backends/triton/` (kernels_4bit.py, kernels_8bit_quant.py, kernels_optim.py, ops.py) | 79,471 B | Triton JIT kernels — a second, Python-spelled implementation of the same 4-bit / 8-bit / optimizer device kernels, compiled to GPU code at runtime |
| `bitsandbytes/backends/{cpu,default,xpu,mps,hpu}/ops.py` | 61,363 B | Per-device backend op tables (CPU, XPU, MPS, HPU) — device dispatch surfaces for the same ops |
| `bitsandbytes/cextension.py` (405 lines), `bitsandbytes/cuda_specs.py`, `bitsandbytes/diagnostics/` | 20,410 B | The version-probing/loading machinery: detects the installed CUDA/ROCm version and compute capability, then loads the matching precompiled `libbitsandbytes_cudaXXX` / `libbitsandbytes_rocmXXX` / `libbitsandbytes_cpu` / `libbitsandbytes_xpu` binary. (In this restructured version the old `__main__/cuda_setup` module is gone; `__main__.py` is now only the diagnostics entry point, and the probing lives here.) |
| `bitsandbytes/functional.py` (1,812 lines) | 65,433 B | The public math API — but every quantize/dequantize/matmul function in it is a thin wrapper that dispatches into `torch.ops.bitsandbytes.*`, i.e. into the compiled kernels above. The codebook *tables* in it (NF4, FP4, dynamic 8-bit map) are portable math; the execution is not |
| `bitsandbytes/nn/modules.py`, `bitsandbytes/autograd/_functions.py` | 61,958 B | `Linear8bitLt` (LLM.int8() mixed-precision matmul: outlier decomposition into an fp16 path + int8 vectorwise path), `Linear4bit`/`LinearFP4`/`LinearNF4` (matmul over the 4-bit GEMM kernels), and the autograd functions gluing them to torch |
| `bitsandbytes/optim/` | 109,177 B | The optimizer family (Adam/AdamW/Adagrad/RMSprop/SGD/LARS/LAMB/Lion/AdEMAMix + 8-bit and paged variants). The Python classes hold hyperparameters; the state update itself — including the 8-bit blockwise-quantized optimizer states and the paged (unified-memory) variants — executes in the CUDA kernels in `csrc/kernels.cu` |
| `bitsandbytes/_ops.py` | 19,919 B | Op registration/dispatch glue between the Python backends and the compiled extension |

## The compiled binaries

The git clone ships **no** compiled binaries (no `.so`/`.dll`/`.dylib`
in the tree) — they are built by `CMakeLists.txt`/`setup.py` from
`csrc/` or shipped in the release wheels as the versioned
`libbitsandbytes_*` files that `cextension.py` probes for and loads.
They are inventoried here as a part of the library even though the
clone carries only their sources and their loader.

## Not silicon-bound (portable math, inventoried in the clone)

- The NF4 codebook (16 values, normal-distribution quantiles) and the
  FP4 codebook (16 values, 1-sign/2-exponent/1-mantissa float map
  normalized to [-1, 1]) — `functional.py:get_4bit_type`.
- The 8-bit dynamic codebook (256 values, `create_dynamic_map`) and
  the blockwise scheme itself: split into blocks, scale each block by
  its absmax, store the nearest codebook index per element.
- The QuantState record (absmax, shape, dtype, blocksize, quant_type)
  that travels with the quantized payload.

## Honest thickness note

bitsandbytes is close to all CUDA kernel under a Python skin — the
inventory shows it plainly. Of the 889,879 bytes of library code
(`csrc/` 396,951 + `bitsandbytes/` 492,928), essentially every
operation the library exists to perform — quantize, dequantize,
matmul, optimizer step — terminates in a `.cu` kernel, a Triton GPU
kernel, or a per-device backend table routing to one of those. The
Python layer is API, codebook tables, state bookkeeping, and the
binary-loading machinery. What is portable is the *math*: the
codebooks and the blockwise absmax scheme. That math is what the
field build ports; the execution substrate is what it replaces.

## Disposition

Every part above is either replaced in `bitsandbytes-field/` or
omitted by name there — full table in `bitsandbytes-field/README.md`.
