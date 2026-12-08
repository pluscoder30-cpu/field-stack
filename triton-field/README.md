# triton — field conversion

The stock GPU kernel language and compiler, with its silicon
substrate removed and replaced by Chris Ayotte's field layer: one
holographic address space, addresses assigned as payloads land,
payloads resolved by their 256-bit field address, dispatch by address
across the 356 field units (see `triton_field/field_layer.py` for the
pattern sources in his own documents: the stock-engine conversion
brief and the combined discipline, 2026-12-02/03, and the holographic
VRAM stick table, 2026-11-18).

## Honest starting point

Triton is a compiler, not a library with a device binding around a
portable core. Its Python surface exists to be traced into MLIR and
lowered — Triton dialect → TritonGPU → LLVM IR → PTX (NVIDIA) or
HSACO (AMD) — specialized per GPU architecture, cached per arch, and
launched through vendor drivers. There is no hardware-free compiled
artifact to keep. So this conversion does not port the compiler: it
re-expresses the language's *portable semantics* — the part a kernel
author actually relies on — in **pure Python stdlib**, over field
payloads:

- `@jit` registers a Python kernel function (`triton_field.jit`).
- `kernel[grid](...)` executes the kernel once per program id over
  the grid (1–3 axes), with `tl.program_id(axis)` /
  `tl.num_programs(axis)` semantics.
- Kernel arguments that are data are `FieldPayload`s: flat typed
  payloads landed in the field address space, keeping their own
  encoding (int64 / float64 in the ported subset) end to end.
- `tl.load` / `tl.store` read and write resolved payload arrays
  through `payload + offsets` pointer blocks, honouring offset masks
  (`mask=`, `other=`) so an edge program whose offsets run past the
  payload end touches nothing out of range — the portable edge
  semantics of the language, executed in Python.
- `tl.arange`, block arithmetic and comparisons (the mask producers),
  and the `tl.sum` / `tl.max` / `tl.min` block reductions.
- `autotune` becomes a registry note: the configs are recorded and
  landed in the field address space as a note payload, and the first
  config supplies the constexprs. No timing runs, no arch probing.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `python/triton/language/` (311,228 B: `core.py` 142,008 B, `semantic.py` 111,627 B) — the `tl` surface as an MLIR-tracing front end, incl. its dtype promotion rules in `semantic.py` | `language.py`: the ported subset (`program_id`, `num_programs`, `arange`, `load`, `store`, block ops, reductions) executed directly over resolved payloads. No promotion: a load returns the payload's own encoding, a store writes the target payload's encoding (P7) |
| `python/triton/runtime/jit.py` (46,964 B) — argument specialization (dtype/alignment/divisibility per target), cache keys built from specialization + arch + `num_warps`/`num_stages` | `kernel.py`: `@jit` registration + grid launch. No specialization and no arch in any key — the same Python function is the kernel for every program |
| `python/triton/runtime/autotuner.py` (23,307 B) — per-target timing benchmarks over configs, re-run when a key argument changes | `kernel.AutotunedKernel`: configs recorded once and landed as a registry-note payload in the field space; first config supplies the constexprs. A note, not a probe (P3) |
| `python/triton/runtime/cache.py` (12,353 B) — on-disk cache of compiled artifacts keyed by arch/specialization | Nothing to cache: there is no compiled artifact. The field registry itself persists across processes (the persistence gate) |
| Device pointers into per-GPU VRAM + shared-memory tiling as the residency model behind `tl.load`/`tl.store` | `payload.FieldPayload`: the payload lands once in the one address space; load/store resolve it by its 256-bit address. No residency model, no tiling-as-residency (P6) |
| SM/warp grid topology (`num_warps`, warp size, SM count) as the execution topology | Grid launch over program ids in Python; dispatch of each payload by its address across the 356 field units (`field_layer.FieldAddressSpace.dispatch_unit`) (P10) |
| `python/triton/runtime/driver.py` + backend `driver.py`/`driver.c` — dlopen of libcuda / libamdhip64, `cuLaunchKernel` / hip launch | Omitted, not replaced: there is no vendor driver in a field build (see below). Launch is the grid loop in `kernel.py` |

## Omitted by name (no silent skips)

- **The entire compiler backend** — `lib/` (3,309,937 B) and
  `include/` (850,050 B): the MLIR dialects (Triton, TritonGPU,
  TritonNvidiaGPU, Gluon, TritonInstrument), the conversions
  (TritonToTritonGPU, TritonGPUToLLVM), the LLVM-IR target, warp
  specialization and the software pipeliner — plus
  `python/triton/compiler/` (104,099 B: `code_generator.py`,
  `compiler.py`) and the C++ bindings in `python/src/` (308,711 B).
  The MLIR/PTX compiler is omitted by name; it is not reimplemented.
- **The per-vendor backends under `third_party/`** — `amd/`
  (6,327,202 B: ROCm/HSACO compiler + driver, HIP language extras)
  and `nvidia/` (1,710,604 B: PTX compiler + CUDA driver, Hopper
  support, CUDA language extras), and the per-arch backend selection
  machinery that picks between them (`python/triton/backends/`,
  `runtime/driver.py`'s active-driver registry) (P2/P3).
- **The driver/loader layer** — `third_party/nvidia/backend/driver.py`
  + `driver.c` (ctypes `CDLL` of libcuda, cubin loading,
  `cuLaunchKernel`) and the AMD equivalent (libamdhip64, HSACO).
  There is no silicon driver to load in the field build (P1).
- **Proton and the profiling/instrumentation surface** —
  `third_party/proton/` (1,153,003 B), `python/triton/tools/`
  (60,185 B), `_instrumentation.py`, the TritonInstrument dialect,
  and `experimental/gsan`. Profiling a GPU that is not there is not
  ported.
- **Gluon** — `python/triton/experimental/gluon/` and the Gluon
  dialect in `lib/`/`include/`: the lower-level, layout-explicit
  kernel language whose whole surface is shared-memory / warp-layout
  control (P6 residency made explicit). Omitted by name.
- **The full `tl` op set beyond the ported subset** — `tl.dot` and
  the tensor-core paths, `tl.load_tensor_descriptor` / TMA
  descriptors, atomics, `tl.debug_barrier` / warp primitives,
  `language/extra/` (libdevice bindings, CUDA/HIP extras), `tl.math`
  / `tl.random` beyond the ported reductions, inline asm, and the
  interpreter (`runtime/interpreter.py`). Only the subset listed
  above is ported; the rest is named here rather than faked.
- **JIT specialization itself** — `do_not_specialize`, alignment /
  divisibility specialization, and the `constexpr` compile-time
  branching machinery as a *compilation* feature: in the field build
  constexprs are ordinary launch-time keyword arguments, because
  there is no compilation for them to specialize.
- **The test, unittest, docs and examples trees** (`test/`
  8,088,161 B, `unittest/`, `docs/` 4,032,293 B, `examples/`,
  `benchmarks` under `python/test/`) — not part of the ported
  runtime surface; not carried.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/stacks/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
kernel execution in the ported surface is pure Python in this
sandbox — that is the sandbox stand-in for field execution, named as
such. This build does not import stock Triton anywhere, does not
interoperate with stock Triton kernels, compiled artifacts, or
`torch` tensors, and performance parity with compiled PTX/HSACO
kernels is neither achieved nor claimed.
