"""Wave 8 runnable checks — libigl-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + libigl_field only.

Fixture — a hand-listed tetrahedron (vertices and faces written out
by hand here, not read from any file):

  V = (0,0,0), (1,0,0), (0,1,0), (0,0,1)
  F = (0,2,1), (0,1,3), (0,3,2), (1,2,3)   (outward orientation)

Hand computations (done from the geometry, before any code):

  Face crosses cross(v1-v0, v2-v0):
    (0,2,1): (0,1,0)x(1,0,0) = (0,0,-1)      dblA=1, A=1/2
    (0,1,3): (1,0,0)x(0,0,1) = (0,-1,0)      dblA=1, A=1/2
    (0,3,2): (0,0,1)x(0,1,0) = (-1,0,0)      dblA=1, A=1/2
    (1,2,3): (-1,1,0)x(-1,0,1) = (1,1,1)     dblA=sqrt(3), A=sqrt(3)/2
  Face normals: (0,0,-1), (0,-1,0), (-1,0,0), (1,1,1)/sqrt(3).

  Area-weighted vertex normals (sums of the crosses above):
    v0: (0,0,-1)+(0,-1,0)+(-1,0,0) = (-1,-1,-1) -> /sqrt(3)
    v1: (0,0,-1)+(0,-1,0)+(1,1,1)  = (1,0,0)
    v2: (0,0,-1)+(-1,0,0)+(1,1,1)  = (0,1,0)
    v3: (0,-1,0)+(-1,0,0)+(1,1,1)  = (0,0,1)

  Cotangents: faces A/B/C are right triangles (right angle at v0,
  45 deg at the other two corners, cot = 0 and 1); face D is
  equilateral (side sqrt(2), all angles 60 deg, cot = 1/sqrt(3)).
  libigl entries are 1/2 cot(angle at the vertex), so per face:
    A/B/C: (0, 1/2, 1/2) in face order;  D: 1/(2 sqrt(3)) x3.
  Assembled Laplacian (off-diag = sum over adjacent faces of
  1/2 cot of the opposite angle; diag = -row sum):
    L00 = -3;  L01 = L02 = L03 = 1/2 (1+1) = 1
    L12 = L13 = L23 = 1/2 (0 + 1/sqrt(3)) = 1/(2 sqrt(3))
    L11 = L22 = L33 = -(1 + 1/sqrt(3));  every row sums to 0.

  Barycentric mass diagonal (1/3 of adjacent face areas):
    v0: (1/2+1/2+1/2)/3 = 1/2
    v1..v3: (1/2 + 1/2 + sqrt(3)/2)/3 = (2+sqrt(3))/6
  Full mass: per face A/12 * [[2,1,1],...]:
    M00 = 3 * (1/2)/6 = 1/4;  M11 = 1/12 + 1/12 + sqrt(3)/12 = (2+sqrt(3))/12
    M01 = 1/24 + 1/24 = 1/12;  M12 = 1/24 + sqrt(3)/24 = (1+sqrt(3))/24

Independent route: this script also recomputes every cotangent from
corner angles via atan2/dot (a different formula from the module's
law-of-cosines entry formula) and every normal from its own cross
products, and compares — the expectations are not the module
agreeing with itself.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="libigl-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "libigl-field"))

import libigl_field as lf
from field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    phase_at,
    waveform_bits,
)

PASS = 0
FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS {name}")
    else:
        FAIL += 1
        print(f"FAIL {name}")


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


def vclose(a, b, tol=1e-12):
    return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))


SQ3 = math.sqrt(3.0)
V = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]
F = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]

# --- independent in-check geometry (own cross/dot/angle code) ----------------
def isub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def icross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def idot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def inorm(a): return math.sqrt(idot(a, a))

def indep_half_cot_at(V, face, corner):
    a = V[face[corner]]
    u = isub(V[face[(corner+1) % 3]], a)
    w = isub(V[face[(corner+2) % 3]], a)
    ang = math.atan2(inorm(icross(u, w)), idot(u, w))
    return 0.5 / math.tan(ang)

# --- pure-surface checks -------------------------------------------------------
normals, dbl, areas = lf.per_face_normals(V, F)
exp_normals = [(0, 0, -1), (0, -1, 0), (-1, 0, 0),
               (1/SQ3, 1/SQ3, 1/SQ3)]
check("face normals match hand values", all(vclose(n, e) for n, e in zip(normals, exp_normals)))
check("double areas = [1,1,1,sqrt3]", vclose(dbl, [1, 1, 1, SQ3]))
check("areas = [.5,.5,.5,sqrt3/2]", vclose(areas, [0.5, 0.5, 0.5, SQ3/2]))

pvn = lf.per_vertex_normals(V, F, "area")
exp_pvn = [(-1/SQ3, -1/SQ3, -1/SQ3), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
check("area-weighted vertex normals match hand values",
      all(vclose(n, e) for n, e in zip(pvn, exp_pvn)))

# angle & uniform weightings vs independent in-check accumulation
for weighting in ("angle", "uniform"):
    acc = [[0.0]*3 for _ in V]
    for fi, face in enumerate(F):
        c = icross(isub(V[face[1]], V[face[0]]), isub(V[face[2]], V[face[0]]))
        un = tuple(x / inorm(c) for x in c)
        for corner, v in enumerate(face):
            if weighting == "angle":
                a = V[v]
                u = isub(V[face[(corner+1) % 3]], a)
                w = isub(V[face[(corner+2) % 3]], a)
                wt = math.atan2(inorm(icross(u, w)), idot(u, w))
            else:
                wt = 1.0
            for d in range(3):
                acc[v][d] += wt * un[d]
    exp = [tuple(x / inorm(tuple(a)) for x in a) for a in acc]
    got = lf.per_vertex_normals(V, F, weighting)
    check(f"{weighting}-weighted vertex normals match independent accumulation",
          all(vclose(n, e) for n, e in zip(got, exp)))

C = lf.cotmatrix_entries(V, F)
exp_C = [(0.0, 0.5, 0.5), (0.0, 0.5, 0.5), (0.0, 0.5, 0.5),
         (1/(2*SQ3), 1/(2*SQ3), 1/(2*SQ3))]
check("cotmatrix entries match hand values",
      all(vclose(c, e) for c, e in zip(C, exp_C)))
check("cotmatrix entries match independent angle route",
      all(close(C[fi][k], indep_half_cot_at(V, F[fi], k))
          for fi in range(4) for k in range(3)))

L = lf.cotmatrix(V, F)
exp_L = [[-3.0, 1.0, 1.0, 1.0],
         [1.0, -(1+1/SQ3), 1/(2*SQ3), 1/(2*SQ3)],
         [1.0, 1/(2*SQ3), -(1+1/SQ3), 1/(2*SQ3)],
         [1.0, 1/(2*SQ3), 1/(2*SQ3), -(1+1/SQ3)]]
check("cotmatrix matches hand-assembled Laplacian",
      all(vclose(r, e) for r, e in zip(L, exp_L)))
check("cotmatrix rows sum to 0", all(close(sum(r), 0.0, 1e-9) for r in L))
check("cotmatrix is symmetric",
      all(close(L[i][j], L[j][i]) for i in range(4) for j in range(4)))

md = lf.massmatrix_diag_barycentric(V, F)
check("barycentric mass diag matches hand values",
      vclose(md, [0.5, (2+SQ3)/6, (2+SQ3)/6, (2+SQ3)/6]))
check("barycentric mass diag sums to total area",
      close(sum(md), 0.5*3 + SQ3/2))

M = lf.massmatrix_full(V, F)
check("full mass M00 = 1/4", close(M[0][0], 0.25))
check("full mass M11 = (2+sqrt3)/12", close(M[1][1], (2+SQ3)/12))
check("full mass M01 = 1/12", close(M[0][1], 1/12))
check("full mass M12 = (1+sqrt3)/24", close(M[1][2], (1+SQ3)/24))
check("full mass total = total area", close(sum(sum(r) for r in M), 1.5 + SQ3/2))

try:
    lf.per_vertex_normals(V, F, "bogus")
    check("unknown weighting refused", False)
except ValueError:
    check("unknown weighting refused", True)

# --- field behaviour -------------------------------------------------------------
mesh = lf.FieldMesh()
state_addr = mesh.land_mesh(V, F)
check("mesh state landed at a 256-bit address", len(state_addr) == 64)
Vr, Fr = mesh.resolve_mesh()
check("resolved mesh reproduces hand-listed V", [tuple(v) for v in Vr] == V)
check("resolved mesh reproduces hand-listed F", [tuple(f) for f in Fr] == F)

st = mesh._state()
check("face table entries are addresses, not row numbers",
      all(len(a) == 64 for face in json.loads(mesh.space.resolve(st["faces_address"]).decode())["faces"] for a in face))
check("identical vertex payload lands at a new address (dynamic addressing)",
      mesh.space.land("libigl-vertex-1", json.dumps({"vertex": 1, "xyz": [0.0, 0.0, 0.0]}).encode()) != st["vertex_addresses"][0])

wf_payload = json.loads(mesh.space.resolve(st["faces_waveform_address"]).decode())
flat_bits = [x & 1 for face in F for x in face]
check("face-table waveform carriage decodes to the table's bits",
      waveform_bits(wf_payload) == flat_bits)
try:
    phase_at(0)
    check("phase_at(0) raises (no zero)", False)
except ValueError:
    check("phase_at(0) raises (no zero)", True)

addr_n, res_n = mesh.per_vertex_normals("area")
check("landed vertex normals match hand values",
      all(vclose(n, e) for n, e in zip(res_n, exp_pvn)))
addr_L, res_L = mesh.cotmatrix()
check("landed cotmatrix matches hand values",
      all(vclose(r, e) for r, e in zip(res_L, exp_L)))
addr_m, res_m = mesh.massmatrix_diag_barycentric()
check("landed mass diag matches hand values",
      vclose(res_m, [0.5, (2+SQ3)/6, (2+SQ3)/6, (2+SQ3)/6]))
check("landed results resolve back from their addresses",
      json.loads(mesh.space.resolve(addr_L).decode()) == res_L)

check("live agreement holds for state, vertices, faces, results", mesh.verify())
check("coherence of intact mesh state = 1.0", close(mesh.coherence(), 1.0))
check("is_coherent vs 0.5618 threshold", mesh.is_coherent() and COHERENCE_THRESHOLD == 0.5618)
d = mesh.dispatch()
check("dispatch inside the 356 units", 0 <= d["unit"] < FIELD_UNITS_TOTAL == 356 and d["of_total"] == 356)

# --- cross-process persistence gate ---------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, os.path.join(%r))
import libigl_field as lf
m = lf.FieldMesh.adopt(sys.argv[1])
addr, L = m.cotmatrix()
addr2, md = m.massmatrix_diag_barycentric()
print(json.dumps({"L00": L[0][0], "L11": L[1][1], "md0": md[0],
                  "verify": m.verify(), "coh": m.coherence()}))
""" % (os.path.dirname(os.path.abspath(__file__)) + "/../../../libigl-field",)
env = dict(os.environ)
out = subprocess.run([sys.executable, "-c", child, mesh.state_address],
                     capture_output=True, text=True, env=env)
got = json.loads(out.stdout.strip().splitlines()[-1]) if out.returncode == 0 else {}
check("cross-process: child adopts mesh from state address", out.returncode == 0)
check("cross-process: child reproduces L00 = -3", close(got.get("L00", 0), -3.0))
check("cross-process: child reproduces L11 = -(1+1/sqrt3)",
      close(got.get("L11", 0), -(1 + 1/SQ3)))
check("cross-process: child reproduces mass diag v0 = 1/2", close(got.get("md0", 0), 0.5))
check("cross-process: live agreement and coherence hold in child",
      got.get("verify") is True and close(got.get("coh", 0), 1.0))

print(f"\n{PASS}/{PASS + FAIL} checks passed")
sys.exit(1 if FAIL else 0)
