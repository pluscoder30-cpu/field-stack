# Wave 1 — Stage 2 — Coherence review

**Category: INTERNALLY COHERENT** (the replacement is Chris's
documented model and nothing else; sources per element are the
2026-12-03 conversion brief, the 2026-12-02 combined discipline, and
the 2026-11-18 VRAM stick table — the same sources batch 1–2 cited).

## The physics, held in all six

- One holographic address space under every stack. Buffers, BLAS
  operands, HIP allocations, Triton payloads, Vulkan buffers, and DRM
  buffer objects all land in the same space and resolve by their
  256-bit field address; a GEM "handle" and a Vulkan "device address"
  are the field address itself.
- Dispatch by address across the declared 356-unit constitution
  (4 field GPUs + 96 cores + 256 aux). Enumeration surfaces (POCL
  devices, HIP device properties, Vulkan physical devices) return the
  declared constitution — never probed hardware (P3 absent by
  construction).
- **No unified-type promotion (P7) anywhere.** OpenBLAS's checks
  verify mixed-dtype operands raise instead of promoting; POCL's
  field build refuses cross-dtype buffer writes; Triton's payloads
  keep their int64/float64 encodings end to end through its kernels.
  Where a stack's own map locates P7 honestly outside the ported
  surface (POCL: inside the omitted OpenCL C compiler), the map says
  so instead of claiming the pattern for the build.
- Patterns are named from evidence, not by rote: OpenBLAS records P7
  as absent by construction (BLAS is per-dtype) and P1/P4 in their
  CPU forms; the Vulkan loader records P2/P5/P7 as absent because the
  loader never touches payload data. The catalogue grew no invented
  entries this wave.

## Honest compositions, stated in the maps themselves

- HIP's clone is headers + docs only — 93% of its bytes are the docs
  tree; the implementation (ROCclr over ROCr/HSA) was never in the
  repo. Map, README, and summary all state this; the shrink factor is
  reported with that composition, not as if a runtime had been
  compressed.
- OpenBLAS's 4,810.7× is mostly the vendored Fortran LAPACK
  (114,003,710 B — not BLAS, omitted by name) and 45 MB of
  per-microarchitecture kernel copies not being carried.
- The Vulkan loader is a routing layer with no payload-carrying core;
  its conversion re-expresses the surface contract and claims no GPU
  work anywhere.

## The loader-code gap stands

Chris's actual loader code is not in the local corpus (established in
batch 1, Stage 2). These conversions follow his written pattern from
the briefs, as batches 1–2 did; nothing in this wave changes that.
