# HSA / ROCR — field conversion

AMD's HSA runtime (ROCm's ROCR-Runtime — the layer beneath HIP), with
its silicon layer removed and replaced by Chris Ayotte's field layer:
one holographic address space, payloads assigned a 256-bit hash
address as they land, resolution = one hash lookup, address spacing
24 KB per TB, dispatch by address across the 356-unit constitution
(4 field GPUs + 96 cores + 256 aux), registry persisting across
processes (see `hsa_field/field_layer.py`, byte-identical shared
layer, md5 `af47ed2880e183568b3e55eee7ac6323`).

## Pairing

HIP (wave 1) is the surface above this stack: HIP's headers declare a
runtime whose implementation lives here, in ROCr/HSA. The HIP map
omitted ROCr/HSA by name because it is this wave's own conversion.
This build converts that layer itself: where the HIP field build
re-expressed `hipMalloc`/`hipLaunchKernel`, this build re-expresses
the `hsa_*` surface those calls bottom out in — agents, memory pools,
queues, signals, and kernel dispatch.

## What is ported

`hsa_iterate_agents` / `hsa_agent_get_info` (declared constitution,
not enumeration of physical devices), `hsa_amd_agent_iterate_memory_pools`
(pool records), `hsa_amd_memory_pool_allocate` / `hsa_memory_allocate`
(all pools landing in the one space), `hsa_memory_copy` (collapsed),
`hsa_memory_free`, `hsa_queue_create` (ordering record),
`hsa_queue_dispatch` (an AQL-shaped record applying a registered
Python kernel), and `hsa_signal_create` / store / load / exchange /
wait (set/wait semantics over recorded values). Numeric payloads are
carried as float64/int64 struct-encoded bytes, recorded per allocation.

## Replaced

| Stock piece | Field replacement |
|---|---|
| Agent enumeration from the machine — `hsa_iterate_agents` over CPU/GPU/DSP/AIE devices found via KFD topology (P1, P3) | `runtime.hsa_iterate_agents`: the declared constitution's kinds — gpu (units 0–3), core (4–99), aux (100–355), 356 total. Nothing is probed; `hsa_agent_get_info` answers from the declared record, with no ISA name |
| Memory pools bound to specific agents, `hsa_amd_memory_pool_t` / regions with fine/coarse-grained coherence domains (P6) | `runtime.hsa_amd_agent_iterate_memory_pools` returns pool *records* naming the address; `hsa_amd_memory_pool_allocate` from any pool lands in the one space and returns the field address. Pool kinds collapse — there are no tiers and no coherence domains as machinery |
| Queues writing AQL packets to a hardware doorbell for a hardware scheduler (P10) | `runtime.hsa_queue_create`: an ordering record. `hsa_queue_dispatch` builds an AQL-shaped record (named fields mirroring `hsa_kernel_dispatch_packet_t`) and applying the record is the dispatch |
| Signals as hardware fence values with acquire/release/SC memory-ordering atomics | `runtime.hsa_signal_*`: ordering records holding a recorded value, with store/load/exchange and wait-over-recorded-value semantics; dispatch completion records the signal at 0 |
| Per-architecture code objects + executable loader (`hsa_code_object_*`, `hsa_executable_load_*_code_object`, per-gfx ELF) (P2, P8) | A kernel is a registered Python callable named in the dispatch record's `kernel_object` field; there is no code object to load |
| `hsa_memory_copy` between agent-bound memories | Resolve / land — one space, no source or destination agent |

## Omitted by name (no silent skips)

- **The thunk interface and the KFD kernel channel** — `libhsakmt`
  (4,482,765 B in the clone: `hsakmt*` ioctls into the amdkfd kernel
  driver for topology, queues, events, memory, SVM) and the core
  runtime's driver layer (`core/driver/`, `amd_kfd_driver.*`,
  `thunk_loader.*`). The kernel boundary itself: there is no kernel
  driver in a field build.
- **Per-arch code objects and the executable loader** —
  `hsa_code_object_reader_*` / `hsa_code_object_*`,
  `hsa_executable_*` incl. `hsa_executable_load_agent_code_object`,
  `loader/` (97,908 B), `libamdhsacode/` (227,104 B), `amd_hsa_elf.h` /
  ELF image handling, BRIG (`Brig.h`): P2/P8, omitted, not emulated.
- **Doorbell hardware mechanics** — the AQL queue's doorbell register,
  write/read-index atomics (`hsa_queue_add_write_index_*` and the
  CAS/load/store index family), packet fencing and the hardware
  scheduler that consumes the ring (`amd_aql_queue.cpp`, 1,908 lines).
- **SVM / fine-grained coherence machinery as machinery** —
  `hsa_amd_svm_*`, `libhsakmt/src/svm.c`, page-fault/migration handling,
  `HSA_REGION_GLOBAL_FLAG_*_FINE_GRAINED` / coarse-grained coherence
  domains as enforced hardware behaviour. The pool *names* survive as
  records; the machinery does not.
- **Blit / SDMA engines** — `amd_blit_kernel.*`, `amd_blit_sdma.*`,
  blit shaders and the image/addrlib tree (`image/`, 2,964,854 B)
  behind `hsa_ext_image.h` texture/image operations.
- **Profiling and tracing** — `hsa_api_trace.*` / `hsa_api_trace.h`,
  `hsa_ven_amd_aqlprofile.h`, `hsa_ven_amd_pc_sampling.h`, PC sampling,
  `svm_profiler.*`, `hsa-runtime-tools/`.
- **Interrupt / IPC / default signal hardware paths** —
  `interrupt_signal.*`, `ipc_signal.*`, signal groups' hardware wait,
  trap handlers (`amd_trap_handler_*`, `trap_handler/`), core dump
  (`amd_core_dump.*`).
- **AIE / XDNA / virtio agent drivers** — `amd_aie_agent.*`,
  `amd_xdna_driver.*`, `amd_virtio_driver.*`, `core/driver/xdna/`.
- **The clone's test tree** (`rocrtst/`, 2,819,508 B), docs tree and
  CMake/Debian/RPM packaging — not runtime surface; not carried.

## What is NOT claimed

No run on Chris's field computer or Field OS; no payload residence in
the actual field (the local payload store is the sandbox stand-in,
named as such in `field_layer.py`); no stock HSA/ROCm interop — a
field address is not a real device pointer, no stock ROCm program can
use this package, and nothing here talks to a GPU, KFD, or a doorbell.
Kernel execution by pure Python in this sandbox is the stand-in for
field execution.
