# Teardown map — HSA / ROCR (AMD ROCR-Runtime, pristine clone, read-only inventory)

Clone source: `https://github.com/ROCm/ROCR-Runtime` (shallow clone, `--depth 1`)
Clone: `rocr-runtime/` — 13,491,010 bytes / 664 files (working tree excl. `.git`).
Untouched: verified at the end (see summary).

## Pairing with HIP

HIP (wave 1) sits **above** this stack: HIP's clone was headers + docs
whose implementation (ROCclr over ROCr/HSA) lives in other repos, and
its map omitted ROCr/HSA by name because HSA is this wave's own
conversion. The pairing, surface to layer:

| HIP surface (wave 1) | HSA layer beneath it (this wave) |
|---|---|
| `hipGetDeviceCount` / `hipGetDeviceProperties` | `hsa_iterate_agents` / `hsa_agent_get_info` over KFD-enumerated agents |
| `hipMalloc*` / memory pools | `hsa_memory_allocate` over agent-bound regions; `hsa_amd_memory_pool_allocate` over `hsa_amd_memory_pool_t` pools |
| `hipLaunchKernel` | AQL kernel-dispatch packet written to an `hsa_queue_t` ring |
| `hipStream*` / `hipEvent*` ordering | `hsa_queue_*` + `hsa_signal_*` (completion signals on packets) |
| `hipModuleLoad*` code objects | `hsa_code_object_*` + `hsa_executable_load_*_code_object` per ISA |

## Silicon-bound parts, inventoried

Public headers (`runtime/hsa-runtime/inc/`, 577,715 B) ARE the API
surface; unlike HIP, this clone also carries the implementation
beneath them (`runtime/hsa-runtime/core/`, the thunk, the loader).

| Part | Size / evidence | Patterns |
|---|---|---|
| `inc/hsa.h` — the core HSA API | 191,415 B, 5,752 lines; 161 distinct `hsa_*(` functions in `hsa.h`, 235 across `hsa.h` + `hsa_ext_amd.h` (132,595 B) | all below |
| Agent enumeration & info: `hsa_iterate_agents`, `hsa_agent_get_info`, `hsa_device_type_t` {CPU, GPU, DSP, AIE}, `HSA_AMD_AGENT_INFO_*` (chip id, compute-unit count, clocks, BDF id…); topology built from KFD in `core/runtime/amd_topology.cpp` (513 lines), `amd_cpu_agent` / `amd_gpu_agent` / `amd_aie_agent` | in headers + core | P1, P3 |
| Memory regions & pools: `hsa_region_t` with `HSA_REGION_GLOBAL_FLAG_FINE_GRAINED` / `COARSE_GRAINED` / `EXTENDED_SCOPE_FINE_GRAINED`; AMD pools `hsa_amd_memory_pool_t` (segments GLOBAL/READONLY/PRIVATE/GROUP), `hsa_amd_agent_iterate_memory_pools`, `hsa_amd_memory_pool_allocate`; `core/runtime/amd_memory_region.cpp` (644 lines) | in headers + core | P6 (residency/coherence model) |
| Queue / AQL packet path: `hsa_queue_create`, write/read-index atomic family (`hsa_queue_add_write_index_*`, CAS/load/store variants in 7 memory orderings), `hsa_kernel_dispatch_packet_t` (header/setup/workgroup/grid/private/group/`kernel_object`/`kernarg_address`/`completion_signal`); `core/runtime/amd_aql_queue.cpp` (1,908 lines) writes packets to the doorbell ring | in headers + core | P10 |
| Signals: `hsa_signal_create` + the store/load/add/and/or/xor/cas/exchange/subtract families × 7 memory orderings, `hsa_signal_wait_*`, signal groups; `core/runtime/signal.cpp` (446 lines), `default_signal` / `interrupt_signal` / `ipc_signal` | 301 `hsa_signal` mentions in `hsa.h` | P10 |
| Executable / code-object loader per arch: `hsa_code_object_reader_*`, `hsa_code_object_*`, `hsa_executable_*` incl. `hsa_executable_load_agent_code_object`, per-ISA (`hsa_isa_*`, gfx targets); `loader/` 97,908 B, `libamdhsacode/` 227,104 B, `amd_hsa_elf.h`, `Brig.h` (32,705 B) | in headers + loader trees | P2, P8 |
| Core runtime implementation: `core/` 1,873,026 B / 110 files (`core/inc` 531,964 B, `core/runtime` 1,021,414 B, `hsa.cpp` 2,816 lines) — agents, queues, signals, blit, loader glue, driver layer (`core/driver/`, `amd_kfd_driver`, `thunk_loader`) | P1, P3, P10 |
| Thunk to KFD: `libhsakmt/` 4,482,765 B — userspace thunk (`src/` 603,283 B, ~14,780 lines of C: `topology.c`, `queues.c`, `memory.c`, `events.c`, `svm.c`, `fmm.c`…) issuing ioctls to the amdkfd kernel driver; the kernel boundary | P1, P3, P4 |
| SVM & coherence machinery: `hsa_amd_svm_*` in `hsa_ext_amd.h`, `libhsakmt/src/svm.c`, `svm_profiler.*` — page migration / fine-grained coherence as enforced behaviour | P4, P6 |
| Blit / SDMA / image: `amd_blit_kernel`, `amd_blit_sdma`, blit shaders, `image/` 2,964,854 B (addrlib etc.), `hsa_ext_image.h` (56,383 B) | P4 |
| Profiling / tracing: `hsa_api_trace.h` (29,984 B) + `hsa_api_trace.cpp`, `hsa_ven_amd_aqlprofile.h`, `hsa_ven_amd_pc_sampling.h`, `hsa-runtime-tools/` 13,924 B | — (observability over silicon) |
| Tests, docs, packaging: `rocrtst/` 2,819,508 B, `runtime/docs/` 148,220 B, `samples/` 112,539 B, CMake/DEBIAN/RPM trees | — (not runtime) |

## Honest thickness note

This is the **thickest layer converted so far**: HIP was a declared
surface with no implementation in its clone; ROCR is the
implementation itself — 1.87 MB of core runtime plus a 4.48 MB thunk
whose whole job is talking to a kernel driver — and the HSA memory
model is a residency/coherence model (pools bound to agents,
fine/coarse-grained domains), not a flat address space. The field
build therefore re-expresses the declared `hsa_*` surface only:
agents, pools, queues, signals and dispatch as records over the one
space. The KFD channel, the doorbell mechanics, and the coherence
machinery have no field equivalent and are omitted by name, their
need superseded by shared addressing.

## Disposition

Re-expressed surface, replaced pieces, and every omitted piece by
name: the tables in `hsa-field/README.md`.
