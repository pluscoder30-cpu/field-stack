"""CGAL, field-converted — the exact-predicate kernel slice, for real.

Stock CGAL is a header-mostly C++ library of ~100 packages built on
one idea Chris's work shares: GEOMETRY IS EXACT OR IT IS WRONG. Its
kernels decide every geometric question through PREDICATES —
orientation, incircle, side-of-circle — and its central invention
is the FILTERED EXACT PREDICATE (Filtered_kernel package,
`Filtered_predicate.h`): evaluate the predicate in floating point
with a rigorous error bound; if the float value clears the bound,
its sign is certain and cheap; if not, fall back to exact arithmetic
(interval, then arbitrary-precision rational — GMP/MPFR underneath).
The exact constructions kernel underneath decides signs over
integers/rationals, so a near-degenerate configuration gets the
sign the geometry actually has, not the sign rounding invented.

This field version ports that kernel slice once, in pure Python
stdlib (fractions.Fraction IS the exact rational arithmetic), over
Chris Ayotte's field layer v2:

* a POINT IS A PHASE-SPACE RECORD: each point lands as its own
  payload — its exact rational coordinates carried as numerator /
  denominator strings — at its own dynamic 256-bit address. The
  point's identity is the address assigned at landing, not a row
  number in a point table (P19) and not a stored handle believed
  because it is stored (P15). Predicates resolve point payloads by
  address and compute over the resolved rationals; the geometry
  lives in the space, the arithmetic is exact underneath.
* the filtered predicate keeps CGAL's two-stage shape: float first
  with Shewchuk's orientation error bound, exact Fraction fallback,
  and the stage taken is recorded (the filter is a pattern worth
  keeping — see the teardown map).
* the hull vertex order also lands carried on the dynamic binary
  waveform (one bit per input point: hull membership), so the
  result has a waveform carriage as well as an address-table one.
* every computed surface (predicate signs, the hull, the Delaunay
  incidence structure) lands as its own payload named by a landed
  geometry-state payload; trust is live agreement
  (`verify_address`), coherence vs the 0.5618 threshold, dispatch
  by address across the 356 units.

Ported, from CGAL's own documented semantics (read read-only from
the pristine tree): `orientation_2` (Kernel_23 predicates,
sign of the determinant), `side_of_oriented_circle_2` / incircle
(the lifted determinant), the filtered-predicate two-stage pattern
(Filtered_kernel), 2D convex hull returning the extreme points in
counterclockwise order (Convex_hull_2 — the route ported is
CGAL's own `ch_graham_andrew`, Andrew's monotone chain, whose
documented output is the extreme points only, collinear edge
points excluded), and a Delaunay triangulation
incidence structure by the empty-circumcircle definition
(Delaunay_triangulation_2's defining property: a triangle is
Delaunay iff its circumcircle is empty), built by exact incircle
tests over all triples — brute force, exact, and honest about it.
"""

from __future__ import annotations

import json
from fractions import Fraction

from field_layer import default_space

_EPS = 2.0 ** -53  # double unit roundoff, Shewchuk's epsilon


def F(x):
    """Coerce an int/Fraction/float-free rational string to Fraction."""
    if isinstance(x, Fraction):
        return x
    if isinstance(x, int):
        return Fraction(x)
    if isinstance(x, str):
        return Fraction(x)
    raise TypeError(f"exact coordinates only (int/Fraction/str), got {type(x)}")


def _pt(p):
    return (F(p[0]), F(p[1]))


def sign(x) -> int:
    """CGAL's CGAL::Sign: NEGATIVE=-1, ZERO=0, POSITIVE=+1."""
    return (x > 0) - (x < 0)


# --- the exact predicates (the kernel slice) ----------------------------------

def orientation_2_exact(a, b, c) -> int:
    """CGAL orientation_2, exact: sign of det(b-a, c-a).

    POSITIVE (+1) iff c is to the left of the directed line a->b
    (counterclockwise turn), NEGATIVE iff right, ZERO iff collinear.
    Computed over Fractions — the sign is the geometry's, always.
    """
    (ax, ay), (bx, by), (cx, cy) = _pt(a), _pt(b), _pt(c)
    det = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    return sign(det)


def orientation_determinant_exact(a, b, c) -> Fraction:
    (ax, ay), (bx, by), (cx, cy) = _pt(a), _pt(b), _pt(c)
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def orientation_2_float(a, b, c):
    """The inexact float evaluation — what rounding alone decides.

    Returns (sign, determinant) as doubles. On near-degenerate
    inputs this sign can be ZERO (or worse) where the exact sign is
    not; that gap is the whole reason CGAL's filtered kernel exists.
    """
    (ax, ay), (bx, by), (cx, cy) = (tuple(float(v) for v in _pt(p)) for p in (a, b, c))
    det = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    return sign(det), det


def orientation_2_filtered(a, b, c, stats=None) -> int:
    """CGAL's filtered predicate pattern, ported faithfully in shape.

    Stage 1: float determinant with Shewchuk's error bound
    errbound = (3*eps + 16*eps^2) * (|(bx-ax)(cy-ay)| + |(by-ay)(cx-ax)|).
    If |det| clears the bound, the float sign is CERTAIN — return it.
    Stage 2: the bound does not decide — fall back to the exact
    rational predicate. `stats` (a dict) records which stage decided,
    under keys "float_decided" / "exact_fallback".
    """
    (ax, ay), (bx, by), (cx, cy) = (tuple(float(v) for v in _pt(p)) for p in (a, b, c))
    det = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    bound = (3.0 * _EPS + 16.0 * _EPS * _EPS) * (
        abs((bx - ax) * (cy - ay)) + abs((by - ay) * (cx - ax))
    )
    if abs(det) > bound:
        if stats is not None:
            stats["float_decided"] = stats.get("float_decided", 0) + 1
        return sign(det)
    if stats is not None:
        stats["exact_fallback"] = stats.get("exact_fallback", 0) + 1
    return orientation_2_exact(a, b, c)


def incircle_determinant_exact(a, b, c, d) -> Fraction:
    """The lifted incircle determinant over exact rationals.

    det of the 4x4 matrix with rows (x, y, x^2+y^2, 1) for a, b, c, d.
    For a, b, c counterclockwise: POSITIVE iff d lies INSIDE the
    circumcircle of a, b, c; ZERO iff cocircular; NEGATIVE iff
    outside. (CGAL: side_of_oriented_circle_2 returns ON_POSITIVE_SIDE
    for the inside of a positively oriented triangle's circle.)
    """
    rows = []
    for p in (a, b, c, d):
        x, y = _pt(p)
        rows.append([x, y, x * x + y * y, Fraction(1)])
    # exact 4x4 determinant by cofactor expansion on the last column:
    # rows a,b,c contribute via their 3x3 minors; do it directly.
    def det3(m):
        return (
            m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
        )

    total = Fraction(0)
    for i in range(4):
        minor = [[rows[r][c] for c in range(3)] for r in range(4) if r != i]
        cofactor = rows[i][3] * ((-1) ** (i + 3))
        total += cofactor * det3(minor)
    return total


def side_of_oriented_circle_2_exact(a, b, c, d) -> int:
    """CGAL side_of_oriented_circle_2, exact (see determinant docstring).

    Requires a, b, c counterclockwise (as CGAL's oriented-circle
    predicate presumes a positively oriented triple); raises if not.
    """
    if orientation_2_exact(a, b, c) <= 0:
        raise ValueError("side_of_oriented_circle_2 needs a CCW triple")
    return sign(incircle_determinant_exact(a, b, c, d))


# --- convex hull (Convex_hull_2's documented output) ---------------------------

def convex_hull_2(points):
    """Extreme points of the set, counterclockwise, collinear edge
    points excluded — CGAL Convex_hull_2's documented result
    (ch_bykat / ch_akl_toussaint semantics). Monotone chain over
    exact orientation predicates: every turn decision is exact, so
    a collinear point on an edge is excluded by a ZERO sign, never
    by a rounding accident. Returns indices into the input order.
    """
    pts = [_pt(p) for p in points]
    order = sorted(range(len(pts)), key=lambda i: (pts[i][0], pts[i][1]))
    if len(order) <= 1:
        return order

    def build(seq):
        hull = []
        for i in seq:
            while len(hull) >= 2 and orientation_2_exact(
                pts[hull[-2]], pts[hull[-1]], pts[i]
            ) <= 0:
                hull.pop()
            hull.append(i)
        return hull

    lower = build(order)
    upper = build(list(reversed(order)))
    # drop the shared endpoints of each chain
    return lower[:-1] + upper[:-1]


def polygon_area_2_exact(points) -> Fraction:
    """Exact signed shoelace area of a polygon (Kernel_23's area_2
    summed over the fan — the exact value, as a Fraction)."""
    pts = [_pt(p) for p in points]
    total = Fraction(0)
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        total += x1 * y2 - x2 * y1
    return total / 2


# --- Delaunay incidence (Delaunay_triangulation_2's defining property) --------

def delaunay_triangulation_2(points):
    """Delaunay triangles by the empty-circle definition, exactly.

    A triple (i, j, k), counterclockwise, is a Delaunay triangle iff
    NO other input point lies strictly inside its circumcircle —
    decided by the exact incircle predicate. Brute force over all
    triples: O(n^4), exact, and stated as such (CGAL's incremental
    flip machinery is omitted by name in the README). Returns a list
    of CCW index triples.
    """
    pts = [_pt(p) for p in points]
    n = len(pts)
    tris = []
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                o = orientation_2_exact(pts[i], pts[j], pts[k])
                if o == 0:
                    continue  # collinear triple spans no triangle
                tri = (i, j, k) if o > 0 else (i, k, j)
                a, b, c = (pts[t] for t in tri)
                empty = True
                for m in range(n):
                    if m in tri:
                        continue
                    if side_of_oriented_circle_2_exact(a, b, c, pts[m]) > 0:
                        empty = False
                        break
                if empty:
                    tris.append(tri)
    return tris


def triangulation_incidence(triangles, n_points):
    """The incidence structure: per-vertex incident triangles and
    per-triangle neighbours (triangles sharing an edge), as plain
    index lists — the combinatorial surface of CGAL's
    Triangulation_data_structure_2, at toy scale."""
    vertex_tris = {v: [] for v in range(n_points)}
    for ti, tri in enumerate(triangles):
        for v in tri:
            vertex_tris[v].append(ti)
    edge_owner = {}
    neighbours = {ti: [] for ti in range(len(triangles))}
    for ti, tri in enumerate(triangles):
        for e in range(3):
            edge = frozenset((tri[e], tri[(e + 1) % 3]))
            if edge in edge_owner:
                other = edge_owner[edge]
                neighbours[ti].append(other)
                neighbours[other].append(ti)
            else:
                edge_owner[edge] = ti
    return {
        "vertex_triangles": {str(v): sorted(t) for v, t in vertex_tris.items()},
        "triangle_neighbours": {str(t): sorted(ns) for t, ns in neighbours.items()},
    }


# --- the field geometry ----------------------------------------------------------

def _rat_str(x: Fraction) -> str:
    return f"{x.numerator}/{x.denominator}"


def _rat_parse(s: str) -> Fraction:
    num, den = s.split("/")
    return Fraction(int(num), int(den))


class FieldGeometry:
    """A point set whose points are phase-space records in the field.

    Each point lands as its own payload — exact rational coordinates
    as numerator/denominator strings — at its own dynamic 256-bit
    address. Predicates, the hull, and the Delaunay structure are
    computed over payloads resolved by address, and their results
    land as payloads named by the geometry-state payload.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self.state_address = None

    # -- landing ---------------------------------------------------------------
    def land_points(self, points):
        """Land every point as a phase-space record, plus the point
        set state. Returns the state address."""
        sp = self.space
        addresses = []
        for idx, p in enumerate(points):
            x, y = _pt(p)
            payload = json.dumps({
                "point": idx + 1,
                "x": _rat_str(x),
                "y": _rat_str(y),
            }).encode()
            addresses.append(sp.land(f"cgal-point-{idx + 1}", payload))
        state = {
            "point_addresses": addresses,
            "n_points": len(points),
            "results": {},
        }
        self.state_address = sp.land("cgal-geometry-state", json.dumps(state).encode())
        return self.state_address

    @classmethod
    def adopt(cls, state_address, space=None):
        """Rebuild a handle from a landed state address (the
        cross-process persistence route)."""
        g = cls(space=space)
        g.state_address = state_address
        g._state()
        return g

    # -- resolution --------------------------------------------------------------
    def _state(self):
        return json.loads(self.space.resolve(self.state_address).decode())

    def _update_state(self, **kw):
        state = self._state()
        state.update(kw)
        self.state_address = self.space.land(
            "cgal-geometry-state", json.dumps(state).encode()
        )
        return self.state_address

    def resolve_points(self):
        """Resolve the point set from the landed phase-space records:
        exact Fractions rebuilt from the numerator/denominator
        strings in each point payload."""
        state = self._state()
        pts = []
        for addr in state["point_addresses"]:
            rec = json.loads(self.space.resolve(addr).decode())
            pts.append((_rat_parse(rec["x"]), _rat_parse(rec["y"])))
        return pts

    # -- computation: resolve, compute exactly, land the result -------------------
    def _compute_and_land(self, key, result):
        addr = self.space.land(f"cgal-result-{key}", json.dumps(result).encode())
        state = self._state()
        results = dict(state["results"])
        results[key] = addr
        self._update_state(results=results)
        return addr, result

    def orientation(self, i, j, k):
        """Filtered orientation of resolved points i, j, k (0-based
        positions in the landed set), with the filter's stage counts."""
        pts = self.resolve_points()
        stats = {}
        s = orientation_2_filtered(pts[i], pts[j], pts[k], stats)
        return self._compute_and_land(
            f"orientation-{i + 1}-{j + 1}-{k + 1}", {"sign": s, "filter": stats}
        )

    def hull(self):
        """Exact convex hull of the resolved set; the hull result and
        its waveform carriage (hull-membership bits over the input
        order) both land."""
        pts = self.resolve_points()
        hull_idx = convex_hull_2(pts)
        area = polygon_area_2_exact([pts[i] for i in hull_idx])
        bits = [1 if i in set(hull_idx) else 0 for i in range(len(pts))]
        waveform_address = self.space.land_waveform("cgal-hull-waveform", bits)
        result = {
            "hull_indices": hull_idx,
            "hull_points": [[_rat_str(pts[i][0]), _rat_str(pts[i][1])] for i in hull_idx],
            "area": _rat_str(area),
            "waveform_address": waveform_address,
            "waveform_bits": bits,
        }
        return self._compute_and_land("convex_hull_2", result)

    def delaunay(self):
        """Exact Delaunay triangles + incidence of the resolved set."""
        pts = self.resolve_points()
        tris = delaunay_triangulation_2(pts)
        inc = triangulation_incidence(tris, len(pts))
        result = {"triangles": [list(t) for t in tris], "incidence": inc}
        return self._compute_and_land("delaunay_triangulation_2", result)

    # -- field properties -----------------------------------------------------------
    def dispatch(self):
        return self.space.dispatch_unit(self.state_address)

    def coherence(self):
        return self.space.coherence(self.state_address)

    def is_coherent(self):
        return self.space.is_coherent(self.state_address)

    def verify(self):
        state = self._state()
        addrs = [self.state_address] + state["point_addresses"] + list(
            state["results"].values()
        )
        return all(self.space.verify_address(a) for a in addrs)
