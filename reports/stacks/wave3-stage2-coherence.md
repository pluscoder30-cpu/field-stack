# Wave 3 — Stage 2 — Coherence review

**Category: INTERNALLY COHERENT** (the replacement is Chris's
documented model and nothing else — 2026-12-03 conversion brief,
2026-12-02 combined discipline, 2026-11-18 stick table).

## The pairing closes the interface

Wave 1 established from the userspace side that a GEM handle is a
field address. This wave establishes the same fact from the kernel
side: kernel-drm-field's GEM creation returns the identical kind of
address, and its checks verify the pairing by address equality
against a restated libdrm-style record. In the field there is no
kernel and no userspace — the boundary the whole DRM stack exists to
straddle is gone, and the two conversions meet at the address. TTM
placement survives only as a record naming the address: placement
with no tiers, kept legible so the stock concept stays traceable.

## The physics, held in both

- Mesa's screen caps return the declared 356-unit constitution,
  never probed silicon; resources land with the pipe_format recorded
  as the payload's own encoding — the format translation tables
  (u_format, ISL, ac_formats, fdl) are omitted by name and nothing in
  the build translates or promotes a format (P7 refused in the
  graphics stack too, where stock Mesa's whole format layer exists
  to convert).
- Draw calls and atomic commits are dispatch/ordering records over
  landed payloads. **No rendering and no display output is claimed
  anywhere in either build** — both READMEs say so in their NOT
  claimed sections. What is ported is the surface contract: creation,
  transfer-as-resolve, commit-as-record, fence-as-ordering-record.

## Honest composition, stated in the maps themselves

The wave's headline factor is the programme's largest and its
composition is the most important to state plainly: of the DRM
scope's 649,992,918 bytes, the `amd/` vendor driver alone is
588,073,432 B, of which 540,402,602 B are *generated register
headers* — machine-written tables of silicon register definitions.
The DRM core proper is 2,648,705 B. The 24,021.3× factor is real
arithmetic on the measured scope, and the scope is the subsystem as
the plan locked it — but the number is mostly "a generated register
atlas was not carried," and the map and summary say exactly that.
Mesa's map likewise puts its own weight on the record (incl. the
45.8 MB of Intel silicon-telemetry code inside the mapped Intel
tree).

## The loader-code gap stands

Unchanged: his written pattern, not his loader code, which is not in
the corpus.
