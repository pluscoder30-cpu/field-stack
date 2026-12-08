# Open3D — field build

Upstream: https://github.com/isl-org/Open3D (shallow clone `--depth 1`,
route recorded in the summary). Open3D is a C++17/Python library for
3D data processing: point clouds, meshes, registration, visualization,
reconstruction, and ML ops, built over resident Eigen arrays (legacy
API) and a device-dispatched Tensor core (CPU/CUDA/SYCL).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `open3d/` (working tree excl. `.git`) | 85,989,176 | 2,438 |
| Field build `open3d-field/` | 42,198 | 4 |

Shrink factor: **≈2,038×** — and the honest reading of it: Open3D is
enormous mostly because of what this build does not attempt
(visualization alone is 40 MB, docs 26 MB); the factor measures the
scope boundary as much as the port. The ported core is real, but it is
a small, named slice of the upstream.

The field build is the point-cloud core only, ported for real onto the
shared v2 field layer (`open3d_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`).
Stated plainly: **most of Open3D is not carried** — see Omissions.

## What was ported (`open3d_field/core.py`)

- **Point-cloud record** — upstream `geometry/PointCloud` keeps points
  in a resident `std::vector<Eigen::Vector3d>`. Here every point is
  its own landed payload and the cloud is a manifest payload naming
  the point addresses. This is the sensor-mapping fit: a single sensor
  reading resolves, verifies, and measures coherence on its own,
  without resolving the whole cloud; the cloud is the manifest.
- **Voxel downsampling** — upstream `PointCloud::VoxelDownSample`
  formula exactly: `voxel_min_bound = min_bound − voxel_size/2`,
  index `floor((p − voxel_min)/voxel_size)`, output = per-voxel
  average (points and colours). One stated difference: upstream
  iterates an `unordered_map` (output order unspecified); this port
  emits voxels sorted by voxel index so the record is reproducible.
- **Statistical outlier removal** — upstream
  `RemoveStatisticalOutliers` exactly: per-point mean distance to its
  `nb_neighbors` nearest neighbours (the nanoflann KNN includes the
  point itself at distance 0), cloud mean and standard deviation with
  Bessel's correction, keep `0 < mean < mean + std_ratio·std_dev`.
- **KD-tree** — a genuine recursive median-split tree over resolved
  points (upstream wraps nanoflann over a resident Eigen matrix);
  KNN and radius search returning indices + squared distances, as
  upstream's `SearchKNN` returns `distance2`.
- **Point-to-point ICP** — upstream `RegistrationICP` shape:
  NN correspondences within a max correspondence distance, closed-form
  rigid step (Horn's quaternion method — the same optimum the upstream
  SVD estimation computes), composition, `fitness` = inlier
  correspondences / target points, `inlier_rmse`. The result is itself
  a landed record.

All state — points, manifests, downsampled clouds, inlier clouds, ICP
results — lives in the one field address space: 256-bit dynamic
addresses, wave-carrier shapes, coherence vs the 0.5618 threshold,
dispatch across the 356 units, cross-process persistence gate
(33/33 checks, `reports/waves6-8/checks/check_open3d_field.py`).

## Omissions BY NAME

Most of Open3D, named (sizes from the pristine census):

- **Visualization — 40,016,205 B / 349 files**, the single largest
  subsystem: the GUI (GLFW + Dear ImGui + Filament; `gui/Resources`
  alone is 37,464,361 B of embedded assets), the Filament rendering
  engine bindings, gaussian-splat rendering, the legacy OpenGL
  visualizer, shaders, and the WebRTC visualizer server. No field
  equivalent is attempted; rendering is a silicon-display surface.
- **Tensor core `cpp/open3d/core` — 1,786,189 B / 213 files** and
  **`cpp/open3d/t` — 2,107,402 B / 158 files**: the Device/dtype Tensor
  substrate (CPU/CUDA/SYCL dispatch, hash maps, tensor geometry,
  tensor pipelines/registration/SLAM, tensor IO). Replaced as a
  substrate by the field layer; its tensor-API surface is not carried.
- **ML ops `cpp/open3d/ml` — 1,682,017 B / 274 files**: PyTorch and
  TensorFlow op bindings, continuous-conv / sparse-conv layers,
  neighbour-search ops for learning pipelines.
- **Geometry beyond the point-cloud core** (of 768,166 B / 57 files):
  TriangleMesh and its factory/simplification, LineSet, VoxelGrid,
  Octree, Image, surface reconstruction (Poisson, ball-pivoting,
  alpha shapes), planar-patch detection, normal estimation, point-cloud
  smoothing, RGBD, half-edge machinery.
- **Pipelines beyond point-to-point ICP** (of 403,939 B / 47 files):
  the rest of `registration` (feature matching, RANSAC, global
  registration, colour/point-to-plane ICP variants, pose-graph
  optimization), `integration` (TSDF volume integration, 80,289 B),
  `color_map` (62,531 B), `odometry` (39,863 B).
- **IO — 495,249 B / 81 files**: all file formats (PLY/PCD/XYZ/etc.
  readers and writers), sensor drivers (RealSense/Azure Kinect
  capture), and the RPC/ZMQ remote-visualization protocol. Persistence
  in the field build is the field layer's gate, not a file format.
- **Camera — 14,074 B / 7 files**: `PinholeCameraIntrinsic`,
  trajectories and parameters. (Named per the brief's census request;
  small, but not carried — camera records would land as payloads in a
  future item, they are not silently folded into this one.)
- **Python package & bindings** (`python/` 1,165,794 B; `cpp/pybind/`
  ≈ 1.2 MB): the pybind11 surface, the web visualizer, CLI tools.
- **Vendored / fetched 3rdparty — 5,668,825 B / 161 files in-tree**,
  named by size: glew 3,857,369 B; vkmemalloc 752,963 B; uvatlas
  215,889 B; tinyfiledialogs 163,702 B; rply 117,280 B; plus the
  dependency *fetch* machinery (`find_dependencies.cmake`, 98,222 B)
  for the deps not vendored in-tree — Eigen, nanoflann, FLANN, TBB,
  Filament, GLFW, ImGui, libjpeg/png, assimp, qhull, fmt, jsoncpp and
  the rest of `3rdparty/find_dependencies.txt`. None is carried: the
  field build is pure-stdlib Python.
- **Docs (26,428,575 B / 176 files), examples (941,593 B), C++ tests
  and benchmarks** — not part of the runtime surface.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in the
actual field (the local store is the named stand-in); no stock-Open3D
interop (no PLY/PCD bytes, no C++ ABI); no performance claim — the
KD-tree and ICP are checked at hand scale.
