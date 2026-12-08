"""iwd daemon surface, re-expressed over the shared field layer (v2).

Stock iwd is a D-Bus daemon: `src/station.c` holds a station state
machine over a netdev, `src/knownnetworks.c` holds known-network
records persisted as files under the storage dir, and `src/network.c`
joins the two. All of that state lives here in the ONE holographic
address space instead: networks and stations land as payloads, every
state change is a NEW landing (the old landing still resolves — the
history is the record), and the current state of a record is its
latest landing by landing step. Package logic operates on resolved
payloads only; there is no second store, no settings file, no D-Bus
object tree, no netdev.

What is modelled is the daemon's state surface and management
intent: known-network records, station state, connect/disconnect
intent, and scan-result records. What is NOT modelled (omitted by
name in the README): the D-Bus ABI itself, EAP/crypto internals,
nl80211 socket machinery, and the actual association handshake with
hardware — a "connected" station here is a landed state record, not
a claim that any radio associated with anything.
"""
from __future__ import annotations

import hashlib
import json

from .field_layer import default_space, waveform_bits

# Stock `enum security` (src/common.h): SECURITY_NONE/WEP/PSK/8021X.
SECURITY_TYPES = ("none", "wep", "psk", "8021x")

# Stock `enum station_state` (src/station.h), lowercased in order.
STATION_STATES = (
    "disconnected", "autoconnect_quick", "autoconnect_full",
    "connecting", "connecting_auto", "connected", "disconnecting",
    "roaming", "ft_roaming", "fw_roaming", "netconfig",
)

_NO_NETWORK = "none"  # payload marker for "no network"; zero/null do not exist


def _land(name: str, record: dict) -> str:
    payload = json.dumps(record, sort_keys=True).encode("utf-8")
    return default_space().land(name, payload)


def _records(kind: str) -> list[dict]:
    """All landed records of a kind, oldest first, from resolved payloads."""
    space = default_space()
    out = []
    for address in space.addresses():
        entry = space.entry(address)
        try:
            rec = json.loads(space.resolve(address).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue  # e.g. waveform payloads are phase tracks, not records
        if isinstance(rec, dict) and rec.get("kind") == kind:
            rec["_address"] = address
            rec["_step"] = entry["landing_step"]
            out.append(rec)
    out.sort(key=lambda r: r["_step"])
    return out


def _latest(kind: str, record_id: str) -> dict | None:
    matches = [r for r in _records(kind) if r["record_id"] == record_id]
    return matches[-1] if matches else None


def _public(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if not k.startswith("_")}


# --- known networks -----------------------------------------------------------

def _known_id(ssid: str, security: str) -> str:
    return f"known:{ssid}|{security}"


def add_known_network(ssid: str, security: str = "psk", passphrase=None,
                      hidden: bool = False, auto_connect: bool = True) -> str:
    """Land a known-network record; returns its field address.

    Mirrors stock `struct network_info` + `network_config`
    (src/knownnetworks.h): ssid, security type, hidden and
    autoconnectable flags. A passphrase is never stored: only its
    SHA-256 digest lands (hashlib is the stdlib piece that genuinely
    carries this; the EAP/PSK derivation itself is omitted by name).
    Re-adding the same ssid+security lands a NEW record version; the
    current record is the latest landing.
    """
    if security not in SECURITY_TYPES:
        raise ValueError(f"unknown security type {security!r}")
    if not ssid:
        raise ValueError("ssid must be non-empty")
    record = {
        "kind": "known_network",
        "record_id": _known_id(ssid, security),
        "ssid": ssid,
        "security": security,
        "passphrase_sha256": (
            hashlib.sha256(passphrase.encode("utf-8")).hexdigest()
            if passphrase is not None else "unset"
        ),
        "hidden": bool(hidden),
        "auto_connect": bool(auto_connect),
        "forgotten": False,
    }
    return _land("iwd:known-network", record)


def get_known_network(address: str) -> dict:
    """Resolve one known-network landing by its field address."""
    rec = json.loads(default_space().resolve(address).decode("utf-8"))
    if rec.get("kind") != "known_network":
        raise ValueError(f"address {address} is not a known-network record")
    return rec


def find_known_network(ssid: str, security: str | None = None) -> dict | None:
    """The current (latest, non-forgotten) record for an ssid, or None."""
    cands = [r for r in _records("known_network")
             if r["ssid"] == ssid and not r["forgotten"]
             and (security is None or r["security"] == security)]
    if not cands:
        return None
    latest_by_id = {}
    for r in cands:
        latest_by_id[r["record_id"]] = r  # records are step-ordered
    return _public(list(latest_by_id.values())[-1])


def list_known_networks() -> list[dict]:
    """Current known networks: latest landing per record, forgotten excluded."""
    latest = {}
    for r in _records("known_network"):
        latest[r["record_id"]] = r
    return [_public(r) for r in latest.values() if not r["forgotten"]]


def set_known_network_auto_connect(ssid: str, security: str,
                                   auto_connect: bool) -> str:
    """Land a new version of a known network with a changed flag."""
    cur = _latest("known_network", _known_id(ssid, security))
    if cur is None or cur["forgotten"]:
        raise KeyError(f"no known network {ssid!r}/{security!r}")
    new = _public(cur)
    new["auto_connect"] = bool(auto_connect)
    return _land("iwd:known-network", new)


def forget_known_network(ssid: str, security: str) -> str:
    """Forget a network: a new landing marked forgotten (history kept)."""
    cur = _latest("known_network", _known_id(ssid, security))
    if cur is None:
        raise KeyError(f"no known network {ssid!r}/{security!r}")
    new = _public(cur)
    new["forgotten"] = True
    return _land("iwd:known-network", new)


def check_passphrase(ssid: str, security: str, passphrase: str) -> bool:
    """True iff the passphrase's SHA-256 matches the landed digest."""
    cur = find_known_network(ssid, security)
    if cur is None or cur["passphrase_sha256"] == "unset":
        return False
    digest = hashlib.sha256(passphrase.encode("utf-8")).hexdigest()
    return digest == cur["passphrase_sha256"]


# --- stations -----------------------------------------------------------------

def _station_id(station_id: str) -> str:
    return f"station:{station_id}"


def _station_record(station_id: str, state: str, network_ssid: str,
                    scanning: bool) -> dict:
    return {
        "kind": "station",
        "record_id": _station_id(station_id),
        "station_id": station_id,
        "state": state,
        "connected_network": network_ssid,
        "scanning": bool(scanning),
    }


def create_station(station_id: str) -> str:
    """Land a station in the disconnected state; returns its address."""
    if _latest("station", _station_id(station_id)) is not None:
        raise ValueError(f"station {station_id!r} already exists")
    return _land("iwd:station",
                 _station_record(station_id, "disconnected", _NO_NETWORK, False))


def get_station(station_id: str) -> dict:
    """The station's current record (its latest landing)."""
    cur = _latest("station", _station_id(station_id))
    if cur is None:
        raise KeyError(f"no station {station_id!r}")
    return _public(cur)


def station_history(station_id: str) -> list[dict]:
    """Every landed state of a station, in landing order (the record)."""
    return [_public(r) for r in _records("station")
            if r["record_id"] == _station_id(station_id)]


def set_station_state(station_id: str, state: str) -> str:
    """Land a new station state, carrying the connected network forward."""
    if state not in STATION_STATES:
        raise ValueError(f"unknown station state {state!r}")
    cur = get_station(station_id)
    network = cur["connected_network"] if state not in (
        "disconnected", "autoconnect_quick", "autoconnect_full") else _NO_NETWORK
    return _land("iwd:station", _station_record(
        station_id, state, network, cur["scanning"]))


# --- connect / disconnect intent ----------------------------------------------

def _land_intent(station_id: str, action: str, ssid: str) -> str:
    return _land("iwd:intent", {
        "kind": "intent",
        "record_id": f"intent:{station_id}",
        "station_id": station_id,
        "action": action,
        "ssid": ssid,
    })


def list_intents(station_id: str) -> list[dict]:
    return [_public(r) for r in _records("intent")
            if r["record_id"] == f"intent:{station_id}"]


def connect(station_id: str, ssid: str, security: str | None = None) -> str:
    """Record connect intent and move the station to `connecting`.

    The network must be a current known network (stock iwd connects
    to Network objects backed by known-network records). Returns the
    intent landing's address. No association happens — see module
    docstring.
    """
    if find_known_network(ssid, security) is None:
        raise KeyError(f"no known network for ssid {ssid!r}")
    cur = get_station(station_id)
    if cur["state"] == "connected":
        raise ValueError(f"station {station_id!r} is already connected")
    intent_addr = _land_intent(station_id, "connect", ssid)
    _land("iwd:station", _station_record(station_id, "connecting", ssid,
                                         cur["scanning"]))
    return intent_addr


def complete_connection(station_id: str) -> str:
    """Land the `connected` state for a station in `connecting`."""
    cur = get_station(station_id)
    if cur["state"] != "connecting":
        raise ValueError(
            f"station {station_id!r} is {cur['state']}, not connecting")
    return _land("iwd:station", _station_record(
        station_id, "connected", cur["connected_network"], cur["scanning"]))


def disconnect(station_id: str) -> str:
    """Record disconnect intent and land the `disconnected` state."""
    cur = get_station(station_id)
    intent_addr = _land_intent(station_id, "disconnect",
                               cur["connected_network"])
    _land("iwd:station", _station_record(station_id, "disconnected",
                                         _NO_NETWORK, cur["scanning"]))
    return intent_addr


# --- scan records ---------------------------------------------------------------

def record_scan(station_id: str, results: list[dict]) -> str:
    """Land a scan-result record for a station; returns its address.

    Each result is {ssid, security, signal_strength} — the record
    form of stock's scan BSS list as the daemon surface exposes it.
    No radio scan occurs; this lands the results as given.
    """
    get_station(station_id)  # station must exist
    cleaned = []
    for r in results:
        if r["security"] not in SECURITY_TYPES:
            raise ValueError(f"unknown security type {r['security']!r}")
        cleaned.append({
            "ssid": str(r["ssid"]),
            "security": r["security"],
            "signal_strength": int(r["signal_strength"]),
        })
    return _land("iwd:scan", {
        "kind": "scan",
        "record_id": f"scan:{station_id}",
        "station_id": station_id,
        "results": cleaned,
    })


def get_scan_results(station_id: str) -> list[dict]:
    """The latest scan record's results for a station ([] if none)."""
    cur = _latest("scan", f"scan:{station_id}")
    return list(cur["results"]) if cur is not None else []


# --- the waveform: station flags on the dynamic binary waveform -----------------

def land_station_flags_waveform(station_id: str) -> str:
    """Land the station's boolean flags on the dynamic binary waveform.

    Bits, in order: [connected, scanning, has-known-network-for-current].
    The payload is the phase track itself (layer v2 `land_waveform`);
    there is no static 0/1 record of these flags anywhere.
    """
    cur = get_station(station_id)
    has_known = (
        cur["connected_network"] != _NO_NETWORK
        and find_known_network(cur["connected_network"]) is not None
    )
    bits = [1 if cur["state"] == "connected" else 0,
            1 if cur["scanning"] else 0,
            1 if has_known else 0]
    return default_space().land_waveform(f"iwd:flags:{station_id}", bits)


def read_station_flags_waveform(address: str) -> list[int]:
    """Decode a flags phase track landed by `land_station_flags_waveform`."""
    phases = json.loads(default_space().resolve(address).decode("utf-8"))
    return waveform_bits(phases)
