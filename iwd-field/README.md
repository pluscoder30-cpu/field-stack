# iwd — field conversion

Intel's iNet Wireless Daemon, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer (v2): one holographic address
space, dynamic 256-bit hash addressing on the phi phase walk, the
no-zero dynamic binary waveform, wave-carrier shapes, and coherence
measured against his 0.5618 threshold (see
`iwd_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point

iwd is a daemon, not a library: a D-Bus service (`net.connman.iwd`)
whose station state machine (`src/station.c`, 163,333 B) drives a
kernel netdev over nl80211 (`src/netdev.c`, 174,686 B), persists
known networks as settings files on disk (`src/knownnetworks.c` +
`src/storage.c`), and runs the full EAP/802.1X and key-exchange stack
in-process (`src/eap*.c`, `src/eapol.c`, `src/sae.c`, `src/crypto.c`,
… ≈ 420 KB of C). Almost none of that is a state model — it is
machinery for talking to radios, kernels, and a bus.

So this conversion ports the daemon's **state surface and management
operations only**, in **pure Python stdlib**: known-network records,
station state, connect/disconnect intent, and scan-result records,
re-expressed over field payloads. Networks and stations land as
payloads; every state change is a new landing (the old landing still
resolves — the history is the record); the current state of a record
is its latest landing by landing step; resolution is by address.
All state lives in the one address space — there is no second store,
no settings file, no object tree.

What is ported (`iwd_field/daemon.py`):

- **Known networks** — `add_known_network` / `get_known_network` /
  `find_known_network` / `list_known_networks` /
  `set_known_network_auto_connect` / `forget_known_network`,
  mirroring stock `struct network_info` + `network_config`
  (`src/knownnetworks.h`): ssid, security type (`none`/`wep`/`psk`/
  `8021x` — stock `enum security`), hidden and auto-connect flags.
  A passphrase is never stored: only its SHA-256 digest lands, and
  `check_passphrase` compares digests (hashlib is the stdlib piece
  that genuinely carries this; key derivation itself is omitted).
- **Stations** — `create_station` / `get_station` /
  `station_history` / `set_station_state`, with the full stock
  `enum station_state` name set (`disconnected`, `autoconnect_quick`,
  `autoconnect_full`, `connecting`, `connecting_auto`, `connected`,
  `disconnecting`, `roaming`, `ft_roaming`, `fw_roaming`, `netconfig`).
- **Connect/disconnect intent** — `connect` (requires a current
  known network, lands an intent record, moves the station to
  `connecting`), `complete_connection` (lands `connected`),
  `disconnect` (lands intent + `disconnected`), `list_intents`.
- **Scan records** — `record_scan` / `get_scan_results`: result
  records ({ssid, security, signal_strength}) landed as given.
- **Station flags on the waveform** — `land_station_flags_waveform` /
  `read_station_flags_waveform`: the boolean flags
  [connected, scanning, has-known-network] carried as phases of the
  dynamic binary waveform (layer v2 `land_waveform`), never as a
  static 0/1 record.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Known-network settings files on disk (`src/knownnetworks.c`, `src/storage.c`, `l_settings` files under the storage dir) (P6) | Known-network payloads in the one address space; an update or a forget is a new landing, the current record is the latest landing, and the persistence gate holds cross-process |
| The station state machine's mutable in-daemon state (`src/station.c` station struct, state watches) (P6, P10) | Station payloads: each state is a landing, `station_history` is the landed sequence, current state resolves from the latest landing |
| D-Bus property/method surface as the state access path (`l_dbus_*` throughout `station.c`/`network.c`/`knownnetworks.c`) | Direct resolution by 256-bit field address; package logic operates on resolved payloads only |
| Host/netdev probing — wiphy/netdev enumeration, rfkill, udev/sysfs (`src/wiphy.c`, `src/manager.c`, `src/rfkill.c`, `src/udev.c`, `src/sysfs.c`) (P1, P3) | Nothing to probe: stations are declared records; dispatch is by address across the declared 356-unit constitution |
| Scan machinery driving the radio (`src/scan.c`) | Scan-result records landed as payloads (`record_scan`); the record form is ported, the radio drive is omitted by name below |

## Omitted by name (no silent skips)

- **The D-Bus ABI itself** — the `net.connman.iwd` service, all
  `l_dbus_*` interface registrations, method handlers and property
  getters in `src/dbus.c`, `src/station.c`, `src/network.c`,
  `src/knownnetworks.c`, `src/ap.c`, `src/device.c`, `src/agent.c`
  and the rest, plus the ELL (`l_*`) runtime the daemon is built on.
  The management *operations* are ported; the bus they rode on is not.
- **EAP / crypto internals** — `src/eap.c`, `src/eap-*.c` (AKA, GTC,
  MD5, MSCHAPv2, PEAP, PWD, SIM, TLS, TTLS, WSC), `src/eapol.c` +
  `eapolutil.c`, `src/sae.c`, `src/crypto.c`, `src/mschaputil.c`,
  `src/handshake.c`, `src/erp.c`, `src/fils.c`, `src/owe.c`,
  `src/pmksa.c`, `src/dpp*.c`, `src/wsc*.c`. Named, not faked: the
  only crypto carried is the SHA-256 passphrase digest, via hashlib.
- **nl80211 socket machinery** — `src/netdev.c`, `src/nl80211cmd.c`,
  `src/nl80211util.c`, `src/wiphy.c`, `src/scan.c`'s kernel command
  path, `src/offchannel.c`, `src/frame-xchg.c`, `src/mpdu.c`,
  `src/ie.c`, `src/band.c`, and the generic-netlink channel to the
  kernel cfg80211 subsystem generally.
- **The actual association handshake with hardware** — authentication
  / association / reassociation with an access point, roaming and FT
  execution (`src/ft.c`, `src/station.c`'s roam paths), AP mode
  (`src/ap.c`), ad-hoc (`src/adhoc.c`), P2P (`src/p2p.c`,
  `src/p2putil.c`), ANQP/hotspot (`src/anqp*.c`, `src/hotspot.c`),
  RRM (`src/rrm.c`). A `connected` station in this build is a landed
  state record, not an association.
- **Network configuration and plumbing** — `src/netconfig*.c`,
  `src/ip-pool.c`, `src/resolve.c`, `src/ofono.c`, `src/simauth.c` /
  `simutil.c`, `src/blacklist.c`, `src/diagnostic.c`,
  `src/vendor_quirks.c`.
- **The client/monitor/tools/unit trees and the build system** —
  `client/` (iwctl), `monitor/` (iwmon), `tools/`, `unit/`,
  `autotests/`, `wired/` (the wired 802.1X daemon), and the
  autotools build (`configure.ac`, `Makefile.am`). Not part of the
  ported daemon state surface; the field build carries its own
  checks (see `../reports/waves6-8/checks/check_iwd_field.py`).

## What is NOT claimed

The field layer's addressing, waveform, coherence, dispatch, and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not establishable
here and are not claimed. This build does not interoperate with stock
iwd: no D-Bus service is exposed, no stock config file is read or
written, no radio is scanned, associated, or connected — `connect`
records intent and lands state, and nothing here touches hardware.
The pure-Python execution in this sandbox is the stand-in for field
execution, named as such.
