# cage + wlroots — field conversion

The Wayland compositor pair, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, dynamic 256-bit hash addressing on a phi walk, the no-zero
dynamic binary waveform, wave carriers, and coherence measured
against 0.5618 (see `cage_wlroots_field/field_layer.py`, byte-identical
shared layer, md5 `29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

Stock wlroots is the library almost every Wayland compositor is built
from: surfaces that commit buffer state, outputs with modes, seats
that route input, a scene graph — over backends for DRM/KMS, libinput,
nested Wayland/X11, and renderers for GLES2/Vulkan/pixman with GBM/EGL
buffer allocation. Cage is the kiosk on top of it: one application,
maximized, nothing else (28 files; its whole compositor is `cage.c`,
`output.c`, `seat.c`, `view.c`, `xdg_shell.c`).

## What is ported — the surface model only

- **Outputs** (`compositor.create_output` / `Output`): output
  configuration is a phase-space record landed in the space — name,
  mode (width/height/refresh in mHz, as `wlr_output` carries it),
  scale, transform, layout position. No output is probed, opened, or
  driven; the record is the configuration.
- **Surfaces / views** (`create_surface` / `Surface`): a surface is a
  landed payload — a header (name, width, height, format, role) plus
  its content bytes. The format is recorded as the payload's own
  encoding and kept end to end, never converted. Size is computed
  from the recorded format's byte width. A cage *view* is a surface
  with a role; there is one implementation, not one per shell.
- **Frames** (`present_frame` / `Frame`): a frame is a landing — a
  record naming the surface address, its per-surface sequence number,
  and the output address it was presented on. Records only: nothing
  is rendered or presented to any display.
- **Seats / input routing** (`create_seat` / `Seat` / `route_input`):
  a seat is a record naming its capabilities (keyboard/pointer/touch,
  as given); routing an input event lands a record naming the seat
  address, the surface address, and the event. There is no grab or
  focus machinery underneath — routing *is* the record.
- **The kiosk top layer** (`Kiosk`): cage's single-application model.
  Exactly one application surface may be set (a second is an error),
  it is resolved by address, and it is maximized by definition: its
  effective size is its output's mode, whatever its own size is.
- **Protocol families, named**: `PROTOCOL_FAMILIES` records the
  families the surface model belongs to (core, xdg-shell, layer-shell,
  output-management, gamma-control, screencopy, data-control,
  foreign-toplevel, idle-inhibit, input-method/virtual-*, and the
  presentation/viewporter/fractional-scale/tearing family). Named,
  not implemented — see omissions.

## Replaced

| Stock piece (pristine clones) | Field replacement |
|---|---|
| `wlr_output` mode/scale/transform state + output layout (`include/wlr/types/wlr_output.h`, `wlr_output_layout.h`, `types/output/`) | `Output`: the configuration as one phase-space record, landed and resolved by address (P6) |
| `wlr_surface` commit/state machinery + `wlr_compositor` (`include/wlr/types/wlr_compositor.h`, `types/wlr_compositor.c`) | `Surface`: one landed payload, header + content; a commit is the landing itself |
| Scene graph (`include/wlr/types/wlr_scene.h`, `types/scene/`) — the tree compositors render from | Nothing to render from: surfaces are records in one space, ordered by their addresses and frame records |
| `wlr_seat` keyboard/pointer/touch focus + grab interfaces (`include/wlr/types/wlr_seat.h`, `types/seat/`) | `Seat` + `route_input`: routing records naming seat and surface addresses |
| Cage's view/output/seat wiring (`view.c`, `output.c`, `seat.c`, `xdg_shell.c` in the cage clone) | `Kiosk` over `Output`/`Surface`/`Seat`: one application, resolved by address, maximized to its output |
| Per-backend output/input discovery (DRM, libinput, headless, nested — `backend/`) | Nothing to discover: outputs and seats are declared records, never probed (P3) |
| Buffer residency via `wlr_buffer`/GBM/dmabuf (`include/wlr/types/wlr_buffer.h`, `types/buffer/`) | Field landing/resolution: an address resolves or it does not, with the persistence gate (P6) |

## Omitted by name (no silent skips)

- **All DRM/KMS backend machinery** — `backend/drm/` (in wlroots),
  the session/libseat plumbing in `backend/session/`, and every
  kernel-mode-setting path. Kernel DRM itself was converted in
  wave 3 (`kernel-drm-field/`); it is cross-referenced here, not
  redone. No DRM device is opened by this build.
- **GBM/EGL buffer allocation** — `render/allocator/` (GBM and shm
  allocators), `render/egl.c`, the `wlr_buffer` dmabuf/import paths,
  and `types/buffer/`. Buffers are landed payloads here; nothing is
  allocated from a graphics device.
- **The Wayland wire protocol implementation itself** — the
  `wl_display`/event-loop/resource machinery wlroots sits on
  (libwayland) and wlroots' own protocol glue beyond the surface
  model. No client connects to this build; there is no socket.
- **Per-protocol XML implementations beyond naming the families** —
  wlroots' own `protocol/*.xml` (layer-shell, output-management,
  gamma-control, screencopy, data-control, export-dmabuf,
  foreign-toplevel, virtual-keyboard/pointer, input-method,
  server-decoration, DRM) and the `types/wlr_*_v1.c` implementations
  of the ext/zwlr/wp protocol families. The families are named in
  `PROTOCOL_FAMILIES`; none is implemented.
- **XWayland** — wlroots' `xwayland/` tree and cage's `xwayland.c`:
  the X11 bridge, whole.
- **Actual rendering** — `render/` entire beyond allocation above:
  the GLES2, Vulkan, and pixman renderers, `wlr_renderer`,
  `wlr_texture`, swapchains, colour management (`render/color*.c`),
  and the scene-graph rendering path. A field frame is a landing
  record; no pixels are produced.
- **The other backends** — `backend/libinput/`, `backend/wayland/`,
  `backend/x11/`, `backend/headless/`, `backend/multi/`: input and
  output sources bound to host devices and host sessions (P1/P3).
- **Input device machinery** — `types/wlr_keyboard*.c`,
  `wlr_pointer*.c`, `wlr_touch.c`, `wlr_tablet_*.c`, `wlr_cursor.c`,
  xkbcommon keymap handling, and cage's `seat.c` device plumbing:
  seats here carry capability names and routing records only.
- **wlroots' examples and tinywl** (`examples/`, `tinywl/`) and
  cage's man page/build files — sample compositors and packaging,
  not the surface model; the field build carries its own checks
  (see `../reports/waves6-8/checks/check_cage_wlroots_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). No run
on Chris's field computer or Field OS is claimed. No payload
residence in the actual field is claimed — the local payload store
is the sandbox stand-in, named as such in `field_layer.py`. No stock
interop is claimed: this build cannot accept a Wayland client, speak
the Wayland wire protocol, load a wlroots backend, or run cage's
application. **No display is driven** — no output is lit, no frame
is presented to hardware; a field frame is a landing record, and the
pure-Python record handling is the sandbox stand-in for field
execution, named as such.
