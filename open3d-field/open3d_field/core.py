"""Open3D, field build — the point-cloud core, ported for real.

Ports, on the shared v2 field layer, the parts of Open3D that are
portable math over point sets (upstream file/line evidence in the
teardown map):

* a point-cloud record — upstream `geometry/PointCloud` holds points
  in resident Eigen arrays (`points_`, a std::vector<Eigen::Vector3d>);
  here every point is its own landed payload and the cloud is a
  manifest payload naming the point addresses. That is the
  sensor-mapping shape: each sensor reading is addressable on its
  own, and the cloud is the manifest that resolves them.
* voxel downsampling — upstream `PointCloud::VoxelDownSample`
  (PointCloud.cpp:367-...): voxel_min_bound = min_bound - voxel_size/2,
  voxel index = floor((p - voxel_min_bound) / voxel_size), output
  point = the AVERAGE of the points in the voxel (AccumulatedPoint,
  PointCloud.cpp:258-303). One deliberate difference, stated plainly:
  upstream iterates an unordered_map, so its output order is
  unspecified; this port emits voxels sorted by voxel index so the
  record is reproducible.
* statistical outlier removal — upstream
  `PointCloud::RemoveStatisticalOutliers` (PointCloud.cpp:621-695):
  per point, the mean distance to its nb_neighbors nearest neighbours
  (the KD-tree search includes the point itself, at distance 0 —
  nanoflann knnSearch over the cloud's own points); cloud mean and
  standard deviation over those means WITH Bessel's correction
  (/(valid-1), line 683-685); keep points whose mean is > 0 and
  < cloud_mean + std_ratio * std_dev.
* a KD-tree — upstream `geometry/KDTreeFlann` wraps nanoflann over a
  resident Eigen matrix. Here: a genuine recursive median-split tree
  built over resolved points; search returns indices and SQUARED
  distances, as upstream's SearchKNN does (distance2).
* point-to-point ICP — upstream
  `pipelines/registration/RegistrationICP` with
  `TransformationEstimationPointToPoint`: correspondences by nearest
  neighbour within a max correspondence distance; the step itself is
  the closed-form rigid fit (centroids, cross-covariance, Horn's
  quaternion method — the same optimum the upstream SVD route
  computes); fitness = inlier correspondences / target points and
  inlier RMSE as in `RegistrationResult`.

Everything stateful lives in the field address space: points,
manifests, downsampled clouds, inlier clouds, and ICP result records
are landed payloads, resolved by address. No resident arrays, no
device, no zero state in the layer's own model (payload *content*
keeps upstream data semantics — point indices are data).

NOT ported, by name: see README.md (rendering/visualization, the
tensor core and ML ops, IO formats, meshes/surfaces, octrees,
odometry, integration, the GUI — most of Open3D).
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space

# ---------------------------------------------------------------------------
# small vector / matrix helpers (pure Python; the portable math)
# ---------------------------------------------------------------------------

def _sub(a, b): return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
def _add(a, b): return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _dist2(a, b):
    d = _sub(a, b)
    return _dot(d, d)

def _centroid(points):
    n = len(points)
    return [sum(p[i] for p in points) / n for i in range(3)]

def _mat_vec(R, v):
    return [sum(R[i][j] * v[j] for j in range(3)) for i in range(3)]

def _mat_mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)]

IDENTITY4 = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0],
             [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def apply_transform(points, T):
    """Apply a 4x4 rigid transform (upstream PointCloud::Transform)."""
    R = [row[:3] for row in T[:3]]
    t = [T[0][3], T[1][3], T[2][3]]
    return [_add(_mat_vec(R, p), t) for p in points]


# ---------------------------------------------------------------------------
# the point-cloud record: points as landed payloads + a manifest
# ---------------------------------------------------------------------------

def _land_payload(space, name, obj):
    return space.land(name, json.dumps(obj).encode("utf-8"))


def _resolve_payload(space, address):
    return json.loads(space.resolve(address).decode("utf-8"))


def land_point_cloud(points, name="pointcloud", colors=None, space=None):
    """Land a point cloud: one payload per point, one manifest payload.

    Returns the manifest's field address. The manifest records the
    point addresses in order — the cloud IS the list of its points'
    addresses, so a single sensor reading can be resolved (and its
    coherence measured) without resolving the whole cloud.
    """
    space = space or default_space()
    pts = [[float(c) for c in p] for p in points]
    if colors is not None and len(colors) != len(pts):
        raise ValueError("colors must match points in length")
    addresses = []
    for i, p in enumerate(pts):
        rec = {"kind": "point", "cloud": name, "index": i, "xyz": p}
        if colors is not None:
            rec["rgb"] = [float(c) for c in colors[i]]
        addresses.append(_land_payload(space, f"{name}/point", rec))
    manifest = {"kind": "pointcloud", "name": name,
                "point_addresses": addresses, "count": len(pts)}
    return _land_payload(space, f"{name}/manifest", manifest)


def resolve_point_cloud(address, space=None):
    """Resolve a cloud manifest back to (points, colors-or-None)."""
    space = space or default_space()
    manifest = _resolve_payload(space, address)
    if manifest.get("kind") != "pointcloud":
        raise ValueError("address does not name a pointcloud manifest")
    points, colors = [], []
    for pa in manifest["point_addresses"]:
        rec = _resolve_payload(space, pa)
        points.append(rec["xyz"])
        if "rgb" in rec:
            colors.append(rec["rgb"])
    return points, (colors if colors else None)


def point_addresses(address, space=None):
    space = space or default_space()
    return list(_resolve_payload(space, address)["point_addresses"])


# ---------------------------------------------------------------------------
# voxel downsampling (upstream PointCloud::VoxelDownSample)
# ---------------------------------------------------------------------------

def voxel_down_sample(address, voxel_size, space=None):
    """Average points per voxel, upstream formula. Returns
    (new_manifest_address, out_points, voxel_indices, counts) with
    voxels sorted by index (upstream's unordered_map order is
    unspecified; sorted order is this port's stated difference)."""
    if voxel_size <= 0:
        raise ValueError("voxel_size <= 0 (upstream LogError)")
    space = space or default_space()
    points, colors = resolve_point_cloud(address, space)
    if not points:
        raise ValueError("empty point cloud")
    min_bound = [min(p[i] for p in points) for i in range(3)]
    voxel_min = [min_bound[i] - voxel_size * 0.5 for i in range(3)]
    voxels = {}
    for idx, p in enumerate(points):
        key = tuple(int(math.floor((p[i] - voxel_min[i]) / voxel_size))
                    for i in range(3))
        acc = voxels.setdefault(key, {"sum": [0.0, 0.0, 0.0], "n": 0,
                                      "csum": [0.0, 0.0, 0.0]})
        for i in range(3):
            acc["sum"][i] += p[i]
            if colors:
                acc["csum"][i] += colors[idx][i]
        acc["n"] += 1
    out_points, out_colors, keys, counts = [], [], [], []
    for key in sorted(voxels):
        acc = voxels[key]
        out_points.append([acc["sum"][i] / acc["n"] for i in range(3)])
        if colors:
            out_colors.append([acc["csum"][i] / acc["n"] for i in range(3)])
        keys.append(key)
        counts.append(acc["n"])
    new_addr = land_point_cloud(out_points, name="voxel_downsampled",
                                colors=out_colors if colors else None,
                                space=space)
    return new_addr, out_points, keys, counts


# ---------------------------------------------------------------------------
# KD-tree over resolved points (upstream geometry/KDTreeFlann surface)
# ---------------------------------------------------------------------------

class KDTree:
    """Recursive median-split KD-tree. Search returns (indices,
    squared distances), matching upstream SearchKNN's distance2."""

    def __init__(self, points):
        self.points = [[float(c) for c in p] for p in points]
        self._root = self._build(list(range(len(self.points))), 0)

    def _build(self, idxs, depth):
        if not idxs:
            return None
        axis = depth % 3
        idxs.sort(key=lambda i: self.points[i][axis])
        mid = len(idxs) // 2
        return {"index": idxs[mid], "axis": axis,
                "left": self._build(idxs[:mid], depth + 1),
                "right": self._build(idxs[mid + 1:], depth + 1)}

    def search_knn(self, query, knn):
        best = []  # list of (dist2, index), kept sorted, capped at knn

        def visit(node):
            if node is None:
                return
            i = node["index"]
            d2 = _dist2(query, self.points[i])
            best.append((d2, i))
            best.sort()
            del best[knn:]
            axis = node["axis"]
            diff = query[axis] - self.points[i][axis]
            near, far = (node["left"], node["right"]) if diff < 0 \
                else (node["right"], node["left"])
            visit(near)
            if len(best) < knn or diff * diff < best[-1][0]:
                visit(far)

        visit(self._root)
        best.sort()
        return [i for _, i in best], [d for d, _ in best]

    def search_radius(self, query, radius):
        r2 = radius * radius
        found = []

        def visit(node):
            if node is None:
                return
            i = node["index"]
            d2 = _dist2(query, self.points[i])
            if d2 <= r2:
                found.append((d2, i))
            axis = node["axis"]
            diff = query[axis] - self.points[i][axis]
            near, far = (node["left"], node["right"]) if diff < 0 \
                else (node["right"], node["left"])
            visit(near)
            if diff * diff <= r2:
                visit(far)

        visit(self._root)
        found.sort()
        return [i for _, i in found], [d for d, _ in found]


def build_kdtree(address, space=None):
    space = space or default_space()
    points, _ = resolve_point_cloud(address, space)
    return KDTree(points)


# ---------------------------------------------------------------------------
# statistical outlier removal (upstream RemoveStatisticalOutliers)
# ---------------------------------------------------------------------------

def remove_statistical_outliers(address, nb_neighbors, std_ratio, space=None):
    """Returns (kept_manifest_address, kept_indices, stats) following
    PointCloud.cpp:621-695 exactly: neighbour means include the point
    itself (distance 0); std dev uses Bessel's correction; a point is
    kept iff 0 < mean < cloud_mean + std_ratio * std_dev."""
    if nb_neighbors < 1 or std_ratio <= 0:
        raise ValueError("nb_neighbors and std_ratio must be positive")
    space = space or default_space()
    points, colors = resolve_point_cloud(address, space)
    if not points:
        empty = land_point_cloud([], name="sor_empty", space=space)
        return empty, [], {"cloud_mean": 0.0, "std_dev": 0.0, "threshold": 0.0}
    tree = KDTree(points)
    avg = []
    for p in points:
        _, d2 = tree.search_knn(p, nb_neighbors)
        avg.append(sum(math.sqrt(d) for d in d2) / len(d2) if d2 else -1.0)
    valid = [a for a in avg if a > 0]
    # Upstream: a point whose only neighbour is itself has mean 0 and
    # is neither valid nor kept. With >= 2 points and nb_neighbors >= 2
    # every mean is > 0 unless duplicate points coincide.
    valid_count = len(valid)
    cloud_mean = sum(valid) / valid_count
    sq_sum = sum((a - cloud_mean) ** 2 for a in valid)
    std_dev = math.sqrt(sq_sum / (valid_count - 1)) if valid_count > 1 else 0.0
    threshold = cloud_mean + std_ratio * std_dev
    kept = [i for i, a in enumerate(avg) if 0 < a < threshold]
    kept_addr = land_point_cloud(
        [points[i] for i in kept], name="sor_inliers",
        colors=[colors[i] for i in kept] if colors else None, space=space)
    stats = {"avg_distances": avg, "cloud_mean": cloud_mean,
             "std_dev": std_dev, "threshold": threshold}
    return kept_addr, kept, stats


# ---------------------------------------------------------------------------
# point-to-point ICP (upstream RegistrationICP + PointToPoint estimation)
# ---------------------------------------------------------------------------

def _largest_eigenvector_symmetric(mat):
    """Largest-eigenvalue eigenvector of a symmetric matrix by cyclic
    Jacobi rotations (the portable math behind Horn's method)."""
    n = len(mat)
    a = [row[:] for row in mat]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    for _ in range(100):
        off = math.sqrt(sum(a[i][j] ** 2 for i in range(n)
                            for j in range(n) if i != j))
        if off < 1e-12:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                if abs(a[p][q]) < 1e-15:
                    continue
                theta = 0.5 * math.atan2(2 * a[p][q], a[q][q] - a[p][p]) \
                    if a[p][p] != a[q][q] else math.pi / 4
                c, s = math.cos(theta), math.sin(theta)
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp + s * akq
                    a[k][q] = -s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk + s * aqk
                    a[q][k] = -s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp + s * vkq
                    v[k][q] = -s * vkp + c * vkq
    idx = max(range(n), key=lambda i: a[i][i])
    return [v[k][idx] for k in range(n)]


def compute_transformation(source_points, target_points):
    """Closed-form rigid fit for paired points (Horn's quaternion
    method): returns the 4x4 transform mapping source onto target —
    the optimum upstream's SVD-based PointToPoint estimation computes."""
    if len(source_points) != len(target_points) or not source_points:
        raise ValueError("paired point sets of equal, nonzero size required")
    cs = _centroid(source_points)
    ct = _centroid(target_points)
    # cross-covariance S[i][j] = sum (p_i)(q_j) over centred pairs
    S = [[0.0] * 3 for _ in range(3)]
    for p, q in zip(source_points, target_points):
        pc, qc = _sub(p, cs), _sub(q, ct)
        for i in range(3):
            for j in range(3):
                S[i][j] += pc[i] * qc[j]
    (Sxx, Sxy, Sxz), (Syx, Syy, Syz), (Szx, Szy, Szz) = S
    N = [[Sxx + Syy + Szz, Syz - Szy, Szx - Sxz, Sxy - Syx],
         [Syz - Szy, Sxx - Syy - Szz, Sxy + Syx, Szx + Sxz],
         [Szx - Sxz, Sxy + Syx, -Sxx + Syy - Szz, Syz + Szy],
         [Sxy - Syx, Szx + Sxz, Syz + Szy, -Sxx - Syy + Szz]]
    w, x, y, z = _largest_eigenvector_symmetric(N)
    norm = math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w / norm, x / norm, y / norm, z / norm
    R = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    t = _sub(ct, _mat_vec(R, cs))
    return [R[0] + [t[0]], R[1] + [t[1]], R[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def registration_icp(source_address, target_address,
                     max_correspondence_distance, max_iteration=30,
                     space=None):
    """Point-to-point ICP over two landed clouds. Iterates: NN
    correspondences within the distance cap, closed-form step,
    compose. Returns (result_record_address, result dict) with
    upstream RegistrationResult fields: transformation, fitness
    (inlier correspondences / target points), inlier_rmse."""
    space = space or default_space()
    source, _ = resolve_point_cloud(source_address, space)
    target, _ = resolve_point_cloud(target_address, space)
    tree = KDTree(target)
    max_d2 = max_correspondence_distance ** 2
    T = [row[:] for row in IDENTITY4]
    fitness, rmse = 0.0, 0.0
    iterations = 0
    for iterations in range(1, max_iteration + 1):
        moved = apply_transform(source, T)
        pairs_s, pairs_t = [], []
        for p in moved:
            idxs, d2s = tree.search_knn(p, 1)
            if idxs and d2s[0] <= max_d2:
                pairs_s.append(p)
                pairs_t.append(target[idxs[0]])
        if not pairs_s:
            fitness, rmse = 0.0, 0.0
            break
        step = compute_transformation(pairs_s, pairs_t)
        T = _compose(step, T)
        fitness = len(pairs_s) / len(target)
        rmse = math.sqrt(sum(_dist2(apply_transform([s], step)[0], t)
                             for s, t in zip(pairs_s, pairs_t)) / len(pairs_s))
        if rmse == 0.0:
            break
    result = {"kind": "registration_result", "transformation": T,
              "fitness": fitness, "inlier_rmse": rmse,
              "iterations": iterations,
              "correspondences": int(round(fitness * len(target)))}
    addr = _land_payload(space, "registration_result", result)
    return addr, result


def _compose(step, T):
    """4x4 composition step ∘ T."""
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = sum(step[i][k] * T[k][j] for k in range(4))
    return out
