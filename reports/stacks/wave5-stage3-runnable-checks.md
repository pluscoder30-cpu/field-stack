# Wave 5 — Stage 3 — Runnable checks

**Category: VERIFIED** — the coordinator re-ran both check scripts at
rollup; results below are the coordinator's own run, matching each
child's recorded output file. Both passed on their children's first
runs; no corrections were needed this wave.

| Check script | Result |
|---|---|
| `check_onednn_field.py` | 52/52 PASS |
| `check_llvm_field.py` | 24/24 PASS |
| **Wave total** | **76/76 PASS** |

Both scripts import only their field package, use hand-computed
expectations, and include the cross-process persistence gate.

Coverage highlights: oneDNN — every ported primitive against
hand-computed values (convolution with a diagonal kernel →
[[6,8],[12,14]], inner_product [[24,52]], softmax on known values,
pooling windows), the reorder record round-trip with values
unchanged, descriptor records, dtype-mixing refusal; LLVM — the
target registry holding exactly the one declared target with
per-vendor names refused, (7+5)·3 = 36 computed over landed payloads,
load/store round-trip, a dispatch plan assigning all ops units
inside the 356, a second module reusing a stored intermediate
(36−4=32, 32·4=128), and a module record re-executed to the same
result from a fresh process.
