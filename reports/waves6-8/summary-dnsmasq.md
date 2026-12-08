# Summary — dnsmasq field teardown (wave 6)

Source: `git clone --depth 1 https://github.com/imp/dnsmasq dnsmasq`
(public mirror of the thekelleys.org.uk source), HEAD
`cf08eeee12b0f76a1259736c7795bfae82e08d2c`. Read-only inventory
only — never modified, executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `dnsmasq/` (working tree excl. `.git`) | 3,488,378 | 150 |
| Field build `dnsmasq-field/` (excl. `__pycache__`) | 27,471 | 4 |

Shrink factor: **127.0×** — stated plainly: most of the clone is
wire-protocol and host machinery (forwarding, DHCP exchanges,
sockets, DNSSEC, TFTP, dbus/ubus) that is omitted by name; the field
build is the cache + lease state model itself, ported once.

## Replaced / ported

Cache (`src/cache.c`, P6) → answers landed as payloads with a landed
index; lease database (`src/lease.c`, P6) → leases landed as
payloads (allocate first-free, renew counted, release as a new
`released` record); socket/interface placement (P1/P3) → dispatch by
address across the 356 units. Field layer v2 verbatim, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## Omitted by name (headline)

Socket/event loop machinery (`dnsmasq.c`, `poll.c`, `network.c`,
`forward.c`, `rfc1035.c` wire code); DNSSEC validation internals
beyond naming (`dnssec.c`, `crypto.c`); TFTP (`tftp.c`); dbus/ubus
glue (`dbus.c`, `ubus.c`, plus ipset/nftset/conntrack); DHCP wire
protocol (`rfc2131.c`, `rfc3315.c`, `dhcp*.c`, `radv.c`); stock
option/config parsing (`option.c`). Full list in
`dnsmasq-field/README.md`.

## Checks — 21/21 PASS

`reports/waves6-8/checks/check_dnsmasq_field.py` — field package
only, hand-computed expectations (pool .10/.11 allocation order,
released address reused next). Covers cache put/lookup/resolve,
per-qtype records, TTL<1 rejection, lease allocate/renew/release/
exhaustion, dynamic addressing (`verify_address`), coherence 1.0 ≥
0.5618, `phase_at(0)` raising, waveform round-trip, and the
cross-process persistence gate (child resolves cache + lease
byte-identical, digest-matched). No corrections needed.

## Process notes

Exact clone source and HEAD as above. An execution-risk notice
fired on the clone result; per the task authorization (Chris
Ayotte, 2026-12-07 18:23 MST, plus prior tree-wide approvals) work
proceeded READ-ONLY on the pristine source, as waves 1–5 did, and
the clone was never executed/imported/built.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock dnsmasq interop (no DNS/DHCP wire
protocol, no socket is bound).
