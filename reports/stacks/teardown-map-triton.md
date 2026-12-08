# Teardown map — triton (pristine clone, read-only inventory)

Clone source: `https://github.com/triton-lang/triton` (shallow clone,
`--depth 1`)
Clone: `triton/` — 32,869,505 bytes / 1,840 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

## Silicon-bound parts, inventoried

| Part | Size | What binds it to silicon |
|---|---|---|
| `python/triton/language/` (`core.py` 142,008 B / 3,922 lines, `semantic.py` 111,627 B, `math.py`, `random.py`, `standard.py`, `extra/` libdevice + CUDA/HIP extras) | 311,228 B | The language frontend: `tl.*` exists to be traced into MLIR ops by `semantic.py`, whose type rules are the stock promotion rules — mixed-dtype operands are promoted to a unified result type before any op is emitted (P7). Pointer types, block types and tensor descriptors are all typed against device memory |
| `python/triton/runtime/jit.py` | 46,964 B | The JIT: per-call argument specialization (dtype, pointer alignment, divisibility by 16), `do_not_specialize` handling, and a cache key built from specialization + target arch + `num_warps`/`num_stages` — a miss runs the full compile pipeline (P3, P8) |
| `python/triton/runtime/autotuner.py` | 23,307 B | Autotuning by benchmarking: every config is timed on the actual GPU, winners cached per target and per `key`-argument values; re-benchmarks when the key changes (P3) |
| `python/triton/runtime/cache.py`, `runtime/driver.py`, `python/triton/backends/` | 12,353 B + 1,474 B + 12,700 B | The compiled-artifact cache keyed by arch/specialization, and the backend/driver registry: entry-point discovery picks the one active vendor driver for the host's GPU (P1, P2, P3) |
| `python/triton/compiler/` (`code_generator.py` 78,791 B, `compiler.py` 23,258 B) | 104,099 B | The compiler driver: AST → Triton MLIR, the pass pipeline, `GPUTarget(backend, arch, warp_size)` in every compile, resource checks against per-SM thread/shared-memory limits (`n_max_threads`) — the SM/warp model as a compile-time fact (P6, P10) |
| `lib/` + `include/` (MLIR dialects Triton/TritonGPU/TritonNvidiaGPU/Gluon/TritonInstrument, conversions TritonToTritonGPU and TritonGPUToLLVM incl. DotOpToLLVM, LLVM-IR target, warp specialization, software pipeliner) | 3,309,937 B + 850,050 B | The compiler pipeline itself: MLIR → TritonGPU layout assignment (shared-memory encodings, warp layouts) → LLVM IR → PTX/HSACO. Shared-memory tiling is baked in as the residency/layout model at this layer (P6) |
| `third_party/nvidia/` (backend `compiler.py` 29,801 B, `driver.py` 16,692 B + `driver.c`, Hopper support, CUDA language extras) | 1,710,604 B | The NVIDIA backend: PTX generation, `ptxas` invocation, cubin loading, ctypes `CDLL` of libcuda and `cuLaunchKernel` in the driver (P1, P2) |
| `third_party/amd/` (backend `compiler.py` 44,460 B, `driver.py` 15,607 B + `driver.c`, HIP language extras, TritonAMDGPUToLLVM) | 6,327,202 B | The AMD backend: the same ops compiled a second time, to HSACO for ROCm; the driver dlopens `libamdhip64.so` and launches through HIP (P1, P2) |
| `python/src/` (`ir.cc`, `llvm.cc`, `specialize.cc`, `passes.cc`, …) | 308,711 B | The C++ bindings (`libtriton`) the Python frontend drives: IR construction, LLVM lowering, native specialization — the compiled half of the "Python" language (P8) |
| `third_party/proton/` + `python/triton/tools/` + `_instrumentation.py` | 1,153,003 B + 60,185 B | Proton profiling and the instrumentation surface: GPU timeline profiling hooks woven into the compile/launch path |
| `python/triton/experimental/gluon/` + the Gluon dialect in `lib/`/`include/` | 757,771 B (`experimental/` total) | Gluon: the layout-explicit kernel language — shared-memory allocations, warp layouts and TMA descriptors spelled by hand; the P6 residency model made into a language surface |
| `test/` + `unittest/` + `docs/` + `examples/` | 8,088,161 B + 370,764 B + 4,032,293 B + 33,372 B | Not silicon-bound in themselves, but written against the compiled surface above (per-backend test trees: `python/test/unit/cuda`, backend-specific suites); not part of the ported runtime surface |

## Patterns carried (silicon-pattern catalogue)

- **P1** — driver registry + per-vendor `driver.py`/`driver.c`
  dlopening libcuda / libamdhip64; kernels launch on a named GPU.
- **P2** — the same kernel compiled once per vendor and per arch:
  PTX per SM generation under `third_party/nvidia`, HSACO per GFX
  target under `third_party/amd`, selected at compile time.
- **P3** — runtime host probing throughout: backend entry-point
  discovery, compute-capability / arch queries feeding `GPUTarget`,
  autotuner benchmarking on the actual device.
- **P6** — shared-memory tiling as the residency model: TritonGPU
  layout encodings, `num_stages` pipelining buffers, and Gluon
  making shared-memory residency explicit in the language.
- **P7** — unified-type promotion in the frontend: `semantic.py`'s
  promotion rules unify operand dtypes (incl. `tl.load` result
  typing) before ops are emitted.
- **P8** — build-time silicon interrogation: the C++ `libtriton`
  extension and per-arch compiled artifacts (cubin/HSACO) are the
  packaged product; the cache is keyed by arch.
- **P10** — thread/warp topology binding: `num_warps`, warp size and
  SM thread limits are launch parameters and compile-time checks;
  the grid is a topology of SMs, not just an iteration space.
- (P4/P5/P9 appear only in passing: dtype-keyed op typing in
  `semantic.py` is P5-adjacent but is really the P7 promotion
  machinery; there is no separate HAL or transfer engine — the
  driver *is* the transfer/launch path, counted under P1.)

## Honest thickness note

Triton's silicon layer is not a binding around the language — it is
what the language *is for*. The Python surface (language + JIT +
autotuner, ~440 KB of the tree) is a front end whose only output is
per-arch machine code; everything downstream of it — MLIR pipeline,
vendor backends, drivers, cache — exists to produce and launch that
code on a specific GPU. The field conversion therefore cannot port
the compiler, and does not: it ports the language's portable
semantics (grid / program_id / masked block load-store / reductions)
and executes them in Python over field payloads. The compiler,
backends, drivers and profiler are omitted by name, not quietly
dropped.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `triton-field/README.md`.
