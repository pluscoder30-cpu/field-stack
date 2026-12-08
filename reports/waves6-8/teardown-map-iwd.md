# Teardown map — iwd (Intel iNet Wireless Daemon, pristine clone, read-only inventory)

Clone source: `https://git.kernel.org/pub/scm/network/wireless/iwd.git`
(shallow clone, `--depth 1`). HEAD: `d003d0e593323b3de427f01284ede81ba61e9dcc`
("Release 3.12").
Clone: `iwd/` — 4,876,644 bytes / 736 files (working tree excl. `.git`).
Untouched: inventory only (`find`/`grep`/`du`/`cat`-class reads);
nothing executed, imported, or built. An execution-risk notice fired
on the clone result; work proceeded read-only on Chris's recorded
authorization (2026-12-07 18:23 MST), as waves 1–5 did.

## Silicon-bound parts, inventoried

`src/` is 2,529,634 B of the 4,876,644 B clone; the daemon surface
this conversion ports (station state, known networks, network join)
is a thin state model wrapped in bus, kernel, and crypto machinery.

| Part | Size / evidence | Patterns |
|---|---|---|
| Station state machine: `src/station.c` (163,333 B) — `enum station_state` in `src/station.h` (disconnected, autoconnect_quick/full, connecting, connecting_auto, connected, disconnecting, roaming, ft_roaming, fw_roaming, netconfig); 272 `l_dbus` mentions, D-Bus methods `Disconnect`/`Scan` registered in-file | in `src/` | P1, P6, P10 |
| Netdev / kernel channel: `src/netdev.c` (174,686 B, the largest file), `src/nl80211cmd.c`, `src/nl80211util.c`, `src/wiphy.c` (69,253 B); 21 files under `src/` reference nl80211 — generic-netlink sockets to cfg80211, per-device state | P1, P3, P4 |
| Known networks as files: `src/knownnetworks.c` (29,133 B) + `src/storage.c` — `struct network_info` {ssid, `enum security` type, `network_config` (hidden, autoconnectable, connected_time…)} in `src/knownnetworks.h`, persisted as `l_settings` files, watched for changes | P6 |
| Network join object: `src/network.c` (56,099 B) — seen-network objects joining scan results to known-network records, D-Bus `net.connman.iwd.Network` | P6 |
| D-Bus ABI: `src/dbus.c` + `l_dbus_*` across the tree (`station.c` 272, `ap.c` 113, `dpp.c` 118, `ofono.c` 108, `agent.c` 93, `network.c` 84 mentions…) — the `net.connman.iwd` service is the daemon's only public face | — (bus ABI; omitted by name) |
| EAP / crypto internals: `src/eap.c` + `eap-aka/gtc/md5/mschapv2/peap/pwd/sim/tls/ttls/wsc`, `src/eapol.c` (83,018 B), `src/sae.c` (42,495 B), `src/crypto.c` (30,318 B), `src/handshake.c`, `src/erp.c`, `src/fils.c`, `src/owe.c`, `src/dpp.c` (119,066 B) + `dpp-util.c`, `src/wsc.c` + `wscutil.c` (76,850 B) — ≈ 420 KB of authentication/key machinery | — (crypto; omitted by name) |
| Host probing & device discovery: `src/manager.c` (23,389 B), `src/rfkill.c`, `src/udev.c`, `src/sysfs.c`, `src/vendor_quirks.c` — wiphy/netdev enumeration from the host, rfkill state, per-vendor quirks | P1, P3 |
| Scan / frame machinery: `src/scan.c` (66,374 B), `src/frame-xchg.c`, `src/offchannel.c`, `src/mpdu.c`, `src/ie.c` (63,572 B), `src/band.c` (42,062 B) — driving the radio and parsing management frames | P1, P4 |
| Modes beyond station: `src/ap.c` (128,809 B), `src/p2p.c` (148,809 B) + `p2putil.c` (67,934 B), `src/adhoc.c`, `src/anqp*.c`, `src/hotspot.c`, `src/rrm.c`, `src/ft.c` | P1, P10 |
| Netconfig plumbing: `src/netconfig.c` + `netconfig-commit.c`, `src/ip-pool.c`, `src/resolve.c`, `src/ofono.c`, `src/simauth.c`/`simutil.c` | P4 |
| Rest of clone: `client/` 219,955 B (iwctl), `monitor/` 264,380 B (iwmon), `unit/` 474,302 B, `tools/` 170,474 B, `autotests/`, `wired/`, `doc/`, autotools build | P8 (autotools per-host build) |

## Candidate new patterns

- **candidate P-new: daemon-as-bus-service** — the program's entire
  public surface is a D-Bus service definition; the state model
  exists only as bus objects/properties, so extracting the surface
  means separating the state records from the ABI that carries them.
  (Waves 1–5 stacks were libraries; iwd is the first daemon.)
- **candidate P-new: settings-file record store** — durable records
  (known networks) are individual settings files in a watched
  directory (`storage.c` + `l_settings`), one file per record, with
  the filesystem as the database. Field disposition: records are
  payloads in the one space; the directory-as-database goes with the
  files.

## Disposition

Re-expressed surface, replaced pieces, and every omitted piece by
name: the tables in `iwd-field/README.md`. The ported surface is the
network/station state model and its management operations (known
networks, station state, connect/disconnect intent, scan records);
the D-Bus ABI, EAP/crypto internals, nl80211 machinery, and the
association handshake are omitted by name.
