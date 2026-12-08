# Teardown map — st (pristine clone, read-only inventory)

Clone source: `git clone --depth 1 https://git.suckless.org/st st`
(https clone from suckless, as specified; no mirror was needed).
Clone HEAD (from `.git/logs/HEAD`, plain file read):
`fdaadd5b1e1bc900769b3c38031c0a658e5cd4da`
Clone: `st/` — 156,638 bytes / 15 files (working tree excl. `.git`).
Never executed, imported, or built. Process note: an execution-risk
notice fired on a clone result in this wave; work proceeded
READ-ONLY on Chris Ayotte's recorded authorization (2026-12-07
18:23 MST), as waves 1–5 did. (The first st clone attempt was
interrupted by a service restart and left no tree; the clone was
re-run cleanly and measured after.)

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `x.c` (48,365 B) + `win.h` — X11 window, Xft/fontconfig fonts, XIM, selection, X events | 48,365 B | P1, P9 | The terminal is placed on a named display server; rendering is swapped through the X/font stack — a vendor HAL for the display |
| `st.c` (58,889 B) — terminal model (`Term`: grid, cursor, scrollback in `st.h` Glyph/Line) + the PTY half (`tty*`: fork, pty, shell spawn) + full escape handling | 58,889 B | P6, P10 | Grid lives in host-RAM allocations redrawn in place; the model is driven by the host's pty/event machinery |
| `config.def.h` (20,868 B) — fonts, X resources, colour palettes, key/mouse bindings | 20,868 B | P1, P3 | Configuration names host fonts, the display server, and host input devices |
| `st.info` — terminfo entry | small | P8 | A capability description compiled for the host's terminfo database |
| `Makefile` / `config.mk` | small | P8 | Ordinary per-host build config (X11 include/lib paths) |

## Patterns carried (catalogue numbers)

- **P1** — device placement: the named X display / window.
- **P6** — local residency: the grid as host-RAM allocations that
  must be resident for the renderer to draw.
- **P8** — per-host packaging (weak form): terminfo entry, X11
  build paths.
- **P9** — HAL swapping (display form): fontconfig/freetype/Xft
  stand between the model and every actual glyph.
- **P10** — event-topology binding (weak form): redraw and input
  are driven by the host's X event loop and pty fd.

P2/P3/P5/P7 do not materially appear — st is deliberately minimal,
which is exactly why its clone is 15 files: the honest thickness
note is that there is little apparatus to remove beyond the whole
rendering half, and the conversion says so rather than inflating
the map.

## Disposition

Ported terminal model (grid, cursor, scrollback, named core escape
set), replaced pieces, and every omitted piece by name:
`st-field/README.md`. X11/fontconfig rendering, glyph
rasterisation, and escape completeness beyond the named core set
are omitted by name, per scope.
