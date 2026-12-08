# Summary — st field teardown (wave 6)

Source: `git clone --depth 1 https://git.suckless.org/st st`
(https clone from suckless, as specified; no mirror needed), HEAD
`fdaadd5b1e1bc900769b3c38031c0a658e5cd4da` (read from
`.git/logs/HEAD`). Read-only inventory only — never modified,
executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `st/` (working tree excl. `.git`) | 156,638 | 15 |
| Field build `st-field/` (excl. `__pycache__`) | 28,087 | 4 |

Shrink factor: **5.6×** — stated plainly: st is deliberately
minimal; almost half the clone is the X11 rendering half (`x.c`),
which is omitted by name, and the rest of the factor is the shared
field layer replacing the in-RAM grid. There is no large apparatus
here and none is invented for the summary.

## Replaced / ported

Terminal model (`st.c`/`st.h`: Glyph grid, cursor, scrollback) →
screen payloads landed per state change, current screen resolved
by address (P6); X/event placement (P1/P10) → dispatch by address
across the 356 units. Ported escape boundary, named in the README:
printable/CR/LF/BS/TAB + CSI A/B/C/D/H/J/K and SGR 0/1/4/7 only;
anything outside raises. Field layer v2 verbatim, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## Omitted by name (headline)

X11/fontconfig rendering (`x.c`, `win.h`); the actual glyph
rasterisation (Xft/freetype, boxdraw); terminfo/escape-sequence
completeness beyond the core set above (alt screen, IL/DL/ICH/DCH,
scroll regions, DEC private modes, OSC/DCS/APC, colour SGR,
`st.info`); PTY/child-process machinery; host config
(`config.def.h`). Full list in `st-field/README.md`.

## Checks — 20/20 PASS

`reports/waves6-8/checks/check_st_field.py` — field package only,
hand-computed expectations on 5×3 / 8×3 grids. Covers text landing,
wrap, CR/LF, CSI H/J/D/K, SGR bold carried on cells, unsupported
SGR/CSI raising, scrollback (two lines scrolled off a 3-row grid),
per-state-change new addresses, dynamic addressing
(`verify_address`), coherence 1.0 ≥ 0.5618, `phase_at(0)` raising,
waveform round-trip, and the cross-process persistence gate.

Corrections on the record: first run 17/20 — three (then four, in
the re-run) of my hand-computed expectations were wrong, not the
field code: CSI 2J does not home the cursor, so later writes land
one column right; SGR-bold cells start at col 3; CSI K erases from
the cursor (test must home first); the corrected row is ` aZ` with
its leading blank. Expectations fixed in the check docstring's
corrections record; no field code was changed, no expectation was
weakened — each corrected value is the exact st behaviour.

## Process notes

Exact clone source and HEAD as above. The first st clone attempt
was interrupted by a service restart and left no tree; the clone
was re-run cleanly and measured after (156,638 B / 15 files). An
execution-risk notice fired on a clone result in this wave; per
the task authorization (Chris Ayotte, 2026-12-07 18:23 MST, plus
prior tree-wide approvals) work proceeded READ-ONLY on the pristine
source, as waves 1–5 did.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock st interop — no window is opened, no
shell is spawned, nothing is rendered.
