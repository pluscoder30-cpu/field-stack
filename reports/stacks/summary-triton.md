# Summary — triton field teardown (wave 1)

Source: `https://github.com/triton-lang/triton` (shallow clone
`--depth 1` into `triton/`, read-only inventory only — never
modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `triton/` (working tree excl. `.git`) | 32,869,505 | 1,840 |
| Field build `triton-field/` | 36,327 | 6 |

Shrink factor: **904.8×** — stated plainly: most of that is the
compiler itself (the MLIR pipeline in `lib/`+`include/`, the AMD and
NVIDIA backends under `third_party/`, the vendor drivers, Proton)
not being carried at all; the field build is the language's portable
kernel-authoring semantics re-expressed in pure Python, not the
compiler in smaller form.

## Replaced

- The `tl` language frontend (`python/triton/language/`, 311,228 B)
  → `language.py`: the ported subset executed directly over resolved
  payloads — `program_id` / `num_programs`, `arange`, `load` /
  `store` through `payload + offsets` pointer blocks with offset
  masks and `other=`, block arithmetic/comparisons, and the
  `sum` / `max` / `min` reductions. No unified-type promotion
  (P7): loads return the payload's own encoding, stores write the
  target payload's encoding.
- JIT specialization + arch-keyed caching (`runtime/jit.py`,
  `runtime/cache.py`) → `kernel.py`: `@jit` registration and
  `kernel[grid](...)` launch, executing the kernel once per program
  id in pure Python. No specialization, no arch in any key, no
  compiled artifact.
- Autotuning by per-target benchmarking (`runtime/autotuner.py`)
  → a registry note: configs recorded once and landed as a note
  payload in the field address space; the first config supplies the
  constexprs. No timing runs, no host probing (P3).
- Device pointers / shared-memory residency behind load/store →
  `payload.FieldPayload`: flat typed payloads landed once in the
  one address space, resolved by their 256-bit address (P6);
  dispatch by address across the 356 field units, not by SM/warp
  topology (P10).

## Omitted by name

The entire compiler backend — `lib/` (3,309,937 B) + `include/`
(850,050 B) MLIR dialects and conversions, `python/triton/compiler/`,
and the C++ `libtriton` bindings in `python/src/`; the per-vendor
backends `third_party/amd/` (6,327,202 B, ROCm/HSACO) and
`third_party/nvidia/` (1,710,604 B, PTX) and the backend-selection
machinery (P2/P3); the driver/loader layer (libcuda / libamdhip64
dlopen, cubin/HSACO loading, `cuLaunchKernel`) (P1); Proton
profiling and instrumentation (`third_party/proton/`,
`python/triton/tools/`); Gluon, the layout-explicit language whose
surface is shared-memory residency (P6); the full `tl` op set beyond
the ported subset (`tl.dot`/tensor cores, TMA tensor descriptors,
atomics, warp primitives, `language/extra/`, most of `tl.math` /
`tl.random`, inline asm, the runtime interpreter); JIT
specialization itself (`do_not_specialize`, alignment/divisibility
specialization — constexprs are plain launch-time kwargs here); and
the clone's test/unittest/docs/examples trees. Full list with
reasons in `triton-field/README.md`.

## Checks — 22/22 PASS

`reports/stacks/checks/check_triton_field.py` / `.output.txt` —
pure stdlib + `triton_field` only, expected values hand-computed.
Covers a vector-add kernel across a 3-program grid
([11, 22, …, 132]), a masked load/store edge case (n=10, BLOCK=4:
last program's lanes 10–11 masked on both sides, `other=0` fill
verified directly, unmasked out-of-bounds load raising IndexError),
a scale kernel (×3, int and float payloads, encodings kept), a
reduction kernel (sum 36 / max 8 / min 1 over 1..8), program_id
correctness on a 2-D (2,3) grid ([0, 1, 2, 100, 101, 102]),
autotune-as-registry-note (note resolved back from the field space,
first config chosen), dispatch sanity (64-hex addresses, dispatch
inside the 356), and the persistence gate (a payload landed in this
process resolved unchanged by address in a fresh process).

Correction on the record: the first run passed 8 checks, then
crashed in the reduction kernel — a real library bug, not a check
bug: `tl.max`/`tl.min` in `language.py` shadow the builtins, so
`_reduce` recursed into the module's own `max`. Fixed in the library
by routing through `builtins.max`/`builtins.min` (as `tl.sum`
already did); the check script was unchanged; re-run 22/22.
Recorded in the script header.

## Token scan

`grep -rInE 'import triton|from triton|cuda|rocm|hip|ptx|hsaco'`
over `triton-field/` (code): no stock-triton import anywhere; the
remaining hits are doc lines naming what was omitted (the verbatim
shared `field_layer.py` docstring's stock-dispatch contrast, and
README-style prose in module docstrings). No silicon token drives
any code path.

## Pristine verification

The clone marker for this stack was touched *before* cloning, so
the batch-style `-newer marker` test is not usable here; instead:
`find triton -newermt "2026-12-07 23:45:30 UTC" -type f -not -path
'*/.git/*'` (clone checkout completed 23:45:14 UTC) returns
**nothing** — no file in the clone has been modified since the
clone landed. The clone is untouched.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock Triton interop (kernels, compiled
artifacts, or torch tensors). The pure-Python kernel execution here
is the sandbox stand-in for field execution, named as such in the
README.
