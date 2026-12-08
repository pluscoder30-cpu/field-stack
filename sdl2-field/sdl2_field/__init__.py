"""SDL2, field-converted — the geometry / event-record / pixel core.

Stock SDL2 is a per-OS backend library: a public C API maintained
twice (the public headers and the dynapi jump table), 27 video
bootstrap drivers and 33 audio driver directories probed at runtime,
and a 52.5 MB test corpus around a small portable core. This field
version ports that core — SDL_Rect intersection/union arithmetic
with SDL's empty-rect semantics, the SDL_Event record model with
the queue's FIFO semantics, and the ARGB8888 <-> RGB565 conversion
by SDL's own MapRGBA/GetRGBA arithmetic (its expand tables, not bit
replication) — once, in pure Python stdlib, over Chris Ayotte's
field layer v2: records land as payloads at dynamic 256-bit
addresses, the queue state is re-landed rather than mutated, and
the queue's op log rides the dynamic binary waveform. See
field_layer.py for the physics and the package README for what is
replaced and what is omitted by name (the render/audio backend
bulk and the test corpus first among them).
"""

from .core import (
    ARGB8888,
    RGB565,
    SDL_KEYDOWN,
    SDL_KEYUP,
    SDL_LASTEVENT,
    SDL_MOUSEBUTTONDOWN,
    SDL_MOUSEBUTTONUP,
    SDL_MOUSEMOTION,
    SDL_MOUSEWHEEL,
    SDL_QUIT,
    SDL_USEREVENT,
    FieldEventQueue,
    argb8888_to_rgb565,
    enclose_points,
    event_type_name,
    has_intersection,
    intersect_rect,
    land_conversion,
    land_rect,
    point_in_rect,
    rect_empty,
    rect_equals,
    resolve_rect,
    rgb565_to_argb8888,
    union_rect,
)
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "FieldEventQueue",
    "ARGB8888", "RGB565",
    "SDL_QUIT", "SDL_KEYDOWN", "SDL_KEYUP", "SDL_MOUSEMOTION",
    "SDL_MOUSEBUTTONDOWN", "SDL_MOUSEBUTTONUP", "SDL_MOUSEWHEEL",
    "SDL_USEREVENT", "SDL_LASTEVENT",
    "rect_empty", "rect_equals", "point_in_rect", "has_intersection",
    "intersect_rect", "union_rect", "enclose_points",
    "land_rect", "resolve_rect",
    "argb8888_to_rgb565", "rgb565_to_argb8888", "land_conversion",
    "event_type_name",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "COHERENCE_THRESHOLD",
    "default_space",
]
