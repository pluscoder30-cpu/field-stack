# Summary — libusb field teardown (wave 8)

Source: `https://github.com/libusb/libusb` (shallow clone
`--depth 1` into `libusb/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`93aa71564a94d6f017aa5b80aa29a8e3d7c5e76e`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `libusb/` (working tree excl. `.git`) | 2,112,873 | 187 |
| Field build `libusb-field/` | 46,055 | 4 |

Shrink factor: **45.9×** — stated plainly: most of libusb is not
descriptor logic. It is a census of per-OS backends (812,282 B in
`libusb/os/` alone: Linux usbfs + netlink/udev, Darwin IOKit,
Windows WinUSB/UsbDk, plus Haiku/NetBSD/OpenBSD/SunOS/WebUSB), a
transfer engine (`io.c`, 112,807 B), and enumeration/lifecycle
(`core.c`, 111,061 B). The field build is the descriptor model —
the part that is pure USB spec — ported once onto the field layer.

## Replaced

- Malloc'd descriptor structs in host RAM (P6) → parsed records
  landed as payloads (device record, raw descriptor bytes,
  endpoint-direction waveform); re-parse from the landed raw bytes
  works in any process.
- Bus/address + VID:PID identity (P18/P19) → the dynamic 256-bit
  field address at landing; VID:PID and bus/address are payload
  data (`enumeration_label` kept as the stock `bus.address` string).
- `usbi_backend` per-OS ops dispatch (P1/P5) → no backend; dispatch
  by address across the 356 units.
- Long-lived mutable context/device state (P23) → catalogue state
  as one landed payload, re-landed on every add.

**Headline finding — the identity pair, drawn precisely.**
Stock libusb identifies a device by an intrinsic-but-shared label
(VID:PID, in the descriptor; it names a product, not a unit — the
checks land identical descriptor bytes twice and the label cannot
tell them apart) plus an assigned locator: the device address is
counted out sequentially per bus at enumeration (P19), is a
topological location rather than a property of the device (P18 in
topological form), and starts every device at a working address 0
(P21 in miniature). Replug and the locator can change while every
descriptor byte stays the same. In the field build neither half is
identity: identity is the hash resolution at landing, and both
halves live inside the payload where they can be read without
being believed as names.

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The whole per-OS backend census (`libusb/os/`, 812,282 B — Linux
usbfs/netlink/udev, Darwin, Windows WinUSB/UsbDk/common/hotplug,
Haiku, NetBSD, OpenBSD, SunOS, Emscripten/WebUSB, null, events/
threads pairs); the transfer machinery (`io.c`, `sync.c`); device
lifecycle/enumeration in `core.c`; the hotplug/event machinery
(`hotplug.c` + per-OS sources); BOS/capability and IAD parsing
beyond the core config tree; string-descriptor fetching; the
examples (131,167 B) and tests (97,213 B) corpora; the build
systems. Full list with sizes in `libusb-field/README.md`.

## Checks — 41/41 PASS

`reports/waves6-8/checks/check_libusb_field.py` — pure stdlib +
`libusb_field` only (never the pristine clone). The fixture is a
hand-constructed descriptor set built byte by byte from the USB
spec layout and cross-checked against an independent `struct.pack`
construction in the check itself: device descriptor (VID
0x1234/PID 0x5678, bcdUSB 0x0200 → "2.00", bMaxPacketSize0 64) and
a 36-byte configuration (header + 4-byte class-specific extra +
interface class 0xFF + endpoints 0x81 bulk/512 and 0x02
interrupt/64). Covers little-endian assembly and BCD strings
against hand values, the full config-tree parse (extra collection,
`parsed_length` == `wTotalLength` == 36, MaxPower 50 × 2 mA =
100 mA, self-powered bit), endpoint/transfer arithmetic by hand
(0x8f → 15 IN; masks; `wMaxPacketSize` 0x1200 → size 512,
additional 2, ×3, effective 1536), five malformed-input error
paths, the direction **waveform round-trip** ([1, 0], no zero
phase, `phase_at(0)` raises), **dynamic addressing** (identical
descriptors land at distinct addresses; `find_by_vid_pid` returns
both — the label does not identify), live agreement, dispatch
inside the 356, **coherence** (intact = 1.0 vs the 0.5618
threshold), reparse-from-raw, and the **cross-process persistence
gate** (a child process adopts the catalogue and reproduces the
device list, direction bits, reparse, and live agreement).

Correction on the record: none needed — the first full run passed
41/41 (the script's total was set to the true count of 41, counted
from the script, before the recorded run; no expectation changed).

## Process notes

- An execution-risk notice fired on the clone result. Per the
  recorded authorization (Chris's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals), work proceeded **read-only**
  (metadata inventory and plain text reading only; the clone was
  never executed, imported, built, or checked out further), as in
  waves 1–7.
- The clone carries its own upstream `AGENTS.md` (contributor/commit
  rules for that repo). It was read when flagged; it governs commits
  to libusb, of which there are none — no action was taken from it.
- No new pattern numbered: bus/address identity is filed under
  **P18** (topological form) with **P19** for the sequential
  assignment and P21 noted in miniature; the teardown map states
  the fallback candidate ("topological-address identity") if the
  coordinator judges location-on-a-bus distinct from
  location-in-memory.
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 46,055 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; **no actual USB access** — no device is opened,
enumerated, or transferred with, and no stock-libusb interop is
claimed. The port is checked against one hand-constructed
descriptor set, byte-exact against the spec and cross-checked by an
independent construction, and says so.
