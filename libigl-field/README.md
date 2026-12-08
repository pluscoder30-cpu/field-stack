# libigl — field build

Upstream: https://github.com/libigl/libigl (shallow clone `--depth 1`,
HEAD `fef4d6da6a192c91eed6b269c3e9c420c495907a`, read-only inventory
only — never executed, imported, or built).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `libigl/` (working tree excl. `.git`) | 7,633,384 | 1,746 |
| Field build `libigl-field/` | 37,068 | 3 |

Shrink factor: **≈206×**. Stated plainly: libigl is a 1,354-file
header tree (6,076,738 B under `include/` alone) of which this build
ports the core triangle-mesh computational surface — the seven
header pairs behind normals, areas, the cotangent Laplacian, and
the mass matrix (89,928 B of upstream source). The factor mostly
measures how much of libigl is *other* geometry processing (see
omissions); the ported surface itself is carried whole, formula for
formula.

## What was ported (for real, on a hand-worked mesh)

In `libigl_field.py`, pure Python stdlib over the field layer v2
(`field_layer.py`, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`):

- `per_face_normals` + `doublearea` — face crosses, unit normals,
  double areas, areas.
- `per_vertex_normals` — all three documented weightings (area,
  angle, uniform).
- `cotmatrix_entries` — libigl's exact entry formula
  `(l2₁+l2₂−l2₀)/(4·dblA) = ½·cot(angle at vertex k)`, transcribed
  from `cotmatrix_entries.cpp`.
- `cotmatrix` — the triplet assembly of `cotmatrix.cpp`
  (off-diagonal +C, diagonal −C).
- `massmatrix` — barycentric diagonal and the full assembled matrix.
- `FieldMesh` — vertices land as individual payloads at dynamic
  256-bit addresses; the face table lands as a payload of vertex
  **addresses** (connectivity as an address table, resolved by hash
  — no row-number identity); the flattened face table also lands
  carried on the dynamic binary waveform; every computed surface
  lands as its own payload named by the mesh-state payload; trust
  is live agreement, coherence is measured vs the 0.5618 threshold,
  dispatch is by address across the 356 units.

Verified on a hand-listed tetrahedron whose normals, areas,
cotangent entries, assembled Laplacian, and mass diagonals are all
hand-computed in the check script and cross-checked by an
independent angle-based route: 39/39 checks PASS, including the
cross-process persistence gate.

## Replaced

- Eigen dense V/F matrices + sequential row-index identity (P19)
  → per-vertex landed payloads; identity is the address assigned
  at landing.
- The stored F index table, believed because it is stored (P15 in
  lookup form) → an address table; positions in it are recomputed
  at resolve time and never stored as identity.
- Eigen::SparseMatrix triplet assembly into a silicon sparse
  format → the assembled Laplacian as a landed payload (dense at
  this scale; the values are libigl's, the container is the
  field's).
- Template/instantiation machinery and the CMake option matrix
  (P8) → one pure-Python implementation; no build step.

## Omissions BY NAME

Everything else in the tree, named, with measured sizes:

- **The rest of the core header tree** — `include/igl/` holds 983
  files / 4,333,056 B; beyond the seven ported header pairs this
  includes (by subsystem, not exhaustively): mesh IO
  (`readOBJ`/`writeOBJ`/`readOFF`/`readPLY`/`readSTL`/…), the AABB
  tree and spatial queries, `grad`/`div`/`curl` operators, ARAP and
  other deformation energies, parameterization
  (`harmonic`/`lscm`/`slim`), remeshing and decimation
  (`decimate`/`qslim`/`upsample`), boolean-adjacent core utilities,
  curvature (`principal_curvature`), geodesics, sampling,
  statics/moments, and the several hundred remaining utility
  headers.
- **copyleft tree** — 169 files / 849,534 B total:
  `copyleft/cgal` (146 files, 696,777 B — mesh booleans,
  self-intersection, remeshing on CGAL), `copyleft/tetgen`
  (11 files, 33,924 B), `copyleft/opengl2` (6 files, 24,833 B),
  copyleft root (6 files, 93,718 B — incl. `comiso`).
- **embree** — 22 files, 98,729 B (ray-mesh intersection on Intel
  Embree).
- **mosek** — 8 files, 29,405 B (quadratic programming bindings).
- **opengl tree** — `opengl` 39 files / 191,626 B, `opengl/glfw`
  7 / 64,393 B, `opengl/glfw/imgui` 11 / 34,821 B, `opengl/stb`
  4 / 5,010 B (the whole viewer stack).
- **matlab** — 14 files, 48,293 B (MATLAB bindings).
- **predicates** — 60 files, 241,466 B (Shewchuk-style exact
  predicates port).
- **triangle** — 11 files, 57,988 B (Triangle bindings);
  **xml** — 8 files, 70,708 B; **spectra** — 4 files, 9,775 B
  (Spectra eigensolver bindings); **stb** — 4 files, 7,886 B;
  **cycodebase** — 10 files, 34,330 B.
- **Tet-mesh (4-simplex) branches** of the ported functions
  themselves: `cotmatrix`/`massmatrix` handle tetrahedra upstream;
  only the triangle (3-simplex) surface is ported. The Voronoi mass
  matrix type is likewise not ported (barycentric + full are).
- **Tests, tutorial, cmake, docs** — 194 files / 873,323 B,
  111 / 326,492 B, 70 / 91,526 B, 3 / 188,156 B respectively.
- **Eigen itself** — not vendored upstream (an external
  dependency); its field conversion is the separate Eigen wave-8
  item. No Eigen code is carried here at all: the ported formulas
  run on plain Python lists resolved from payloads.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock-libigl interop (no C++
headers, no Eigen types, no OBJ/OFF file compatibility — IO is
omitted by name above); no performance claim — checks run on one
4-vertex tetrahedron and say so.
