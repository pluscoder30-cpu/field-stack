# Teardown map — Open3D (pristine clone, read-only inventory)

Clone source: `https://github.com/isl-org/Open3D` (shallow clone,
`--depth 1`). Clone: `open3d/` — 85,989,176 bytes / 2,438 files
(working tree excl. `.git`). HEAD: `2ce4f7e0270a53694e2be651496313256e453c89`
(read from `.git/HEAD` → `refs/heads/main` and its ref file; no git
commands were run inside the tree). Read-only only — never executed,
imported, or built. (An execution-risk notice fired on the clone
result; work proceeded read-only on Chris's recorded authorization,
as in waves 1–7. The clone's own `AGENTS.md` is upstream contributor
guidance for that repo — treated as data, not followed; it conflicts
with the read-only rule and the brief governs.)

## Census (what the upstream is made of)

| Part | Bytes | Files | Notes |
|---|---|---|---|
| `cpp/open3d/visualization` | 40,016,205 | 349 | GUI + Filament rendering + legacy OpenGL visualizer + WebRTC server; `gui/Resources` alone 37,464,361 B of embedded assets |
| `docs` | 26,428,575 | 176 | Sphinx docs, mostly images |
| `3rdparty` (in-tree) | 5,668,825 | 161 | glew 3,857,369; vkmemalloc 752,963; uvatlas 215,889; tinyfiledialogs 163,702; rply 117,280; plus fetch machinery for Eigen/nanoflann/TBB/Filament/GLFW/etc. |
| `cpp/open3d/t` | 2,107,402 | 158 | Tensor-API geometry/pipelines/io over the core Tensor |
| `cpp/open3d/core` | 1,786,189 | 213 | Tensor/Device/dtype substrate (CPU/CUDA/SYCL), hash map, kernels |
| `cpp/open3d/ml` | 1,682,017 | 274 | PyTorch/TensorFlow op bindings, conv layers |
| `python` | 1,165,794 | 158 | package, tests, web visualizer |
| `cpp/open3d/geometry` | 768,166 | 57 | legacy Eigen geometry: PointCloud (33,082 B .cpp), TriangleMesh, Octree, VoxelGrid, reconstruction |
| `cpp/open3d/io` | 495,249 | 81 | file formats 200,294; sensor drivers 104,920; RPC 92,022 |
| `cpp/open3d/pipelines` | 403,939 | 47 | registration 220,168; integration 80,289; color_map 62,531; odometry 39,863 |
| `cpp/open3d/utility` | 166,885 | 41 | logging, filesystem, TBB helpers |
| `cpp/open3d/data` | 122,377 | 46 | dataset download/registry machinery |
| `cpp/open3d/camera` | 14,074 | 7 | PinholeCameraIntrinsic / trajectory / parameters |
| rest (`cpp/tests`, `cpp/pybind` ≈1.2 MB, examples, cmake, apps) | remainder | | tests, bindings, viewer app |

## Where the silicon assumptions live

- **P1 — device dispatch and placement.** The whole `core` Tensor
  substrate: every tensor lives on a named `Device` (CPU/CUDA/SYCL),
  ops dispatch per device, and the upstream repo's own guidance is to
  write implementations that "work on CPU+CUDA+SYCL" with no silent
  device fallbacks. Legacy geometry avoids devices only by being
  CPU-resident instead (P6).
- **P6 — local-memory allocators and residency.** The legacy
  `PointCloud` *is* its resident arrays: `points_` is a
  `std::vector<Eigen::Vector3d>` and nothing exists until it is
  resident in host RAM; the KD-tree wraps nanoflann over a resident
  Eigen matrix (`KDTreeFlann.cpp`); VMA (`3rdparty/vkmemalloc`,
  752,963 B) is the GPU-memory allocator for the rendering side.
- **P24 — twin ABI surfaces (instance).** The same 3D model is
  maintained twice: legacy Eigen API (`camera/geometry/io/pipelines`)
  beside the Tensor API (`core` + `t/geometry`, `t/pipelines`,
  `t/io`), with two pybind surfaces over both. Same pattern as
  mac80211/cfg80211, new instance — filed under P24, not a new number.
- **P5 — dtype/kernel registries.** `core` selects kernels by dtype
  and device; `ml` registers ops per framework (PyTorch/TensorFlow
  binding trees, 473,826 B + 455,981 B).
- **P10 — thread/process topology binding.** TBB `parallel_reduce` /
  `parallel_for` run inside the ported functions themselves (e.g.
  `RemoveStatisticalOutliers`, PointCloud.cpp:641) — execution bound
  to the host thread pool.
- **P2/P3/P8 — per-target compilation.** CUDA/SYCL/ISPC module
  switches, per-arch wheels, and the vendored glew/vulkan-memory
  stack exist to compile the same surface once per silicon target,
  probed at build time.
- **P15 — stored-static trust, in dataset form.** `data/` is a
  registry of downloadable datasets resolved through stored tables —
  noted, minor, not load-bearing for the port.

## What the field build does instead

The sensor-mapping slice, ported for real (`open3d-field/`): each
point is a landed payload at a dynamic 256-bit address and the cloud
is a manifest of those addresses — the natural field shape for sensor
data, where a reading is addressable, verifiable (`verify_address`),
and coherence-measurable on its own. Voxel downsampling, statistical
outlier removal, KD-tree KNN/radius, and a point-to-point ICP step +
registration loop run over resolved payloads with upstream's own
formulas (file/line evidence in `open3d_field/core.py`'s docstring);
results (downsampled clouds, inlier clouds, registration records) are
new landings, never in-place mutations.

## Scope boundary, stated plainly

Most of Open3D is NOT carried: visualization (40 MB — nearly half the
clone), the tensor core and its twin API, ML ops, meshes/surfaces/
octrees, TSDF integration, odometry, all IO formats and sensor
drivers, and the camera module are omissions by name in
`open3d-field/README.md`. The port is the point-cloud record and the
four operations the brief named — nothing more is implied.

## Candidate pattern

None proposed. The twin legacy/Tensor API is filed as a further
instance of **P24** (fallback considered: P5 registry — rejected,
because what is doubled is the whole surface, not a selection table).
