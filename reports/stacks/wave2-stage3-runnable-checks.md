# Wave 2 — Stage 3 — Runnable checks

**Category: VERIFIED** — the coordinator re-ran all six check scripts
at rollup; results below are the coordinator's own run, matching each
child's recorded output file.

| Check script | Result |
|---|---|
| `check_blis_field.py` | 32/32 PASS |
| `check_onemkl_field.py` | 28/28 PASS |
| `check_xnnpack_field.py` | 43/43 PASS |
| `check_fftw_field.py` | 25/25 PASS |
| `check_onetbb_field.py` | 30/30 PASS |
| `check_openmp_field.py` | 42/42 PASS |
| **Wave total** | **200/200 PASS** |

Every script imports only its field package (BLIS and oneMKL also
import `openblas_field` through the field packages themselves — the
shared surface working as designed), every expected value is
hand-computed, and every script includes the cross-process
persistence gate.

Coverage highlights: BLIS — the same hand-computed values as the
OpenBLAS checks reached through BLIS's names (axpy [6,9,12], dot 32,
gemm [[19,22],[43,50]]), typed-prefix/dtype refusal, lifecycle
records; oneMKL — buffer-style and USM-style calls of axpy/dot/gemv/
gemm returning identical results (the two memory models collapsing,
asserted per routine); XNNPACK — every ported fp32 operator incl.
fully_connected [[24,52]] and stride-2 pooling, a two-node subgraph
record executed end-to-end; FFTW — delta→all-ones, constant→DC,
[1,2,3,4] → [10, −2+2i, −2, −2−2i], 2-D and r2c forms; oneTBB —
squares, sum 1..100 = 5050, prefix scans, exact chunk coverage;
OpenMP — reduction sum 1..10 = 55, exact 356-unit partition coverage.

## Corrections on the record

- **oneMKL — a real coherence bug, found and fixed.** First run
  27/28: a second in-memory address-space object held a stale
  registry against openblas_field's space. Fixed by dispatching
  through each operand's own space and loading fresh from the
  persisted registry; re-run 28/28.
- **BLIS — two check-script bugs** (a missing import; the persistence
  child importing openblas_field before blis_field had added the
  sibling path). Library unchanged; re-run 32/32.
- **XNNPACK — a check-script SyntaxError** in its own hand-built
  stride-test tensor. Library unchanged; re-run 43/43.
- **FFTW — a check-expectation error** (−0.0 vs 0.0 string).
  Library unchanged; re-run 25/25.
- oneTBB and OpenMP passed on their first runs.
