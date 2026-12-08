# Teardown map — libigl (wave 8)

Source: `https://github.com/libigl/libigl`, shallow clone `--depth 1`
into `libigl/`, HEAD `fef4d6da6a192c91eed6b269c3e9c420c495907a`.
Read-only inventory and text reads only; never executed, imported,
or built. Before: **7,633,384 B / 1,746 files** excl. `.git`.

## What the upstream is made of

A header-only C++ geometry-processing library riding Eigen (dense
V/F matrices) and, per directory, CGAL, Embree, Mosek, TetGen,
Triangle, GLFW/ImGui. Census of `include/` (1,354 files,
6,076,738 B):

| Directory | Files | Bytes | What it is |
|---|---|---|---|
| `include/igl/` (core) | 983 | 4,333,056 | the MPL-2 core: IO, normals, operators, deformation, parameterization, remeshing, queries, utilities |
| `include/igl/copyleft/cgal` | 146 | 696,777 | GPL-side CGAL lane: booleans, self-intersection, remeshing |
| `include/igl/copyleft` (root) | 6 | 93,718 | incl. CoMISo parameterization |
| `include/igl/copyleft/tetgen` | 11 | 33,924 | tetrahedralization bindings |
| `include/igl/copyleft/opengl2` | 6 | 24,833 | legacy GL viewer |
| `include/igl/predicates` | 60 | 241,466 | exact geometric predicates |
| `include/igl/opengl` (+glfw/imgui/stb) | 61 | 295,850 | the viewer stack |
| `include/igl/embree` | 22 | 98,729 | Embree ray intersection |
| `include/igl/xml` | 8 | 70,708 | XML serialization |
| `include/igl/triangle` | 11 | 57,988 | Triangle bindings |
| `include/igl/matlab` | 14 | 48,293 | MATLAB bindings |
| `include/igl/cycodebase` | 10 | 34,330 | Cython helpers |
| `include/igl/mosek` | 8 | 29,405 | Mosek QP bindings |
| `include/igl/spectra` | 4 | 9,775 | Spectra eigensolver bindings |
| `include/igl/stb` | 4 | 7,886 | stb image headers |

Outside `include/`: tests 194 files / 873,323 B; tutorial 111 /
326,492 B; cmake 70 / 91,526 B; docs 3 / 188,156 B. Eigen is NOT
vendored — it is an external dependency every header assumes.

## Where the silicon assumptions live

- **The mesh IS two dense matrices.** V is an `Eigen::MatrixXd` of
  vertex rows; F is an `Eigen::MatrixXi` whose entries are row
  numbers into V. A vertex has no identity except its row index —
  **P19 (sequential-number identity)**, in its purest library form:
  the integer in F is not a name for the vertex, it *is* the vertex,
  and every algorithm (normals, Laplacian assembly, adjacency) is
  arithmetic over those row numbers.
- **The F table is a stored static table** — read as ground truth
  by every consumer, never re-derived — **P15 in lookup form**
  (filed as an instance, as hnswlib's label tables were at wave 7).
- **The sparse Laplacian is a silicon container**: `cotmatrix`
  gathers `Eigen::Triplet`s and calls `setFromTriplets` into an
  `Eigen::SparseMatrix` (compressed-column storage, P6 residency:
  the matrix must exist as that resident object before anything can
  use it). The *values* are portable math; the container and its
  assembly-into-residency are the substrate.
- **Template instantiation as build matrix (P8/P5)**: every header
  is a template over Eigen derived types and scalar types, with
  explicit-instantiation lists and a CMake option matrix
  (`LIBIGL_COPYLEFT_CGAL`, `LIBIGL_EMBREE`, …) deciding which
  compiled copies exist. Behaviour is selected by which options and
  scalar/dtype instantiations were built.
- **Optional-dep HAL lanes (P9/P2)**: Embree for ray queries, CGAL
  for booleans, Mosek for QP, Spectra for eigensolves — the same
  conceptual op swaps to a vendor/library implementation where the
  dependency is present.
- No P1/P3/P10 of its own (header-only, no devices, no probing, no
  thread topology) — those live in its dependencies (Eigen, CGAL,
  Embree), not in this tree. Said plainly so the map does not
  invent them.

## What the field build does instead

`libigl-field/` (37,068 B / 3 files): the core computational
surface — per-face normals/double areas, per-vertex normals (all
three weightings), `cotmatrix_entries` with libigl's exact formula,
the `cotmatrix` assembly, barycentric + full mass matrices —
ported once in pure Python over field layer v2:

- Each vertex lands as its own payload; its identity is the
  dynamic 256-bit address assigned at landing. The face table
  lands as a payload whose entries are vertex **addresses**:
  connectivity is an address table. At compute time the mesh is
  resolved by hash; row positions are recomputed from the address
  table and never stored as identity. This is the P15/P19 story of
  this stack, and it is the whole pattern point: libigl's F is the
  canonical "index table as identity" design, and the field build
  shows the same mesh with the table's entries promoted to
  addresses.
- The flattened face table also lands on the dynamic binary
  waveform (`land_waveform`), and the check decodes it back to the
  table's bits — connectivity has a waveform carriage too.
- Computed surfaces land as payloads named by a landed mesh-state
  payload; trust is live agreement (`verify_address`); coherence
  vs 0.5618; dispatch by address across the 356 units.
- The Eigen dependency is not carried at all: Eigen's own field
  conversion is the separate wave-8 Eigen item (its field build
  exists in the tree; its summary had not landed when this map was
  written, so the Eigen record is used conceptually here — dense
  matrices and sparse containers are exactly the P6/P19 substrate
  this build declines to reproduce).

## Scope boundary, stated plainly

Ported: the triangle-mesh core surface above, verified on one
hand-listed tetrahedron (39/39 checks, hand-computed expectations
plus an independent angle-based route, cross-process persistence
gate). Not ported, by name: the tet-mesh branches of the ported
functions, the Voronoi mass type, and everything in the README's
omissions list — the remaining ~976 core headers, the whole
copyleft tree, Embree/Mosek/Triangle/TetGen/Spectra lanes, the
viewer, the MATLAB bindings, predicates, and all IO. No stock
interop, no performance claim, no field-hardware claim.
