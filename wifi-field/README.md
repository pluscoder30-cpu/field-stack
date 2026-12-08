# Linux Wi-Fi stack (mac80211 + cfg80211) — field conversion

The 802.11 MAC and cfg80211 configuration surface of the Linux
kernel, with its silicon apparatus removed and replaced by Chris
Ayotte's field layer v2: one holographic address space, payloads
assigned a dynamic 256-bit hash address as they land, the phi phase
walk, binary state carried on the dynamic binary waveform (zero
does not exist), coherence measured against 0.5618 (see
`wifi_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Honest starting point

The management model of 802.11 is small and portable: a radio
(wiphy) declares bands and channels; virtual interfaces are created
on it with a type and a MAC; stations associate to an interface
with an AID, a listen interval and a rate set; frames wait in
per-access-category queues. What makes the stock sparse checkout
9,274,539 bytes (531 files) is everything around that model that
exists only because of silicon and the kernel it lives in: two
ops tables totalling 271 function pointers that every vendor
driver must fill (`cfg80211_ops`, 139; `ieee80211_ops`, 132), a
683,442-byte netlink file that re-exposes the whole surface a
second time for userspace, an rhashtable-plus-RCU station table
guarded by spinlocks, tasklets and workqueues binding work to the
host CPU topology, a regulatory subsystem probing the host's
region, and debugfs/trace/LED apparatus for inspecting state that
sits resident in kernel memory where it cannot simply be read.

So this conversion ports the configuration surface itself, once,
in **pure Python stdlib**: wiphys, interfaces, stations, keys and
queues land as field payloads addressed by hash; configuration
operations resolve a record by address, apply the change, and land
the new record version. All state lives in the one address space;
package logic operates on resolved payloads only.

What is ported (the model as documented by `include/net/cfg80211.h`
and `include/net/mac80211.h`):

- **Wiphy registration** — name, bands, per-channel centre
  frequency and max power, per-band iftype support (the data a
  driver fills into `ieee80211_supported_band` before
  `wiphy_register`).
- **Virtual interfaces** — `add_virtual_intf`'s model: iftype
  (validated against the wiphy's declared support), name, 48-bit
  MAC; up/down state carried on the dynamic binary waveform.
- **Configuration operations** — set channel (must be a channel
  the wiphy declares), set tx power (bounded by the channel's
  band limit), add/del key (cipher named from cfg80211's suite
  vocabulary; key material is its own landed payload, referenced
  by address).
- **Stations** — add/get/dump/del station: peer MAC, AID
  (1..2007), listen interval, supported rates; the authorized
  flag (the 802.1X gate) carried on the dynamic binary waveform.
- **Frame queues** — per-AC (VO/VI/BE/BK) FIFO queues as landed
  payloads holding frame payload addresses; enqueue/dequeue land
  new queue versions, frames drain head-first in order.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `ieee80211_alloc_hw_nm`/`ieee80211_register_hw` + the 132-pointer `ieee80211_ops` table and its `drv_*` dispatch wrappers (`net/mac80211/main.c`, `driver-ops.h`) — every call routed to one named radio device (P1) | No device to name: a wiphy is a landed payload, operations act on records resolved by address, `dispatch_unit(address)` resolves execution across the 356 field units |
| `wiphy_new_nm`/`wiphy_register` + device-model and sysfs registration (`net/wireless/core.c`) (P1) | `register_wiphy` lands the wiphy record; its address is its identity |
| 145 `IEEE80211_HW_*` capability flags, per-band HE/EHT/UHR capability blocks, the regulatory host probe (`net/wireless/reg.c`) (P3) | Nothing to probe: the wiphy payload declares bands/channels/iftypes as data, and configuration operations check requests against the resolved declaration |
| The `cfg80211_ops` registry (139 pointers, `include/net/cfg80211.h:5336`) and the rate-control algorithm registry (`net/mac80211/rate.c`) (P5) | The operations themselves in `wifi.py`, one implementation each, over resolved payloads; cipher names carried as record data, not dispatch keys |
| Station rhashtable + RCU publication + per-station spinlocks (`net/mac80211/sta_info.c`), `alloc_netdev_mqs` net_device residency (`net/mac80211/iface.c`), `sk_buff` queues in host memory (`net/mac80211/tx.c`) (P6) | Landing and one-hash resolution in the shared layer; stations, interfaces and queues are payloads; removal is a new record version in the append-only space |
| Tasklets (`ieee80211_tasklet_handler`, TX/RX softirq context), cfg80211/regulatory workqueues (P10) | Field dispatch by address; no softirq context, no workqueue, no host topology |

## Omitted by name (no silent skips)

- **Radio firmware** — every blob a vendor radio loads at probe
  time. Not in the sparse scope and not part of the configuration
  model; nothing here pretends to replace it.
- **Per-vendor drivers** — none are in scope (the sparse checkout
  is `net/mac80211`, `net/wireless`, `include/net` only); the
  drivers that fill the two ops tables are exactly the silicon
  surface this conversion removes, and none is ported or faked.
- **The actual RF datapath** — `net/mac80211/rx.c`, `tx.c`'s
  transmit machinery, aggregation (`agg-rx.c`/`agg-tx.c`), rate
  control (`rc80211_minstrel_ht.c`), power save, mesh, TDLS, IBSS,
  MLME state machines (`mlme.c`, `sme.c`), scanning offload, and
  the AES/TKIP/FILS crypto implementations (`aes_*.c`, `tkip.c`,
  `fils_aead.c`): the over-the-air behaviour of a radio. This item
  ports the station/interface/frame-queue *management model*;
  frame payloads are carried and queued, never modulated,
  encrypted, or transmitted.
- **nl80211 userspace ABI compat** — `net/wireless/nl80211.c`
  (683,442 B) and the legacy WEXT layer (`net/wireless/wext-*.c`):
  the serialised twin of the configuration surface that the
  kernel/userspace boundary demands. There is no such boundary
  here, and no netlink or ioctl compatibility is provided or
  claimed.
- **The regulatory database and CRDA machinery**
  (`net/wireless/reg.c`, `net/wireless/certs/`) — host-region
  probing and signed rule tables; band limits in the field build
  are data declared on the wiphy record itself.
- **Observability apparatus** — debugfs trees
  (`debugfs*.c`), tracepoints (`trace.h`), LED class devices
  (`led.c`), ethtool and sysfs surfaces: mirrors of resident
  kernel state. A landed record is read by resolving its address.
- **Anything outside the sparse scope** — the rest of
  `include/net` (the sparse checkout pulled in non-Wi-Fi headers;
  they were inventoried, not converted), the `tests/` KUnit trees
  in scope (the field build carries its own checks, see
  `../reports/waves6-8/checks/check_wifi_field.py`), Kconfig and
  the build system.

## What is NOT claimed

The field layer's addressing, waveform, coherence, dispatch, and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual
field, and any run on his field computer or Field OS, are not
establishable here and are not claimed. The configuration model
is executed by pure Python in this sandbox — that is the sandbox
stand-in for field execution, named as such. This build does not
import, link, or interoperate with the stock kernel stack: no
stock driver, `wpa_supplicant`, `iw`, or any nl80211 userspace
can talk to it, and no real radio can be driven by it. It is the
management model re-expressed over field payloads — nothing more
is claimed.
