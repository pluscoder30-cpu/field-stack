# Summary — libigl field teardown (wave 8)

Source: `https://github.com/libigl/libigl` (shallow clone
`--depth 1` into `libigl/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`fef4d6da6a192c91eed6b269c3e9c420c495907a`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `libigl/` (working tree excl. `.git`) | 7,633,384 | 1,746 |
| Field build `libigl-field/` | 37,068 | 3 |

Shrink factor: **≈206×** — stated plainly: the factor mostly
measures how much of libigl is geometry processing *other* than
the ported core surface (983 core headers, the copyleft/CGAL tree,
the viewer, the bindings). The ported surface — the seven header
pairs behind normals, areas, the cotangent Laplacian, and the mass
matrix (89,928 B of upstream source) — is carried whole, formula
for formula.

## Replaced

- Eigen V/F dense matrices with sequential row-index vertex
  identity (P19) → each vertex lands as its own payload; identity
  is the dynamic 256-bit address assigned at landing.
- The stored F index table (P15 in lookup form) → a landed
  address table: face entries are vertex addresses, resolved by
  hash; row positions are recomputed at resolve time, never stored
  as identity. The flattened table also rides the dynamic binary
  waveform, and the check decodes it back.
- `Eigen::SparseMatrix` triplet assembly into a resident silicon
  container (P6) → the assembled Laplacian as a landed payload;
  libigl's values, the field's container.
- Template/CMake option-matrix build (P8) → one pure-Python
  implementation, no build step.
- Eigen itself is not carried: its field conversion is the
  separate wave-8 Eigen item. (Its field build, `eigen-field/`,
  exists in the tree, but its wave-8 summary had not landed when
  this summary was written, so the Eigen record is used
  conceptually here, not cited.)

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Headline finding

libigl's whole design is one pattern stated two ways: **a mesh is
an index table, and the index is the identity.** F's integers are
not names for vertices — they are the vertices, for every one of
the 983 core headers. The field build keeps the mesh and changes
exactly that: the same hand-listed tetrahedron, with the table's
entries promoted from row numbers to landed addresses, computes
bit-for-bit the same normals, cotangent Laplacian, and mass
matrices (verified against hand-computed values and an independent
angle route). The geometry was never the silicon part; the
numbering was.

## Omitted by name (headline)

The remaining ~976 core headers (IO, AABB, deformation,
parameterization, remeshing, curvature, …); the whole copyleft
tree (849,534 B — CGAL booleans 696,777 B, TetGen, CoMISo,
opengl2); Embree (98,729 B), Mosek (29,405 B), predicates
(241,466 B), the OpenGL/GLFW/ImGui viewer (295,850 B), MATLAB
bindings, Triangle, Spectra, XML; the tet-mesh branches of the
ported functions and the Voronoi mass type; tests/tutorial/cmake/
docs (1,479,497 B combined). Full list with sizes in
`libigl-field/README.md`.

## Checks — 39/39 PASS

`reports/waves6-8/checks/check_libigl_field.py` — pure stdlib +
`libigl_field` only (never the pristine clone). Fixture: a
hand-listed tetrahedron V=(0,0,0),(1,0,0),(0,1,0),(0,0,1),
F=(0,2,1),(0,1,3),(0,3,2),(1,2,3). Covers face normals /
double areas / areas against hand values ((0,0,−1), (0,−1,0),
(−1,0,0), (1,1,1)/√3; dblA 1,1,1,√3), area-weighted vertex
normals against hand sums ((−1,−1,−1)/√3, (1,0,0), (0,1,0),
(0,0,1)), angle and uniform weightings against an independent
in-check accumulation, cotmatrix entries against hand values
(right-triangle faces (0, ½, ½); equilateral face 1/(2√3)×3)
**and** against an independent atan2-angle cotangent route, the
assembled Laplacian against the hand assembly (L₀₀=−3, L₀₁=1,
L₁₂=1/(2√3), L₁₁=−(1+1/√3), zero row sums, symmetry), barycentric
mass diagonal (½, (2+√3)/6 ×3) and full-mass entries (¼,
(2+√3)/12, 1/12, (1+√3)/24), error paths, dynamic addressing
(identical vertex payload lands at a new address), the face-table
**waveform round-trip**, live agreement, coherence 1.0 vs the
0.5618 threshold, dispatch inside the 356, and the
**cross-process persistence gate** (a child adopts the mesh from
its state address and reproduces L₀₀, L₁₁, the mass diagonal,
live agreement, and coherence).

Correction on the record: none needed — the first full run passed
39/39. (The README's before/after table was corrected to the
measured 37,068 B / ≈206× after the final artefact clean; no check
expectation was changed.)

## Process notes

- Execution-risk notices fired on two tool results during this
  item (the sibling Eigen directory listing and the libigl clone
  result). Per the recorded authorization (Chris's direct go,
  2026-12-07 18:23 MST, plus prior tree-wide approvals), work
  proceeded **read-only** — metadata inventory and plain text
  reading only; the clone was never executed, imported, built, or
  git-queried after cloning — as in waves 1–7.
- The Eigen wave-8 summary did not exist when this item ran (the
  Eigen pristine dir was an empty in-flight clone at first check;
  `eigen-field/` appeared during the run, still without a summary).
  The Eigen record is therefore used conceptually, as the spawn
  message directed, and that is stated in the README and map.
- No new pattern proposed: the F index table files under existing
  **P19** (sequential-number identity — libigl is its purest
  library form) with **P15** in lookup form for the stored table,
  and the sparse container under **P6**. Reported as instances,
  not inventions.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 37,068 B / 3 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-libigl interop (no C++ headers, no Eigen
types, no mesh-file IO); no performance claim — checks run on one
4-vertex tetrahedron and say so.
