"""SDL2's geometry / event-record / pixel-format core, field-converted.

Stock SDL2 (release-2.32.x) is an app-facing window/input/audio glue
library: a public C API in `include/` (94 headers) over per-OS backend
drivers — 27 video bootstrap entries in `src/video/SDL_video.c`, 33
audio driver directories under `src/audio/` — selected at runtime by
probing, with every call additionally routed through the dynapi jump
table (`src/dynapi/`, 208,365 B) so the public ABI and the internal
ABI are maintained as twin surfaces. See the package README for the
full replaced/omitted tables.

This field version ports, for real, the three pieces of SDL that are
portable record arithmetic, once, in pure Python stdlib, over payloads
landed in Chris Ayotte's field layer v2:

* **The geometry core** — `SDL_Rect` intersection / union / enclose /
  point-in-rect / equality / emptiness, ported line-faithfully from
  `src/video/SDL_rect_impl.h` and the inline functions in
  `include/SDL_rect.h`, including SDL's empty-rect semantics:
  a rect is empty iff its width or height is <= 0 (a NULL rect is
  empty too — here, host-language `None` at the API edge, never a
  landed value); edge-touching rects do NOT intersect
  (`Amax <= Amin` fails); `SDL_IntersectRect` writes the raw result
  even when disjoint, so a disjoint result carries negative w/h;
  `SDL_UnionRect` special-cases empty operands (empty ∪ B = B,
  empty ∪ empty = the all-zero rect — SDL's `SDL_zerop`; those zeros
  are coordinate *data* in a record, not a state of the space).
* **The event record model** — SDL_EventType values verbatim from
  `include/SDL_events.h` (SDL_QUIT = 0x100, SDL_KEYDOWN = 0x300,
  SDL_MOUSEMOTION = 0x400, SDL_USEREVENT = 0x8000, SDL_LASTEVENT =
  0xFFFF), events as landed records (type, timestamp, payload
  fields), and a queue with SDL's FIFO semantics: `SDL_PushEvent`
  appends at the tail, `SDL_PollEvent` removes from the head and
  reports "no event" (host `None`) when the queue is empty.
* **One pixel-format conversion** — ARGB8888 <-> RGB565, bit-exact
  by SDL's own documented functions: packing is `SDL_MapRGBA`
  arithmetic (RGB565 masks R 0xF800 / G 0x07E0 / B 0x001F, losses
  3/2/3, so `(r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)`), unpacking
  is `SDL_GetRGBA` arithmetic through SDL's own `SDL_expand_byte`
  tables (`lookup_3` for the 5-bit channels, `lookup_2` for the
  6-bit channel — v * 255 / 31 resp. v * 255 / 63, rounded, exactly
  as tabulated in `src/video/SDL_pixels.c`; NOT bit replication).
  RGB565 has no alpha channel: SDL reports alpha 255 (opaque) for
  it, via `lookup_8[0]`.

Field residence: a rect record, an event record, and a pixel
conversion record are landed payloads (JSON), identified by their
dynamic 256-bit field addresses. The event queue's state is one
landed payload re-landed on every push/poll — nothing is mutated in
place; history is the address chain, and the queue's op log (one bit
per op: push = high, poll = low) rides the dynamic binary waveform.
The geometry and pixel functions themselves are pure record
arithmetic over resolved payloads — the same math, once, with no
per-OS backend copy behind it.
"""

from __future__ import annotations

import json

from .field_layer import default_space, waveform_bits

# -- SDL_Rect geometry (src/video/SDL_rect_impl.h, include/SDL_rect.h) ----------


def rect_empty(r) -> bool:
    """SDL_RectEmpty: (!r) || r->w <= 0 || r->h <= 0."""
    return r is None or r[2] <= 0 or r[3] <= 0


def rect_equals(a, b) -> bool:
    """SDL_RectEquals."""
    return a is not None and b is not None and tuple(a) == tuple(b)


def point_in_rect(p, r) -> bool:
    """SDL_PointInRect: half-open — x in [r.x, r.x+r.w), y likewise."""
    return r[0] <= p[0] < r[0] + r[2] and r[1] <= p[1] < r[1] + r[3]


def has_intersection(a, b) -> bool:
    """SDL_HasIntersection (SDL_rect_impl.h): edge contact is not
    intersection — the overlap must be strictly positive on both axes."""
    amin, amax = a[0], a[0] + a[2]
    bmin, bmax = b[0], b[0] + b[2]
    amin, amax = max(amin, bmin), min(amax, bmax)
    if amax <= amin:
        return False
    amin, amax = a[1], a[1] + a[3]
    bmin, bmax = b[1], b[1] + b[3]
    amin, amax = max(amin, bmin), min(amax, bmax)
    if amax <= amin:
        return False
    return True


def intersect_rect(a, b):
    """SDL_IntersectRect: returns (result_rect, ok). The result is
    written exactly as stock writes it — including negative w/h when
    the rects are disjoint — and ok is !SDL_RectEmpty(result)."""
    amin = max(a[0], b[0])
    amax = min(a[0] + a[2], b[0] + b[2])
    x, w = amin, amax - amin
    amin = max(a[1], b[1])
    amax = min(a[1] + a[3], b[1] + b[3])
    y, h = amin, amax - amin
    result = (x, y, w, h)
    return result, not rect_empty(result)


def union_rect(a, b):
    """SDL_UnionRect, with stock's empty-operand special cases:
    empty A -> copy of B; empty B -> copy of A; both empty -> the
    all-zero rect (SDL_zerop)."""
    if rect_empty(a):
        if rect_empty(b):
            return (0, 0, 0, 0)
        return tuple(b)
    if rect_empty(b):
        return tuple(a)
    amin = min(a[0], b[0])
    amax = max(a[0] + a[2], b[0] + b[2])
    x, w = amin, amax - amin
    amin = min(a[1], b[1])
    amax = max(a[1] + a[3], b[1] + b[3])
    y, h = amin, amax - amin
    return (x, y, w, h)


def enclose_points(points, clip=None):
    """SDL_EnclosePoints: smallest rect covering the points (w/h are
    max-min+1 — points are pixels, inclusively), optionally clipped.
    Returns (rect, ok); ok is False when no point survives the clip."""
    pts = [tuple(p) for p in points]
    if not pts:
        raise ValueError("SDL_EnclosePoints requires count >= 1")
    if clip is not None:
        if rect_empty(clip):
            return None, False
        cx2, cy2 = clip[0] + clip[2] - 1, clip[1] + clip[3] - 1
        pts = [p for p in pts if clip[0] <= p[0] <= cx2 and clip[1] <= p[1] <= cy2]
        if not pts:
            return None, False
    minx = min(p[0] for p in pts)
    maxx = max(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    maxy = max(p[1] for p in pts)
    return (minx, miny, maxx - minx + 1, maxy - miny + 1), True


# -- rect records in the field ---------------------------------------------------


def land_rect(space, name, rect) -> str:
    """Land an SDL_Rect as a record payload; returns its address."""
    payload = json.dumps({"kind": "rect", "rect": list(rect)}).encode("utf-8")
    return space.land(name, payload)


def resolve_rect(space, address):
    rec = json.loads(space.resolve(address))
    return tuple(rec["rect"])


# -- pixel formats (include/SDL_pixels.h, src/video/SDL_pixels.c) ----------------

# SDL's own expansion tables (SDL_pixels.c): lookup_3 expands a 5-bit
# channel (loss 3), lookup_2 a 6-bit channel (loss 2). Values are
# round(v * 255 / 31) resp. round(v * 255 / 63), as tabulated upstream.
LOOKUP_3 = [0, 8, 16, 24, 32, 41, 49, 57, 65, 74, 82, 90, 98, 106, 115, 123,
            131, 139, 148, 156, 164, 172, 180, 189, 197, 205, 213, 222, 230,
            238, 246, 255]
LOOKUP_2 = [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60,
            64, 68, 72, 76, 80, 85, 89, 93, 97, 101, 105, 109, 113, 117, 121,
            125, 129, 133, 137, 141, 145, 149, 153, 157, 161, 165, 170, 174,
            178, 182, 186, 190, 194, 198, 202, 206, 210, 214, 218, 222, 226,
            230, 234, 238, 242, 246, 250, 255]

ARGB8888 = "SDL_PIXELFORMAT_ARGB8888"
RGB565 = "SDL_PIXELFORMAT_RGB565"


def argb8888_to_rgb565(pixel: int) -> int:
    """SDL_MapRGBA onto RGB565: (r >> Rloss) << Rshift | ... with
    Rloss/Gloss/Bloss = 3/2/3 and shifts 11/5/0. Alpha is dropped —
    RGB565's Amask is 0."""
    r = (pixel >> 16) & 0xFF
    g = (pixel >> 8) & 0xFF
    b = pixel & 0xFF
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def rgb565_to_argb8888(pixel: int) -> int:
    """SDL_GetRGBA from RGB565: channels expanded through
    SDL_expand_byte (LOOKUP_3 / LOOKUP_2); alpha is 255 — RGB565 has
    no alpha bits, and SDL's lookup_8[0] is 255 (opaque)."""
    r = LOOKUP_3[(pixel >> 11) & 0x1F]
    g = LOOKUP_2[(pixel >> 5) & 0x3F]
    b = LOOKUP_3[pixel & 0x1F]
    return (0xFF << 24) | (r << 16) | (g << 8) | b


def land_conversion(space, name, pixel: int, direction: str) -> str:
    """Convert one pixel and land the conversion as a record payload
    (source pixel, format pair, result pixel); returns its address."""
    if direction == "argb8888->rgb565":
        result = argb8888_to_rgb565(pixel)
        src_fmt, dst_fmt = ARGB8888, RGB565
    elif direction == "rgb565->argb8888":
        result = rgb565_to_argb8888(pixel)
        src_fmt, dst_fmt = RGB565, ARGB8888
    else:
        raise ValueError(f"unknown conversion direction {direction!r}")
    payload = json.dumps({
        "kind": "pixel-conversion", "from": src_fmt, "to": dst_fmt,
        "source": pixel, "result": result,
    }).encode("utf-8")
    return space.land(name, payload)


# -- the event record model (include/SDL_events.h) --------------------------------

# SDL_EventType values, verbatim from include/SDL_events.h.
SDL_FIRSTEVENT = 0x0000
SDL_QUIT = 0x100
SDL_KEYDOWN = 0x300
SDL_KEYUP = 0x301
SDL_TEXTINPUT = 0x303
SDL_MOUSEMOTION = 0x400
SDL_MOUSEBUTTONDOWN = 0x401
SDL_MOUSEBUTTONUP = 0x402
SDL_MOUSEWHEEL = 0x403
SDL_USEREVENT = 0x8000
SDL_LASTEVENT = 0xFFFF

EVENT_TYPE_NAMES = {
    SDL_QUIT: "SDL_QUIT",
    SDL_KEYDOWN: "SDL_KEYDOWN",
    SDL_KEYUP: "SDL_KEYUP",
    SDL_TEXTINPUT: "SDL_TEXTINPUT",
    SDL_MOUSEMOTION: "SDL_MOUSEMOTION",
    SDL_MOUSEBUTTONDOWN: "SDL_MOUSEBUTTONDOWN",
    SDL_MOUSEBUTTONUP: "SDL_MOUSEBUTTONUP",
    SDL_MOUSEWHEEL: "SDL_MOUSEWHEEL",
}


def event_type_name(type_value: int) -> str:
    if type_value in EVENT_TYPE_NAMES:
        return EVENT_TYPE_NAMES[type_value]
    if SDL_USEREVENT <= type_value < SDL_LASTEVENT:
        return "SDL_USEREVENT"
    return "SDL_UNKNOWN_EVENT"


class FieldEventQueue:
    """SDL's event queue as landed records with FIFO semantics.

    Stock keeps the queue in an SDL_DataQueue of fixed-size blocks
    inside the process (src/events/SDL_events.c), mutated in place
    under a mutex. Here the queue state — the ordered list of event
    record addresses plus the op-log bits — is one landed payload,
    re-landed on every push/poll; the queue object holds only that
    state payload's address. Each event is its own landed payload:
    {kind: "event", type, timestamp, fields}. Push appends at the
    tail; poll removes from the head (SDL_PollEvent) and returns
    host-language None when empty — absence at the API edge, never a
    landed zero event.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()
        self._state_address = None

    @classmethod
    def adopt(cls, space, state_address):
        q = cls(space)
        q._state_address = state_address
        return q

    def state_address(self):
        return self._state_address

    def _state(self):
        if self._state_address is None:
            return {"events": [], "op_bits": []}
        return json.loads(self.space.resolve(self._state_address))

    def _land_state(self, state):
        payload = json.dumps(state).encode("utf-8")
        self._state_address = self.space.land("sdl2-event-queue-state", payload)

    def push_event(self, type_value: int, timestamp: int = 1, **fields) -> str:
        """SDL_PushEvent: land the event record, append its address
        at the queue tail. Returns the event record's address."""
        if not (SDL_FIRSTEVENT <= type_value <= SDL_LASTEVENT):
            raise ValueError(f"event type {type_value:#x} outside SDL_EventType range")
        record = {"kind": "event", "type": type_value, "timestamp": timestamp,
                  "fields": fields}
        addr = self.space.land(f"sdl2-event-{event_type_name(type_value)}",
                               json.dumps(record).encode("utf-8"))
        state = self._state()
        state["events"].append(addr)
        state["op_bits"].append(1)
        self._land_state(state)
        return addr

    def poll_event(self):
        """SDL_PollEvent: remove and return the head event record
        (FIFO), or None when the queue is empty."""
        state = self._state()
        if not state["events"]:
            return None
        addr = state["events"].pop(0)
        state["op_bits"].append(0)
        self._land_state(state)
        return json.loads(self.space.resolve(addr))

    def peek_events(self):
        """SDL_PeepEvents with SDL_PEEKEVENT: the queued event
        records in FIFO order, without removing them."""
        state = self._state()
        return [json.loads(self.space.resolve(a)) for a in state["events"]]

    def __len__(self):
        return len(self._state()["events"])

    def op_bits(self):
        """The queue's op log: one bit per push (high) / poll (low)."""
        return list(self._state()["op_bits"])

    def op_waveform_address(self) -> str:
        """Land the op log on the dynamic binary waveform."""
        return self.space.land_waveform("sdl2-event-queue-oplog", self.op_bits())

    def op_bits_from_waveform(self, address) -> list:
        phases = json.loads(self.space.resolve(address))
        return waveform_bits(phases)
