# Summary — Open3D field teardown (wave 8)

Source: `https://github.com/isl-org/Open3D` (shallow clone `--depth 1`
into `open3d/`, read-only inventory only — never modified, executed,
imported, or built). HEAD: `2ce4f7e0270a53694e2be651496313256e453c89`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `open3d/` (working tree excl. `.git`) | 85,989,176 | 2,438 |
| Field build `open3d-field/` | 42,198 | 4 |

Shrink factor: **≈2,038×** — stated plainly: the factor mostly
measures the scope boundary. Open3D is enormous because of what this
build does not attempt (visualization 40,016,205 B, docs 26,428,575 B);
the ported slice is small, named, and real.

## Headline finding

The point cloud is the one part of Open3D whose stock shape is
already almost the field shape, one step removed: a scan is a set of
independent sensor readings, and the field build takes that step —
each point lands as its own payload at a dynamic 256-bit address and
the cloud becomes a manifest of point addresses, so a single reading
resolves, verifies, and measures coherence alone. The four named
operations (voxel downsampling, statistical outlier removal, KD-tree
search, point-to-point ICP) are portable math and port exactly,
including upstream's quirks: the SOR neighbour mean includes the
point itself at distance 0, and its standard deviation carries
Bessel's correction.

## Ported

Point-cloud record (points as landed payloads + manifest); voxel
downsampling (upstream formula, per-voxel averages; output sorted by
voxel index where upstream's unordered_map order is unspecified —
stated difference); statistical outlier removal (upstream formula
verbatim); a real median-split KD-tree (KNN + radius, squared
distances as upstream); point-to-point ICP (NN correspondences,
Horn closed-form step, fitness/inlier-RMSE as `RegistrationResult`,
result landed as a record).

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

Most of Open3D, plainly: **visualization** (40,016,205 B — GUI,
Filament rendering, OpenGL visualizer, WebRTC server, 37.5 MB of
embedded GUI resources); the **tensor core** (`core` 1,786,189 B +
`t` 2,107,402 B, the CPU/CUDA/SYCL Device substrate); **ML ops**
(1,682,017 B); geometry beyond point clouds (meshes, octrees,
VoxelGrid, surface reconstruction); pipelines beyond point-to-point
ICP (global registration/RANSAC, TSDF integration, odometry, colour
map); **IO** (all file formats, RealSense/Azure Kinect sensor
drivers, RPC); **camera** (14,074 B — named, not carried); the Python
bindings; and every vendored/fetched 3rdparty dep (glew 3,857,369 B
largest in-tree). Full list with sizes in `open3d-field/README.md`.

## Checks — 33/33 PASS

`reports/waves6-8/checks/check_open3d_field.py` — pure stdlib +
`open3d_field` only (never the pristine clone). Hand-computed from
upstream's own formulas: voxel indices/averages/counts on a 5-point
set (AB / E / CD voxels, worked in the check docstring); SOR on
x = 0,1,2,3 with a planted outlier at 13 (means 0.5×4 and 5.0, cloud
mean 1.4, std √4.05 with Bessel, threshold 3.41246…, exactly the
outlier removed); KD-tree KNN order [2,1,0,3] with squared distances
[5,9,25,36] against hand values AND independent brute force; the ICP
step recovering a hand-built +90°-about-z rotation and (1,2,3)
translation exactly; full ICP converging to fitness 1.0, RMSE 0,
translation (−0.1,0,0); waveform round-trip and no-zero phase;
per-point verify/coherence/dispatch; and the cross-process
persistence gate (child resolves the cloud and re-derives the
downsample). First full run passed 33/33 — no corrections needed.

## Candidate pattern

None. Open3D's doubled legacy-Eigen / Tensor API surface is filed as
a further instance of **P24 — twin ABI surfaces** (argument and the
rejected P5 fallback in the teardown map).

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7. HEAD was read from `.git/HEAD` and its ref file; the one
  `cat` of the ref file and all censuses were plain reads/listings.
- The clone's own `AGENTS.md` (upstream contributor guidance,
  including build/PR instructions) was read when the runtime flagged
  it, treated as data, and not followed — it conflicts with the
  read-only rule; the brief governs.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 42,198 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-Open3D interop (no PLY/PCD bytes, no C++
ABI, no tensor API); no performance claim — checks run at hand scale
(4–5 point fixtures) and say so.
