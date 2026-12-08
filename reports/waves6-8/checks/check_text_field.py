"""Wave 8 runnable checks — text-field (FreeType + HarfBuzz).

Runs the FIELD package only (never imports or executes the pristine
clones): pure Python stdlib + text_field only. Every expected value
is hand-computed below. Corrections record: the first draft of
`expand_contour` in core.py mishandled the closing segment of an
all-on-curve contour (its `start` variable shadowed the contour
start); the walk was rewritten before the first check run, and the
square-contour check below is the one that pins the correct
behaviour. No expectation was moved.

HAND-COMPUTED FIXTURES
======================

26.6 fixed point (raw = value * 64):
  1.5 -> 96; 2.25 -> 144; -0.5 -> -32; from_26_6(96) = 3/2.
  mul: 96 * 144 = 13824; 13824 >> 6 = 216 raw = 3.375 = 1.5 * 2.25.
  div: (144 << 6) // 96 = 9216 // 96 = 96 raw = 1.5 = 2.25 / 1.5.
  1/3 is not 1/64-exact, so to_26_6(1/3) raises.

The leaf glyph (one contour, font units):
  (0,0) on, (32,64) off, (64,0) on, (32,-64) off, close.
  Segment 1: quad (0,0) ctrl (32,64) end (64,0).
    x(t) = 64t(1-t) + 64t^2 = 64t;  y(t) = 128t(1-t).
    B(1/2) = (32, 32). y extremum at t=1/2 gives 32.
  Segment 2: quad (64,0) ctrl (32,-64) end (0,0).
    x(t) = 64(1-t);  y(t) = -128t(1-t).  B(1/2) = (32, -32).
  Bounding box: (0, -32) to (64, 32).
  Signed area, per quad (cross(P0,Q)+cross(Q,P1))/3:
    seg1: cross((0,0),(32,64)) = 0; cross((32,64),(64,0)) = -4096
          -> -4096/3.
    seg2: cross((64,0),(32,-64)) = -4096; cross((32,-64),(0,0)) = 0
          -> -4096/3.
    total = -8192/3 (clockwise in y-up, hence negative).

Implied on-curve points:
  Contour (0,0) on, (20,40) off, (60,40) off, (80,0) on: the two
  offs imply an on at their midpoint (40,40). Segments: quad
  (0,0)/(20,40)/(40,40), quad (40,40)/(60,40)/(80,0), line
  (80,0)->(0,0).
  Contour (0,0) off, (64,0) off, (64,64) on: starts at the last
  on point (64,64); segments quad (64,64)/(0,0)/(32,0) [the end
  is the implied midpoint of the two offs] and quad
  (32,0)/(64,0)/(64,64).
  Square (0,0),(64,0),(64,64),(0,64) all on: 4 lines, signed area
  by cross/2 per line: 0 + 2048 + 2048 + 0 = 4096.

Toy font (constructed and documented here, as the task specifies):
  cmap {f:10, i:11, A:20, V:21}; advances {10:300, 11:200,
  12:450, 20:600, 21:600}; GSUB ligature [10,11] -> 12;
  GPOS kern (20,21) -> -80.
  "fi": cmap gives glyphs 10 (cluster 0), 11 (cluster 1); the
    ligature replaces both with glyph 12, cluster = first
    component's cluster 0, advance 450. Total 450.
  "AV": no ligature; kern applies to A's advance: 600-80 = 520;
    V stays 600. Clusters 0, 1. Total 1120.
  "fiAV": items [12 @ cluster 0 adv 450, 20 @ cluster 2 adv 520,
    21 @ cluster 3 adv 600]. Total 1570. Ligature bits [1, 0, 0].
  "fx": x is unmapped -> ValueError (never glyph 0 / .notdef).
"""
import json
import os
import subprocess
import sys
import tempfile
from fractions import Fraction

_TD = tempfile.mkdtemp(prefix="text-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "text-field"))

from text_field import FieldText
from text_field.core import (
    add_26_6, div_26_6, expand_contour, from_26_6, mul_26_6,
    point_to_26_6, quad_eval, sub_26_6, to_26_6,
)
from text_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


ft = FieldText()
space = default_space()

# --- 26.6 fixed point ---------------------------------------------------------
check("26.6 encode: 1.5->96, 2.25->144, -0.5->-32",
      to_26_6(Fraction(3, 2)) == 96 and to_26_6(Fraction(9, 4)) == 144
      and to_26_6(Fraction(-1, 2)) == -32)
check("26.6 decode: 96 -> 3/2", from_26_6(96) == Fraction(3, 2))
check("26.6 add/sub: 96+144=240, 144-96=48",
      add_26_6(96, 144) == 240 and sub_26_6(144, 96) == 48)
check("26.6 mul: 1.5 * 2.25 = 3.375 (raw 216)", mul_26_6(96, 144) == 216)
check("26.6 div: 2.25 / 1.5 = 1.5 (raw 96)", div_26_6(144, 96) == 96)
check("26.6 encode of 1/3 raises (not 1/64-exact)",
      raises(lambda: to_26_6(Fraction(1, 3)), ValueError))
check("26.6 div by zero raw raises", raises(lambda: div_26_6(96, 0), ValueError))
check("26.6 point scale: (32, 64) -> (2048, 4096)",
      point_to_26_6((32, 64)) == (2048, 4096))

# --- outline expansion / Bezier / bbox / area ----------------------------------
LEAF = [(0, 0, True), (32, 64, False), (64, 0, True), (32, -64, False)]
segs = expand_contour(LEAF)
check("leaf expands to 2 quad segments", len(segs) == 2
      and all(s[0] == "quad" for s in segs))
check("leaf seg1 midpoint B(1/2) = (32, 32)",
      quad_eval(segs[0][1], segs[0][2], segs[0][3], Fraction(1, 2))
      == (Fraction(32), Fraction(32)))
check("leaf seg2 midpoint B(1/2) = (32, -32)",
      quad_eval(segs[1][1], segs[1][2], segs[1][3], Fraction(1, 2))
      == (Fraction(32), Fraction(-32)))

IMPLIED = [(0, 0, True), (20, 40, False), (60, 40, False), (80, 0, True)]
isegs = expand_contour(IMPLIED)
check("consecutive offs imply on at midpoint (40,40)",
      isegs[0][3] == (Fraction(40), Fraction(40))
      and isegs[1][1] == (Fraction(40), Fraction(40))
      and len(isegs) == 3 and isegs[2][0] == "line")
STARTOFF = [(0, 0, False), (64, 0, False), (64, 64, True)]
ssegs = expand_contour(STARTOFF)
check("contour starting off starts at last on (64,64), implied end (32,0)",
      len(ssegs) == 2 and ssegs[0][1] == (Fraction(64), Fraction(64))
      and ssegs[0][3] == (Fraction(32), Fraction(0)))
SQUARE = [(0, 0, True), (64, 0, True), (64, 64, True), (0, 64, True)]
check("square expands to 4 line segments (closing segment included)",
      len(expand_contour(SQUARE)) == 4
      and all(s[0] == "line" for s in expand_contour(SQUARE)))

# --- font landing ---------------------------------------------------------------
CMAP = {"f": 10, "i": 11, "A": 20, "V": 21}
ADV = {10: 300, 11: 200, 12: 450, 20: 600, 21: 600}
TABLES = ["head", "maxp", "hhea", "cmap", "loca", "glyf", "hmtx",
          "GSUB", "GPOS", "name", "post"]
font = ft.land_font(CMAP, ADV, ligatures=[([10, 11], 12)],
                    kern_pairs=[([20, 21], -80)], sfnt_tables=TABLES)
check("font address is 256-bit hex", len(font) == 64
      and all(c in "0123456789abcdef" for c in font))
check("font round-trip: cmap + SFNT table directory resolve as landed",
      ft.font(font)["cmap"] == CMAP and ft.sfnt_tables(font) == TABLES)
check("font landing rejects a cmap glyph with no advance",
      raises(lambda: ft.land_font({"z": 99}, ADV), ValueError))

out = ft.land_glyph_outline(font, 12, [LEAF])
check("leaf bbox = (0, -32, 64, 32) (hand-worked)",
      ft.outline_bbox(out) == (Fraction(0), Fraction(-32),
                               Fraction(64), Fraction(32)))
check("leaf signed area = -8192/3 (hand-worked)",
      ft.outline_signed_area(out) == Fraction(-8192, 3))
sq_out = ft.land_glyph_outline(font, 20, [SQUARE])
check("square signed area = 4096, bbox (0,0,64,64)",
      ft.outline_signed_area(sq_out) == Fraction(4096)
      and ft.outline_bbox(sq_out) == (Fraction(0), Fraction(0),
                                      Fraction(64), Fraction(64)))

# --- shaping ----------------------------------------------------------------------
fi = ft.shape(font, "fi")
check("'fi' shapes to the ligature glyph 12, cluster 0, advance 450",
      len(fi) == 1 and fi[0]["glyph"] == 12 and fi[0]["cluster"] == 0
      and fi[0]["x_advance"] == 450 and fi[0]["ligature"] is True)
check("'fi' total advance = 450", ft.total_advance(fi) == 450)
av = ft.shape(font, "AV")
check("'AV' kern: advances [520, 600], clusters [0, 1], total 1120",
      [i["x_advance"] for i in av] == [520, 600]
      and [i["cluster"] for i in av] == [0, 1]
      and ft.total_advance(av) == 1120)
combo = ft.shape(font, "fiAV")
check("'fiAV': glyphs [12, 20, 21], clusters [0, 2, 3], total 1570",
      [i["glyph"] for i in combo] == [12, 20, 21]
      and [i["cluster"] for i in combo] == [0, 2, 3]
      and ft.total_advance(combo) == 1570)
check("unmapped character raises (never glyph 0 / .notdef)",
      raises(lambda: ft.shape(font, "fx"), ValueError))
check("single 'f' shapes unligatured, advance 300",
      ft.shape(font, "f") == [{"glyph": 10, "cluster": 0, "x_advance": 300,
                               "x_offset": 0, "y_offset": 0,
                               "ligature": False}])

buf, wave = ft.land_buffer(font, "fiAV")
check("landed buffer resolves with the hand-worked items",
      ft.buffer(buf)["items"] == combo)
check("buffer ligature bits ride the waveform: [1, 0, 0]",
      ft.buffer_ligature_bits(buf) == [1, 0, 0])

# --- field layer behaviour ---------------------------------------------------------
check("live agreement: verify_address(font)", space.verify_address(font))
check("coherence: intact font = 1.0, coherent vs 0.5618",
      space.coherence(font) == 1.0 and space.is_coherent(font)
      and COHERENCE_THRESHOLD == 0.5618)
d = space.dispatch_unit(font)
check("dispatch inside the 356 units", 0 <= d["unit"] < 356
      and d["of_total"] == FIELD_UNITS_TOTAL == 356)
check("no zero state: phase_at(0) raises", raises(lambda: phase_at(0), ValueError))
font2 = ft.land_font(CMAP, ADV, ligatures=[([10, 11], 12)],
                     kern_pairs=[([20, 21], -80)], sfnt_tables=TABLES)
check("dynamic addressing: identical font lands at a new address, both resolve",
      font2 != font and ft.font(font2)["cmap"] == CMAP)

# --- cross-process persistence gate --------------------------------------------------
child = r"""
import json, os, sys
sys.path.insert(0, os.environ["TF_DIR"])
from fractions import Fraction
from text_field import FieldText
ft = FieldText()
font, out, buf = sys.argv[1], sys.argv[2], sys.argv[3]
assert ft.sfnt_tables(font)[7] == "GSUB"
assert ft.outline_signed_area(out) == Fraction(-8192, 3)
assert ft.outline_bbox(out) == (Fraction(0), Fraction(-32), Fraction(64), Fraction(32))
assert [i["glyph"] for i in ft.buffer(buf)["items"]] == [12, 20, 21]
assert ft.buffer_ligature_bits(buf) == [1, 0, 0]
assert ft.total_advance(ft.shape(font, "fiAV")) == 1570
print("child OK")
"""
env = dict(os.environ)
env["TF_DIR"] = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..", "..", "..", "text-field")
r = subprocess.run([sys.executable, "-c", child, font, out, buf],
                   capture_output=True, text=True, env=env)
check("cross-process persistence gate (font, outline, buffer resolve "
      "and shape in a child process)", r.returncode == 0
      and "child OK" in r.stdout, r.stderr.strip()[:200])

print(f"\n{len(failures)} failures" if failures else "\nALL PASS")
sys.exit(1 if failures else 0)
