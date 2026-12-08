# Teardown map — CGAL (wave 8)

Upstream: https://github.com/CGAL/cgal — shallow clone `--depth 1`,
branch `main`, HEAD `7e7bf3d64489adb66bb554dae916509480e3b0fd`
(read from `.git/HEAD` and its ref file as text; no git commands run
inside the tree). Working tree excl. `.git`: **368,141,743 bytes /
17,662 files**, in **162 top-level directories** — CGAL's package
layout: each top-level directory is one package (plus support dirs
`Data/`, `Documentation/`, `Installation/`, `Scripts/`,
`Maintenance/`, `Testsuite/`, `LICENSES/`). Read-only inventory
only — never executed, imported, or built.

## What CGAL is made of

CGAL is the Computational Geometry Algorithms Library: a federation
of ~100+ algorithm packages over one kernel. The load-bearing idea,
and the reason this item is Chris's home ground, is that **geometry
is decided by predicates and predicates are decided exactly**:

- **Kernel_23** (299 files / 1,837,514 B) — geometric objects
  (Point_2, Segment_2, Circle_2…) and the predicates over them:
  `orientation_2` is the sign of a 2×2 determinant;
  `side_of_oriented_circle_2` is the sign of the lifted 4×4
  determinant (rows x, y, x²+y², 1). Signs, not approximations,
  drive every algorithm above the kernel.
- **Filtered_kernel** (65 files / 367,747 B) — the filtered
  predicate pattern: `Filtered_predicate.h` (Sylvain Pion) wraps an
  exact predicate EP and an approximate predicate AP with
  converters; the approximate evaluation runs in interval
  arithmetic (`Interval_nt.h`, `Uncertain.h`) and its result is
  accepted only when the interval certifies the sign — otherwise
  the exact predicate decides. The shipped kernels instantiate
  this as EPICK (Exact Predicates, Inexact Constructions) and
  EPECK (…Exact Constructions) in Kernel_23's
  `Exact_predicates_*_kernel.h`.
- **Number_types** (213 files / 1,197,145 B) — the exact arithmetic
  underneath: `Gmpz.h`, `Gmpq.h`, `Gmpfr.h`, `Gmpfi.h` — CGAL's
  signs are ultimately GMP/MPFR integer and rational arithmetic,
  plus `Interval_nt.h` for the filter stage.
- **Convex_hull_2** (77 files / 228,837 B) — hull algorithms by
  name: `ch_bykat`, `ch_eddy`, `ch_jarvis`, `ch_melkman`,
  `ch_akl_toussaint`, and `ch_graham_andrew` — Andrew's monotone
  chain, the route ported here. Documented output: the extreme
  points, counterclockwise; collinear points on an edge are not
  extreme and are not returned.
- **Triangulation_2** (270 files / 2,961,976 B) +
  **TDS_2** (53 / 518,444 B) — triangulations over a
  vertex/face-handle data structure. `Delaunay_triangulation_2.h`
  decides flips and insertions by `side_of_oriented_circle(...) ==
  ON_POSITIVE_SIDE` (lines 559, 607, 626 in the cloned header) —
  the Delaunay property *is* the incircle predicate: a face is
  Delaunay iff its circumcircle is empty.

Everything else — the other ~150 directories — is algorithm
packages built on that kernel (meshing, arrangements, Nef
polyhedra, polygon mesh processing, alpha shapes, Minkowski sums,
spatial searching…), plus the support tree. Full census with sizes
is the appendix below; the field build's README names the omissions
against it.

## Where the silicon assumptions live

- **P8 — build-time interrogation, at library scale.** CGAL is
  header-mostly but not build-free: `Installation/` (352 files /
  1,133,370 B) is CMake machinery that probes the host for GMP,
  MPFR, Boost, Eigen, Qt and generates `CGAL/config.h`; the exact
  arithmetic itself is a compiled C library (GMP/MPFR) linked per
  platform. The geometry is portable; its *substrate* is compiled
  silicon code selected at configure time.
- **P5 — kernel/number-type registries.** Behaviour is selected by
  traits templates: kernel × number type × filter policy is a
  compile-time registry of instantiations (EPICK vs EPECK vs
  Cartesian vs Homogeneous kernels, Gmpq vs CORE vs LEDA number
  types). One algorithm exists as a template fanned over the
  registry — the header-era form of P2's per-target copies.
- **P19 — handle/index identity in the TDS.** Triangulation
  vertices and faces are identity-by-handle into the data
  structure's own containers; a vertex *is* its slot. (Filed as an
  instance; the field build's points are addresses, not slots.)
- **P15 in lookup form.** The triangulation data structure is a
  stored incidence table believed because it is stored; the field
  build lands the incidence as a computed payload and re-derives
  agreement live.
- **Interval arithmetic as FPU-mode machinery.** The filter stage
  depends on directed rounding — `CGAL/FPU.h` manipulates the
  floating-point unit's rounding modes, a literal silicon control
  register. The field port keeps the filter's *shape* (float +
  rigorous bound, exact fallback) with Shewchuk's static error
  bound, which needs no rounding-mode control.
- **Candidate P-new — error-bound-certified fast path (filtered
  evaluation).** A result is produced by a deliberately inexact
  evaluation whose *error bound*, computed alongside, certifies
  whether the inexact sign may be trusted; exactness is the
  fallback, not the default path. This is a distinct data model —
  the trust object is a bound, not a value and not a stored table —
  and it is the one CGAL pattern the field build deliberately
  KEEPS (ported, with its stage recorded per call). Fallback
  filing if the coordinator disagrees: a staged-evaluation instance
  noted beside P3 (runtime route selection), though P3 probes the
  host and this probes the *number*. Coordinator to number.

## What the field build does instead

`cgal-field/cgal_field.py`, pure stdlib over field layer v2:

- **Points as phase-space records.** A point lands as its own
  payload — exact rational coordinates as numerator/denominator
  strings — at a dynamic 256-bit address. This fits the field
  layer naturally: the registry already holds phase-space records
  (landing phase, epoch, carrier shape), and a point payload is
  one more such record whose content is a position in the plane,
  held exactly. Identity is the landing address (not P19's slot);
  predicates resolve payloads by address and compute over the
  resolved Fractions — Python's `fractions` IS the arbitrary-
  precision rational arithmetic CGAL reaches GMP for, with no
  compiled substrate (no P8).
- **The exact predicates, ported as signs:** `orientation_2_exact`
  (the determinant, over Fractions), `side_of_oriented_circle_2_
  exact` (the lifted determinant, +3400 / +5000 / 0 / −1100 on the
  hand-worked circle), with CGAL's CCW precondition enforced.
- **The filter, kept as a pattern:** `orientation_2_filtered` —
  float determinant + Shewchuk bound; float decides only when it
  clears the bound, exact Fraction decides otherwise, and the
  stage taken is recorded in the landed result.
- **The case that justifies all of it, in the checks:** with
  n = 2²⁷, a=(0,0), b=(n+1, n), c=(n, n−1), the exact determinant
  is **−1** but the double determinant is **0.0** (n²−1 rounds to
  n² at 2⁵⁴) — float alone calls three near-collinear points
  collinear; the filter's bound (~24 at that magnitude) refuses
  the float answer and the exact stage returns −1.
- **Hull:** CGAL's own `ch_graham_andrew` route (monotone chain)
  over the exact predicate — collinear edge points fall to an
  exact ZERO sign, not a rounding accident. Hand set: hull
  [0,1,2,3], exact area 12.
- **Delaunay:** the empty-circumcircle definition decided by the
  exact incircle predicate over all triples (brute force, stated
  as such), plus the TDS-style incidence structure (vertex→
  triangles, triangle→neighbours) landed as a payload. Hand set
  (square + center): exactly the four center triangles.
- Hull membership also lands on the dynamic binary waveform;
  every result lands as a payload named by the geometry-state
  payload; trust is live agreement, coherence vs 0.5618, dispatch
  across the 356 units, and the cross-process persistence gate is
  in the checks (56/56 PASS).

## Scope boundary, plainly

Ported: the 2D exact-predicate kernel slice (orientation,
incircle), the filtered-orientation pattern, 2D convex hull
(graham-andrew route), and a small Delaunay incidence structure by
the defining empty-circle property. NOT ported: everything else in
the 162-directory census — all 3D geometry, all other kernels and
number types, CGAL's incremental/flip Delaunay machinery, and
every algorithm package. Named with sizes in the field README;
full census below.

## Appendix — full top-level census (bytes / files / directory)

| Directory | Files | Bytes |
|---|---|---|
| Data/ | 264 | 69156496 |
| Arrangement_on_surface_2/ | 1801 | 26502120 |
| Surface_mesh_deformation/ | 482 | 17964112 |
| Alpha_wrap_2/ | 81 | 11533103 |
| Surface_mesh_simplification/ | 144 | 9003333 |
| QP_solver/ | 257 | 7764677 |
| Documentation/ | 104 | 7752670 |
| Surface_mesh_parameterization/ | 89 | 7626642 |
| AABB_tree/ | 143 | 7493845 |
| Periodic_2_triangulation_2/ | 115 | 7454940 |
| Mesh_smoothing_3/ | 49 | 6951474 |
| Mesh_3/ | 285 | 6815765 |
| PMP_Remeshing/ | 113 | 6503878 |
| Periodic_3_triangulation_3/ | 203 | 5946835 |
| Poisson_surface_reconstruction_3/ | 59 | 5938945 |
| Periodic_3_mesh_3/ | 51 | 5593387 |
| Lab/ | 552 | 4822681 |
| BGL/ | 253 | 4564347 |
| PMP_Mesh_repair/ | 159 | 4357847 |
| Constrained_triangulation_3/ | 103 | 4356226 |
| Alpha_shapes_3/ | 88 | 4017779 |
| Point_set_processing_3/ | 151 | 3948769 |
| Isosurfacing_3/ | 85 | 3842638 |
| Linear_cell_complex/ | 217 | 3503772 |
| Alpha_wrap_3/ | 88 | 3459116 |
| PMP_Boolean_operations/ | 438 | 3223880 |
| Segment_Delaunay_graph_2/ | 144 | 2999778 |
| Triangulation_2/ | 270 | 2961976 |
| Frechet_distance/ | 197 | 2884497 |
| Polygon_mesh_processing/ | 136 | 2847931 |
| Triangulation_3/ | 235 | 2814687 |
| Polygonal_surface_reconstruction/ | 33 | 2806814 |
| Polyline_simplification_2/ | 74 | 2639048 |
| Surface_mesh_topology/ | 126 | 2602884 |
| GraphicsView/ | 318 | 2329737 |
| Periodic_4_hyperbolic_triangulation_2/ | 87 | 2314036 |
| Skin_surface_3/ | 90 | 2312127 |
| Surface_mesh_approximation/ | 49 | 2304716 |
| Shape_detection/ | 120 | 2268744 |
| Ridges_3/ | 42 | 2237367 |
| Nef_3/ | 243 | 2206179 |
| Tetrahedral_remeshing/ | 63 | 2199225 |
| Stream_lines_2/ | 65 | 2107560 |
| Stream_support/ | 177 | 2094117 |
| Straight_skeleton_2/ | 334 | 2057962 |
| Scale_space_reconstruction_3/ | 47 | 2024709 |
| Kinetic_surface_reconstruction/ | 28 | 1952659 |
| Boolean_set_operations_2/ | 223 | 1915654 |
| Kernel_23/ | 299 | 1837514 |
| Visibility_2/ | 88 | 1762945 |
| Triangulation_on_sphere_2/ | 60 | 1708602 |
| Jet_fitting_3/ | 37 | 1618247 |
| Combinatorial_map/ | 98 | 1616424 |
| Mesh_2/ | 98 | 1525274 |
| STL_Extension/ | 183 | 1474508 |
| Minkowski_sum_2/ | 188 | 1451203 |
| Surface_mesh_segmentation/ | 49 | 1306671 |
| Barycentric_coordinates_2/ | 107 | 1257627 |
| Classification/ | 82 | 1256776 |
| Generalized_map/ | 79 | 1249726 |
| Surface_mesher/ | 97 | 1228936 |
| Circular_kernel_2/ | 148 | 1207632 |
| Polyhedron/ | 109 | 1200184 |
| Number_types/ | 213 | 1197145 |
| Kinetic_space_partition/ | 108 | 1181132 |
| Segment_Delaunay_graph_Linf_2/ | 117 | 1139371 |
| Installation/ | 352 | 1133370 |
| Nef_2/ | 82 | 1130698 |
| SMDS_3/ | 59 | 1066629 |
| Algebraic_kernel_d/ | 126 | 1057187 |
| Convex_decomposition_3/ | 49 | 994124 |
| Nef_S2/ | 60 | 986397 |
| Triangulation/ | 109 | 979370 |
| Polynomial/ | 139 | 974790 |
| Optimal_transportation_reconstruction_2/ | 78 | 928965 |
| Heat_method_3/ | 34 | 867984 |
| TDS_3/ | 75 | 826162 |
| Bounding_volumes/ | 151 | 820473 |
| Shape_regularization/ | 106 | 765519 |
| Optimal_bounding_box/ | 40 | 757601 |
| Apollonius_graph_2/ | 112 | 754367 |
| Spatial_sorting/ | 79 | 712322 |
| Spatial_searching/ | 139 | 710637 |
| Circular_kernel_3/ | 135 | 709107 |
| Convex_hull_3/ | 83 | 674066 |
| Intersections_3/ | 186 | 672848 |
| Kernel_d/ | 140 | 670068 |
| Surface_mesh_shortest_path/ | 67 | 645460 |
| Basic_viewer/ | 35 | 640197 |
| Subdivision_method_3/ | 62 | 618549 |
| Three/ | 41 | 612138 |
| Triangulation_on_hyperbolic_surface_2/ | 46 | 601953 |
| Envelope_3/ | 121 | 600849 |
| Surface_mesh/ | 68 | 595608 |
| Principal_component_analysis/ | 70 | 593338 |
| CGAL_ipelets/ | 69 | 592356 |
| SearchStructures/ | 57 | 587004 |
| Generator/ | 86 | 579338 |
| Orthtree/ | 68 | 562454 |
| Surface_mesh_skeletonization/ | 38 | 560132 |
| Weights/ | 80 | 559112 |
| CGAL_ImageIO/ | 52 | 556842 |
| Interpolation/ | 65 | 518933 |
| TDS_2/ | 53 | 518444 |
| Advancing_front_surface_reconstruction/ | 37 | 464038 |
| NewKernel_d/ | 75 | 461492 |
| Voronoi_diagram_2/ | 180 | 457331 |
| Polygon_repair/ | 128 | 454777 |
| HalfedgeDS/ | 89 | 453241 |
| Cartesian_kernel/ | 55 | 438806 |
| Partition_2/ | 91 | 436517 |
| Envelope_2/ | 41 | 422421 |
| CGAL_Core/ | 39 | 419671 |
| Hyperbolic_triangulation_2/ | 68 | 413224 |
| Homogeneous_kernel/ | 36 | 369356 |
| Filtered_kernel/ | 65 | 367747 |
| Surface_sweep_2/ | 178 | 360980 |
| Barycentric_coordinates_3/ | 49 | 360267 |
| Snap_rounding_2/ | 60 | 360233 |
| Circulator/ | 32 | 356607 |
| LCC_processing/ | 44 | 348658 |
| Algebraic_foundations/ | 96 | 258820 |
| Cone_spanners_2/ | 47 | 247898 |
| Minkowski_sum_3/ | 36 | 240817 |
| Polytope_distance_d/ | 60 | 237409 |
| Intersections_2/ | 51 | 237304 |
| Convex_hull_2/ | 77 | 228837 |
| Polygon/ | 69 | 220440 |
| Scripts/ | 59 | 218679 |
| Box_intersection_d/ | 63 | 216271 |
| Convex_hull_d/ | 26 | 202744 |
| Maintenance/ | 32 | 190270 |
| Distance_3/ | 36 | 182307 |
| Alpha_shapes_2/ | 38 | 180731 |
| Point_set_3/ | 34 | 171198 |
| LICENSES/ | 11 | 150881 |
| Solver_interface/ | 37 | 148748 |
| Algebraic_kernel_for_spheres/ | 21 | 139902 |
| Inscribed_areas/ | 49 | 139701 |
| Set_movable_separability_2/ | 41 | 124154 |
| Matrix_search/ | 30 | 109188 |
| Property_map/ | 26 | 88946 |
| Point_set_2/ | 29 | 84637 |
| Distance_2/ | 26 | 79076 |
| Surface_mesh_decomposition/ | 7 | 63340 |
| Interval_skip_list/ | 24 | 62621 |
| Straight_skeleton_extrusion_2/ | 54 | 58902 |
| Modular_arithmetic/ | 27 | 58814 |
| Algebraic_kernel_for_circles/ | 17 | 52757 |
| Miscellany/ | 16 | 50583 |
| Hash_map/ | 19 | 46140 |
| Mesher_level/ | 18 | 42319 |
| Principal_component_analysis_LGPL/ | 8 | 35927 |
| Profiling_tools/ | 19 | 32828 |
| Optimisation_basic/ | 19 | 26713 |
| Interval_support/ | 15 | 24589 |
| Arithmetic_kernel/ | 22 | 23567 |
| Testsuite/ | 11 | 18241 |
| Random_numbers/ | 11 | 14527 |
| Union_find/ | 9 | 12879 |
| Modifier/ | 9 | 3422 |
| LEDA/ | 6 | 1257 |

The 162 directories above hold 17,619 files / 368,010,742 B; the
remaining 43 files / 131,001 B are root-level files and hidden
directories (`.github/` and friends). Total tree: 368,141,743 B /
17,662 files excl. `.git`, measured before any field work.
