# Summary — Intel NEO + Level Zero field teardown (wave 4)

Sources: `https://github.com/oneapi-src/level-zero` and
`https://github.com/intel/compute-runtime` — both shallow clones
(`--depth 1`), read-only inventory only — never modified, executed,
imported, or built. ONE stack: Level Zero is the API/loader
specification, NEO is Intel's implementation of it (plus OpenCL)
on Intel GPUs. Cross-reference: POCL's wave map inventories its
Level Zero backend from the consumer side; this summary is the
stack itself.

## Before / after

| | Bytes | Files |
|---|---|---|
| `level-zero/` (excl. `.git`) | 25,301,681 | 303 |
| `intel-neo/` (excl. `.git`) | 80,541,429 | 7,654 |
| **Stock total — combined** | **105,843,110** | **7,957** |
| Field build `intel-neo-field/` | 33,054 | 4 |

Shrink factor: **3,202.1×** — stated plainly: most of that is
NEO's implementation not being carried at all (the per-generation
trees, built-in kernels, SPIR-V compilation path, the OpenCL side,
SVM coherency machinery, sysman and tools — 80,541,429 B of the
stock total is NEO), plus the Level Zero loader/DDI dispatch and
validation/tracing layers; the field build is the Level Zero
surface (enumeration, context, queues/lists, the three
allocations, kernel registration and launch) re-expressed over
the shared field layer, not the stack in smaller form.

## Replaced

- Driver/device enumeration (`zeDriverGet`/`zeDeviceGet`, device
  properties with per-device engine counts) →
  `core.ze_driver_get` / `ze_device_get`: one driver, enumeration
  returns the declared constitution — 356 units as dispatch kinds
  (4 gpu / 96 core / 256 aux), never probed.
- Command-queue groups (hardware copy/compute/link engines) →
  dispatch kinds (gpu / core / aux): `CommandQueue` /
  `CommandList` are ordering records; a list's launches and copies
  execute in append order.
- `zeMemAllocDevice` / `zeMemAllocHost` / `zeMemAllocShared` →
  `core.ze_mem_alloc_device` / `ze_mem_alloc_host` /
  `ze_mem_alloc_shared`: **all three land in the one space and
  return the 256-bit field address** — the kind survives only as a
  label; identical payloads land byte-identically and round-trip
  identically through any of the three (checked).
- Context (`zeContextCreate`) → `core.Context`: a record landed
  in the one space, resolvable by its address.
- SPIR-V module creation + NEO per-generation compilation
  (`zeModuleCreate`, compiler interface, offline compiler) →
  `core.Module.register_kernel`: registered Python callables,
  applied over resolved payloads via a command-list record
  executed in order. No compilation, no build step.
- Loader/DDI dispatch and the validation/tracing layers →
  nothing to dispatch between: the package is imported directly.
- Shared layer copied byte-identical: `field_layer.py` md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

NEO's implementation entire as an implementation (the L0 core,
shared device/memory/command-stream machinery, DDI glue);
per-generation support trees (gen12lp / xe_hpg_core / xe_hpc_core
/ xe2_hpg_core / xe3_core / xe3p_core / generated register trees
and the per-gen `cmdlist_hw_*.inl` files); built-in kernels
(`shared/source/built_ins/kernels/*.builtin_kernel`) and SIP
kernels; the SPIR-V compilation path (compiler interface, device
binary formats, ocloc offline compiler, binary caches); the
OpenCL runtime side (`opencl/`, 12,828,294 B / 1,300 files) as a
named sibling surface; SVM/USM coherency machinery (unified
memory, CPU page-fault manager, migration, prefetch/advise);
sysman and metrics (the `zes*` API and NEO's `level_zero/sysman/`);
tools/tracing/validation layers (the `zet*`/`zer*` APIs, NEO
`level_zero/tools/`); events, fences, semaphores, images,
samplers, graphs, mutable command lists, fabric links, host
functions and the rest of the `ze*` surface beyond the ported
subset; direct-submission / hardware command-stream plumbing;
both repos' CMake build systems and the C headers as an ABI.
Full list with reasons in `intel-neo-field/README.md`.

## Checks — 35/35 PASS

`reports/stacks/checks/check_intel_neo_field.py` / `.output.txt` —
imports only `intel_neo_field`, expected values hand-computed /
declared. Covers driver/device enumeration vs the constitution
(356 units; gpu/core/aux counts 4/96/256; boundary kinds),
command-queue groups as dispatch kinds, the context as a landed
space record, the three allocation kinds returning resolvable
addresses with byte-identical landed payloads and identical
round-trip bytes in the one space, a command list with a kernel
(vector add) executed in order with hand-computed results
(incl. two launches in append order, a memory-copy record, and
saxpy with a scalar on the aux kind), dispatch sanity
hand-verified against `int(address[:8], 16) % 356`, and the
cross-process persistence gate. First run passed 35/35 with no
corrections; recorded in the script docstring.

## Pristine verification

Both clones were inventoried by plain reading and filesystem
measurement only — never executed, imported, built, or modified
during this wave. (A `git status` check inside the clones was not
run: the clone delivery flagged an execution-risk check on the
tool result, and git commands inside the clone content were
therefore not used. No file in either clone was written to by
this wave — a filesystem check finds 0 clone files newer than the
field build's first files, and all writes went to
`intel-neo-field/` and `reports/`.)

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; **no stock Level Zero/NEO interop** (nothing
here can be loaded by the stock loader, consume a stock `ze_*`
handle or SPIR-V module, or enumerate/run on an actual Intel GPU);
no C ABI.
