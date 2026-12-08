# Summary — nnn field teardown (wave 6)

Source: `https://github.com/jarun/nnn` (shallow clone `--depth 1`
into `nnn/`, read-only inventory only — never modified, executed,
imported, or built). HEAD: `3af6a5c5f4b54c91b18f2cdb4f43b2bb3f0c1949`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `nnn/` (working tree excl. `.git`) | 937,602 | 129 |
| Field build `nnn-field/` | 38,296 | 4 |

Shrink factor: **24.5×** — stated plainly: nnn starts small (under
a megabyte; the manager is one 263,255 B C file), so the factor is
modest next to the library waves. What is not carried is the
substrate the model was fused to: the ncurses UI and icon apparatus
(~168 KB of headers plus the render path in `nnn.c`), the ~70
plugin shell scripts (210,687 B), the per-platform build/patch
apparatus, and the host-filesystem machinery itself (directory
walks, inotify, fork/exec, mount/archive shell-outs). The field
build is nnn's file-management model — listings, contexts,
selection, bookmarks, sessions — ported once onto the field layer.

## Replaced

- Path-string identity (candidate P-new) → dynamic 256-bit field
  addresses assigned as entries land; entry names are payload data
  and a path-shaped name is rejected.
- `pdents` host-RAM listing array (P6) → listings as landed
  payloads: **a directory listing IS a set of landed entries
  resolved by address** — the mask, in Chris's terms.
- `g_ctx[8]` fixed context array + per-context path buffers →
  context state payloads (listing address + cursor entry address);
  navigate/move/switch land new state, nothing mutates in place,
  no null cursor (empty listing refused — zero does not exist).
- Selection buffer + `.selection` path file → selection payload of
  entry addresses, with the per-entry selection bits carried on
  the **dynamic binary waveform** (phase track via `land_waveform`).
- Bookmark symlinks → bookmark payloads resolving a key to a
  listing address. Binary session file → one session payload
  naming context state addresses.
- `inotify` watching (P10) → nothing to watch: listings change
  only when a new listing payload lands.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The ncurses UI itself; plugin shell-outs (all of `plugins/` and
the spawn/fork/exec framework); **the actual host filesystem
mutation syscalls** (copy/move/rename/trash/delete/create/chmod —
the field build manages entries in the address space; host-file
mutation execution is the named boundary); archive mounting (and
archive create/extract via `atool`/`bsdtar`/`zip`/`tar`); remote
mounting (sshfs, `nmount`/`mtpmount`, unmount); the per-platform
Makefile/patches apparatus; shell integration and doc/test trees.
Full list with reasons in `nnn-field/README.md`.

## Checks — 33/33 PASS

`reports/waves6-8/checks/check_nnn_field.py` — pure stdlib +
`nnn_field` only (never the pristine clone), every expected value
hand-computed. Covers entry landing and 256-bit addressing, listing
resolution in order with hand-computed sizes, dynamic addressing
(identical entry lands at a new address, both resolve), live
agreement (`verify_address`), dispatch inside the 356, filter and
sort landing new listings with the original untouched, context
open/move/navigate with old states unchanged, the CTX_MAX=8 bound,
the no-null-cursor refusal, selection contents, **waveform
round-trip** (selection bits decode to [1, 0, 1]; no zero phase;
identical bits still advance; `phase_at(0)` raises), invert
selection, bookmark resolution, session save/restore, **coherence**
(intact listing = 1.0, `is_coherent` vs the 0.5618 threshold), error
paths, and the **cross-process persistence gate** (listing,
selection waveform, and bookmark all resolve in a child process).

Correction on the record: none needed — the first run passed 33/33.

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–5.
- New pattern reported for the coordinator's catalogue assignment:
  **candidate P-new: path-as-identity** (see teardown map).
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 38,296 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-nnn interop (no `nnn` binary, no ncurses
interface, no config-dir/`.selection`/session compatibility); no
operation on host files. The pure-Python model here is the sandbox
stand-in for field execution, named as such in the README.
