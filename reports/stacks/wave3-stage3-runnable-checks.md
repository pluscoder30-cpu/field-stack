# Wave 3 — Stage 3 — Runnable checks

**Category: VERIFIED** — the coordinator re-ran both check scripts at
rollup; results below are the coordinator's own run, matching each
child's recorded output file.

| Check script | Result |
|---|---|
| `check_mesa_field.py` | 50/50 PASS |
| `check_kernel_drm_field.py` | 51/51 PASS |
| **Wave total** | **101/101 PASS** |

Both scripts import only their field package, use hand-computed or
declared expectations, and include the cross-process persistence
gate. Both passed on their children's first runs and on the
coordinator's re-run; no corrections were needed this wave.

Coverage highlights: Mesa — screen caps against the constitution,
format-kept land/resolve round-trips, transfer semantics, a draw
dispatch record plus its registered op's hand-computed effect on a
small buffer (`00 01 02 ff` → `01 02 03 00`), fence ordering records;
kernel DRM — GEM land/resolve by handle-address, TTM placement
records naming the address with no tiers, the wave-1 pairing by
address equality, KMS record enumeration against declared values,
atomic commit contents and property ordering, fence/syncobj ordering
and signalling records.
