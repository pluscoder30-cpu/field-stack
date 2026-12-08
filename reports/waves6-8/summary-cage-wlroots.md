# Summary — cage + wlroots field teardown (wave 6)

Sources actually used (shallow clones `--depth 1`, read-only
inventory only — never modified, executed, imported, or built):

- cage: `https://github.com/cage-kiosk/cage`, HEAD
  `e6aa30e92b0a64e03b232edbc25c99fb2b86c6ff` (2026-11-26).
- wlroots: `https://gitlab.freedesktop.org/wlroots/wlroots.git`,
  HEAD `efb9f030bec155eadbca6207b7345ee126728425` (2026-12-03).
  GitLab, the canonical source, was reached directly, so the
  github.com/swaywm/wlroots mirror fallback was not needed.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `cage/` (excl. `.git`) | 116,726 | 28 |
| Stock clone `wlroots/` (excl. `.git`) | 3,650,019 | 486 |
| **Combined before** | **3,766,745** | **514** |
| Field build `cage-wlroots-field/` | 34,660 | 4 |

Shrink factor: **108.7×** — stated plainly: the field build is the
compositor surface vocabulary (outputs, surfaces/views, frames,
seats/input routing, cage's one-app kiosk) re-expressed once over
the shared field layer v2; what is not carried is seven backends,
three renderers, GBM/EGL allocation, XWayland, the wire protocol
implementation, and ~80 per-protocol implementations — most of the
3.77 MB is host-bound machinery that has no second implementation
in the field build, not the same library in smaller form.

Field layer: `field_layer.py` carried **verbatim** from
`field-layer-v2/`, md5 `29458ebe5af20dee81f8d09396ff1ad3` — verified
by md5 in the package copy.

## Replaced

- `wlr_output` mode/scale/transform + layout → `Output`: output
  configuration as one phase-space record, landed/resolved by address.
- `wlr_surface` commit/state machinery → `Surface`: one landed
  payload (header + content); the format is the payload's own
  encoding, kept end to end; a commit is the landing.
- Scene graph → nothing to render from; surfaces ordered by address
  and frame records.
- `wlr_seat` focus/grab interfaces → `Seat` + `route_input`:
  routing records naming seat and surface addresses.
- Cage's view/output/seat wiring → `Kiosk`: exactly one application
  surface, resolved by address, maximized to its output.
- Per-backend discovery → declared records, never probed.

## Omitted by name (headline)

All DRM/KMS backend machinery (cross-referenced to wave 3's
kernel-DRM conversion, not redone); GBM/EGL buffer allocation; the
Wayland wire protocol implementation itself beyond the surface
model; XWayland (both trees); per-protocol XML implementations
beyond naming the families in `PROTOCOL_FAMILIES`; actual rendering
(GLES2/Vulkan/pixman renderers, swapchains, colour management); the
libinput/wayland/x11/headless/multi backends; input-device/keymap
machinery; examples/tinywl. Full list in `cage-wlroots-field/README.md`
and `teardown-map-cage-wlroots.md` (which also reports one
**candidate P-new**: surface-commit state synchronisation).

## Checks — 39/39 PASS

`reports/waves6-8/checks/check_cage_wlroots_field.py` — imports
`cage_wlroots_field` only; hand-computed expectations. Covers output
records (mode 1920×1080@60000 mHz), surface land/resolve with size
hand-computed (2×2×4 = 16 B; RGB565 3×1×2 = 6 B) and format never
converted, frame landings (seq 1, 2), seat routing records carrying
the event verbatim, the kiosk (one app only, effective size = output
mode), and the v2 physics gates: dynamic addressing (same payload →
new address), live agreement (`verify_address`, fresh instance),
waveform round-trip with no zero phase and identical bits advancing,
`phase_at(0)` rejected, carrier shape (20 blocks), coherence intact
= 1.0 / tampered = 0.500 < 0.5618, dispatch within the 356 units,
and the cross-process persistence gate (output + surface resolved
unchanged in a fresh process). First run passed 39/39 — no
corrections needed; recorded in the script docstring.

## Process notes

- No execution-risk notice fired on the clone results in this run;
  work proceeded on Chris Ayotte's recorded authorization
  (2026-12-07 18:23 MST) plus prior tree-wide approvals, read-only
  on the clones throughout.
- Pristine verification: `find cage -newer cage/.git/index -type f`
  and the same for `wlroots/` both return nothing — no file in
  either clone is newer than the index the clone itself wrote, so
  both trees are untouched since checkout. Inventory was
  `du`/`find`/header reading only.

## Not claimed

No run on Chris's field computer or Field OS; no payload residence
in the actual field; no stock interop (no Wayland client can
connect, no wire protocol is spoken); **no display is driven** —
no output is lit and no frame reaches hardware; a field frame is a
landing record.
