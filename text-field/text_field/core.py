"""The desktop's text surface, field-converted: FreeType outlines
+ HarfBuzz shaping, on the shared field layer v2.

Stock pair (pristine clones, read-only): FreeType loads a font file
whose SFNT table directory points at stored tables (`head`, `maxp`,
`cmap`, `glyf`, `GSUB`, `GPOS`, ...), keeps the face resident in host
RAM, and renders glyphs in 26.6 fixed point; HarfBuzz shapes text by
running a buffer of glyph records through the font's GSUB/GPOS
tables — in its stock form, through FreeType itself (`hb-ft.cc`).
Both libraries are, at their centre, **table-driven**: the font is a
set of stored-static tables (catalogue P15) and the code is the
machinery that walks them in host RAM (P6).

The field model keeps the tables as *content* and removes the
residency: a toy font — cmap, advances, ligature rules, kern pairs,
and its SFNT table directory listed by name — lands as ONE payload
in the one holographic address space, identified by its dynamic
256-bit field address. Glyph ids are record content inside it.
Glyph id 0 deserves the head-on note it got in tokenizers: in a
real font, glyph 0 is `.notdef`, the working "missing" slot. Here
an unmapped character raises — nothing falls into glyph 0.

Ported for real (pure Python stdlib, exact integer / Fraction math,
hand-checked in the checks):

FreeType side
* **26.6 fixed point** (`FT_F26Dot6`, the arithmetic of
  `src/base/ftcalc.c` in its portable form): a value is an integer
  count of 1/64 units; encode/decode/add/subtract/multiply/divide
  are integer operations on the raw count.
* **TrueType quadratic outline handling** (the `glyf` model of
  `src/truetype/ttgload.c`): a contour is on-curve/off-curve
  points; two consecutive off-curve points imply an on-curve point
  at their midpoint; a contour starting off-curve starts at the
  last on-curve point, or at the implied midpoint of last and
  first when both are off-curve. Expansion yields line and
  quadratic-Bézier segments.
* **Quadratic Bézier evaluation, bounding box, signed area** over
  the expanded segments, in exact rational arithmetic: evaluation
  by the Bernstein form; a quad's per-axis extremum at
  t = (P0-Q)/(P0-2Q+P1) when it lies in (0,1); signed area by the
  line integral ½∫(x dy − y dx), which for a quadratic segment is
  (cross(P0,Q) + cross(Q,P1))/3 and for a line cross(P0,P1)/2.

HarfBuzz side
* **The shaping pipeline shape** (`hb-shape.cc` / `hb-ot-shape.cc`
  in portable form): text → cmap glyph mapping with cluster =
  input character index → GSUB ligature substitution → GPOS kern
  pair adjustment → a buffer of glyph item records {glyph,
  cluster, x_advance, x_offset, y_offset}. A ligature item carries
  the cluster of its first component (HarfBuzz's monotonic cluster
  rule at the default cluster level). Shaped buffers land as
  payloads; whether each output item was ligature-produced rides
  the dynamic binary waveform.

What is NOT ported is named in the README: the rasterizers' scan
conversion, the CFF/Type1/other drivers, the bytecode interpreter,
the complex-script shapers' rule censuses, subsetting, and the
test font corpora, among others.
"""

from __future__ import annotations

import json
from fractions import Fraction

from .field_layer import default_space, waveform_bits

FRAC_BITS_26_6 = 6
SCALE_26_6 = 1 << FRAC_BITS_26_6  # 64 sub-units per unit


# ---------------------------------------------------------------------------
# 26.6 fixed point (FreeType)
# ---------------------------------------------------------------------------

def to_26_6(value) -> int:
    """Encode a number as an FT_F26Dot6 raw count (value * 64).

    Exact for values with a 1/64-exact representation; anything
    else raises rather than silently rounding — the model's
    arithmetic is integer arithmetic on the raw count.
    """
    raw = Fraction(value) * SCALE_26_6
    if raw.denominator != 1:
        raise ValueError(f"{value!r} is not exactly representable in 26.6")
    return int(raw)


def from_26_6(raw: int) -> Fraction:
    return Fraction(raw, SCALE_26_6)


def add_26_6(a: int, b: int) -> int:
    return a + b


def sub_26_6(a: int, b: int) -> int:
    return a - b


def mul_26_6(a: int, b: int) -> int:
    """Raw * raw -> raw: (a * b) >> 6, arithmetic shift (floor)."""
    return (a * b) >> FRAC_BITS_26_6


def div_26_6(a: int, b: int) -> int:
    """Raw / raw -> raw: (a << 6) // b (floor division, b != 0)."""
    if b == 0:
        raise ValueError("26.6 division by a zero raw count")
    return (a << FRAC_BITS_26_6) // b


def point_to_26_6(point) -> tuple[int, int]:
    return (to_26_6(point[0]), to_26_6(point[1]))


# ---------------------------------------------------------------------------
# TrueType quadratic outlines (FreeType)
# ---------------------------------------------------------------------------

def _midpoint(p, q):
    return (Fraction(p[0] + q[0], 2), Fraction(p[1] + q[1], 2))


def expand_contour(points) -> list:
    """Expand one TrueType contour to line/quad segments.

    `points` is a closed contour of (x, y, on_curve) in order.
    Returns segments ("line", p0, p1) / ("quad", p0, ctrl, p1)
    with Fraction coordinates, applying the TrueType implied
    on-curve rules stated in the module docstring.
    """
    pts = [(Fraction(x), Fraction(y), bool(on)) for x, y, on in points]
    if len(pts) < 2:
        raise ValueError("a contour needs at least two points")
    if pts[0][2]:
        start, rest = pts[0], pts[1:] + [pts[0]]
    elif pts[-1][2]:  # first off, last on: start at the last point
        start, rest = pts[-1], pts[:-1] + [pts[-1]]
    else:  # both ends off: start at their implied on-curve midpoint
        mx, my = _midpoint(pts[-1], pts[0])
        start, rest = (mx, my, True), pts + [(mx, my, True)]
    segments = []
    cur_start, ctrl = start, None
    for p in rest:
        if p[2]:  # on-curve point ends a line or a quad
            if ctrl is None:
                seg = ("line", (cur_start[0], cur_start[1]), (p[0], p[1]))
            else:
                seg = ("quad", (cur_start[0], cur_start[1]),
                       (ctrl[0], ctrl[1]), (p[0], p[1]))
            if seg[1] != seg[-1]:
                segments.append(seg)
            cur_start, ctrl = p, None
        elif ctrl is None:
            ctrl = p
        else:  # two off-curve in a row: implied on-curve midpoint
            mx, my = _midpoint(ctrl, p)
            segments.append(("quad", (cur_start[0], cur_start[1]),
                             (ctrl[0], ctrl[1]), (mx, my)))
            cur_start, ctrl = (mx, my, True), p
    if ctrl is not None:
        raise ValueError("contour walk ended with a dangling control point")
    return segments


def quad_eval(p0, ctrl, p1, t: Fraction):
    """B(t) = (1-t)^2 P0 + 2(1-t)t Q + t^2 P1, exact."""
    t = Fraction(t)
    u = 1 - t
    return (u * u * p0[0] + 2 * u * t * ctrl[0] + t * t * p1[0],
            u * u * p0[1] + 2 * u * t * ctrl[1] + t * t * p1[1])


def _cross(a, b) -> Fraction:
    return Fraction(a[0]) * Fraction(b[1]) - Fraction(a[1]) * Fraction(b[0])


def segments_bbox(segments):
    """(min_x, min_y, max_x, max_y) over endpoints + quad extrema."""
    xs, ys = [], []
    for seg in segments:
        if seg[0] == "line":
            cand = [seg[1], seg[2]]
        else:
            _, p0, q, p1 = seg
            cand = [p0, p1]
            for axis in (0, 1):
                denom = p0[axis] - 2 * q[axis] + p1[axis]
                if denom != 0:
                    t = Fraction(p0[axis] - q[axis], denom)
                    if 0 < t < 1:
                        cand.append(quad_eval(p0, q, p1, t))
        for p in cand:
            xs.append(Fraction(p[0]))
            ys.append(Fraction(p[1]))
    return (min(xs), min(ys), max(xs), max(ys))


def segments_signed_area(segments) -> Fraction:
    """Signed area by ½∫(x dy − y dx) per segment (see docstring)."""
    total = Fraction(0)
    for seg in segments:
        if seg[0] == "line":
            total += _cross(seg[1], seg[2]) / 2
        else:
            _, p0, q, p1 = seg
            total += (_cross(p0, q) + _cross(q, p1)) / 3
    return total


# ---------------------------------------------------------------------------
# The combined field text engine
# ---------------------------------------------------------------------------

def _land_json(space, name, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldText:
    """Toy fonts as landed payloads; outlines + shaping over them.

    Holds no font state — only the space. Every font and every
    shaped buffer is a payload resolved by address.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()

    # -- font landing ------------------------------------------------------
    def land_font(self, cmap: dict, advances: dict, ligatures=(),
                  kern_pairs=(), sfnt_tables=()) -> str:
        """Land a toy font as one payload.

        cmap: {character: glyph_id}; advances: {glyph_id: units};
        ligatures: [([glyph, ...], ligature_glyph)]; kern_pairs:
        [([left, right], x_advance_adjustment)]; sfnt_tables: the
        font's SFNT table directory, by name — stored-static table
        content carried as record content (P15 examined, not
        trusted: identity is the address, agreement is recomputed).
        Glyph ids are dict keys in JSON, so they land as strings
        and are read back as ints.
        """
        for ch, gid in cmap.items():
            if len(ch) != 1:
                raise ValueError("cmap keys are single characters")
            if gid not in advances:
                raise ValueError(f"cmap glyph {gid} has no advance")
        for seq, lig in ligatures:
            if lig not in advances:
                raise ValueError(f"ligature glyph {lig} has no advance")
            for gid in seq:
                if gid not in advances:
                    raise ValueError(f"ligature component {gid} has no advance")
        return _land_json(self.space, "font:toy", {
            "type": "toy_font",
            "cmap": dict(cmap),
            "advances": {str(g): int(a) for g, a in advances.items()},
            "ligatures": [[list(seq), int(lig)] for seq, lig in ligatures],
            "kern_pairs": [[list(pair), int(adj)] for pair, adj in kern_pairs],
            "sfnt_tables": list(sfnt_tables),
        })

    def font(self, font_address: str) -> dict:
        obj = _resolve_json(self.space, font_address)
        if obj.get("type") != "toy_font":
            raise ValueError("address does not resolve to a toy font")
        return obj

    def sfnt_tables(self, font_address: str) -> list:
        return list(self.font(font_address)["sfnt_tables"])

    # -- FreeType side: outlines over the font's glyph records --------------
    def land_glyph_outline(self, font_address: str, glyph_id: int,
                           contours) -> str:
        """Land one glyph's outline (contours of (x, y, on_curve))."""
        self.font(font_address)  # the outline belongs to a landed font
        norm = [[[x, y, bool(on)] for x, y, on in contour]
                for contour in contours]
        return _land_json(self.space, f"glyph:{glyph_id}",
                          {"type": "glyph_outline", "font": font_address,
                           "glyph": int(glyph_id), "contours": norm})

    def glyph_outline(self, outline_address: str) -> dict:
        obj = _resolve_json(self.space, outline_address)
        if obj.get("type") != "glyph_outline":
            raise ValueError("address does not resolve to a glyph outline")
        return obj

    def outline_segments(self, outline_address: str) -> list:
        obj = self.glyph_outline(outline_address)
        out = []
        for contour in obj["contours"]:
            out.extend(expand_contour([tuple(p) for p in contour]))
        return out

    def outline_bbox(self, outline_address: str):
        return segments_bbox(self.outline_segments(outline_address))

    def outline_signed_area(self, outline_address: str) -> Fraction:
        return segments_signed_area(self.outline_segments(outline_address))

    # -- HarfBuzz side: shaping ---------------------------------------------
    def shape(self, font_address: str, text: str) -> list:
        """Shape text: cmap -> ligatures (GSUB) -> kerns (GPOS).

        Returns item records {glyph, cluster, x_advance, x_offset,
        y_offset, ligature}. Cluster is the input character index
        of the item's first component — record content from the
        upstream model, carried in the payload. An unmapped
        character raises; it never falls into glyph 0 (.notdef).
        """
        font = self.font(font_address)
        cmap, advances = font["cmap"], font["advances"]
        items = []
        for idx, ch in enumerate(text):
            if ch not in cmap:
                raise ValueError(f"character {ch!r} has no glyph in the toy cmap")
            gid = cmap[ch]
            items.append({"glyph": gid, "cluster": idx,
                          "x_advance": int(advances[str(gid)]),
                          "x_offset": 0, "y_offset": 0, "ligature": False})
        # GSUB: ligature substitution, longest sequence first, left to right.
        lig_rules = sorted(font["ligatures"], key=lambda r: -len(r[0]))
        out, i = [], 0
        while i < len(items):
            matched = None
            for seq, lig in lig_rules:
                if [it["glyph"] for it in items[i:i + len(seq)]] == list(seq):
                    matched = (seq, lig)
                    break
            if matched is None:
                out.append(items[i])
                i += 1
            else:
                seq, lig = matched
                out.append({"glyph": lig, "cluster": items[i]["cluster"],
                            "x_advance": int(advances[str(lig)]),
                            "x_offset": 0, "y_offset": 0, "ligature": True})
                i += len(seq)
        # GPOS: kern pair adjustment on the left item's x_advance.
        kerns = {tuple(pair): adj for pair, adj in font["kern_pairs"]}
        for j in range(len(out) - 1):
            adj = kerns.get((out[j]["glyph"], out[j + 1]["glyph"]))
            if adj is not None:
                out[j]["x_advance"] += adj
        return out

    def total_advance(self, items) -> int:
        return sum(it["x_advance"] for it in items)

    def land_buffer(self, font_address: str, text: str):
        """Shape and land the buffer; returns (buffer_addr, wave_addr).

        Whether each output item is ligature-produced is binary
        state, so it rides the dynamic binary waveform alongside
        the buffer payload — never a static row of 0/1 at rest.
        """
        items = self.shape(font_address, text)
        bits = [1 if it["ligature"] else 0 for it in items]
        wave_addr = self.space.land_waveform(f"bufwave:{font_address[:12]}", bits)
        buf_addr = _land_json(self.space, "buffer",
                              {"type": "shaped_buffer", "font": font_address,
                               "text": text, "items": items,
                               "waveform": wave_addr})
        return buf_addr, wave_addr

    def buffer(self, buffer_address: str) -> dict:
        obj = _resolve_json(self.space, buffer_address)
        if obj.get("type") != "shaped_buffer":
            raise ValueError("address does not resolve to a shaped buffer")
        return obj

    def buffer_ligature_bits(self, buffer_address: str) -> list:
        obj = self.buffer(buffer_address)
        phases = json.loads(self.space.resolve(obj["waveform"]).decode("utf-8"))
        return waveform_bits(phases)
