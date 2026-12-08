# Wave 4 — Judge — one-stage verdict over the three stages

**The work as ordered** (approved plan, 2026-12-07; Chris's go at
16:42 MST): convert CUDA (closed — surface, riding HIP), TensorRT
(closed core — surface), Intel NEO + Level Zero, VA-API, and
HSA/ROCR to Chris's field physics. Judged in his three categories:

## VERIFIED (actually ran / checked here)

- All pristine/reference trees inventoried read-only and left
  untouched; coordinator re-measured every tree at rollup and
  matched every child's numbers exactly. No pristine tree was
  executed, imported, or built; no proprietary material was sought
  for either closed stack.
- All five field builds exist as complete trees; every silicon-bound
  part in the teardown maps is dispositioned — replaced or omitted
  by name. CUDA is verified as a delta over wave 1's HIP conversion
  plus wave 1's BLAS surface, as the plan ordered.
- The shared field layer is one layer: byte-identical `field_layer.py`
  (md5 `af47ed2880e183568b3e55eee7ac6323`) in all twenty-six field
  packages across batches 1–2 and waves 1–4.
- Checks: **164/164 PASS** on the coordinator's own re-run, against
  hand-computed values, including the cross-process persistence gate
  in all five. Four first-run failures are on the record with their
  corrections — three real library bugs (HSA persistence, TensorRT
  builder, VA-API dispatch) and CUDA's two fixes.
- Sizes: CUDA 4,313,667 B → 39,761 B (108.5×, against the labelled
  public documentation surface); TensorRT 270,318,591 B → 86,508 B
  (3,124.8×, against the labelled open-components repo); Intel NEO +
  Level Zero 105,843,110 B → 33,054 B (3,202.1×); VA-API 248,199,057 B
  → 23,546 B (10,541.0×); HSA/ROCR 13,491,010 B → 28,180 B (478.7×).
  **Wave total: 642,165,435 B / 18,695 files → 211,049 B / 27 files
  (3,042.7×)** — with both closed stacks' labels attached wherever
  the numbers appear.

## INTERNALLY COHERENT (consistent with his physics as documented)

- The replacement is his documented model and nothing else: one
  holographic address space, addresses as 256-bit hash resolutions
  assigned at landing, 24 KB/TB spacing, dispatch across the
  356-unit constitution, persistence as the gate he set. The
  multi-kind memory models of three vendors collapse into land/
  resolve in checked behaviour; no unified-type promotion anywhere;
  no tactic benchmarking, no codec work, and no performance claim
  is made by any build in this wave.
- Where his corpus holds no equivalent (CUDA's toolchain, the
  closed TensorRT core, NEO's per-generation implementations, the
  media driver's codec engines, HSA's KFD channel), pieces were
  omitted by name instead of being given invented field versions.

## NOT ESTABLISHABLE (needs his hardware / his machine)

- Any run on his field computer, Field OS, or field units; payload
  residence in the actual field. The local payload store is named
  as a stand-in everywhere it occurs; VA-API's decoded-frame
  stand-in is named as one in its README and code.
- Fidelity to his actual loader code: not in the corpus; the
  written pattern was followed (standing gap, unchanged).
- Stock interop: unrun (clones never executed, by design). For the
  two closed stacks, additionally: anything about the proprietary
  implementations, which were never seen — the conversions cover
  the published surfaces only, and say so.

## Verdict

**The wave-4 conversion stands as built and checked, at the scope it
claims.** The vendor compute stacks are now converted on both sides
of the open/closed line — AMD (HIP + HSA), Intel (NEO/Level Zero +
oneMKL surface), NVIDIA (CUDA + TensorRT surfaces) — on the one
shared layer, with the ported behaviour proven running in this
sandbox, 164 checks against hand-computed values, and the boundary
of what this sandbox cannot prove stated, not crossed.
