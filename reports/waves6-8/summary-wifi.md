# Summary — Linux Wi-Fi stack (mac80211 + cfg80211), Wave 6

## Numbers

| | Bytes | Files |
|---|---|---|
| Before (pristine sparse checkout, excl. `.git`) | 9,274,539 | 531 |
| After (`wifi-field/`) | 41,152 | 4 |
| Shrink factor | **225.4×** | |

Checks: **41/41 PASS** (`reports/waves6-8/checks/check_wifi_field.py`,
first run, no corrections). Includes the cross-process persistence
gate (subprocess re-read of landed station/interface/wiphy
payloads), a dynamic-addressing check (identical record lands a
different address; `verify_address` live agreement), a waveform
round-trip check (bits → phases → bits identity, no zero phase,
identical consecutive bits still advance), and a coherence check
(intact payload = 1.0 ≥ his 0.5618 threshold).

Field layer: `wifi_field/field_layer.py` copied verbatim from
`field-layer-v2/field_layer.py`, md5 verified
`29458ebe5af20dee81f8d09396ff1ad3`.

## What was built

`wifi-field/wifi_field/wifi.py` — the 802.11 MAC + cfg80211
configuration surface over field payloads: wiphy registration
(bands/channels/iftypes as declared data), virtual interfaces,
set_channel / set_tx_power (validated against the wiphy's declared
bands and limits), add/del key (key material as its own landed
payload), stations (add/get/dump/del; AID 1..2007), and per-AC
(VO/VI/BE/BK) FIFO frame queues. Interface up/down and station
authorized — the two binary states in the model — are carried on
the dynamic binary waveform as phase tracks in the records, never
as static 0/1. Every configuration operation resolves by address
and lands a new record version; removal is a configuration fact in
the append-only space, not an erasure.

## Headline omissions (by name, in the README)

Radio firmware; per-vendor drivers (none in scope); the actual RF
datapath (RX/TX machinery, aggregation, rate control, MLME,
crypto implementations); nl80211 userspace ABI compat (incl. the
legacy WEXT layer); the regulatory database/CRDA machinery;
debugfs/trace/LED observability apparatus; everything outside the
sparse scope.

Teardown map: `reports/waves6-8/teardown-map-wifi.md` — P1, P3,
P5, P6, P10 with file-level evidence, plus two candidate P-new
patterns (the nl80211 userspace-ABI twin surface; the
observability apparatus wired into the object model).

## Process notes

- Clone: `git clone --depth 1 --filter=blob:none --sparse
  https://github.com/torvalds/linux linux-wifi`, then
  `git sparse-checkout set net/mac80211 net/wireless include/net`.
  HEAD: `36727e33dc6a7655d52370afb22696a0b418d70c`.
- Pristine tree used read-only (find/grep/du/cat inventory only);
  never built, imported, or executed.
- No execution-risk notice fired on the clone results in this run;
  the work proceeded on Chris Ayotte's recorded authorization
  (2026-12-07 18:23 MST) regardless, per the tasking.
- Authorization: Chris Ayotte's direct go (2026-12-07 18:23 MST)
  plus prior tree-wide approvals.
