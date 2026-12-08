# Wave 1 — Stage 3 — Runnable checks

**Category: VERIFIED** — the coordinator re-ran all six check scripts
at rollup; results below are the coordinator's own run, matching each
child's recorded output file.

| Check script | Result |
|---|---|
| `check_openblas_field.py` | 42/42 PASS |
| `check_pocl_field.py` | 27/27 PASS |
| `check_hip_field.py` | 28/28 PASS |
| `check_triton_field.py` | 22/22 PASS |
| `check_vulkan_loader_field.py` | 31/31 PASS |
| `check_libdrm_field.py` | 29/29 PASS |
| **Wave total** | **179/179 PASS** |

Every script imports only its field package (never the pristine clone,
never the stock library it replaces), every expected value is
hand-computed, and every script includes the cross-process persistence
gate (land in the parent process, resolve byte-identical in a child
process).

Coverage highlights: OpenBLAS — every ported routine, all gemm
transpose paths, trsm on both sides, float32 paths, mixed-dtype
refusal; POCL — constitution enumeration incl. boundary unit kinds,
vector-add and saxpy kernels over ND ranges; HIP — the memcpy-named
surface with all copy kinds collapsed, saxpy launch, stream ordering
records; Triton — multi-program grids, masked edge case (n=10,
BLOCK=4), reductions, 2-D program_id; Vulkan loader — enumeration of
the 356 in the 4/96/256 split, dispatch-table resolution of exactly
the 13 ported entry points (unported names resolve to `None`,
forwarded nowhere); libdrm — buffer round-trip by handle-address,
prime sharing between records, display-plane records.

## Corrections on the record

- **Triton — a real library bug, found and fixed.** First run passed
  8 checks then crashed: `tl.max`/`tl.min` shadowed the builtins, so
  the reduction helper recursed. Fixed in the library
  (`builtins.max/min`); check script unchanged; re-run 22/22.
- **Vulkan-Loader — a check-expectation error.** First run failed
  1/31: the script hand-counted a test payload as 38 bytes (actually
  34). The library was right; the expectation was fixed; re-run 31/31.
- OpenBLAS, POCL, HIP, libdrm passed on their first runs (OpenBLAS
  removed one dead drafting line from its triangular solver and
  re-ran to the same 42/42; recorded in its docstring).
