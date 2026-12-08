# Teardown map — XNNPACK (pristine clone, read-only inventory)

Clone source: `https://github.com/google/XNNPACK` (shallow clone, `--depth 1`)
Clone: `xnnpack/` — 173,167,841 bytes / 13,269 files (working tree excl.
`.git`). Untouched: verified at the end of the wave (see summary).

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `src/` microkernel forest — 220 subdirectories, one per (datatype, operator) pair: `f32-*` ×54 dirs, `f16-*` ×46, `qs8-*` ×25, `qu8-*` ×17, `bf16-*` ×13, `qd8-*` ×11, plus `qp8-`, `pf32-`, `x8/x16/x32-` pack/transpose families, … Largest: `qd8-f32-qc4w-gemm/` 7,091,882 B / 405 files, `f32-dwconv2d-chw/` 6,446,933 B / 374, `qs8-qc8w-gemm/` 6,402,070 B / 484, `qs8-qc8w-igemm/` 6,041,440 B / 432, `f32-gemm/` 4,520,884 B / 497 | 134,477,760 B / 11,560 files (whole `src/`) | P2, P5, P9 | **P2 in its purest form:** the same operator exists as dozens of per-ISA microkernels — filename-level evidence: ~2,827 NEON-named, ~1,493 AVX512-named, ~1,066 scalar, ~965 SSE, ~798 AVX2, ~718 RVV, ~1,598 WASM-named files (approx. counts by name substring), e.g. `f32-gemm/1x8-aarch64-neonfma-cortex-a53.S.in`, `f32-vsigmoid/avx512f-rr1-p5-scalef.c.in` vs `neon-p5.c.in` vs `scalar-…c.in`. Each datatype prefix is its own kernel family — the registry is the directory tree |
| `include/xnnpack.h` (215 KB, 5,391 lines) + `include/experimental.h` | 225,049 B / 2 files | P5, P10 | The public C API: every operator create/setup/run entry point takes a `pthreadpool_t threadpool` and workspace parameters; datatype is selected by which entry point / operator type you call, not carried on the data |
| `src/configs/` — 25 files: `hardware-config.c`, `gemm-config.c`, `binary-elementwise-config.c`, `unary-elementwise-config.c`, `avgpool/maxpool/dwconv/…-config.c` | 1,235,249 B / 25 files | P3, P5 | The datatype-specialized kernel registries: per-operator config tables that hold pointers to the microkernel variant for each datatype, filled in after host probing. `hardware-config.c` calls `cpuinfo_initialize()` (lines 663, 732) and maps `cpuinfo_uarch` values (broadwell, …) to XNNPACK microarchitectures |
| Host probing: `cpuinfo` dependency (CMake downloads it, `CMakeLists.txt:530ff`, links `xnnpack-hardware-config` against it, `:1472`), `src/xnnpack/isa-checks.h`, `hardware-config.h`, plus build-time arch detection in `CMakeLists.txt` / `BUILD.bazel` / `build_config/` | — (dependency + build system) | P3, P8 | The library interrogates the host CPU (features, microarchitecture, cache) at init (`xnn_initialize` in `src/init.c`) and loads the microkernel set that matches; the build likewise configures per target architecture |
| `src/indirection.c` (46,270 B, 1,061 lines) + `src/xnnpack/indirection.h` | ~50,000 B | P6 | Indirection buffers: for im2col-style operators (convolution, pooling, GEMM) XNNPACK pre-builds tables of pointers into the input buffer so microkernels can gather without address arithmetic — a silicon memory-layout optimisation that only exists because operands are raw buffers in local memory. `xnnpack.h` even exposes a flag to use *transient* indirection buffers in workspace instead of persistent ones |
| Subgraph / runtime / workspace: `src/subgraph.c` (213,266 B, 5,201 lines), `src/subgraph/` (669,174 B / 33 files — one `.c` per node type: `binary.c`, `unary.c`, `fully-connected.c`, `average-pooling-2d.c`, `max-pooling-2d.c`, `convolution-2d.c`, …, plus `rewrites/` fusion), `src/runtime.c` (50,163 B, 1,327 lines), `src/memory-planner.c` (12,316 B), `src/memory.c` (13,172 B), `src/cache.c` (17,024 B — weights cache), `src/operator-run.c` (113,452 B) | ~1,150,000 B | P6, P10 | The graph layer plans which workspace buffer each value lives in (memory planner), reuses/resides tensors in a workspace allocator, caches packed weights, and executes nodes on a pthreadpool. Residency in the workspace *is* the execution precondition |
| pthreadpool topology binding: `pthreadpool_t` throughout `xnnpack.h`, `third_party/pthreadpool` BUILD, `src/mutex.c`, operator setup/run signatures | — | P10 | Execution is scheduled across a thread pool sized to the host's core topology; every operator and runtime entry point takes the pool explicitly |
| `src/operators/` (1,166,690 B / 26 files: `binary-elementwise-nd.c`, `unary-elementwise-nc.c`, `fully-connected-nc.c`, `average-pooling-nhwc.c`, `max-pooling-nhwc.c`, `convolution-nhwc.c`, …) + `src/tensor.c` (34,343 B), `src/microparams-init.c` (51,313 B), `src/params.c`, `src/tables/` (65,394 B — exp/log lookup tables) | ~1,300,000 B | P5 | The operator layer validates, looks the kernel up in the datatype config registry, sets up indirection/workspace, and dispatches to the selected microkernel. The lookup tables in `tables/` are portable math and are the kind of thing P5 says to port verbatim — the ported sigmoid/tanh use the same functions directly, not the tables |
| `ynnpack/` | 15,401,284 B / 524 files | P2, P5 | A whole second, newer kernel library carried in-tree (its own `kernels/`, `subgraph/`, `composites/`) — the same per-ISA/per-datatype pattern, again |
| `bench/` (3,696,059 B / 180), `test/` (13,951,082 B / 521), `tools/`, `scripts/` (1,804,424 B), `gen/`, `gemm_compiler/` | ~20,500,000 B | P8 | Benchmark/test/tool trees and the code-generation machinery (`scripts/generate-*.sh`, `gen/`) that fans one microkernel template (`.c.in` / `.S.in`) out into the per-ISA forest above |

## Patterns carried (catalogue numbers)

- **P2** — the same op compiled once per silicon target: the entire
  microkernel forest. This is the catalogue's purest instance — one
  binary-add exists as `f32-vbinary/` NEON, AVX, AVX2, AVX-512, SSE,
  RVV, WASM and scalar microkernels, and then again per datatype.
- **P3** — runtime host probing: the `cpuinfo` dependency and
  `hardware-config.c` (`cpuinfo_initialize()`, uarch mapping),
  `isa-checks.h`. Nothing in the field build probes: the 356-unit
  constitution is declared.
- **P5** — datatype-specialized kernel registries: `src/configs/*-config.c`
  tables per operator × datatype, and the datatype directory prefixes
  themselves (`f32-`, `f16-`, `qs8-`, `qd8-`, …). Field disposition
  per the task: **no unified-type promotion** — fp32/fp16/qs8 keep
  their encodings; this build ports fp32 honestly (dtype in the
  payload header) and names the rest as omitted.
- **P6** — local-memory residency: indirection buffers
  (`indirection.c`), the workspace allocator and memory planner
  (`memory.c`, `memory-planner.c`), the weights cache (`cache.c`).
  In the field build a payload lands once and resolves by address;
  there is no workspace to be resident in and no indirection table
  to build.
- **P10** — thread/process topology binding: `pthreadpool_t` in
  essentially every public signature, sized to host cores. Field
  dispatch is by address across the 356 units.
- **P8** — build-time silicon interrogation and per-arch packaging:
  CMake/Bazel arch configuration, the `.c.in`/`.S.in` generation
  machinery in `scripts/` + `gen/` + `gemm_compiler/`.
- **P1 / P4 / P9 in their CPU forms** — there are no named GPU devices,
  but the detected microarchitecture is the placement decision (P3/P9
  config selection swaps the whole kernel set per chip — a HAL swap),
  and indirection buffers + packed-weight layouts are the transfer
  engine into kernel-ready local buffers (counted under P6 above).
- **P7 — explicitly NOT carried, and not introduced:** XNNPACK never
  promotes either; each datatype family is separate by construction.
  The field build preserves that: fp32 only, other encodings omitted
  by name rather than unified into fp32.

## Honest thickness note

XNNPACK's silicon layer is not a binding around a portable core — it
*is* the library. Strip the per-ISA microkernels, the cpuinfo probing
that selects them, the datatype config registries, the indirection
buffers, and the workspace/pthreadpool runtime, and what remains is
the operator *mathematics* (elementwise arithmetic, GEMM, pooling)
and the subgraph *concept* (nodes executed in order). That is exactly
what the field conversion ports: a representative fp32 subset of the
operator surface, each op once, over landed payloads, and the
subgraph as a landed record of executed nodes. Everything else is
omitted by name, not quietly dropped.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `xnnpack-field/README.md`.
