# Summary — openmp (libomp) field teardown (wave 2)

Source: `https://github.com/llvm/llvm-project` — **sparse + shallow
checkout, `openmp/` subtree only** (`git clone --depth 1
--filter=blob:none --sparse`, `git sparse-checkout set openmp`, HEAD
`d262c5970214c2c295c8bbc94bc9ba30e0b2294f`), read-only inventory
only — never modified, executed, built, or imported. **Scope lock:
the pristine scope is the openmp subproject subtree of llvm-project
only — LLVM itself is wave 5, separately scoped, and was neither
measured nor inventoried here.** All before-numbers below are that
subtree, labelled as such.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock subtree `llvm-openmp/openmp/` (the openmp subproject subtree of llvm-project @ shallow sparse checkout, excl. `.git`) | 7,879,025 | 919 |
| Field build `openmp-field/` | 25,747 | 4 |

Shrink factor: **306.0×** — stated plainly: most of that is the
thread machinery itself not being carried (the KMP runtime core,
affinity/topology, barrier/spin machinery, the device-offload
runtime, OMPT/OMPD, tools, and the tests/docs trees); the field
build is the runtime's query surface and worksharing semantics
re-expressed as a ported subset, not the whole runtime in smaller
form.

## Replaced

- Team sizing from the host (`kmp_runtime.cpp`; `OMP_NUM_THREADS` /
  `omp_get_num_procs()` defaults in `kmp_settings.cpp`) → the
  declared constitution: `omp_get_num_threads()` =
  `omp_get_max_threads()` = `omp_get_num_procs()` = 356
  (4 field GPUs + 96 field cores + 256 aux). No probing, no
  environment ICVs read.
- Affinity + topology detection (`kmp_affinity.cpp`,
  `kmp_topology_t`, masks) → `omp_get_thread_num(payload)`: the
  dispatch unit resolved from the payload's 256-bit address.
  No affinity, no pinning.
- Worksharing loop dispatch (`kmp_dispatch.cpp`, `kmp_sched.cpp`) →
  `partition_indices` / `parallel_for`: the payload's dispatch unit
  is the base, index `i` → unit `(base + i) % 356`; coverage exact.
- Barrier / spin-wait synchronisation (`kmp_barrier.cpp`,
  `kmp_wait_release.*`) → no threads and no waits: a construct
  completes when its partition has been applied and its result
  landed. No spin waits.
- Ported behaviour: payload landing/resolution with the persistence
  gate, parallel-for over a landed payload (results landed as a new
  payload), reduction (`sum`/`prod`/`min`/`max` or a
  `(callable, identity)` pair), and sections as named task records
  (name, result, address, dispatch unit).
- Shared layer copied byte-identical: `field_layer.py` md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

The KMP thread machinery itself (team creation, thread lifecycle,
thread-private storage); affinity/topology detection; barrier/spin
implementations and locks; the device-offload surface in this
subtree (`device/`, `kmp_device_env.*` — the host-side libomptarget
plugins live outside `openmp/` and were out of scope); the OMPT
tooling interface and `tools/` (Archer, multiplex, omptest); OMPD
(`libompd/`); the Fortran and full C/C++ bindings beyond the ported
surface (`kmp_ftn_*`, `module/`, unported `omp_*` routines, the
`__kmpc_*` compiler-facing routines, and the tasking engine behind
them); the per-OS/per-arch `z_*` platform layer and CMake host
probing; vendored ITT notify, runtime statistics, stub mode; and
the subtree's tests, docs and build trees. Full list with reasons
in `openmp-field/README.md`.

## Checks — 42/42 PASS

`reports/stacks/checks/check_openmp_field.py` / `.output.txt` —
imports only `openmp_field`, expected values hand-computed. Covers
num_threads = 356 with the 4/96/256 split, payload landing /
round-trip and dtype, `omp_get_thread_num` hand-verified against
`int(address[:8], 16) % 356` with kinds at the hand-stated
boundaries, partition coverage exact on a 720-item payload (all 356
units reached, all three dispatch kinds reachable, first 8 units ×3
and the rest ×2, no overlap/gap), parallel-for doubling
([1..6] → [2,4,6,8,10,12]) and index passing, reduction sum
(1..10 = 55) / prod / min / max / callable form and its refusals,
sections as named task records, and the cross-process persistence
gate (payload landed in this process resolved unchanged — values
and dispatch unit — in a fresh process). First run passed 42/42
with no corrections; recorded in the script docstring.

## Token scan

`grep -rInE 'cuda|rocm|hip|mps|metal|torch\.device|dlpack|import torch'`
over `openmp-field/`:

- Three benign hits only: `field_layer.py:143` — a doc line in the
  verbatim shared layer contrasting stock dispatch (`cuda:0, mps,
  cpu`) with field dispatch; and `runtime.py:56-57` — the substring
  `mps` inside `json.dumps`, a false positive, not a token.

## Pristine verification

`find llvm-openmp/openmp -newer reports/stacks/.clone-marker-openmp -type f -not -path '*/.git/*'`
returns **nothing** — the pristine subtree is untouched.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock libomp interop (no compiled ABI, no
`__kmpc_*` surface); no speedup claim — execution in the field
build is sequential Python, the sandbox stand-in for field
execution, named as such in the README.
