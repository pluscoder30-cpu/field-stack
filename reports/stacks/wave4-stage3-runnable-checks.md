# Wave 4 — Stage 3 — Runnable checks

**Category: VERIFIED** — the coordinator re-ran all five check scripts
at rollup; results below are the coordinator's own run, matching each
child's recorded output file (the VA-API script's recorded output
carries 35 [PASS] lines; on the coordinator's re-run one persistence
line interleaved with its child-process output and a line-count grep
read 34 — FAIL count was 0 and the run's own verdict line read
RESULT: ALL PASS, as did every other script).

| Check script | Result |
|---|---|
| `check_cuda_field.py` | 41/41 PASS |
| `check_tensorrt_field.py` | 24/24 PASS |
| `check_intel_neo_field.py` | 35/35 PASS |
| `check_vaapi_field.py` | 35/35 PASS |
| `check_hsa_field.py` | 29/29 PASS |
| **Wave total** | **164/164 PASS** |

Every script imports only its field package (CUDA's also imports
`hip_field`/`openblas_field` through the field package itself — the
shared surfaces working as designed), every expected value is
hand-computed, and every script includes the cross-process
persistence gate.

Coverage highlights: CUDA — memcpy direction collapse, constitution
enumeration, saxpy launch, cuBLAS GemmEx in documented column-major
([20,43,22,51]), mixed-type refusal; TensorRT — matmul→bias→relu
[0, 5.5] by hand, elementwise chain [0, 40, 60], build-record
contents incl. the no-tactics assertion, engine resolved and
re-executed from a child process; NEO — the three-allocation-kind
collapse byte-identical, command-list ordering; VA-API — declared
profile/entrypoint enumeration, ordered begin/render/end dispatch
records; HSA — pool collapse, AQL-shaped dispatch record with saxpy
[10,20,30] → [12,24,36], signal semantics over recorded values.

## Corrections on the record

- **HSA — a real library bug.** First run 28/29: dispatch write-back
  in `hsa_queue_dispatch` was not persisted (a missing save). Fixed
  in the library; no expectation changed; re-run 29/29.
- **TensorRT — a real library bug.** First run crashed (KeyError in
  `Builder.build` — layer address read from the wrong record).
  Fixed; re-run 24/24.
- **VA-API — a real library bug.** First run failed on
  `PictureDispatch.end` reading the entrypoint off the wrong object.
  Fixed in `core.py`; no check logic changed; re-run 35/35.
- **CUDA — two fixes:** a missing `cudaMemcpyHostToHost` re-export,
  and the wave-2 stale-space pattern recurring (operands constructed
  in the wrong space) — fixed by constructing all openblas operands
  in the CUDA surface's own space; re-run 41/41.
- NEO passed on its first run.
