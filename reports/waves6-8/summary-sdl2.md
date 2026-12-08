# Summary — SDL2 field teardown (wave 8)

Source: `https://github.com/libsdl-org/SDL`, branch
`release-2.32.x` (the SDL2 line; upstream's default branch is SDL3
now and SDL3 was not cloned), shallow clone `--depth 1` into
`sdl2/`, read-only inventory only — never modified, executed,
imported, or built. HEAD: `2e5b9a860e69afc9fa5259c7b1f0bd52857d475e`
(read from `.git/HEAD` and its ref file).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `sdl2/` (working tree excl. `.git`) | 79,011,536 | 1,760 |
| Field build `sdl2-field/` | 42,066 | 4 |

Shrink factor: **≈1,878×** — stated plainly: most of the factor is
the omitted platform census and the 52.5 MB test corpus, not
compression of the ported core; SDL's shared record arithmetic is
genuinely small next to the per-OS bulk around it.

## Ported (for real)

- **SDL_Rect geometry** — intersection/union/enclose/point/equals/
  empty, line-faithful to `src/video/SDL_rect_impl.h` and
  `include/SDL_rect.h`, including the empty-rect semantics:
  edge-touching does not intersect, `SDL_IntersectRect` writes the
  raw result on disjoint rects (negative w/h), union's
  empty-operand special cases and the both-empty `SDL_zerop`
  result carried as coordinate data.
- **The event record model** — SDL_EventType values verbatim from
  `include/SDL_events.h`; events as landed records; a queue with
  SDL's FIFO semantics on hand-fed events (push at tail, poll from
  head, empty polls host `None`); queue state re-landed per op,
  op log on the dynamic binary waveform.
- **ARGB8888 ↔ RGB565** — bit-exact by SDL's own
  `SDL_MapRGBA`/`SDL_GetRGBA` arithmetic (see headline).

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Headline finding

SDL's pixel expansion is **not** bit replication: `SDL_GetRGBA`
expands channels through the `SDL_expand_byte` tables in
`src/video/SDL_pixels.c` (`lookup_3[v] = floor(v·255/31)`,
`lookup_2[v] = floor(v·255/63)`), so RGB565 green 16 unpacks to
64, not the 65 replication gives — and the port's checks pin
exactly that value (0x8204 → 0xFF834020), with both tables verified
against an independent floor-formula replication of all 32/64
entries. The rest of the headline is structural: SDL maintains its
model twice over twice — 27 video bootstrap drivers behind one
internal `SDL_VideoDevice` ABI, and the whole public API again as
the dynapi jump table (208,365 B) — the census is filed under
**P24** in the teardown map.

## Omitted by name (headline)

The render backend bulk (`src/render/`, 2,563,518 B); the audio
backend bulk (31 driver directories, `src/audio/` 998,097 B); the
video backend bulk beyond the census (`src/video/`, 5,886,456 B);
the input-device backends (joystick 1,887,339 B, hidapi
521,276 B, haptic, sensor); the platform core bulk; the rest of
the ~94-header public API; the float-rect twin; line clipping;
and **the test corpus — `test/`, 52,521,085 B / 188 files,
two-thirds of the clone**. Full list with reasons in
`sdl2-field/README.md`.

## Checks — 51/51 PASS

`reports/waves6-8/checks/check_sdl2_field.py` — pure stdlib +
`sdl2_field` only (never the pristine clone). Covers the rect
suite against hand-worked rectangles (overlap (5,5,5,5),
edge-touching (10,0,0,10)/False, disjoint raw (10,10,−6,−6),
negative-origin overlap, union special cases including both-empty
(0,0,0,0), enclose with clip, half-open point-in-rect), rect
records landed/resolved with live agreement and 356-unit
dispatch, the pixel conversion against hand-packed values and the
expand tables against an independent replication, the header's
event-type values verbatim, FIFO queue behaviour on hand-fed
events (peek, two polls, op-log bits [1,1,1,0,0]), the op-log
**waveform round-trip** (bits match; identical bits advance;
`phase_at(0)` raises), **dynamic addressing** (identical rect
lands at a new address, both resolve), **coherence** (intact queue
state = 1.0, `is_coherent` vs the 0.5618 threshold), and the
**cross-process persistence gate** (a child process adopts the
queue from its state-payload address and polls the remaining
SDL_QUIT record, draining the queue, with live agreement).

Correction on the record: the check script's summary-line total
was corrected from a draft 42 to the true count of 51 before the
recorded run; no expectation was changed, and the recorded run
passed 51/51 on its first full execution after that correction
(the pre-correction run also passed every individual check — the
51 PASS lines are in the earlier output — only the printed total
was wrong).

## Process notes

- No execution-risk notice fired on the clone in this session;
  work proceeded read-only regardless (metadata inventory and
  plain text reading only; the clone was never executed,
  imported, built, or checked out further), per the brief.
- Branch handling per the item specifics: `release-2.32.x` exists
  upstream (verified by `git ls-remote` before cloning) and is
  the branch cloned; HEAD recorded above. SDL3 was not touched.
- No new pattern proposed: the platform-backend census and the
  dynapi are filed under the existing **P24** (twin ABI surfaces),
  per the brief's cf. — SDL is that pattern at larger scale, with
  the dynapi as its sharpest instance; fallback filing would have
  been P5 (bootstrap registry) for the census alone, but the
  driver-ABI-behind-API structure is P24's definition.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 42,066 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock-SDL interop (no window opened, no
audio played, no SDL binary or ABI compatibility); no performance
claim — checks run at hand-fed scale (three queued events, single
pixels, hand-worked rectangles) and say so.
