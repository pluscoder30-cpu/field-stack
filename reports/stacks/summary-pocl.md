# Summary — pocl field teardown (wave 1)

Source: `https://github.com/pocl/pocl` (shallow clone `--depth 1`
into `pocl/`, read-only inventory only — never modified, executed,
built, or imported).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `pocl/` (working tree excl. `.git`) | 49,249,874 | 2,599 |
| Field build `pocl-field/` | 24,306 | 4 |

Shrink factor: **2026.2×** — stated plainly: most of that is the
implementation itself not being carried (the 11.3 MB `lib/kernel/`
OpenCL C builtin library, the LLVM compiler, every per-device driver,
and the examples/tests trees); the field build is the OpenCL API
surface re-expressed as a ported subset, not the whole implementation
in smaller form.

## Replaced

- Platform/device enumeration + host probing (`clGetPlatformIDs`,
  `clGetDeviceIDs`, `cpuinfo.c`, topology) → one platform (the field
  address space) and enumeration returning the declared 356-unit
  constitution: 4 field GPUs + 96 field cores + 256 aux.
- Per-device drivers (`lib/CL/devices/`: pthread, basic, HSA, CUDA,
  Level Zero, TCE, Vulkan, remote, TBB, AlmaIF, …) → dispatch by
  address across the 356 units; no driver per anything.
- Buffer allocation in global/local/private memory spaces
  (`clCreateBuffer`, `pocl_mem_management.c`, `bufalloc.c`) →
  `Buffer`: payload lands once in the one space, write/read by its
  256-bit address; cross-dtype writes are refused, never promoted.
- Command queues bound to a device → `CommandQueue` as an ordering
  record; `enqueue_nd_range` executes a registered kernel over
  resolved payloads with 1-D global-id semantics.
- OpenCL C compilation (`pocl_llvm_*`, `lib/llvmopencl/`,
  `clBuildProgram`) → `Program.register_kernel`: Python callables
  registered by name. No build step, pure Python stdlib.
- Shared layer copied byte-identical: `field_layer.py` md5
  `af47ed2880e183568b3e55eee7ac6323` (verified).

## Omitted by name

LLVM-based OpenCL C kernel compilation (all of `pocl_llvm_*` +
`lib/llvmopencl/`); per-device drivers (all of `lib/CL/devices/`);
HSA/CUDA/Level Zero/Vulkan device backends; SPIR-V ingestion; the
`lib/kernel/` builtin library; image/sampler objects; the
global/local/private memory-space model itself, SVM, sub-buffers and
pipes; events/profiling beyond the queue ordering record; GL/EGL/D3D
interop; command buffers and defined builtin kernels; the `pocld`
daemon and remote device discovery; the C ABI/ICD surface itself;
the clone's tests/examples/doc trees. Full list with reasons in
`pocl-field/README.md`.

## Checks — 27/27 PASS

`reports/stacks/checks/check_pocl_field.py` / `.output.txt` — imports
only `pocl_field`, expected values hand-computed. Covers
platform/device enumeration against the constitution numbers
(1 platform; 356 = 4 + 96 + 256, with boundary kinds at indices
3/4/99/100/355), buffer write/read round-trip (int and float, with
cross-dtype and length-mismatch refusals), a vector-add kernel over
an ND range ([1..5] + [10..50] = [11,22,33,44,55]), a second kernel
(saxpy: 2·[1,2,3] + [100,200,300] = [102,204,306], plus a float
scale kernel), dispatch sanity (64-hex address, unit inside the 356),
and the cross-process persistence gate (buffer landed in this process
resolved unchanged by address in a fresh process). First run passed
27/27 with no corrections; recorded in the script docstring.

## Pristine verification

`find pocl -newer reports/stacks/.clone-marker-pocl -type f -not -path '*/.git/*'`
returns **nothing** — the clone is untouched.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock OpenCL interop (no C ABI, no ICD, no
OpenCL C or SPIR-V execution). The pure-Python kernel execution here
is the sandbox stand-in for field execution, named as such in the
README.
