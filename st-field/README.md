# st — field conversion

The stock simple terminal, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, phi walk, dynamic 256-bit hash addressing, wave carrier,
coherence vs 0.5618, and zero does not exist — binary state is a
dynamic binary waveform (see `st_field/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, verbatim from
`field-layer-v2/`).

## Honest starting point

st is already small (156,638 B total) and already split in two:
`st.c` (58,889 B) is the terminal model — a grid of `Glyph` cells
(`st.h`: character + named attribute flags + fg/bg), a cursor, and
scrollback — and `x.c` (48,365 B) is everything that touches a
display server: X11 windows, fontconfig/font rasterisation, X
selection and events. The model is portable; the rendering half
exists only because a silicon display server must be driven.

So this conversion ports the model, once, in **pure Python
stdlib**: a screen is a payload. Every `feed()` resolves the
current screen payload, applies the input, and lands the result as
a new payload — a screen lands per state change, resolved by
address, with the full history of screen addresses kept.

What is ported:

- **The character grid** — cells carrying a character and named
  attributes (`bold`, `underline`, `reverse`), at a declared
  cols × rows.
- **The cursor** — position carried in every screen payload;
  printable text advances it with line wrap; CR/LF/BS/TAB honoured.
- **Scrollback** — lines scrolled off the top are kept (as text) in
  the screen payload, up to a declared limit.
- **The core escape set, genuinely ported** — CSI `A`/`B`/`C`/`D`
  (cursor up/down/right/left), `H` (cursor position), `J` (erase in
  display, modes 0/1/2), `K` (erase in line, modes 0/1/2), and SGR
  `m` codes 0 (reset), 1 (bold), 4 (underline), 7 (reverse).
  Anything outside this set raises — it is a boundary, not a silent
  skip.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `st.c` in-RAM `Term` struct: grid lines allocated in host RAM, redrawn in place (P6) | Screen payloads landed per state change; the current screen resolves by address, with the persistence gate |
| `x.c` window/event loop driving redraws on X events (P1, P10) | Nothing to drive: no window, no events; dispatch is by address across the 356 field units |

## Omitted by name (no silent skips)

- **X11/fontconfig rendering — all of it.** `x.c` (48,365 B) and
  `win.h`: X window creation, Xft font loading and drawing, XIM
  input methods, selection/clipboard, X event handling. No window
  exists in this build.
- **The actual glyph rasterisation** — fontconfig/freetype/Xft
  glyph rendering and `boxdraw` line-drawing: a cell here carries a
  character and attribute names; no pixel is ever produced.
- **Terminfo/escape-sequence completeness beyond the core set
  ported above** — the rest of st's `csihandle`/`strhandle` surface
  is named here as the boundary: alternate screen, insert/delete
  lines and characters (CSI L/M/P/@), scroll regions (CSI r),
  character sets and DEC private modes (CSI ? … h/l), OSC/DCS/APC
  strings, SGR codes beyond 0/1/4/7 (including all colour SGR),
  fg/bg colour state, mouse reporting, and the `st.info` terminfo
  entry itself. Unsupported sequences raise `ValueError` rather
  than being silently ignored.
- **The PTY / child-process machinery** — `st.c`'s `tty*` half
  (fork, pty allocation, shell spawn, SIGCHLD handling) and the
  selection code: no child process exists here.
- **Host configuration** — `config.def.h` (20,868 B: X resource
  names, font names, colour palettes for the display server):
  grid size and scrollback limit are constructor arguments here.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not establishable
here and are not claimed. This build does not interoperate with
stock st: it opens no window, spawns no shell, and renders nothing.
Performance parity is neither achieved nor claimed.
