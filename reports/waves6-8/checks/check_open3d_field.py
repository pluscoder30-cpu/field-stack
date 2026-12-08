"""Wave 8 runnable checks — open3d-field.

Runs the FIELD package only (never imports/executes the pristine clone).
Expectations hand-computed from upstream Open3D's own documented formulas
(cpp/open3d/geometry/PointCloud.cpp, read read-only):

VOXEL (VoxelDownSample, PointCloud.cpp:367; AccumulatedPoint averages):
voxel_size=1.0, points A(0,0,0) B(0.2,0.4,0.2) C(1.5,0,0) D(1.7,0.2,0)
E(0,2,0). min_bound=(0,0,0); voxel_min_bound = min - 0.5 = (-0.5,-0.5,-0.5).
Voxel index = floor((p - voxel_min)/1.0):
 A (0.5,0.5,0.5)->(0,0,0); B (0.7,0.9,0.7)->(0,0,0);
 C (2.0,0.5,0.5)->(2,0,0); D (2.2,0.7,0.5)->(2,0,0);
 E (0.5,2.5,0.5)->(0,2,0).
Averages: AB=(0.1,0.2,0.1) n=2; E=(0,2,0) n=1; CD=(1.6,0.1,0) n=2.
Sorted-by-voxel output: [(0.1,0.2,0.1), (0,2,0), (1.6,0.1,0)], counts [2,1,2].

SOR (RemoveStatisticalOutliers, PointCloud.cpp:621-695): points on the
x-axis at 0,1,2,3 and a planted outlier at 13; nb_neighbors=2 (the
nanoflann KNN includes the point itself at distance 0), std_ratio=1.0.
Neighbour means: 0.5, 0.5, 0.5, 0.5, (0+10)/2=5.0.
cloud_mean = 7/5 = 1.4. sq_sum = 4*(0.9)^2 + (3.6)^2 = 3.24+12.96 = 16.2.
std_dev = sqrt(16.2/(5-1)) = sqrt(4.05) = 2.012461179749811 (Bessel).
threshold = 1.4 + 2.012461179749811 = 3.412461179749811.
Kept indices: [0,1,2,3] — the planted outlier (index 4) is removed.

KDTREE: points P0(3,4,0) P1(1,2,2) P2(2,0,1) P3(0,0,6), query origin.
Squared distances by hand: 25, 9, 5, 36 -> knn order [2,1,0,3],
distances2 [5,9,25,36]; radius 3.0 -> indices [2,1] (d2 5 and 9 <= 9).
Also cross-checked against brute force computed independently below.

ICP STEP (TransformationEstimationPointToPoint closed-form fit):
R_true = +90 deg about z, (x,y,z)->(-y,x,z); t_true = (1,2,3).
Source (1,0,0),(0,1,0),(0,0,1),(1,1,1) -> targets by hand:
(1,3,3), (0,2,3), (1,2,4), (0,3,4). The fit must return R_true and
t_true exactly (to float tolerance), and transformed source == target.

FULL ICP: source = the same 4 points shifted +0.1 in x; NN
correspondences are the true pairs; one registration must converge to
fitness 1.0, inlier_rmse 0.0, translation (-0.1,0,0), identity rotation.
"""
import json, math, os, subprocess, sys, tempfile

_TD = tempfile.mkdtemp(prefix="open3d-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "open3d-field"))
from open3d_field import (KDTree, apply_transform, compute_transformation,
                          land_point_cloud, point_addresses, registration_icp,
                          remove_statistical_outliers, resolve_point_cloud,
                          voxel_down_sample)
from open3d_field.field_layer import (COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL,
                                      default_space, phase_at, waveform_bits,
                                      waveform_phases)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol


def pts_close(a, b, tol=1e-9):
    return len(a) == len(b) and all(
        all(close(x, y, tol) for x, y in zip(p, q)) for p, q in zip(a, b))


space = default_space()

# --- point-cloud record: points as landed payloads -------------------------
VOX_PTS = [(0, 0, 0), (0.2, 0.4, 0.2), (1.5, 0, 0), (1.7, 0.2, 0), (0, 2, 0)]
cloud_addr = land_point_cloud(VOX_PTS, name="sensor_scan", space=space)
addrs = point_addresses(cloud_addr, space)
check("cloud lands 5 point payloads + manifest", len(addrs) == 5 and len(space) == 6,
      f"entries={len(space)}")
pts, _ = resolve_point_cloud(cloud_addr, space)
check("cloud resolves to the landed points", pts_close(pts, VOX_PTS), f"{pts}")
one = json.loads(space.resolve(addrs[2]).decode())
check("single point resolves alone (sensor reading)", one["xyz"] == [1.5, 0.0, 0.0]
      and one["index"] == 2, f"{one}")
check("point address verifies (live agreement)", space.verify_address(addrs[2]))
check("point coherence is 1.0 vs 0.5618 threshold",
      space.coherence(addrs[2]) == 1.0 and space.is_coherent(addrs[2])
      and COHERENCE_THRESHOLD == 0.5618)
d = space.dispatch_unit(addrs[2])
check("dispatch inside the 356 units", 0 <= d["unit"] < FIELD_UNITS_TOTAL == 356
      and d["kind"] in ("field_gpu", "field_core", "field_aux"), f"{d}")

# --- waveform / no-zero ------------------------------------------------------
ph = waveform_phases([0, 1, 1, 0])
check("waveform round-trip", waveform_bits(ph) == [0, 1, 1, 0])
check("waveform never sits at zero phase", all(p > 0 for p in ph))
check("identical bits still advance (dynamic waveform)",
      waveform_phases([1, 1])[0] != waveform_phases([1, 1])[1])
try:
    phase_at(0)
    check("phase_at(0) raises (zero does not exist)", False)
except ValueError:
    check("phase_at(0) raises (zero does not exist)", True)

# --- voxel downsampling -------------------------------------------------------
ds_addr, out, keys, counts = voxel_down_sample(cloud_addr, 1.0, space=space)
check("voxel keys by hand", keys == [(0, 0, 0), (0, 2, 0), (2, 0, 0)], f"{keys}")
check("voxel averages by hand",
      pts_close(out, [(0.1, 0.2, 0.1), (0, 2, 0), (1.6, 0.1, 0.0)]), f"{out}")
check("voxel counts by hand", counts == [2, 1, 2], f"{counts}")
back, _ = resolve_point_cloud(ds_addr, space)
check("downsampled cloud is itself a landed record", pts_close(back, out))
try:
    voxel_down_sample(cloud_addr, 0.0, space=space)
    check("voxel_size 0 refused", False)
except ValueError:
    check("voxel_size 0 refused", True)

# --- KD-tree vs hand values and independent brute force -----------------------
KD_PTS = [(3, 4, 0), (1, 2, 2), (2, 0, 1), (0, 0, 6)]
tree = KDTree(KD_PTS)
idx, d2 = tree.search_knn([0, 0, 0], 4)
check("knn hand order/distances2", idx == [2, 1, 0, 3] and d2 == [5.0, 9.0, 25.0, 36.0],
      f"{idx} {d2}")
ridx, _ = tree.search_radius([0, 0, 0], 3.0)
check("radius hand result", ridx == [2, 1], f"{ridx}")
brute = sorted(range(4), key=lambda i: sum((KD_PTS[i][k]) ** 2 for k in range(3)))
check("knn matches independent brute force", idx == brute, f"brute={brute}")
q = [0.5, 0.5, 0.5]
bidx = min(range(4), key=lambda i: sum((KD_PTS[i][k] - q[k]) ** 2 for k in range(3)))
kidx, kd2 = tree.search_knn(q, 1)
check("knn(1) off-origin matches brute force", kidx == [bidx]
      and close(kd2[0], sum((KD_PTS[bidx][k] - q[k]) ** 2 for k in range(3))),
      f"tree={kidx} brute={bidx}")

# --- statistical outlier removal ------------------------------------------------
SOR_PTS = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (13, 0, 0)]
sor_addr_cloud = land_point_cloud(SOR_PTS, name="sor_scan", space=space)
kept_addr, kept, stats = remove_statistical_outliers(sor_addr_cloud, 2, 1.0, space=space)
check("sor neighbour means by hand",
      pts_close([[a] for a in stats["avg_distances"]],
                [[0.5], [0.5], [0.5], [0.5], [5.0]]), f"{stats['avg_distances']}")
check("sor cloud mean by hand", close(stats["cloud_mean"], 1.4), f"{stats['cloud_mean']}")
check("sor std_dev by hand (Bessel)", close(stats["std_dev"], math.sqrt(4.05)),
      f"{stats['std_dev']}")
check("sor threshold by hand", close(stats["threshold"], 1.4 + math.sqrt(4.05)),
      f"{stats['threshold']}")
check("sor removes exactly the planted outlier", kept == [0, 1, 2, 3], f"{kept}")
inliers, _ = resolve_point_cloud(kept_addr, space)
check("sor inlier cloud resolves", pts_close(inliers, SOR_PTS[:4]), f"{inliers}")

# --- ICP step: closed-form fit recovers the hand transform ----------------------
SRC = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)]
TGT = [(1, 3, 3), (0, 2, 3), (1, 2, 4), (0, 3, 4)]
T = compute_transformation(SRC, TGT)
R = [row[:3] for row in T[:3]]
t = [T[0][3], T[1][3], T[2][3]]
check("icp step rotation = +90deg about z",
      pts_close(R, [(0, -1, 0), (1, 0, 0), (0, 0, 1)], 1e-7), f"{R}")
check("icp step translation = (1,2,3)", pts_close([t], [(1, 2, 3)], 1e-7), f"{t}")
check("icp step maps source onto target",
      pts_close(apply_transform(SRC, T), TGT, 1e-7))

# --- full ICP registration -------------------------------------------------------
tgt_addr = land_point_cloud(SRC, name="icp_target", space=space)
shifted = [(x + 0.1, y, z) for (x, y, z) in SRC]
src_addr = land_point_cloud(shifted, name="icp_source", space=space)
res_addr, res = registration_icp(src_addr, tgt_addr, 1.0, space=space)
check("icp fitness = 1.0", close(res["fitness"], 1.0), f"{res['fitness']}")
check("icp inlier_rmse = 0.0", close(res["inlier_rmse"], 0.0, 1e-7),
      f"{res['inlier_rmse']}")
Tf = res["transformation"]
check("icp recovered translation = (-0.1,0,0)",
      close(Tf[0][3], -0.1, 1e-7) and close(Tf[1][3], 0.0, 1e-7)
      and close(Tf[2][3], 0.0, 1e-7), f"t=({Tf[0][3]},{Tf[1][3]},{Tf[2][3]})")
check("icp result is a landed record", 
      json.loads(space.resolve(res_addr).decode())["kind"] == "registration_result")

# --- cross-process persistence gate ----------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, r"PKG")
from open3d_field import resolve_point_cloud, voxel_down_sample
from open3d_field.field_layer import FieldAddressSpace
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
pts, _ = resolve_point_cloud("ADDR", space=sp)
_, out, keys, counts = voxel_down_sample("ADDR", 1.0, space=sp)
print(json.dumps({"pts": pts, "out": out, "keys": [list(k) for k in keys],
                  "counts": counts, "verify": sp.verify_address("ADDR")}))
"""
pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "open3d-field")
script = child.replace("PKG", os.path.abspath(pkg_dir)).replace("ADDR", cloud_addr)
r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
got = json.loads(r.stdout) if r.returncode == 0 else {}
check("cross-process: child resolves the cloud and re-derives the downsample",
      r.returncode == 0 and pts_close(got.get("pts", []), VOX_PTS)
      and pts_close(got.get("out", []), [(0.1, 0.2, 0.1), (0, 2, 0), (1.6, 0.1, 0.0)])
      and got.get("counts") == [2, 1, 2] and got.get("verify") is True,
      f"rc={r.returncode} {r.stderr.strip()[:200]}")

print(f"\n{ 'ALL PASS' if not failures else 'FAILURES: ' + str(failures)}")
sys.exit(1 if failures else 0)
