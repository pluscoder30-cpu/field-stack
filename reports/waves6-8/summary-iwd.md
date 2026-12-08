# Summary — iwd field teardown (wave 6)

Source: `https://git.kernel.org/pub/scm/network/wireless/iwd.git`
(shallow clone `--depth 1` into `iwd/`, read-only inventory only —
never modified, executed, imported, or built). HEAD:
`d003d0e593323b3de427f01284ede81ba61e9dcc` ("Release 3.12").

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `iwd/` (working tree excl. `.git`) | 4,876,644 | 736 |
| Field build `iwd-field/` | 38,530 | 4 |

Shrink factor: **126.6×** — stated plainly: the clone is a daemon
whose state model is wrapped in a D-Bus service, an nl80211 kernel
channel, and ≈ 420 KB of EAP/crypto C; the field build re-expresses
only the daemon's state surface — known networks, station state,
connect/disconnect intent, scan records — as payloads over the one
field address space (layer v2), in pure Python.

## Replaced

- Known-network settings files (`knownnetworks.c`/`storage.c`) →
  known-network payloads; updates and forgets are new landings, the
  current record is the latest landing; a passphrase lands only as
  its SHA-256 digest (hashlib).
- Mutable in-daemon station state (`station.c`) → station payloads;
  every state change is a landing and `station_history` is the
  landed sequence, with the full stock `station_state` name set.
- D-Bus property/method access path → resolution by dynamic 256-bit
  field address; station flags also land on the dynamic binary
  waveform (phase track, round-trip checked).
- Shared layer v2 copied byte-identical: md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified.

## Omitted by name

The D-Bus ABI itself (the `net.connman.iwd` service and all
`l_dbus_*` registrations); EAP/crypto internals (`eap*.c`,
`eapol.c`, `sae.c`, `crypto.c`, `handshake.c`, DPP/WSC, …); nl80211
socket machinery (`netdev.c`, `nl80211*.c`, `wiphy.c`, the scan/frame
kernel path); the actual association handshake with hardware (auth/
assoc/roam/FT execution, AP/ad-hoc/P2P modes); netconfig plumbing;
the client/monitor/tools/unit trees and the autotools build. Full
list in `iwd-field/README.md`.

## Checks — 33/33 PASS

`reports/waves6-8/checks/check_iwd_field.py` — imports only
`iwd_field`, expected values hand-computed. Covers known-network
records (incl. passphrase-as-digest against an independently computed
SHA-256), update/forget as new landings, the exact station state
sequence disconnected → connecting → connected → disconnected,
intent records, scan round-trip, dynamic addressing (same payload,
new address, both resolve), `verify_address` live agreement,
waveform round-trip ([0,0,0] disconnected, [1,0,1] connected),
coherence intact = 1.0 against the 0.5618 threshold, dispatch within
the 356, and the cross-process persistence gate. First run 33/33 —
no field code changed, no expectation touched (recorded in the check
script's docstring).

## Process notes

- An execution-risk notice fired on the clone result. Per the wave
  brief, work proceeded READ-ONLY on Chris's recorded authorization
  (direct go 2026-12-07 18:23 MST plus prior tree-wide approvals),
  as waves 1–5 did: inventory was `find`/`grep`/`du`/`cat`-class
  reads only; nothing in the clone was executed, imported, built, or
  modified, and no further git commands were run inside it.
- Clone came from git.kernel.org directly (no mirror needed).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock iwd interop (no D-Bus service, no config
files, no radio scanned or associated — `connect` records intent and
lands state only).
