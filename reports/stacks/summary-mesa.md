# Summary — Mesa field teardown (wave 3)

Source actually used: `https://gitlab.freedesktop.org/mesa/mesa.git`
(shallow clone `--depth 1` into `mesa/`, read-only inventory only —
never modified, executed, imported, or built; GitLab, the canonical
source, was reached directly, so no mirror was needed).

**Scope lock honoured:** the Gallium core is converted **once**; the
per-driver families (Intel iris/ANV, AMD radeonsi/RADV, Panfrost,
Freedreno, and the rest of the driver zoo) are **maps** on top of
that core — named sections in the teardown map and named omissions
in the field README, not separate field builds.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `mesa/` (working tree excl. `.git`) | 278,506,197 | 11,907 |
| Field build `mesa-field/` | 31,775 | 6 |

Shrink factor: **8764.9×** — stated plainly: the field build is the
Gallium surface vocabulary (screen, context, resources, transfers,
fences, draw dispatch records) re-expressed once over the shared
field layer; the composition of what is *not* carried is one
compiler stack (NIR/GLSL/SPIR-V plus per-vendor NIR→ISA codegen),
~25 Gallium drivers plus nine out-of-Gallium vendor trees, every
winsys binding, and every format-translation table — most of the
278.5 MB is per-silicon computation that has no second implementation
in the field build, not the same library in smaller form.

## Replaced

- Per-driver `pipe_screen` + runtime caps probing → `FieldScreen`:
  caps are the declared constitution (356 units = 4 + 96 + 256,
  256-bit addressing, 24 KB/TB spacing), returned, never probed.
- Per-driver resource layers / VRAM-GTT residency → `Resource`:
  lands once in the one space; handle **is** the 256-bit field
  address; the pipe_format is recorded as the payload's own encoding
  and kept end to end.
- Winsys command submission + `transfer_map`/`unmap` staging boxes
  → nothing to submit to; map = resolve, unmap = land.
- Format translation tables (`u_format`, ISL, `ac_formats`, fdl) →
  no table and no conversion: the format lives in the payload header.
- Hardware fences/engine timelines → `Fence` ordering records with
  monotonic per-context sequence numbers.
- `draw_vbo` → hardware command buffers → `FieldContext.draw`: a
  dispatch record (op, input address, output address, format, field
  unit) applying a registered Python operation over the resolved
  payload. Records only — no rendering output is claimed.

## Omitted by name

The classic GL state tracker and Gallium frontends by name (dri,
wgl, va, rusticl, lavapipe, mediafoundation, torx, teflon, hgl);
the whole compiler stack (NIR, GLSL, SPIR-V→NIR, TGSI, isaspec,
clc); every per-driver backend by family — Intel iris/ANV/brw/ISL/
perf, AMD radeonsi/RADV/ACO/addrlib, Panfrost + PanVK + bifrost/
valhall, Freedreno + TU + ir3 — **as mapped-not-built, per the
scope lock**, plus nouveau, zink, svga, d3d12, crocus, etnaviv,
lima, vc4/v3d, virgl, asahi, and the other vendor trees; the Vulkan
drivers as implementations and the shared Vulkan runtime/WSI; the
winsys layer entire; the format translation tables; softpipe and
llvmpipe as implementations (no rasterizer of any kind is ported);
EGL/GLX/GBM front doors and the meson per-driver build matrix.
Full list with sizes in `teardown-map-mesa.md` and
`mesa-field/README.md`.

## Checks — 50/50 PASS

`reports/stacks/checks/check_mesa_field.py` / `.output.txt` —
imports `mesa_field` only; expected values hand-computed/declared.
Covers screen caps against the constitution (incl. the 4+96+256=356
sum and unknown-cap KeyError), format support as recordable
encoding, buffer/texture land-resolve round-trips with the format
encoding kept (texture size 2×2×4 Bpp = 16 B hand-computed),
transfer map/unmap semantics (modified unmap lands a new address,
original unchanged), draw dispatch record contents plus the
registered op's hand-computed effect (`00 01 02 ff` → `01 02 03 00`
under plus-one), format never promoted through a draw, fence
ordering records (seq 1 < 2), dispatch sanity for screen/context/
buffer/texture, and the cross-process persistence gate (buffer and
draw output resolved unchanged by address in a fresh process).
First run passed 50/50 — no corrections were needed; recorded in
the script docstring.

## Pristine verification

Marker method, with one correction stated plainly: the
`.clone-marker-mesa` file was touched *before* cloning, so
`find mesa -newer .clone-marker-mesa` lists the clone itself and
proves nothing. The verification actually used is
`find mesa -newer mesa/.git/index -type f` (working tree and `.git`
alike), which returns **nothing** — no file in the clone is newer
than the index the clone itself wrote on completion, so the tree is
untouched since checkout. (No git command was run inside the clone;
inventory was `du`/`find`/header reading only.)

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock Mesa interop; **no rendering output of
any kind** — no rasterization, no pixels, no presented frames.
