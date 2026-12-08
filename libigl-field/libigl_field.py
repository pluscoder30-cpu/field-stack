"""libigl, field-converted — core triangle-mesh geometry over landed payloads.

Stock libigl is a header-only C++ geometry library built on Eigen:
a mesh is two dense matrices — V (vertex rows) and F (face rows of
sequential integer indices into V) — and every algorithm reads and
writes those tables in place. The vertex's identity IS its row
number (P19); the face table is a stored index table trusted
because it is stored (P15 in lookup form).

This field version ports libigl's core computational surface for
triangle meshes — per-face normals, double areas / areas,
per-vertex normals (area / angle / uniform weighting, libigl's
three documented weightings), the cotangent Laplacian
(`cotmatrix_entries` + `cotmatrix` assembly, with libigl's exact
entry formula and sign convention), and the mass matrix
(barycentric diagonal and the full assembled matrix) — once, in
pure Python stdlib, over Chris Ayotte's field layer v2:

* every vertex lands as its own payload at its own dynamic 256-bit
  address; the face table is a landed payload whose entries are
  vertex ADDRESSES, not row numbers — connectivity is an address
  table, resolved by hash at compute time;
* every computed surface (normals, areas, cotangent entries, the
  assembled Laplacian, the mass matrices) lands as its own payload,
  named by a landed mesh-state payload;
* the flattened face table's bits also land carried on the dynamic
  binary waveform (`land_waveform`), so the connectivity has a
  waveform carriage as well as an address-table one;
* trust is live agreement (`verify_address`), coherence is measured
  against the 0.5618 threshold, and dispatch is by address across
  the 356 units. There is no Eigen matrix, no row-number identity,
  and no stored table believed because it is stored.

The ported formulas are libigl's own, read from the pristine
headers (read-only): per_face_normals.cpp (cross of edge vectors),
per_vertex_normals.cpp (weightings), cotmatrix_entries.cpp
(C(i,k) = (l2(other two) - l2(opposite k)) / (4 * dblA) = 1/2 cot of
the angle at vertex k), cotmatrix.cpp (off-diagonal +C, diagonal
-C assembly), massmatrix.cpp (barycentric diag = sum of adjacent
face areas / 3; full = per-face A/12 * [[2,1,1],[1,2,1],[1,1,2]]).
See the package README for what is replaced and what is omitted by
name (the whole copyleft tree, Embree/Mosek/OpenGL/MATLAB bindings,
IO, remeshing, deformation, and the rest of the 983-header core
beyond this surface).
"""

from __future__ import annotations

import json
import math

from field_layer import default_space


# --- small vector helpers (pure stdlib; the portable math) -------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _normalize(a):
    n = _norm(a)
    if n == 0.0:
        raise ValueError("degenerate (zero-length) normal cannot be normalized")
    return (a[0] / n, a[1] / n, a[2] / n)


# --- the ported surface, on plain coordinate/index lists ---------------------
# These functions are the algorithms themselves, written once. The
# FieldMesh class below feeds them resolved payloads; they are also
# directly usable on hand-listed vertices/faces.

def face_crosses(V, F):
    """Unnormalized per-face normals: cross(v1-v0, v2-v0) per face.

    This is igl::per_face_normals' numerator — its length is the
    face's double area and its direction the face normal.
    """
    return [_cross(_sub(V[j], V[i]), _sub(V[k], V[i])) for (i, j, k) in F]


def per_face_normals(V, F):
    """(normals, doubleareas, areas) per face — igl::per_face_normals
    + igl::doublearea."""
    crosses = face_crosses(V, F)
    normals, dbl, areas = [], [], []
    for c in crosses:
        d = _norm(c)
        normals.append(_normalize(c))
        dbl.append(d)
        areas.append(0.5 * d)
    return normals, dbl, areas


def internal_angles(V, F):
    """Per-face corner angles (at v0, v1, v2) — igl::internal_angles."""
    out = []
    for (i, j, k) in F:
        row = []
        for a, b, c in ((i, j, k), (j, k, i), (k, i, j)):
            u = _sub(V[b], V[a])
            w = _sub(V[c], V[a])
            row.append(math.atan2(_norm(_cross(u, w)), _dot(u, w)))
        out.append(tuple(row))
    return out


def per_vertex_normals(V, F, weighting="area"):
    """igl::per_vertex_normals with its three documented weightings.

    weighting: "area" (sum of unnormalized face crosses),
    "angle" (unit face normals weighted by corner angle),
    "uniform" (sum of unit face normals). Result normalized.
    libigl's DEFAULT weighting type resolves to area weighting in
    the two-argument overload's documented behaviour path used here;
    all three are ported so the choice is the caller's.
    """
    if weighting not in ("area", "angle", "uniform"):
        raise ValueError(f"unknown weighting: {weighting!r}")
    crosses = face_crosses(V, F)
    fnormals = [_normalize(c) for c in crosses]
    angles = internal_angles(V, F) if weighting == "angle" else None
    acc = [[0.0, 0.0, 0.0] for _ in V]
    for fi, (i, j, k) in enumerate(F):
        for corner, v in enumerate((i, j, k)):
            if weighting == "area":
                w = crosses[fi]
            elif weighting == "angle":
                a = angles[fi][corner]
                w = tuple(a * x for x in fnormals[fi])
            else:
                w = fnormals[fi]
            acc[v][0] += w[0]
            acc[v][1] += w[1]
            acc[v][2] += w[2]
    return [_normalize(tuple(a)) for a in acc]


def cotmatrix_entries(V, F):
    """igl::cotmatrix_entries for triangles.

    Per face, entry k is (l2 of the two edges not opposite vertex k,
    summed, minus l2 of the edge opposite vertex k) / (4 * dblA),
    which is exactly 1/2 * cot(angle at vertex k) — libigl's formula
    transcribed from cotmatrix_entries.cpp.
    """
    _, dbl, _ = per_face_normals(V, F)
    out = []
    for fi, (i, j, k) in enumerate(F):
        # squared edge lengths, indexed by opposite vertex:
        # l2[0] = |vj-vk|^2 (opposite vi), l2[1] = |vk-vi|^2, l2[2] = |vi-vj|^2
        l2 = [
            _dot(_sub(V[j], V[k]), _sub(V[j], V[k])),
            _dot(_sub(V[k], V[i]), _sub(V[k], V[i])),
            _dot(_sub(V[i], V[j]), _sub(V[i], V[j])),
        ]
        d = dbl[fi]
        if d == 0.0:
            raise ValueError("degenerate face has no cotangent entries")
        out.append(tuple(
            (l2[(m + 1) % 3] + l2[(m + 2) % 3] - l2[m]) / (4.0 * d)
            for m in range(3)
        ))
    return out


def cotmatrix(V, F):
    """igl::cotmatrix, assembled dense: for each face edge (source,
    dest) with entry C (the entry at the opposite vertex), add +C to
    (source, dest) and (dest, source), -C to both diagonals — the
    triplet assembly of cotmatrix.cpp. Returns a list of rows."""
    n = len(V)
    L = [[0.0] * n for _ in range(n)]
    C = cotmatrix_entries(V, F)
    edges = ((1, 2), (2, 0), (0, 1))  # edge e is opposite vertex e
    for fi, face in enumerate(F):
        for e, (s, d) in enumerate(edges):
            source, dest = face[s], face[d]
            c = C[fi][e]
            L[source][dest] += c
            L[dest][source] += c
            L[source][source] -= c
            L[dest][dest] -= c
    return L


def massmatrix_diag_barycentric(V, F):
    """igl::massmatrix, MASSMATRIX_TYPE_BARYCENTRIC, diagonal:
    each vertex gets one third of the area of its adjacent faces."""
    _, _, areas = per_face_normals(V, F)
    diag = [0.0] * len(V)
    for fi, (i, j, k) in enumerate(F):
        for v in (i, j, k):
            diag[v] += areas[fi] / 3.0
    return diag


def massmatrix_full(V, F):
    """igl::massmatrix, MASSMATRIX_TYPE_FULL, assembled dense:
    per face, A/12 * [[2,1,1],[1,2,1],[1,1,2]]."""
    n = len(V)
    _, _, areas = per_face_normals(V, F)
    M = [[0.0] * n for _ in range(n)]
    for fi, face in enumerate(F):
        a = areas[fi] / 12.0
        for r in range(3):
            for c in range(3):
                M[face[r]][face[c]] += a * (2.0 if r == c else 1.0)
    return M


# --- the field mesh ------------------------------------------------------------

class FieldMesh:
    """A triangle mesh whose data lives in the field address space.

    Vertices land individually (identity = the address assigned at
    landing, not a row number). The face table lands as a payload of
    vertex addresses — connectivity as an address table. Computed
    surfaces land as payloads named by the mesh-state payload.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self.state_address = None

    # -- landing ---------------------------------------------------------------
    def land_mesh(self, V, F):
        """Land vertices, the address-table face payload, the waveform
        carriage of the face table, and the mesh state. Returns the
        mesh-state address."""
        sp = self.space
        vertex_addresses = []
        for idx, v in enumerate(V):
            payload = json.dumps({"vertex": idx + 1, "xyz": list(v)}).encode()
            vertex_addresses.append(sp.land(f"libigl-vertex-{idx + 1}", payload))
        face_payload = json.dumps(
            {"faces": [[vertex_addresses[i], vertex_addresses[j], vertex_addresses[k]]
                       for (i, j, k) in F]}
        ).encode()
        faces_address = sp.land("libigl-faces", face_payload)
        # The face table also rides the dynamic binary waveform: one
        # bit per flattened table entry (the entry's position parity
        # on the walk is the carriage; the bits decode via
        # waveform_bits). Bits = low bit of each hand-listed index.
        flat = [x for face in F for x in face]
        waveform_address = sp.land_waveform(
            "libigl-faces-waveform", [x & 1 for x in flat]
        )
        state = {
            "vertex_addresses": vertex_addresses,
            "faces_address": faces_address,
            "faces_waveform_address": waveform_address,
            "n_vertices": len(V),
            "n_faces": len(F),
            "results": {},
        }
        self.state_address = sp.land(
            "libigl-mesh-state", json.dumps(state).encode()
        )
        return self.state_address

    @classmethod
    def adopt(cls, state_address, space=None):
        """Rebuild a FieldMesh handle from a landed state address
        (the cross-process persistence route)."""
        m = cls(space=space)
        m.state_address = state_address
        m._state()
        return m

    # -- resolution --------------------------------------------------------------
    def _state(self):
        return json.loads(self.space.resolve(self.state_address).decode())

    def _update_state(self, **kw):
        state = self._state()
        state.update(kw)
        self.state_address = self.space.land(
            "libigl-mesh-state", json.dumps(state).encode()
        )
        return self.state_address

    def resolve_mesh(self):
        """Resolve (V, F) from the landed payloads: vertex coordinates
        from the vertex payloads, faces as positions in the vertex
        address list (positions are computed from the address table
        at resolve time — they are never stored as identity)."""
        state = self._state()
        V = []
        for addr in state["vertex_addresses"]:
            V.append(tuple(json.loads(self.space.resolve(addr).decode())["xyz"]))
        faces = json.loads(self.space.resolve(state["faces_address"]).decode())["faces"]
        pos = {addr: i for i, addr in enumerate(state["vertex_addresses"])}
        F = [tuple(pos[a] for a in face) for face in faces]
        return V, F

    # -- computation: resolve, compute, land the result ---------------------------
    def _compute_and_land(self, key, fn):
        V, F = self.resolve_mesh()
        result = fn(V, F)
        payload = json.dumps(result).encode()
        addr = self.space.land(f"libigl-result-{key}", payload)
        state = self._state()
        results = dict(state["results"])
        results[key] = addr
        self._update_state(results=results)
        return addr, result

    def per_face_normals(self):
        return self._compute_and_land(
            "per_face_normals",
            lambda V, F: [list(n) for n in per_face_normals(V, F)[0]],
        )

    def face_areas(self):
        return self._compute_and_land(
            "face_areas", lambda V, F: per_face_normals(V, F)[2]
        )

    def per_vertex_normals(self, weighting="area"):
        return self._compute_and_land(
            f"per_vertex_normals_{weighting}",
            lambda V, F: [list(n) for n in per_vertex_normals(V, F, weighting)],
        )

    def cotmatrix_entries(self):
        return self._compute_and_land(
            "cotmatrix_entries",
            lambda V, F: [list(c) for c in cotmatrix_entries(V, F)],
        )

    def cotmatrix(self):
        return self._compute_and_land("cotmatrix", cotmatrix)

    def massmatrix_diag_barycentric(self):
        return self._compute_and_land(
            "massmatrix_diag_barycentric", massmatrix_diag_barycentric
        )

    def massmatrix_full(self):
        return self._compute_and_land("massmatrix_full", massmatrix_full)

    # -- field properties -----------------------------------------------------------
    def dispatch(self):
        return self.space.dispatch_unit(self.state_address)

    def coherence(self):
        return self.space.coherence(self.state_address)

    def is_coherent(self):
        return self.space.is_coherent(self.state_address)

    def verify(self):
        state = self._state()
        addrs = (
            [self.state_address, state["faces_address"],
             state["faces_waveform_address"]]
            + state["vertex_addresses"]
            + list(state["results"].values())
        )
        return all(self.space.verify_address(a) for a in addrs)
