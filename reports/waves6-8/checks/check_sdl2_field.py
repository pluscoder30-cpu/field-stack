"""Wave 8 runnable checks — sdl2-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + sdl2_field only.

Expectations are hand-computed from the upstream SDL2
(release-2.32.x) sources, not from the field code:

Rect (src/video/SDL_rect_impl.h, include/SDL_rect.h):
  A=(0,0,10,10), B=(5,5,10,10): overlap x [5,10), y [5,10)
    -> intersect (5,5,5,5), has_intersection True.
  Edge-touching B=(10,0,10,10): Amax(10) <= Amin(10) -> no
    intersection; SDL_IntersectRect still writes (10,0,0,10).
  Disjoint B=(10,10,4,4): result written raw -> (10,10,-6,-6), False.
  Empty: w=0 or h<0 or None -> empty. Union with empty A=(3,3,0,5),
    B=(1,2,4,6) -> B verbatim; both empty -> (0,0,0,0) (SDL_zerop).
  Union A=(0,0,10,10), B=(5,5,10,10) -> (0,0,15,15);
    disjoint A=(0,0,2,2), B=(4,6,2,2) -> (0,0,6,8).
  EnclosePoints (1,2),(5,3),(-2,7) -> (-2,2, 5-(-2)+1=8, 7-2+1=6).
  PointInRect is half-open: (10,10) is NOT in (0,0,10,10).

Pixels (SDL_MapRGBA / SDL_GetRGBA, src/video/SDL_pixels.c):
  Packing RGB565: masks F800/07E0/001F, losses 3/2/3.
  0xFF804020: r=128>>3=16 -> 16<<11 = 0x8000; g=64>>2=16 -> 16<<5
    = 0x0200; b=32>>3=4 -> 0x0004; total 0x8204.
  Unpacking uses SDL_expand_byte, NOT bit replication:
    lookup_3[v] = floor(v*255/31), lookup_2[v] = floor(v*255/63)
    (verified against the tabulated values in SDL_pixels.c, e.g.
    lookup_3[5]=41, lookup_3[16]=131, lookup_2[16]=64,
    lookup_2[21]=85). The check replicates both tables from that
    formula independently and compares all 32 / 64 entries.
  0x8204 -> r5=16 -> 131, g6=16 -> 64, b5=4 -> 32, a=255
    -> 0xFF834020. (Bit replication would give g=65 — SDL gives 64;
    this is the check that pins SDL's real arithmetic.)
  Primaries round-trip exactly: 0xFFFF0000 -> 0xF800 -> 0xFFFF0000;
    0xFF00FF00 -> 0x07E0; 0xFF0000FF -> 0x001F; white -> 0xFFFF.

Events (include/SDL_events.h): SDL_QUIT=0x100, SDL_KEYDOWN=0x300,
  SDL_KEYUP=0x301, SDL_MOUSEMOTION=0x400, SDL_MOUSEBUTTONDOWN=0x401,
  SDL_MOUSEBUTTONUP=0x402, SDL_MOUSEWHEEL=0x403, SDL_USEREVENT=
  0x8000, SDL_LASTEVENT=0xFFFF. Queue is FIFO (SDL_PushEvent /
  SDL_PollEvent over src/events/SDL_events.c's SDL_DataQueue).

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="sdl2-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sdl2-field"))

from sdl2_field import (
    SDL_KEYDOWN, SDL_KEYUP, SDL_LASTEVENT, SDL_MOUSEBUTTONDOWN,
    SDL_MOUSEMOTION, SDL_MOUSEWHEEL, SDL_QUIT, SDL_USEREVENT,
    FieldEventQueue, argb8888_to_rgb565, enclose_points,
    event_type_name, has_intersection, intersect_rect, land_conversion,
    land_rect, point_in_rect, rect_empty, rect_equals, resolve_rect,
    rgb565_to_argb8888, union_rect,
)
from sdl2_field.core import LOOKUP_2, LOOKUP_3
from sdl2_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at,
    waveform_bits, waveform_phases,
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


space = default_space()

# --- SDL_Rect: emptiness and equality -------------------------------------------
check("RectEmpty: None is empty (SDL's !r case)", rect_empty(None) is True)
check("RectEmpty: w=0 is empty", rect_empty((3, 3, 0, 5)) is True)
check("RectEmpty: negative h is empty", rect_empty((3, 3, 5, -1)) is True)
check("RectEmpty: (0,0,10,10) is not empty", rect_empty((0, 0, 10, 10)) is False)
check("RectEquals: identical rects equal, shifted not",
      rect_equals((1, 2, 3, 4), (1, 2, 3, 4)) and not rect_equals((1, 2, 3, 4), (1, 2, 3, 5)))

# --- SDL_Rect: intersection -------------------------------------------------------
check("HasIntersection: overlapping (0,0,10,10)x(5,5,10,10)",
      has_intersection((0, 0, 10, 10), (5, 5, 10, 10)) is True)
check("HasIntersection: edge-touching is NOT intersection",
      has_intersection((0, 0, 10, 10), (10, 0, 10, 10)) is False)
check("HasIntersection: disjoint is not intersection",
      has_intersection((0, 0, 4, 4), (10, 10, 4, 4)) is False)
res, ok = intersect_rect((0, 0, 10, 10), (5, 5, 10, 10))
check("IntersectRect: overlap -> (5,5,5,5), True", res == (5, 5, 5, 5) and ok is True, str(res))
res, ok = intersect_rect((0, 0, 10, 10), (10, 0, 10, 10))
check("IntersectRect: edge-touching writes (10,0,0,10), False",
      res == (10, 0, 0, 10) and ok is False, str(res))
res, ok = intersect_rect((0, 0, 4, 4), (10, 10, 4, 4))
check("IntersectRect: disjoint writes raw (10,10,-6,-6), False",
      res == (10, 10, -6, -6) and ok is False, str(res))
res, ok = intersect_rect((-5, -5, 10, 10), (0, 0, 10, 10))
check("IntersectRect: negative origin overlap -> (0,0,5,5), True",
      res == (0, 0, 5, 5) and ok is True, str(res))

# --- SDL_Rect: union ----------------------------------------------------------------
check("UnionRect: overlap -> (0,0,15,15)",
      union_rect((0, 0, 10, 10), (5, 5, 10, 10)) == (0, 0, 15, 15))
check("UnionRect: disjoint -> (0,0,6,8)",
      union_rect((0, 0, 2, 2), (4, 6, 2, 2)) == (0, 0, 6, 8))
check("UnionRect: empty A -> B verbatim (SDL special case)",
      union_rect((3, 3, 0, 5), (1, 2, 4, 6)) == (1, 2, 4, 6))
check("UnionRect: empty B -> A verbatim (SDL special case)",
      union_rect((1, 2, 4, 6), (3, 3, 0, 5)) == (1, 2, 4, 6))
check("UnionRect: both empty -> (0,0,0,0) (SDL_zerop)",
      union_rect((3, 3, 0, 0), (5, 5, -1, 2)) == (0, 0, 0, 0))

# --- SDL_Rect: enclose / point -------------------------------------------------------
res, ok = enclose_points([(1, 2), (5, 3), (-2, 7)])
check("EnclosePoints: (1,2),(5,3),(-2,7) -> (-2,2,8,6), True",
      res == (-2, 2, 8, 6) and ok is True, str(res))
res, ok = enclose_points([(1, 2), (50, 50)], clip=(0, 0, 10, 10))
check("EnclosePoints: clipped to one surviving point -> (1,2,1,1), True",
      res == (1, 2, 1, 1) and ok is True, str(res))
res, ok = enclose_points([(50, 50)], clip=(0, 0, 10, 10))
check("EnclosePoints: no point survives clip -> False", res is None and ok is False)
check("EnclosePoints: empty point list raises",
      raises(lambda: enclose_points([]), ValueError))
check("PointInRect: (9,9) in (0,0,10,10); (10,10) not (half-open)",
      point_in_rect((9, 9), (0, 0, 10, 10)) is True
      and point_in_rect((10, 10), (0, 0, 10, 10)) is False
      and point_in_rect((0, 0), (0, 0, 10, 10)) is True)

# --- rect records in the field ---------------------------------------------------------
addr_a = land_rect(space, "rect-a", (0, 0, 10, 10))
addr_b = land_rect(space, "rect-b", (5, 5, 10, 10))
check("landed rect records resolve back to their rects",
      resolve_rect(space, addr_a) == (0, 0, 10, 10) and resolve_rect(space, addr_b) == (5, 5, 10, 10))
res, ok = intersect_rect(resolve_rect(space, addr_a), resolve_rect(space, addr_b))
check("intersection computed over resolved payloads -> (5,5,5,5)",
      res == (5, 5, 5, 5) and ok is True)
check("live agreement on landed rect records",
      space.verify_address(addr_a) and space.verify_address(addr_b))
check("dispatch of a rect record is inside the 356 units",
      0 <= space.dispatch_unit(addr_a)["unit"] < FIELD_UNITS_TOTAL == 356)

# --- pixel conversion: SDL's own arithmetic ----------------------------------------------
check("expand tables match the independent floor(v*255/max) replication",
      LOOKUP_3 == [(v * 255) // 31 for v in range(32)]
      and LOOKUP_2 == [(v * 255) // 63 for v in range(64)],
      f"lookup_3[16]={LOOKUP_3[16]} lookup_2[16]={LOOKUP_2[16]} lookup_2[21]={LOOKUP_2[21]}")
check("ARGB8888 0xFF804020 -> RGB565 0x8204 (hand-packed)",
      argb8888_to_rgb565(0xFF804020) == 0x8204, hex(argb8888_to_rgb565(0xFF804020)))
check("RGB565 0x8204 -> ARGB8888 0xFF834020 (SDL expand, not bit replication)",
      rgb565_to_argb8888(0x8204) == 0xFF834020, hex(rgb565_to_argb8888(0x8204)))
check("primaries pack exactly: red F800, green 07E0, blue 001F, white FFFF",
      argb8888_to_rgb565(0xFFFF0000) == 0xF800
      and argb8888_to_rgb565(0xFF00FF00) == 0x07E0
      and argb8888_to_rgb565(0xFF0000FF) == 0x001F
      and argb8888_to_rgb565(0xFFFFFFFF) == 0xFFFF)
check("primaries round-trip exactly through 565",
      rgb565_to_argb8888(0xF800) == 0xFFFF0000
      and rgb565_to_argb8888(0x07E0) == 0xFF00FF00
      and rgb565_to_argb8888(0x001F) == 0xFF0000FF
      and rgb565_to_argb8888(0xFFFF) == 0xFFFFFFFF)
check("RGB565 black unpacks to opaque black 0xFF000000 (alpha 255, no alpha bits)",
      rgb565_to_argb8888(0x0000) == 0xFF000000)
check("alpha is dropped packing to 565: 0x00804020 packs as 0x8204 too",
      argb8888_to_rgb565(0x00804020) == 0x8204)
conv_addr = land_conversion(space, "conv-804020", 0xFF804020, "argb8888->rgb565")
rec = json.loads(space.resolve(conv_addr))
check("landed conversion record carries source/format/result",
      rec["source"] == 0xFF804020 and rec["result"] == 0x8204
      and rec["from"] == "SDL_PIXELFORMAT_ARGB8888" and rec["to"] == "SDL_PIXELFORMAT_RGB565")

# --- event types: header values verbatim ---------------------------------------------------
check("SDL_EventType values match include/SDL_events.h",
      (SDL_QUIT, SDL_KEYDOWN, SDL_KEYUP, SDL_MOUSEMOTION) == (0x100, 0x300, 0x301, 0x400)
      and SDL_MOUSEBUTTONDOWN == 0x401 and SDL_MOUSEWHEEL == 0x403
      and SDL_USEREVENT == 0x8000 and SDL_LASTEVENT == 0xFFFF)
check("event_type_name: named types and the user range",
      event_type_name(SDL_KEYDOWN) == "SDL_KEYDOWN"
      and event_type_name(0x8001) == "SDL_USEREVENT")

# --- event queue: FIFO over landed records ----------------------------------------------------
q = FieldEventQueue(space)
check("empty queue polls None (absence at the API edge, no landed zero event)",
      q.poll_event() is None and len(q) == 0)
a1 = q.push_event(SDL_KEYDOWN, timestamp=100, sym=97, window_id=1)
a2 = q.push_event(SDL_MOUSEMOTION, timestamp=101, x=10, y=20)
a3 = q.push_event(SDL_QUIT, timestamp=102)
check("push lands distinct event records; queue length 3",
      len({a1, a2, a3}) == 3 and len(q) == 3)
peeked = q.peek_events()
check("peek shows FIFO order without removing",
      [e["type"] for e in peeked] == [SDL_KEYDOWN, SDL_MOUSEMOTION, SDL_QUIT] and len(q) == 3)
e1 = q.poll_event()
check("poll 1: the KEYDOWN record, fields intact",
      e1["type"] == SDL_KEYDOWN and e1["timestamp"] == 100 and e1["fields"]["sym"] == 97)
e2 = q.poll_event()
check("poll 2: the MOUSEMOTION record (FIFO, not LIFO)",
      e2["type"] == SDL_MOUSEMOTION and e2["fields"]["x"] == 10 and e2["fields"]["y"] == 20)
check("op log bits: push,push,push,poll,poll = [1,1,1,0,0]",
      q.op_bits() == [1, 1, 1, 0, 0], str(q.op_bits()))
check("push of an out-of-range type raises",
      raises(lambda: q.push_event(0x10000), ValueError))

# --- waveform: the op log rides the dynamic binary waveform ---------------------------------------
wf_addr = q.op_waveform_address()
check("op-log waveform round-trips to the same bits",
      q.op_bits_from_waveform(wf_addr) == [1, 1, 1, 0, 0])
phases = waveform_phases([1, 0, 1])
check("waveform advances on identical bits and never sits at zero phase",
      phases[0] != phases[2] and all(p != 0.0 for p in phases)
      and waveform_bits(phases) == [1, 0, 1])
check("phase_at(0) raises — steps start at 1",
      raises(lambda: phase_at(0), ValueError))

# --- dynamic addressing ------------------------------------------------------------------------------
addr_again = land_rect(space, "rect-a", (0, 0, 10, 10))
check("identical rect lands at a NEW dynamic address; both resolve",
      addr_again != addr_a and resolve_rect(space, addr_again) == (0, 0, 10, 10))

# --- coherence ------------------------------------------------------------------------------------------
check("coherence: queue state measures 1.0 and is_coherent vs 0.5618",
      space.coherence(q.state_address()) == 1.0 and space.is_coherent(q.state_address())
      and COHERENCE_THRESHOLD == 0.5618)

# --- cross-process persistence gate -----------------------------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["SDL2_FIELD_PKG"])
from sdl2_field import FieldEventQueue
from sdl2_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
q = FieldEventQueue.adopt(space, os.environ["SDL2_QUEUE_STATE"])
ev = q.poll_event()
out = {
    "type": ev["type"] if ev else None,
    "timestamp": ev["timestamp"] if ev else None,
    "remaining": len(q),
    "verified": space.verify_address(os.environ["SDL2_QUEUE_STATE"]),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["SDL2_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sdl2-field")
env["SDL2_QUEUE_STATE"] = q.state_address()
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted queue polls the remaining SDL_QUIT record (FIFO completes)",
      got.get("type") == SDL_QUIT and got.get("timestamp") == 102, proc.stderr.strip()[:200])
check("cross-process: queue drains to empty in the child",
      got.get("remaining") == 0)
check("cross-process: live agreement holds in the child",
      got.get("verified") is True)

total = 51
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
