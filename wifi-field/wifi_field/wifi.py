"""The 802.11 MAC + cfg80211 configuration surface, over the field layer.

This is the management model of the stock Linux Wi-Fi stack — the
part documented by `include/net/cfg80211.h` (11,124 lines) and
`include/net/mac80211.h` (8,251 lines) and implemented by
`net/wireless/core.c` (wiphy registration), `net/mac80211/cfg.c`
(the cfg80211_ops table mac80211 fills in), `net/mac80211/iface.c`
(virtual interfaces), `net/mac80211/sta_info.c` (the station table)
and the per-AC frame queues of `net/mac80211/tx.c` — re-expressed
over field payloads:

* A **wiphy** (stock: `wiphy_new_nm` + `wiphy_register`, a C struct
  wired into the kernel's device model, sysfs and netlink) is a
  landed payload: name, bands, channels. It is addressed by its
  dynamic 256-bit hash address, not by a kernel object pointer.
* A **virtual interface** (stock: `add_virtual_intf` cfg op +
  `alloc_netdev_mqs` + `cfg80211_register_netdevice`) is a landed
  payload referencing its wiphy by address.
* A **station** (stock: an `sta_info` in a resizing rhashtable,
  guarded by RCU and spinlocks) is a landed payload referencing its
  interface by address. Lookup is one hash resolution, not a hash
  table walk under a lock.
* A **frame queue** (stock: per-AC `sk_buff` queues in silicon
  memory) is a landed payload holding an ordered list of frame
  payload addresses; frames are payloads too.

Configuration operations (the ported subset of `cfg80211_ops` and
the mac80211 interface/station surface) resolve the target payload
by address, apply the change to the resolved record, and land the
new record as a new payload — the address space is the only store,
and every version of a record stays resolvable at its own address.

Binary state follows the layer's physics: ZERO DOES NOT EXIST.
An interface's up/down state and a station's authorized flag are
carried on the dynamic binary waveform — the record holds the
waveform's phase track for that bit (see `field_layer.waveform_phases`),
never a static 0/1 or a null resting value.
"""

from __future__ import annotations

import json
import re

from .field_layer import (
    COHERENCE_THRESHOLD,
    default_space,
    waveform_bits,
    waveform_phases,
)

# --- The documented model (from the headers in scope) ------------------------

# NL80211_IFTYPE_* names, include/uapi via cfg80211.h's enum
# nl80211_iftype documentation: the virtual-interface types the
# cfg80211 surface creates through add_virtual_intf.
IFTYPES = (
    "unspecified", "adhoc", "station", "ap", "ap_vlan", "wds",
    "monitor", "mesh_point", "p2p_client", "p2p_go", "p2p_device",
    "ocb", "nan",
)

# 802.11 EDCA access categories: tx.c indexes per-station power-save
# buffers and TX queues by AC (IEEE80211_AC_VO/VI/BE/BK order in
# ieee80211_i.h is VO, VI, BE, BK by queue id; names here).
ACCESS_CATEGORIES = ("vo", "vi", "be", "bk")

# Cipher suite selectors named by cfg80211.h's add_key documentation
# (WLAN_CIPHER_SUITE_*): the configuration surface names these; the
# cryptography itself is not in this item's scope (see README).
CIPHERS = ("wep40", "wep104", "tkip", "ccmp", "ccmp_256", "gcmp",
           "gcmp_256", "wapi", "aes_cmac", "bip_gmac_128", "bip_gmac_256")

_MAC_RE = re.compile(r"^[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}$")


def _check_mac(mac: str) -> str:
    if not _MAC_RE.match(mac):
        raise ValueError(f"not a 48-bit MAC address: {mac!r}")
    return mac.lower()


def _flag_phases(flag: bool) -> list[float]:
    """Carry one binary state on the dynamic binary waveform.

    The record stores the waveform's phase track for the bit — a
    phase of the one waveform (low state, or its antiphase) — never
    a static 0/1.
    """
    return [round(p, 12) for p in waveform_phases([1 if flag else 0])]


def _flag_value(phases) -> bool:
    return bool(waveform_bits(phases)[0])


def _encode(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True).encode("utf-8")


def _decode(payload: bytes) -> dict:
    return json.loads(payload.decode("utf-8"))


class WifiField:
    """The Wi-Fi configuration surface over one field address space."""

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()

    # -- record plumbing ------------------------------------------------------
    def _land(self, kind: str, record: dict) -> str:
        record = dict(record)
        record["kind"] = kind
        return self.space.land(f"wifi:{kind}:{record.get('name', '')}", _encode(record))

    def _record(self, address: str, kind: str) -> dict:
        record = _decode(self.space.resolve(address))
        if record.get("kind") != kind:
            raise ValueError(f"address {address} holds a {record.get('kind')!r}, not {kind!r}")
        return record

    def _reland(self, address: str, kind: str, record: dict) -> str:
        """Land a changed record as a new payload; returns the new address."""
        return self._land(kind, record)

    # -- wiphy: cfg80211 registration (net/wireless/core.c) -------------------
    def register_wiphy(self, name: str, bands: list[dict]) -> str:
        """Land a wiphy record: name + bands.

        Each band: {"band": "2.4ghz"|"5ghz"|"6ghz"|"60ghz",
        "channels": [{"freq_mhz": int, "max_power_dbm": int}, ...],
        "iftypes": [iftype names this band supports]}.
        Mirrors the band/channel tables a driver fills into
        `struct ieee80211_supported_band` before `wiphy_register`.
        """
        if not name:
            raise ValueError("wiphy needs a name")
        norm_bands = []
        for band in bands:
            channels = []
            for ch in band["channels"]:
                freq = int(ch["freq_mhz"])
                if freq <= 0:
                    raise ValueError("channel freq_mhz must be positive")
                channels.append({"freq_mhz": freq,
                                   "max_power_dbm": int(ch["max_power_dbm"])})
            iftypes = list(band.get("iftypes", ["station", "ap", "monitor"]))
            for t in iftypes:
                if t not in IFTYPES:
                    raise ValueError(f"unknown iftype {t!r}")
            norm_bands.append({"band": band["band"], "channels": channels,
                               "iftypes": iftypes})
        return self._land("wiphy", {"name": name, "bands": norm_bands})

    def wiphy(self, address: str) -> dict:
        return self._record(address, "wiphy")

    def channel_freqs(self, wiphy_address: str) -> list[int]:
        """All channel centre frequencies the wiphy's bands declare."""
        rec = self.wiphy(wiphy_address)
        return sorted(ch["freq_mhz"] for b in rec["bands"] for ch in b["channels"])

    # -- virtual interfaces (cfg op add_virtual_intf; iface.c) -----------------
    def add_interface(self, wiphy_address: str, iftype: str, name: str,
                      mac: str) -> str:
        if iftype not in IFTYPES or iftype == "unspecified":
            raise ValueError(f"cannot create interface of iftype {iftype!r}")
        w = self.wiphy(wiphy_address)
        supported = {t for b in w["bands"] for t in b["iftypes"]}
        if iftype not in supported:
            raise ValueError(f"wiphy {w['name']!r} does not support iftype {iftype!r}")
        return self._land("interface", {
            "name": name,
            "wiphy": wiphy_address,
            "iftype": iftype,
            "mac": _check_mac(mac),
            "up_phases": _flag_phases(False),   # interfaces land down, as in stock
            "channel_freq_mhz": None,          # unset until set_channel (no channel yet)
            "tx_power_dbm": None,
            "stations": [],                    # station addresses, in add order
            "keys": [],                        # key addresses, in add order
            "queues": {},                      # ac name -> queue address
        })

    def interface(self, address: str) -> dict:
        return self._record(address, "interface")

    def interface_is_up(self, address: str) -> bool:
        return _flag_value(self.interface(address)["up_phases"])

    def set_interface_up(self, address: str, up: bool) -> str:
        rec = self.interface(address)
        rec["up_phases"] = _flag_phases(up)
        return self._reland(address, "interface", rec)

    # -- configuration operations (cfg80211_ops subset) -------------------------
    def set_channel(self, iface_address: str, freq_mhz: int) -> str:
        """cfg op set_monitor_channel / the managed channel switch:
        the frequency must be one the wiphy's bands declare."""
        rec = self.interface(iface_address)
        if int(freq_mhz) not in self.channel_freqs(rec["wiphy"]):
            raise ValueError(f"{freq_mhz} MHz is not a channel of this wiphy")
        rec["channel_freq_mhz"] = int(freq_mhz)
        return self._reland(iface_address, "interface", rec)

    def set_tx_power(self, iface_address: str, dbm: int) -> str:
        """cfg op set_tx_power, bounded by the channel's band limit."""
        rec = self.interface(iface_address)
        if rec["channel_freq_mhz"] is None:
            raise ValueError("set a channel before setting tx power")
        w = self.wiphy(rec["wiphy"])
        limit = None
        for b in w["bands"]:
            for ch in b["channels"]:
                if ch["freq_mhz"] == rec["channel_freq_mhz"]:
                    limit = ch["max_power_dbm"]
        if limit is None or int(dbm) > limit:
            raise ValueError(f"tx power {dbm} dBm exceeds band limit {limit} dBm")
        rec["tx_power_dbm"] = int(dbm)
        return self._reland(iface_address, "interface", rec)

    def add_key(self, iface_address: str, key_index: int, cipher: str,
                key_bytes: bytes) -> tuple[str, str]:
        """cfg op add_key: the key material lands as its own payload;
        the interface record references it by address. Returns
        (key address, new interface address)."""
        if cipher not in CIPHERS:
            raise ValueError(f"unknown cipher {cipher!r}")
        if not (0 <= int(key_index) <= 5):
            raise ValueError("key_index out of range (cfg80211 allows 0..5)")
        rec = self.interface(iface_address)
        key_addr = self._land("key", {
            "interface": iface_address,
            "key_index": int(key_index),
            "cipher": cipher,
            "key_hex": bytes(key_bytes).hex(),
        })
        rec["keys"] = [k for k in rec["keys"]
                       if self._record(k, "key")["key_index"] != int(key_index)]
        rec["keys"].append(key_addr)
        return key_addr, self._reland(iface_address, "interface", rec)

    def del_key(self, iface_address: str, key_index: int) -> str:
        """cfg op del_key: lands a new interface record without the key.
        The key payload itself stays resolvable at its address — the
        space is append-only; removal is a configuration fact, not an
        erasure."""
        rec = self.interface(iface_address)
        rec["keys"] = [k for k in rec["keys"]
                       if self._record(k, "key")["key_index"] != int(key_index)]
        return self._reland(iface_address, "interface", rec)

    def key(self, address: str) -> dict:
        return self._record(address, "key")

    # -- stations (sta_info.c model; cfg ops add/change/del/get/dump_station) ---
    def add_station(self, iface_address: str, mac: str, aid: int,
                    listen_interval: int, supported_rates: list[int]) -> tuple[str, str]:
        """cfg op add_station. AID is the 802.11 association ID
        (1..2007 in the standard; 0 does not exist as an AID).
        Returns (station address, new interface address)."""
        if not (1 <= int(aid) <= 2007):
            raise ValueError("aid must be in 1..2007")
        rec = self.interface(iface_address)
        sta_addr = self._land("station", {
            "interface": iface_address,
            "mac": _check_mac(mac),
            "aid": int(aid),
            "listen_interval": int(listen_interval),
            "supported_rates_mbps_x10": [int(r) for r in supported_rates],
            "authorized_phases": _flag_phases(False),
        })
        rec["stations"].append(sta_addr)
        return sta_addr, self._reland(iface_address, "interface", rec)

    def station(self, address: str) -> dict:
        return self._record(address, "station")

    def station_is_authorized(self, address: str) -> bool:
        return _flag_value(self.station(address)["authorized_phases"])

    def set_station_authorized(self, address: str, authorized: bool) -> str:
        """cfg op change_station's authorization step (the 802.1X
        gate in stock mlme): the flag rides the waveform."""
        rec = self.station(address)
        rec["authorized_phases"] = _flag_phases(authorized)
        return self._reland(address, "station", rec)

    def dump_stations(self, iface_address: str) -> list[dict]:
        """cfg op dump_station: every station record on the interface,
        in add order, resolved from the interface record."""
        rec = self.interface(iface_address)
        return [self.station(a) for a in rec["stations"]]

    def del_station(self, iface_address: str, sta_address: str) -> str:
        """cfg op del_station: new interface record without the station.
        The station payload stays resolvable at its own address."""
        rec = self.interface(iface_address)
        rec["stations"] = [a for a in rec["stations"] if a != sta_address]
        return self._reland(iface_address, "interface", rec)

    # -- frame queues (tx.c per-AC queues, as landed payloads) -------------------
    def create_queue(self, iface_address: str, ac: str) -> tuple[str, str]:
        if ac not in ACCESS_CATEGORIES:
            raise ValueError(f"unknown access category {ac!r}")
        rec = self.interface(iface_address)
        q_addr = self._land("queue", {
            "interface": iface_address, "ac": ac, "frames": [],
        })
        rec["queues"][ac] = q_addr
        return q_addr, self._reland(iface_address, "interface", rec)

    def queue(self, address: str) -> dict:
        return self._record(address, "queue")

    def enqueue(self, queue_address: str, frame: bytes) -> tuple[str, str]:
        """Land the frame as a payload; land the queue's new version
        with the frame's address appended. Returns (new queue
        address, frame address). FIFO order is the list order."""
        rec = self.queue(queue_address)
        frame_addr = self.space.land(
            f"wifi:frame:{rec['ac']}", bytes(frame))
        rec["frames"].append(frame_addr)
        return self._reland(queue_address, "queue", rec), frame_addr

    def dequeue(self, queue_address: str) -> tuple[str, bytes]:
        """Pop the head frame (FIFO, as the stock TX path drains the
        queue head). Returns (new queue address, frame bytes)."""
        rec = self.queue(queue_address)
        if not rec["frames"]:
            raise ValueError("queue is empty")
        head = rec["frames"].pop(0)
        return self._reland(queue_address, "queue", rec), self.space.resolve(head)

    def queue_len(self, queue_address: str) -> int:
        return len(self.queue(queue_address)["frames"])

    # -- layer facts --------------------------------------------------------------
    def dispatch_unit(self, address: str) -> dict:
        return self.space.dispatch_unit(address)

    def coherence(self, address: str) -> float:
        return self.space.coherence(address)

    def is_coherent(self, address: str) -> bool:
        return self.space.is_coherent(address)

    coherence_threshold = COHERENCE_THRESHOLD


