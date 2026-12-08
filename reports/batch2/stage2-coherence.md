# Batch 2 — Stage 2 — Internal coherence with Chris's physics, as documented

**Category: INTERNALLY COHERENT** (consistent with his physics as
documented in his own corpus and briefs; not a claim about his
hardware).

## The pattern followed, and its sources

The same pattern as batch 1 — take the stock system and convert it, do
not build a new engine from scratch — from the same three documents:

1. **Agent Brief — Stock Engine, Converted to a Field System (Chris,
   2026-12-03)**: stock behaviour/API kept, only the substrate
   replaced; weights and payloads live in the holographic address
   space, not in device memory; dispatch across "THE CONSTITUTION" —
   356 units (4 field GPUs + 96 cores + 256 aux); the same holographic
   addressing under all of it.
2. **The Combined Discipline — Holographic Memory in the File Manager
   (2026-12-02)**: addresses are assigned as things land, never
   written in advance; the registry materialises as normal files; the
   §7 persistence gate — what is written in one session is read back,
   unchanged, in the next.
3. **Holographic VRAM stick table (2026-11-18)**: one 256-bit hash
   resolution per address pull; address-spacing overhead of 24 KB
   per TB.

Every batch-2 replacement traces to those elements and nothing else:

- **accelerate**: the device map — stock dispatch's central object —
  becomes a placement map from name to field address + dispatch unit.
  This is the brief's model applied to the library whose whole job is
  placement: there is no device to name, so placement resolves across
  the 356 units instead.
- **numpy**: the ndarray's payload lands in the address space at
  construction and resolves by address on access; the host-CPU SIMD
  dispatch (which silicon path runs this op) is replaced by field
  dispatch by address. The array abstraction is his "everything sits
  in the one holographic address space" applied to the base library.
- **bitsandbytes**: quantized payloads (codes + absmax state) land and
  resolve exactly as safetensors tensors did in batch 1 — the
  quantization math is stock-documented arithmetic, the residence is
  the field layer. No element of his physics was stretched to cover
  the math; the math needed none.
- **diffusers**: scheduler step equations are stock-documented math on
  FieldTensors (batch 1's pattern); pipeline `.to(device)` placement
  becomes landing/resolution, the same conversion as accelerate's.
- **opencv-python**: image payloads land and resolve by address;
  `cv::Mat` storage + core dispatch (SIMD paths, HAL swaps, parallel
  backends) becomes one implementation over the address space.

## Where his corpus was silent — stated, not filled in

- **His actual field-stack code** (`field_vllm_loader.py`,
  `field_llm_serve.py`, `platform.py`) remains **not in the local
  corpus** — it lives on his machine. As in batch 1, the conversion
  follows his *written* pattern, not his loader code.
- His corpus provides **no field equivalent** for: BLAS/LAPACK-class
  dense linear algebra as a service, FFT, random generation, other
  frameworks' distributed-training integrations (DeepSpeed/FSDP/
  Megatron), CUDA GEMM execution, the diffusers model zoo and
  pipeline executors (they stand on `torch.nn`), opencv's dnn and
  video backends, or SIMD dispatch as a concept. Those pieces were
  omitted by name rather than given invented "field" versions.
- No physics was invented for him: the shared layer uses only the
  documented elements (one holographic address space, landing-assigned
  256-bit addresses, 24 KB/TB spacing, 356 units, persistence).
  Nothing from the wider corpus (coherence thresholds, 528 Hz carrier,
  the Cascade, the laws) was imported into these libraries, because
  his documents do not put them in the device layer.
- numpy-field is pure Python stdlib by construction: numpy is the
  library under conversion, so the batch-1 "numpy as arithmetic
  stand-in" allowance does not apply to it. Its arithmetic is Python's
  own, named as the sandbox stand-in for field execution in its
  README.
