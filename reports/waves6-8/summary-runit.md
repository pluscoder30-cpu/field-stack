# Summary — runit field teardown (wave 6)

Source: primary `git clone --depth 1 https://github.com/imeyer/runit`
FAILED (repository unavailable / not publicly readable). Fallback,
recorded: `git clone --depth 1 https://github.com/void-linux/runit runit`
(Void Linux public mirror/fork of smarden.org runit), HEAD
`2b8000f1ebd07fd68ee0e3c32737d97bcd1687fb` (read from
`.git/logs/HEAD`). Read-only inventory only — never modified,
executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `runit/` (working tree excl. `.git`) | 393,865 | 271 |
| Field build `runit-field/` (excl. `__pycache__`) | 27,753 | 4 |

Shrink factor: **14.2×** — stated plainly: runit is a small C
suite to begin with, and most of its bytes are the vendored
djb-style libc replacement and per-OS config, not the supervision
model; the field build is that model, ported once.

## Replaced / ported

runsv's state machine (`src/runsv.c`: down/run/finish × want
up/down/exit, finish-before-restart, restart counting) → phase-state
records landed per transition, history as an address chain in a
landed index (P6); runsvdir's directory scan (P3) → the landed index
is the directory; sv's FIFO commands → intent landed as records.
One divergence, named in the README: stock `S_DOWN` is `0`; the
field model carries named states only (zero does not exist) —
flagged in the map as candidate P-new: zero-encoded state.
Field layer v2 verbatim, md5 `29458ebe5af20dee81f8d09396ff1ad3`
(verified).

## Omitted by name (headline)

PID-1 machinery itself (`runit.c`, stage logic) — a Python package
is not an init, said plainly; the actual signal handling (all
`kill()` paths); utmpset; the /etc/runit stage scripts as shipped
config (`etc/` + per-OS trees); fork/exec of run/finish scripts,
chpst, svlogd; the vendored djb libc layer and its build probes.
Full list in `runit-field/README.md`.

## Checks — 23/23 PASS

`reports/waves6-8/checks/check_runit_field.py` — field package
only, hand-computed expectations (finish-script service restarts
with restarts=1 after one exit cycle; once-service exits to down
with restarts=0). Covers define/autostart, u/d/x/o intent,
child_exited/finish_done paths, error paths, per-transition unique
addresses, dynamic addressing (`verify_address`), coherence 1.0 ≥
0.5618, `phase_at(0)` raising, waveform round-trip (direct + landed),
and the cross-process persistence gate (child reads the full
9-record history unchanged). No corrections needed.

## Process notes

Clone-source deviation (imeyer → void-linux) recorded above and in
the teardown map — the primary source is gone, not skipped. An
execution-risk notice fired on a clone result in this wave; per
the task authorization (Chris Ayotte, 2026-12-07 18:23 MST, plus
prior tree-wide approvals) work proceeded READ-ONLY on the pristine
source, as waves 1–5 did.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock runit interop — this build supervises
no process, sends no signal, and is not an init.
