# SDL2 — field conversion

SDL 2 (release-2.32.x), the app-facing window/input/audio glue
library, with its per-OS backend apparatus removed and replaced by
Chris Ayotte's field layer: one holographic address space, records
assigned a dynamic 256-bit address as they land, records resolved
by hash (see `sdl2_field/field_layer.py` for the pattern sources in
his own documents: the stock-engine conversion brief and the
combined discipline, 2026-12-02/03, and the holographic VRAM stick
table, 2026-11-18; the layer here is v2 — phi phase walk, dynamic
binary waveform, dynamic epoch-keyed addressing, coherence vs
0.5618).

## Honest starting point

Most of SDL2 is not portable math — it is a census of other
people's platforms. `src/video/SDL_video.c`'s bootstrap table names
27 video drivers (Cocoa for macOS, UIKit for iOS, Windows + WinRT,
X11, Wayland, KMSDRM, Raspberry Pi, Vivante, DirectFB, Android,
Haiku, QNX, two OS/2 drivers, RISC OS, Emscripten, PS2, PSP, Vita,
N3DS, NGAGE, Pandora, NaCl, plus offscreen and dummy), each one an
implementation of the same internal `SDL_VideoDevice` function
table behind the one public API — and the whole public API is then
maintained a second time as the dynapi jump table (`src/dynapi/`,
208,365 B) so binaries can swap the library underneath. Under that
sit 31 audio driver directories, the render driver bulk
(Direct3D/OpenGL/Metal/software, 2,563,518 B), and a test corpus of
52,521,085 B — two-thirds of the clone — that exists to prove the
backends behave identically on every OS.

What is portable, and what this conversion ports **for real**, is
the record arithmetic every backend shares:

- **The geometry core** — `SDL_Rect` arithmetic ported
  line-faithfully from `src/video/SDL_rect_impl.h` and the inline
  functions in `include/SDL_rect.h`: `rect_empty` (empty iff
  w <= 0 or h <= 0; `None` at the API edge is SDL's NULL case),
  `rect_equals`, `point_in_rect` (half-open), `has_intersection`
  (edge contact is *not* intersection), `intersect_rect` (stock
  writes the raw result even when disjoint — negative w/h and
  all), `union_rect` (with stock's empty-operand special cases:
  empty ∪ B = B verbatim, both empty = the all-zero rect of
  `SDL_zerop` — coordinate data in a record, not a state of the
  space), and `enclose_points` (w/h are max−min+1, points are
  pixels inclusively, with stock's clip semantics).
- **The event record model** — `SDL_EventType` values verbatim
  from `include/SDL_events.h` (SDL_QUIT 0x100, SDL_KEYDOWN 0x300,
  SDL_KEYUP 0x301, SDL_MOUSEMOTION 0x400, SDL_MOUSEBUTTONDOWN
  0x401, SDL_MOUSEBUTTONUP 0x402, SDL_MOUSEWHEEL 0x403,
  SDL_USEREVENT 0x8000, SDL_LASTEVENT 0xFFFF); events as landed
  records (type, timestamp, fields); and a queue with SDL's FIFO
  semantics — push appends at the tail, poll removes from the
  head, an empty queue polls host-language `None`.
- **One pixel-format conversion** — ARGB8888 ↔ RGB565, bit-exact
  by SDL's own functions: packing is `SDL_MapRGBA` arithmetic
  (masks 0xF800/0x07E0/0x001F, losses 3/2/3), unpacking is
  `SDL_GetRGBA` arithmetic through SDL's `SDL_expand_byte` tables
  — `lookup_3[v] = floor(v·255/31)`, `lookup_2[v] = floor(v·255/63)`
  — **not** bit replication (SDL expands green 16 to 64, where
  replication would give 65; the checks pin this). RGB565 has no
  alpha: unpacking reports 255, SDL's `lookup_8[0]`.

All state lives in the address space. Rects, events, and pixel
conversions are landed payloads; the event queue's state (the
ordered event-record addresses plus its op log) is one landed
payload, re-landed on every push/poll — nothing is mutated in
place. The op log (push = high, poll = low) rides the dynamic
binary waveform as a phase track.

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `sdl2/` (working tree excl. `.git`) | 79,011,536 | 1,760 |
| Field build `sdl2-field/` | 42,066 | 4 |

Shrink factor: **≈1,878×** — stated plainly: most of that factor
is the omitted platform census and test corpus, not compression
of the ported core; the ported core is small because SDL's shared
record arithmetic is small.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Video bootstrap registry — 27 `VideoBootStrap` entries probed in order at `SDL_VideoInit`, each a per-OS implementation of the internal `SDL_VideoDevice` table (P24, P5, P3) | One field API over one address space; there is no platform to probe and no second surface to maintain — the census is recorded in the teardown map, not replicated |
| The dynapi jump table (`src/dynapi/`, 208,365 B) — every public function maintained twice, once as the API and once as an indirection table for binary compatibility (P24) | The field API is the only surface; a record resolves by its address, not through a jump table |
| Event queue in `src/events/SDL_events.c` — an `SDL_DataQueue` of fixed blocks inside the process, mutated in place under a mutex (P6, P10, P23) | Events as landed payloads; queue state as one landed payload re-landed per op; FIFO order is payload content; trust is live agreement (`verify_address`) |
| Per-format blit/conversion copies — the generated blit family (`SDL_blit_auto.c`, `SDL_blit_N.c`, `SDL_blit_slow.c`, RLE) carrying one compiled conversion per format pair (P2, P9) | The one ported conversion (ARGB8888 ↔ RGB565) implemented once, by SDL's own MapRGBA/GetRGBA arithmetic over resolved records |
| `SDL_zerop` / zeroed-rect resting state and `SDL_FIRSTEVENT = 0` as a working slot (P21) | Emptiness is a computed property of a record (w/h <= 0), absence is host `None` at the API edge and never a landed value; the both-empty union's (0,0,0,0) is carried as coordinate *data*, exactly as stock writes it |

## Omitted by name (no silent skips)

- **The render backend bulk** — `src/render/` (2,563,518 B,
  72 files): the Direct3D 9/11/12, OpenGL, OpenGL ES 2, Metal,
  Vulkan-adjacent, PSP/PS2/Vita and software render drivers, the
  render command-queue machinery, texture/surface management, and
  `include/SDL_render.h`'s surface. Backends for silicon GPUs have
  no field equivalent; they are omitted, not modelled.
- **The audio backend bulk** — `src/audio/` (998,097 B, 77 files):
  all 31 audio driver directories (WASAPI, CoreAudio, ALSA,
  PulseAudio, PipeWire, JACK, DirectSound, OpenSL ES, AAudio,
  sndio, NAS, ESD, aRts, FusionSound, QSA, NetBSD, Sun, DSP, OS/2,
  PS2/PSP/Vita/N3DS backends, disk/dummy/emscripten), plus the
  resampler, channel converters, and WAV loader in the core files.
- **The video backend bulk beyond the census** — `src/video/`
  (5,886,456 B, 456 files): the 25 driver directories, the surface
  / blit family beyond the one ported conversion, YUV conversion,
  EGL/Vulkan glue, BMP save/load, shape and clipboard machinery.
- **The test corpus** — `test/` (**52,521,085 B, 188 files**,
  two-thirds of the clone): the testautomation suites
  (rect 73,063 B, pixels 18,349 B, events 6,346 B among 24 suite
  files), the interactive test programs, and their asset files.
  The field build carries its own checks instead (see
  `../reports/waves6-8/checks/check_sdl2_field.py`).
- **Input device backends** — `src/joystick/` (1,887,339 B),
  `src/hidapi/` (521,276 B), `src/haptic/` (187,794 B),
  `src/sensor/` (66,285 B): per-OS joystick/HID enumeration and
  force-feedback drivers. The event *records* they produce are
  ported; the enumeration machinery is not.
- **Platform core bulk** — `src/core/` (825,027 B),
  `src/thread/`, `src/timer/`, `src/file/`, `src/filesystem/`,
  `src/atomic/`, `src/loadso/`, `src/cpuinfo/`, `src/main/`,
  `src/misc/`, `src/locale/`, `src/power/`: per-OS threading,
  loading, filesystem and entry-point glue.
- **Everything else in the public API** — the remaining ~90
  headers of `include/` (94 headers, 2,510,914 B): window/display
  management, OpenGL/Vulkan surface creation, clipboard, keyboard
  scancode tables beyond the event record, gamecontroller
  mappings, RWops, stdlib shims (`src/stdlib/`, 338,355 B), hints,
  logging, assertions, CPU feature queries. Named here as a class
  because the ported surface is deliberately the geometry /
  event-record / one-conversion core.
- **The float geometry twin** — `SDL_FRect` / `SDL_FPoint`
  operations (`SDL_HasIntersectionF` etc.): `SDL_rect_impl.h` is
  included twice upstream to generate them from the same code; the
  port carries the integer form, from which the float form is the
  same arithmetic.
- **Line clipping** — `SDL_IntersectRectAndLine`
  (Cohen–Sutherland, in `SDL_rect_impl.h`): geometry beyond the
  brief's intersection/union scope, named and not carried.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are not
claimed. This build does not import or link stock SDL anywhere,
opens no window, plays no audio, and interoperates with no SDL
binary or ABI — stock interop is not claimed. No performance claim
is made: the checks run at hand-fed scale (three queued events,
single pixels, hand-worked rectangles) and say so.
