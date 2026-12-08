# CGAL — field build

Upstream: https://github.com/CGAL/cgal (shallow clone `--depth 1`,
branch `main`, HEAD `7e7bf3d64489adb66bb554dae916509480e3b0fd`,
read-only inventory only — never executed, imported, or built).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `cgal/` (working tree excl. `.git`) | 368,141,743 | 17,662 |
| Field build `cgal-field/` | 43,183 | 3 |

Shrink factor: **≈8,525×** — stated plainly: CGAL is 162 top-level
package directories, and this build ports ONE slice of it: the 2D
exact-predicate kernel (Kernel_23's orientation / oriented-circle
predicates, 299 files / 1,837,514 B), the filtered-predicate
pattern (Filtered_kernel, 65 / 367,747 B), one hull algorithm from
Convex_hull_2 (77 / 228,837 B), and the Delaunay defining property
from Triangulation_2 (270 / 2,961,976 B) — about 5.4 MB of upstream
source across four packages, of which the predicate/hull/Delaunay
core is a handful of headers. The factor mostly measures the other
~157 packages (see omissions); the ported slice is carried whole,
sign for sign.

## What was ported (for real, on hand-worked point sets)

In `cgal_field.py`, pure Python stdlib over the field layer v2
(`field_layer.py`, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`):

- `orientation_2_exact` — CGAL's orientation predicate as the sign
  of the determinant, computed over `fractions.Fraction` (the
  arbitrary-precision rational arithmetic CGAL reaches GMP for —
  no compiled substrate). Hand values +1 / −1 / 0, and the
  fractional determinant 5/36 exactly.
- `side_of_oriented_circle_2_exact` — the lifted incircle
  determinant (rows x, y, x²+y², 1), CGAL's CCW precondition
  enforced. Hand-worked on the circle through (0,0), (10,0),
  (0,10) (center (5,5), r²=50): determinants +3400 (inside),
  +5000 (the center), 0 (cocircular), −1100 (outside), each
  cross-checked by an independent circumcenter route in the checks.
- `orientation_2_filtered` — CGAL's filtered-predicate pattern
  (Filtered_kernel's `Filtered_predicate`): float determinant with
  Shewchuk's rigorous error bound decides when it clears the
  bound; the exact rational predicate decides otherwise; the stage
  taken is recorded in the landed result.
- **The case the whole library exists for:** n = 2²⁷,
  a=(0,0), b=(n+1, n), c=(n, n−1). Exact determinant **−1**;
  double-precision determinant **0.0** (n²−1 rounds to n² at 2⁵⁴),
  so float alone pronounces the triple collinear. The filter's
  bound at that magnitude (~24) refuses the float answer and the
  exact stage returns −1. All three facts are separate checks.
- `convex_hull_2` — CGAL's own `ch_graham_andrew` route (Andrew's
  monotone chain) over the exact predicate: extreme points CCW,
  collinear edge points excluded by an exact ZERO sign. Hand set
  of 8 points → hull [0,1,2,3], exact shoelace area 12.
- `delaunay_triangulation_2` + incidence — triangles by
  Delaunay_triangulation_2's defining property (circumcircle
  empty, decided by the exact incircle predicate over all triples;
  brute force, stated as such), with the TDS-style incidence
  structure (vertex→triangles, triangle→neighbours) as a landed
  payload. Hand set (square + center) → exactly the four center
  triangles; the empty-circle property is re-verified in the
  checks by an independent circumcenter computation.
- `FieldGeometry` — **points as phase-space records**: each point
  lands as its own payload (exact rational coordinates as
  numerator/denominator strings) at its own dynamic 256-bit
  address; predicates, hull, and Delaunay resolve points by
  address and compute over the resolved rationals; hull
  membership also lands carried on the dynamic binary waveform;
  every result lands as a payload named by the geometry-state
  payload; trust is live agreement, coherence vs the 0.5618
  threshold, dispatch by address across the 356 units.

Verified: 56/56 checks PASS, including the cross-process
persistence gate (a child process adopts the geometry from its
state address and reproduces hull, Delaunay, live agreement, and
coherence).

## Replaced

- GMP/MPFR compiled exact arithmetic + the CMake/Installation
  probe machinery that links it (P8) → Python `fractions`,
  exact rationals in pure stdlib; no build step, nothing probed.
- Kernel × number-type × filter-policy template registry (P5)
  → one implementation per predicate; the filter is a function,
  not an instantiation.
- TDS vertex/face handle identity (P19) and the stored incidence
  table believed because stored (P15 in lookup form) → points
  and incidence as landed payloads at dynamic addresses; agreement
  is recomputed (`verify_address`), never assumed.
- FPU rounding-mode interval arithmetic (the filter's silicon
  control register, `CGAL/FPU.h`) → Shewchuk's static error bound,
  which certifies the float sign without touching rounding modes.
  The filter's *pattern* is kept — see the candidate pattern in
  the teardown map.

## Omissions BY NAME

Everything else in the 162-directory census (full census with
sizes: `reports/waves6-8/teardown-map-cgal.md`, appendix). By
name, the substantial ones:

- **The rest of Kernel_23** — all 3D objects and predicates,
  constructions (intersections, circumcenters as constructions),
  the Cartesian/Homogeneous kernels, EPECK's exact constructions:
  only the 2D orientation and oriented-circle *predicates* are
  ported, in their exact form and (for orientation) filtered form.
- **Number_types beyond the rational idea** (213 files /
  1,197,145 B) — GMP/MPFR/CORE/LEDA wrappers, interval arithmetic
  as a type, quotient/root-of types: replaced by `fractions`,
  not ported.
- **CGAL_Core** (39 / 419,671 B), **Algebraic_foundations**
  (96 / 258,820 B), **Algebraic_kernel_d** (126 / 1,057,187 B),
  **Arithmetic_kernel**, **Modular_arithmetic** — the algebraic
  substrate below the kernels.
- **Triangulation machinery beyond the defining property** —
  Triangulation_2's incremental insertion and edge-flip engine,
  TDS_2/TDS_3, Triangulation_3 (235 / 2,814,687 B),
  Triangulation (109 / 979,370 B), the periodic / hyperbolic /
  sphere triangulation packages, Delaunay in 3D, and
  Segment_Delaunay_graph_2 / Apollonius_graph_2 (Voronoi-family
  diagrams generally, incl. Voronoi_diagram_2, 180 / 457,331 B).
  The field Delaunay is the empty-circle definition by brute
  force over triples — correct and exact at toy scale, and not
  CGAL's O(n log n) machinery.
- **Convex_hull_3** (83 / 674,066 B), **Convex_hull_d**,
  and the other Convex_hull_2 algorithms by name: `ch_bykat`,
  `ch_eddy`, `ch_jarvis`, `ch_melkman`, `ch_akl_toussaint`
  (only `ch_graham_andrew`'s route is ported; all six return the
  same documented extreme-point output).
- **Mesh generation and processing** — Mesh_2, Mesh_3
  (285 / 6,815,765 B), Surface_mesher, Tetrahedral_remeshing,
  Polygon_mesh_processing (136 / 2,847,931 B) and the whole PMP
  family (Boolean operations 438 / 3,223,880 B, Remeshing,
  Mesh_repair…), Surface_mesh (68 / 595,608 B) and
  Surface_mesh_* packages, Polyhedron, HalfedgeDS, SMDS_3,
  Linear_cell_complex, Combinatorial_map, Generalized_map.
- **Arrangements and 2D maps** — Arrangement_on_surface_2
  (1,801 files / 26,502,120 B, the largest package),
  Boolean_set_operations_2, Minkowski_sum_2/3, Straight_skeleton_2,
  Envelope_2/3, Polygon, Partition_2, Snap_rounding_2.
- **Nef polyhedra** — Nef_2, Nef_3 (243 / 2,206,179 B), Nef_S2.
- **Reconstruction and fitting** — Poisson_surface_reconstruction_3,
  Alpha_wrap_2 (81 / 11,533,103 B) / Alpha_wrap_3,
  Alpha_shapes_2/3, Scale_space_reconstruction_3,
  Advancing_front_surface_reconstruction, Jet_fitting_3,
  Point_set_processing_3, Polygonal_surface_reconstruction.
- **Spatial structures and searching** — AABB_tree
  (144 / 7,493,845 B), Spatial_searching, Spatial_sorting,
  SearchStructures, Orthtree, Box_intersection_d.
- **Solvers and numerics packages** — QP_solver
  (257 / 7,764,677 B), Solver_interface, Matrix_search,
  Polytope_distance_d, Principal_component_analysis.
- **Kernels beyond Kernel_23** — Kernel_d, NewKernel_d,
  Circular_kernel_2/3, Algebraic_kernel_for_circles/_for_spheres,
  Homogeneous_kernel (36 / 369,356 B), Cartesian_kernel.
- **Support and viewer tree** — Installation (352 / 1,133,370 B),
  Documentation (104 / 7,752,670 B), Data (264 / 69,156,496 B —
  example data, the single largest directory), GraphicsView,
  Basic_viewer, CGAL_ipelets, CGAL_ImageIO, Stream_support,
  Scripts, Maintenance, Testsuite, and every package's own
  tests/examples/doc subtrees throughout the census.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock-CGAL interop (no C++
headers, no kernel traits compatibility, no OFF/OFF-like file
formats); no performance claim — the Delaunay is an exact O(n⁴)
brute force over triples and the checks run on 5- and 8-point
hand sets, and say so.
