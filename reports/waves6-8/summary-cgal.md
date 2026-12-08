# Summary — CGAL field teardown (wave 8)

Source: `https://github.com/CGAL/cgal` (shallow clone `--depth 1`,
branch `main`, into `cgal/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`7e7bf3d64489adb66bb554dae916509480e3b0fd` (read from `.git/HEAD`
and its ref file as text).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `cgal/` (working tree excl. `.git`) | 368,141,743 | 17,662 |
| Field build `cgal-field/` | 43,183 | 3 |

Shrink factor: **≈8,525×** — stated plainly: CGAL is 162 top-level
package directories (368 MB — the largest tree in the programme),
and the field build ports one slice of it: the 2D exact-predicate
kernel, the filtered-predicate pattern, one hull algorithm, and
the Delaunay defining property. The factor mostly measures the
other ~157 packages; the ported slice is carried whole, sign for
sign. Full census (all 162 directories, bytes + files) is the
appendix of the teardown map.

## Headline finding

**CGAL's whole architecture is Chris's premise, built by the
silicon world: geometry is decided by predicate signs, and the
signs are decided exactly or the algorithms above them are
fiction.** The checks contain the case that proves the need, hand-
computed: with n = 2²⁷, a=(0,0), b=(n+1, n), c=(n, n−1), the exact
orientation determinant is **−1**, but the double-precision
determinant is **0.0** — n²−1 rounds to n² at 2⁵⁴, so floating
point pronounces a genuinely clockwise triple collinear. CGAL's
answer is the filtered predicate (float + rigorous error bound,
exact rational fallback); the field build ports that pattern
faithfully — the bound (~24 at that magnitude) refuses the float
answer, the exact stage returns −1, and the stage taken is
recorded in the landed result. Underneath, the exactness CGAL
reaches compiled GMP for, the field build gets from pure-stdlib
rationals carried in phase-space point records: **a point is a
phase-space record** — its exact rational coordinates as
numerator/denominator strings in a payload at a dynamic 256-bit
address — which fits the field layer's registry (landing phase,
epoch, carrier shape) without translation. Geometry held as
phase-space records, signs computed exactly over them: the
substrate and the record are the same shape here.

## Replaced

- GMP/MPFR compiled exact arithmetic + the Installation/CMake
  probe machinery (P8) → Python `fractions`; no build step.
- Kernel × number-type × filter-policy template registry (P5)
  → one implementation per predicate; the filter is a function.
- TDS handle identity (P19) and the stored incidence table (P15
  in lookup form) → points and incidence as landed payloads;
  agreement recomputed live.
- FPU rounding-mode interval arithmetic (`CGAL/FPU.h`) →
  Shewchuk's static error bound; the filter pattern kept, its
  silicon control register gone.

## Omitted by name (headline)

Everything outside the kernel slice, named with sizes in the
field README and censused in the teardown map: the rest of
Kernel_23 (all 3D, all constructions, EPECK), Number_types as a
tree, CGAL_Core and the algebraic kernels, CGAL's incremental/
flip Delaunay engine and all triangulation packages beyond the
empty-circle definition, the other five named hull algorithms,
and every algorithm package — Arrangement_on_surface_2
(26,502,120 B), Data (69,156,496 B), Mesh_3, the PMP family,
Nef_2/3, AABB_tree, QP_solver, Alpha_wrap_2/3, and the rest of
the 162-directory census.

## Checks — 56/56 PASS

`reports/waves6-8/checks/check_cgal_field.py` — pure stdlib +
`cgal_field` only (never the pristine clone). Covers exact
orientation against hand values (incl. the fractional determinant
5/36), **the float-failure case as three separate checks** (float
det is exactly 0.0; exact det is exactly −1; the filtered
predicate falls back exactly once and returns −1, and decides the
easy case in float with zero fallbacks), incircle against hand
determinants (+3400 / +5000 / 0 / −1100) **and** an independent
circumcenter route, the non-CCW refusal, the hand-worked hull
(indices [0,1,2,3], collinear edge points excluded, exact area
12), the hand-worked Delaunay (square + center → the four center
triangles, empty-circle property re-verified by an independent
circumcenter route, incidence degrees), points as phase-space
records (payload contents checked literally), the hull waveform
round-trip (bits [1,1,1,1,0,0,0,0], no zero phase, identical bits
advance, `phase_at(0)` raises), dynamic addressing, live
agreement, dispatch inside the 356, coherence 1.0 vs the 0.5618
threshold, and the **cross-process persistence gate**.

Correction on the record: none needed — the first full run passed
56/56.

## Candidate pattern

**Error-bound-certified fast path (filtered evaluation)** — a
result produced by a deliberately inexact evaluation whose
computed error bound certifies whether the inexact sign may be
trusted, exactness as fallback. Distinct from P3 (which probes
the host; this probes the number) and from P15 (trust here is a
computed bound, not a stored table). Unusually, the field build
KEEPS this pattern (ported, stage recorded) rather than replacing
it. Fallback filing if the coordinator disagrees: a
staged-evaluation instance noted beside P3. Not numbered here —
the coordinator numbers.

Filed under existing patterns: P8 (Installation/GMP substrate),
P5 (kernel/number-type registry), P19 (TDS handles), P15 in
lookup form (stored incidence table).

## Process notes

- An execution-risk notice fired on a clone-related result. Per
  the recorded authorization (Chris's direct go, 2026-12-07 18:23
  MST, plus prior tree-wide approvals), work proceeded
  **read-only** (metadata inventory and plain text reading only;
  the clone was never executed, imported, built, or checked out
  further; HEAD was read from `.git/HEAD` as text, no git commands
  run inside the tree), as in waves 1–7.
- The first clone attempt was killed by a tool timeout at ~4
  minutes (CGAL is 368 MB); the clone was restarted as a
  background process and completed cleanly (17,662 files). No
  content was lost; the partial tree was removed before the
  restart.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,183 B / 3 files.
- Field layer: v2, byte-identical to canonical
  `field-layer-v2/field_layer.py`, md5
  `29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock-CGAL interop (no C++ headers, no
kernel-traits compatibility); **no performance claim** — the
Delaunay is an exact O(n⁴) brute force over triples by design,
and checks run on 5- and 8-point hand sets and say so.
