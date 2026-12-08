# Teardown map — Linux Wi-Fi stack (mac80211 + cfg80211)

Pristine source: `linux-wifi/` — sparse checkout of torvalds/linux at
HEAD `36727e33dc6a7655d52370afb22696a0b418d70c`, scope only
`net/mac80211`, `net/wireless`, `include/net`. Read-only inventory
(find/grep/du/cat); never built, imported, or executed.
Before: 9,274,539 bytes / 531 files (mac80211 2,696,010 B;
wireless 1,634,960 B; include/net 3,553,249 B — include/net also
carries non-Wi-Fi headers pulled in by the sparse scope).

The surface this item converts is the management model the headers
document: `include/net/cfg80211.h` (11,124 lines; `struct
cfg80211_ops` at line 5336 carries 139 function pointers) and
`include/net/mac80211.h` (8,251 lines; `struct ieee80211_ops` at
line 4765 carries 132 function pointers), implemented by
`net/mac80211/cfg.c` (6,435 lines), `net/wireless/core.c`,
`net/mac80211/iface.c`, `net/mac80211/sta_info.c` (3,897 lines) and
the queueing in `net/mac80211/tx.c` (6,797 lines).

## Silicon patterns carried (by catalogue number)

### P1 — Device dispatch and placement
The whole stack exists to route calls to one named piece of radio
silicon per machine. `ieee80211_alloc_hw_nm` / `ieee80211_register_hw`
(`net/mac80211/main.c:798,1142`; declared `include/net/mac80211.h:5195,5221`)
bind the MAC to a driver-supplied `ieee80211_ops` table (132
callbacks); every operation then dispatches through the `drv_*`
wrappers in `net/mac80211/driver-ops.h` (186 `ops->` call sites) to
that one device. The wiphy itself is a kernel device object:
`wiphy_new_nm` / `wiphy_register` (`net/wireless/core.c:617,903`)
register it in the device model and sysfs (`wiphy_sysfs_init`,
core.c:2136; the `phy80211` sysfs link, core.c:1756).
**Field disposition:** no device to name. A wiphy is a landed
payload; operations resolve records by address, and
`dispatch_unit(address)` says where an address runs across the 356
units.

### P3 — Runtime host probing and capability detection
The driver declares what its silicon can do and the stack probes and
gates on it: 145 `IEEE80211_HW_*` capability flags in
`include/net/mac80211.h`, per-band capability blocks
(`ieee80211_supported_band` with HE/EHT/UHR iftype capability
getters, cfg80211.h:586,674–734), and the regulatory subsystem
interrogating the host's region (`net/wireless/reg.c`, 118,851 B —
static world regulatory domain at reg.c:233, CRDA/regdb work
requests). Interfaces are then refused or shaped by what the probe
found.
**Field disposition:** nothing to probe. A wiphy payload declares
its bands/channels/iftypes as data; configuration operations check
the request against the resolved declaration (channel in band, tx
power within the band's stated limit). No host is interrogated.

### P5 — Dtype and kernel registries
Behaviour is selected from registries keyed by name: the
`cfg80211_ops` table itself (139 pointers, cfg80211.h:5336) is the
registry every wireless driver must fill; the rate-control registry
in `net/mac80211/rate.c` (`ieee80211_rate_control_register`, rate.c:146;
algorithms such as `rc80211_minstrel_ht.c` selected by name at
rate.c:193); cipher suites keyed by selector in the add_key path.
**Field disposition:** one implementation per operation in
`wifi.py`, operating on resolved payloads. Cipher names are carried
as data in the key record (the configuration surface's vocabulary),
not as a dispatch table to compiled crypto.

### P6 — Local-memory allocators and residency
Everything must be resident in host RAM as kernel objects before it
can be touched, under lock management: the station table is an
rhashtable (`sta_rht_params`, `net/mac80211/sta_info.c:72`) plus an
RCU-published link table (`rcu_assign_pointer`, sta_info.c:625–626)
and per-station spinlocks (`spin_lock_init(&sta->lock)`,
sta_info.c:664); interfaces are net_device allocations
(`alloc_netdev_mqs`, `net/mac80211/iface.c:2326`) registered into
the kernel networking core (`cfg80211_register_netdevice`,
core.c:1763); frames live in `sk_buff` queues in memory
(`skb_queue_tail(&sta->ps_tx_buf[ac])`, `net/mac80211/tx.c:497`).
**Field disposition:** records land in the one address space;
resolution is one hash lookup — no hash table to resize, no RCU, no
locks, no residency. Removal (del_station/del_key) is a new record
version; the space is append-only and the old payload stays
resolvable, which the checks verify.

### P10 — Thread/process topology binding
Work is bound to the host's execution topology: tasklets for TX/RX
softirq context (`ieee80211_tasklet_handler`, main.c:467;
`tasklet_setup` ×3, main.c:1037–1039; `ieee80211_rx_napi` posting to
the tasklet, rx.c:5840–5849), kernel workqueues for cfg80211 and
regulatory events (`queue_work(cfg80211_wq, …)`, core.c:1697;
`schedule_work(&reg_regdb_work)`, reg.c:514).
**Field disposition:** no tasklets, no workqueues, no softirq
context. Work is dispatched by address across the 356 units.

### Candidate P-new: userspace ABI registry as a second, parallel surface
`net/wireless/nl80211.c` is 683,442 bytes — over a third of the
checked-out wireless+mac80211 code — and implements no radio
function at all: it is a netlink command/attribute registry
re-exposing every cfg80211 operation a second time, in a wire
format, for userspace, plus the legacy WEXT compatibility layer
beside it (`net/wireless/wext-*.c`). The configuration surface
exists twice because the kernel/userspace boundary demands a
serialised twin of every operation.
**Field disposition:** omitted by name (see README). In the field
build there is no kernel/userspace boundary to twin across:
callers resolve payloads by address in the one space.

### Candidate P-new: observability apparatus wired into the object model
debugfs trees per wiphy/interface/station (`net/mac80211/debugfs*.c`,
`net/wireless/debugfs.c`), tracepoints (`net/mac80211/trace.h`,
`net/wireless/trace.h` — the `trace_drv_*` calls woven through
driver-ops.h), LED class devices driven off TX/RX activity
(`net/mac80211/led.c:52`), and sysfs links (above, P1) exist so a
human can inspect silicon-resident state that cannot be read
directly.
**Field disposition:** omitted by name. A landed record is read by
resolving its address; there is no hidden resident state to mirror
into a filesystem.

## Not patterns — the portable model that was ported

The station/interface/queue management model itself: wiphy →
virtual interfaces (iftype, MAC, channel, tx power, keys) →
stations (peer MAC, AID 1..2007, listen interval, supported rates,
authorized gate) → per-AC (VO/VI/BE/BK) FIFO frame queues. That
model is data and rules, not silicon, and it is what `wifi.py`
re-expresses over field payloads — with the two binary states in it
(interface up/down, station authorized) carried on the dynamic
binary waveform as phase tracks, never as static 0/1.
