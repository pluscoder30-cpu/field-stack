"""Wave 8 runnable checks — cgal-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + cgal_field only.

Hand computations (done from the geometry, before any code):

ORIENTATION. det(b-a, c-a):
  (0,0),(4,0),(1,2): 4*2 - 0*1 = 8            -> +1 (CCW)
  (0,0),(1,2),(4,0): 1*0 - 2*4 = -8           -> -1 (CW)
  (0,0),(2,2),(3,3): 2*3 - 2*3 = 0            ->  0 (collinear)
  fractional: b=(1/2,1/3), c=(1/3,1/2) from origin:
    det = 1/4 - 1/9 = 5/36                    -> +1, det == 5/36 exactly

THE FLOAT-FAILURE CASE (CGAL's reason for existing). n = 2^27:
  a=(0,0), b=(n+1, n), c=(n, n-1):
  exact det = (n+1)(n-1) - n*n = (n^2 - 1) - n^2 = -1  -> sign -1.
  In double precision n^2 = 2^54 is exact but n^2 - 1 rounds to
  2^54 (the double spacing at 2^54 is 4), so the float determinant
  is 2^54 - 2^54 = 0.0 -> float sign 0 (COLLINEAR — wrong).
  The filtered predicate's Shewchuk bound at this magnitude is
  ~ (3*2^-53) * 2^55 ~ 24, far above |float det| = 0, so the filter
  must REFUSE the float answer and fall back to exact: sign -1,
  recorded as one exact_fallback and zero float_decided.

INCIRCLE. a=(0,0), b=(10,0), c=(0,10) (CCW, det 100). Circumcenter
by perpendicular bisectors: (5,5), radius^2 = 50.
  d=(5,1):  dist^2 to center = 0 + 16 = 16 < 50   INSIDE.
    Lifted det by hand: cofactor on row a gives
    -det[[10,0,100],[0,10,100],[5,1,26]]
    = -(10*(260-100) + 100*(0-50)) = -(1600-5000) = 3400.
  d=(5,5):  the center itself, INSIDE; lifted det = 5000 (same
    cofactor route: -(10*(500-500) + 100*(0-50)) = 5000).
  d=(10,10): dist^2 = 25+25 = 50 = radius^2       COCIRCULAR -> 0.
  d=(11,10): dist^2 = 36+25 = 61 > 50             OUTSIDE;
    lifted det = -(10*(2210-1000) + 100*(0-110)) = -(12100-11000)
    = -1100.
  The check ALSO recomputes inside/outside from the circumcenter
  route (an independent formula) for every d.

CONVEX HULL. Points (index: xy):
  0:(0,0) 1:(4,0) 2:(4,3) 3:(0,3) 4:(2,1) 5:(1,2) 6:(4,1) 7:(2,0)
  Extreme points CCW: (0,0),(4,0),(4,3),(0,3) = indices [0,1,2,3];
  (2,0) and (4,1) are collinear ON hull edges and are excluded
  (CGAL returns extreme points only); (2,1),(1,2) are interior.
  Shoelace area: 4*3 = 12. Hull-membership bits over input order:
  [1,1,1,1,0,0,0,0].

DELAUNAY. Square + center: 0:(0,0) 1:(4,0) 2:(4,4) 3:(0,4) 4:(2,2).
  Every corner-only triple has circumcenter (2,2) — which IS point
  4, strictly inside its circle — so no corner triple is Delaunay.
  The diagonal triples (0,2,4) and (1,3,4) are collinear. The four
  center triangles remain, e.g. (0,0),(4,0),(2,2): circumcenter
  (2,0), radius^2 4; (4,4) and (0,4) are at dist^2 20 — empty.
  Expected triangle vertex sets: {0,1,4} {1,2,4} {2,3,4} {0,3,4};
  point 4 is incident to all 4 triangles, each corner to 2, and
  every triangle has exactly 2 neighbours. The check ALSO verifies
  the empty-circle property for the returned triangles by the
  circumcenter route, independently of the module's determinant.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import os
import subprocess
import sys
import tempfile
from fractions import Fraction

_TD = tempfile.mkdtemp(prefix="cgal-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "cgal-field"))

import cgal_field as cf
from field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, phase_at, waveform_bits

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


# --- exact orientation, hand values -----------------------------------------
check("orient CCW +1", cf.orientation_2_exact((0, 0), (4, 0), (1, 2)) == 1)
check("orient CW -1", cf.orientation_2_exact((0, 0), (1, 2), (4, 0)) == -1)
check("orient collinear 0", cf.orientation_2_exact((0, 0), (2, 2), (3, 3)) == 0)
check("orient fractional sign",
      cf.orientation_2_exact((0, 0), (Fraction(1, 2), Fraction(1, 3)),
                             (Fraction(1, 3), Fraction(1, 2))) == 1)
check("orient fractional determinant == 5/36",
      cf.orientation_determinant_exact((0, 0), (Fraction(1, 2), Fraction(1, 3)),
                                       (Fraction(1, 3), Fraction(1, 2))) == Fraction(5, 36))

# --- the float-failure case ---------------------------------------------------
n = 2 ** 27
A, B, C = (0, 0), (n + 1, n), (n, n - 1)
check("float det of near-degenerate case is exactly 0.0 (hand-derived)",
      float(n + 1) * float(n - 1) - float(n) * float(n) == 0.0)
fsign, fdet = cf.orientation_2_float(A, B, C)
check("float predicate says COLLINEAR (wrong)", fsign == 0 and fdet == 0.0)
check("exact predicate says -1 (the geometry's sign)",
      cf.orientation_2_exact(A, B, C) == -1)
check("exact determinant is exactly -1",
      cf.orientation_determinant_exact(A, B, C) == Fraction(-1))
stats = {}
check("filtered predicate returns the exact sign -1",
      cf.orientation_2_filtered(A, B, C, stats) == -1)
check("filter fell back to exact exactly once",
      stats.get("exact_fallback") == 1 and stats.get("float_decided", 0) == 0)
stats2 = {}
check("filtered predicate decides the easy case in float",
      cf.orientation_2_filtered((0, 0), (4, 0), (1, 2), stats2) == 1
      and stats2.get("float_decided") == 1 and stats2.get("exact_fallback", 0) == 0)

# --- incircle, hand values + independent circumcenter route -------------------
IA, IB, IC = (0, 0), (10, 0), (0, 10)
CENTER, R2 = (5, 5), 50


def center_route(d):
    d2 = (d[0] - CENTER[0]) ** 2 + (d[1] - CENTER[1]) ** 2
    return (d2 < R2) - (d2 > R2)  # +1 inside, 0 on, -1 outside


for d, want_sign, want_det in [((5, 1), 1, 3400), ((5, 5), 1, 5000),
                               ((10, 10), 0, 0), ((11, 10), -1, -1100)]:
    check(f"incircle sign d={d}",
          cf.side_of_oriented_circle_2_exact(IA, IB, IC, d) == want_sign)
    check(f"incircle determinant d={d} == {want_det}",
          cf.incircle_determinant_exact(IA, IB, IC, d) == Fraction(want_det))
    check(f"incircle agrees with circumcenter route d={d}",
          cf.side_of_oriented_circle_2_exact(IA, IB, IC, d) == center_route(d))
try:
    cf.side_of_oriented_circle_2_exact(IA, IC, IB, (5, 1))  # CW triple
    check("incircle refuses a non-CCW triple", False)
except ValueError:
    check("incircle refuses a non-CCW triple", True)

# --- convex hull, hand values ---------------------------------------------------
HULL_PTS = [(0, 0), (4, 0), (4, 3), (0, 3), (2, 1), (1, 2), (4, 1), (2, 0)]
hull_idx = cf.convex_hull_2(HULL_PTS)
check("hull indices == [0,1,2,3]", hull_idx == [0, 1, 2, 3])
check("hull points CCW as hand-listed",
      [HULL_PTS[i] for i in hull_idx] == [(0, 0), (4, 0), (4, 3), (0, 3)])
check("hull area exactly 12",
      cf.polygon_area_2_exact([HULL_PTS[i] for i in hull_idx]) == Fraction(12))

# --- Delaunay, hand values + independent empty-circle route ---------------------
DEL_PTS = [(0, 0), (4, 0), (4, 4), (0, 4), (2, 2)]
tris = cf.delaunay_triangulation_2(DEL_PTS)
tri_sets = sorted(sorted(t) for t in tris)
check("delaunay triangle sets == hand sets",
      tri_sets == [[0, 1, 4], [0, 3, 4], [1, 2, 4], [2, 3, 4]])
check("delaunay triangles all CCW",
      all(cf.orientation_2_exact(DEL_PTS[i], DEL_PTS[j], DEL_PTS[k]) == 1
          for (i, j, k) in tris))


def circumcenter(p, q, r):
    d = 2 * (p[0] * (q[1] - r[1]) + q[0] * (r[1] - p[1]) + r[0] * (p[1] - q[1]))
    ux = ((p[0] ** 2 + p[1] ** 2) * (q[1] - r[1]) + (q[0] ** 2 + q[1] ** 2) * (r[1] - p[1])
          + (r[0] ** 2 + r[1] ** 2) * (p[1] - q[1])) / d
    uy = ((p[0] ** 2 + p[1] ** 2) * (r[0] - q[0]) + (q[0] ** 2 + q[1] ** 2) * (p[0] - r[0])
          + (r[0] ** 2 + r[1] ** 2) * (q[0] - p[0])) / d
    return (Fraction(ux), Fraction(uy))


empty_ok = True
for (i, j, k) in tris:
    cen = circumcenter(*(DEL_PTS[t] for t in (i, j, k)))
    r2 = (DEL_PTS[i][0] - cen[0]) ** 2 + (DEL_PTS[i][1] - cen[1]) ** 2
    for m, p in enumerate(DEL_PTS):
        if m in (i, j, k):
            continue
        if (p[0] - cen[0]) ** 2 + (p[1] - cen[1]) ** 2 < r2:
            empty_ok = False
check("delaunay empty-circle property via circumcenter route", empty_ok)
inc = cf.triangulation_incidence(tris, len(DEL_PTS))
check("center point incident to all 4 triangles",
      len(inc["vertex_triangles"]["4"]) == 4)
check("each corner incident to exactly 2 triangles",
      all(len(inc["vertex_triangles"][str(v)]) == 2 for v in range(4)))
check("every triangle has exactly 2 neighbours",
      all(len(ns) == 2 for ns in inc["triangle_neighbours"].values()))

# --- the field geometry: points as phase-space records --------------------------
g = cf.FieldGeometry()
state_addr = g.land_points(HULL_PTS)
resolved = g.resolve_points()
check("resolved points equal the landed rationals exactly",
      resolved == [(Fraction(x), Fraction(y)) for (x, y) in HULL_PTS])
rec = json.loads(g.space.resolve(g._state()["point_addresses"][4]).decode())
check("point payload is a rational phase-space record",
      rec == {"point": 5, "x": "2/1", "y": "1/1"})
o_addr, o_res = g.orientation(0, 1, 5)
check("field orientation (0,0),(4,0),(1,2) == +1 decided in float",
      o_res == {"sign": 1, "filter": {"float_decided": 1}})
h_addr, h_res = g.hull()
check("field hull indices", h_res["hull_indices"] == [0, 1, 2, 3])
check("field hull area string == 12/1", h_res["area"] == "12/1")
check("hull waveform bits == hand bits",
      h_res["waveform_bits"] == [1, 1, 1, 1, 0, 0, 0, 0])
phases = json.loads(g.space.resolve(h_res["waveform_address"]).decode())
check("waveform round-trip decodes the hull bits",
      waveform_bits(phases) == [1, 1, 1, 1, 0, 0, 0, 0])
check("waveform has no zero phase", all(p != 0.0 for p in phases))
check("identical bits still advance (waveform moves)",
      phases[0] != phases[1])
try:
    phase_at(0)
    check("phase_at(0) raises (zero does not exist)", False)
except ValueError:
    check("phase_at(0) raises (zero does not exist)", True)

g2 = cf.FieldGeometry()
g2.land_points(DEL_PTS)
d_addr, d_res = g2.delaunay()
check("field delaunay triangles == hand sets",
      sorted(sorted(t) for t in d_res["triangles"]) == [[0, 1, 4], [0, 3, 4], [1, 2, 4], [2, 3, 4]])
check("field delaunay incidence: center in 4",
      len(d_res["incidence"]["vertex_triangles"]["4"]) == 4)

# dynamic addressing: the same point payload lands at a new address
sp = g.space
p1 = sp.land("cgal-point-dup", json.dumps({"point": 1, "x": "0/1", "y": "0/1"}).encode())
p2 = sp.land("cgal-point-dup", json.dumps({"point": 1, "x": "0/1", "y": "0/1"}).encode())
check("identical point payload lands at a NEW address", p1 != p2)
check("both addresses resolve to the same record",
      sp.resolve(p1) == sp.resolve(p2))
check("live agreement on points and state",
      g.verify() and sp.verify_address(p1) and sp.verify_address(p2))
disp = g.dispatch()
check("dispatch inside the 356 units",
      0 <= disp["unit"] < FIELD_UNITS_TOTAL == 356 and disp["phase"] != 0.0)
check("coherence of intact state == 1.0", g.coherence() == 1.0)
check("is_coherent vs the 0.5618 threshold",
      g.is_coherent() and COHERENCE_THRESHOLD == 0.5618)

# --- cross-process persistence gate ----------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, %r)
import cgal_field as cf
g = cf.FieldGeometry.adopt(%r)
pts = g.resolve_points()
hull = cf.convex_hull_2(pts)
tris = cf.delaunay_triangulation_2(pts)
print(json.dumps({
    "hull": hull,
    "del_tris": sorted(sorted(t) for t in tris),
    "verify": g.verify(),
    "coherence": g.coherence(),
}))
""" % (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "cgal-field"),
       g2.state_address)
out = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True,
                     env={**os.environ, "FIELD_STORE_DIR": os.environ["FIELD_STORE_DIR"]})
got = json.loads(out.stdout.strip().splitlines()[-1]) if out.returncode == 0 else {}
check("cross-process: child adopts the landed state", out.returncode == 0)
check("cross-process: hull of the square+center set == [0,1,2,3]",
      got.get("hull") == [0, 1, 2, 3])
check("cross-process: delaunay reproduced from the state address",
      got.get("del_tris") == [[0, 1, 4], [0, 3, 4], [1, 2, 4], [2, 3, 4]])
check("cross-process: live agreement + coherence hold",
      got.get("verify") is True and got.get("coherence") == 1.0)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
