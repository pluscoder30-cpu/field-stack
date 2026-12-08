# Teardown map — cage + wlroots (pristine clones, read-only inventory)

Clones (shallow, `--depth 1`, inventory only — never executed,
imported, built, or modified; untouched verified by
`find <tree> -newer <tree>/.git/index -type f` returning nothing):

- cage: `https://github.com/cage-kiosk/cage`, HEAD
  `e6aa30e92b0a64e03b232edbc25c99fb2b86c6ff` (2026-11-26) —
  **116,726 B / 28 files**.
- wlroots: `https://gitlab.freedesktop.org/wlroots/wlroots.git`
  (canonical GitLab reached directly; no mirror needed), HEAD
  `efb9f030bec155eadbca6207b7345ee126728425` (2026-12-03) —
  **3,650,019 B / 486 files**.
- Combined before: **3,766,745 B / 514 files**.

## wlroots — the parts that bind it to silicon

| Part | Size | What binds it | Patterns |
|---|---|---|---|
| `types/` (112 files: `wlr_compositor.c`, `wlr_surface` state machinery, `scene/`, `output/`, `seat/`, `buffer/`, plus ~80 per-protocol `wlr_*_v1.c` implementations) | 1,381,998 B | The compositor object model itself: surface commit/state caches, the scene graph every compositor renders from, seat focus/grab interfaces, buffer wrappers over dmabuf/GBM | P1, P5, P6 |
| `include/` (181 files, `wlr/types/wlr_output.h` mode/scale/transform, `wlr_seat.h` grab interfaces, `wlr_compositor.h` surface roles/state, `wlr_buffer.h`, `wlr_scene.h`) | 557,014 B | The public contract is written in terms of host objects: `wl_resource`s, DRM formats, hardware cursors, per-backend vtables | P1, P5 |
| `render/` (55 files: `allocator/` GBM+shm, `egl.c`, `gles2/`, `vulkan/`, `pixman/`, `color*.c`, swapchain, dmabuf) | 429,159 B | Rendering and buffer allocation against EGL/GLES2/Vulkan on a graphics device; colour pipelines per renderer | P2, P6, P9 |
| `backend/` (40 files: `drm/`, `libinput/`, `session/`, `wayland/`, `x11/`, `headless/`, `multi/`) | 419,745 B | One backend per host source: DRM/KMS devices, libinput devices, nested host sessions — device discovery and fd handling throughout | P1, P3, P4 |
| `xwayland/` | 186,001 B | The X11 bridge: an XWM translating between X11 windows and Wayland surfaces | P1 |
| `protocol/` (14 files: layer-shell, output-management, gamma-control, screencopy, data-control, export-dmabuf, foreign-toplevel, virtual-*, input-method, server-decoration, drm XML) | 152,725 B | The wlroots-specific wire protocols, as XML to be code-generated per compositor build | P8 |
| `examples/` + `tinywl/` | 319,922 + 53,009 B | Sample compositors (tinywl is cage's ancestor) — demonstration code, not library surface | — |
| `xcursor/`, `util/`, `test/`, docs/build | remainder | Host cursor themes, host utilities, meson per-option build matrix | P8 |

## cage — the kiosk on top (116,726 B total)

| File | Size | What it does |
|---|---|---|
| `seat.c` / `seat.h` | 31,824 / 2,342 B | Seat wiring: keyboard/pointer/touch device plumbing from wlroots backends to the one view |
| `cage.c` | 21,649 B | Main: backend/renderer creation, output configuration, the single-application spawn and lifecycle |
| `xdg_shell.c` | 13,469 B | The view: xdg-toplevel surface handling, maximize/fullscreen enforcement |
| `output.c` | 12,358 B | Output mode setting and layout over `wlr_output` |
| `xwayland.c` | 7,499 B | Optional XWayland view support |
| `view.c` | 5,192 B | View abstraction shared by xdg/XWayland surfaces |
| `idle_inhibit_v1.c`, headers, meson | remainder | One small protocol + build |

Patterns carried, by catalogue number: **P1** (backends and the seat/
output vtables are device dispatch — every object routes to a named
host device or session), **P2** (three renderers — GLES2, Vulkan,
pixman — one surface rendered three ways, selected at runtime),
**P3** (backend probing: DRM device enumeration, libinput device
discovery, output hotplug/mode interrogation), **P4** (dmabuf/GBM
buffer shuttling between client, compositor, and scanout memory),
**P5** (DRM-format and protocol registries: format tables in
`render/pixel_format_table.c`, the per-protocol `types/wlr_*` registry),
**P6** (buffer residency: a `wlr_buffer` must be allocated in GBM/
device memory before scanout or rendering can touch it), **P7**
(colour/format conversion in `render/color*.c` and the format
fallbacks — payloads converted into what the device accepts),
**P8** (protocol XML code generation and the meson per-backend/
per-renderer build matrix), **P9** (the backend layer *is* a HAL:
same compositor surface, host binding swapped per machine),
**P10** (frame scheduling bound to output refresh/vblank and backend
event sources).

**candidate P-new: surface-commit state synchronisation** — wlroots'
`wlr_surface` carries a current/pending/cached state triple
(`wlr_surface_state`, `cached_state_link` in `wlr_compositor.h`):
client state is double-buffered and only applied on commit, so the
compositor keeps synchronisation machinery whose whole job is
reconciling two copies of one surface's state. In the field model a
surface is one landed payload — there is no second copy to sync, and
a "commit" is the landing itself. Named as a candidate for the
coordinator to number at wave review.

## Honest thickness note

wlroots is mostly real compositor logic, but every part of it is
addressed at a host: backends at devices, renderers at GPUs, buffers
at GBM, seats at libinput devices, the wire protocol at client
sockets. Cage's own contribution is thin and conceptual — one
application, maximized — and that concept is exactly what survives.
Strip the host and the honest remainder is the surface vocabulary:
outputs as configuration, surfaces, frames, seats that route, and
the one-app kiosk on top. The field conversion re-expresses exactly
that, and omits every backend, renderer, allocator, and the wire
protocol itself by name. **No display is driven and no rendering is
claimed.**

## Disposition

Surface model re-expressed once (`cage-wlroots-field/`), replaced
pieces and every omitted piece by name: the tables in
`cage-wlroots-field/README.md`. DRM/KMS backend machinery is omitted
by cross-reference to wave 3's kernel-DRM conversion, not redone.
