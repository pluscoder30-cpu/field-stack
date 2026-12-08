"""dnsmasq state model, field-converted.

Ports only the state model: cached DNS answers and DHCP leases as
landed payloads in one holographic address space. A DNS answer IS a
resolution in stock dnsmasq (a name resolves to a record); here that
rhyme is literal and is not oversold — a cached record is landed
once and later resolved by its 256-bit field address, and a name
lookup resolves through a landed index payload to that address.
No sockets, no event loop, no wire packets are ported.
"""
from __future__ import annotations
import json
from .field_layer import default_space, waveform_bits, waveform_phases

def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode())
def _get(space, addr):
    return json.loads(space.resolve(addr).decode())

class DnsCache:
    """Cache of answers. Index is itself a landed payload; this
    object holds only the current index address."""
    def __init__(self, space=None):
        self.space = space or default_space()
        self.index_address = _land(self.space, "dnsmasq:index", {"kind":"index","entries":{}})
    @classmethod
    def from_index_address(cls, addr, space=None):
        o = cls.__new__(cls); o.space = space or default_space(); o.index_address = addr; return o
    def _index(self): return _get(self.space, self.index_address)
    def put(self, name, qtype, rdata, ttl):
        if ttl < 1: raise ValueError("ttl must be >=1 (no zero ttl in the field model)")
        rec = {"kind":"answer","name":name.lower(),"qtype":qtype.upper(),"rdata":rdata,"ttl":int(ttl)}
        addr = _land(self.space, f"dns:{name.lower()}:{qtype.upper()}", rec)
        idx = self._index(); idx["entries"][f"{name.lower()}|{qtype.upper()}"] = addr
        self.index_address = _land(self.space, "dnsmasq:index", idx)
        return addr
    def address_of(self, name, qtype):
        return self._index()["entries"].get(f"{name.lower()}|{qtype.upper()}")
    def lookup(self, name, qtype):
        a = self.address_of(name, qtype)
        return None if a is None else _get(self.space, a)
    def resolve_name(self, name, qtype="A"):
        rec = self.lookup(name, qtype)
        return None if rec is None else rec["rdata"]
    def __len__(self): return len(self._index()["entries"])

class LeasePool:
    """DHCP lease state: allocation, renewal, release as landed records.
    Release lands a new record whose state is 'released' — there is
    no deletion and no null resting value."""
    def __init__(self, addresses, lease_time=3600, space=None):
        if not addresses: raise ValueError("pool needs at least one address")
        self.space = space or default_space(); self.lease_time = int(lease_time)
        self.index_address = _land(self.space, "dnsmasq:lease-index",
            {"kind":"lease-index","pool":list(addresses),"by_mac":{},"by_ip":{}})
    @classmethod
    def from_index_address(cls, addr, lease_time=3600, space=None):
        o = cls.__new__(cls); o.space = space or default_space(); o.index_address = addr; o.lease_time = int(lease_time); return o
    def _index(self): return _get(self.space, self.index_address)
    def _save(self, idx): self.index_address = _land(self.space, "dnsmasq:lease-index", idx)
    def allocate(self, mac, hostname):
        idx = self._index()
        if mac in idx["by_mac"]:
            cur = _get(self.space, idx["by_mac"][mac])
            if cur["state"] == "active": return cur
        used = {ip for ip, a in idx["by_ip"].items() if _get(self.space, a)["state"] == "active"}
        free = [ip for ip in idx["pool"] if ip not in used]
        if not free: raise ValueError("pool exhausted")
        ip = free[0]
        lease = {"kind":"lease","mac":mac,"hostname":hostname,"ip":ip,"state":"active","lease_time":self.lease_time,"renewals":1}
        addr = _land(self.space, f"lease:{mac}", lease)
        idx["by_mac"][mac] = addr; idx["by_ip"][ip] = addr; self._save(idx); return lease
    def renew(self, mac):
        idx = self._index(); lease = _get(self.space, idx["by_mac"][mac])
        if lease["state"] != "active": raise ValueError("cannot renew a released lease")
        lease = dict(lease); lease["renewals"] += 1
        addr = _land(self.space, f"lease:{mac}", lease); idx["by_mac"][mac] = addr; idx["by_ip"][lease["ip"]] = addr; self._save(idx); return lease
    def release(self, mac):
        idx = self._index(); lease = dict(_get(self.space, idx["by_mac"][mac])); lease["state"] = "released"
        addr = _land(self.space, f"lease:{mac}", lease); idx["by_mac"][mac] = addr; idx["by_ip"][lease["ip"]] = addr; self._save(idx); return lease
    def lookup_mac(self, mac):
        idx = self._index(); a = idx["by_mac"].get(mac); return None if a is None else _get(self.space, a)
    def lookup_ip(self, ip):
        idx = self._index(); a = idx["by_ip"].get(ip); return None if a is None else _get(self.space, a)
    def active_count(self):
        idx = self._index(); return sum(1 for a in idx["by_mac"].values() if _get(self.space, a)["state"] == "active")

def land_flags(space, name, bits):
    """Land a flag set on the dynamic binary waveform."""
    return space.land_waveform(name, list(bits))
def read_flags(space, address):
    return waveform_bits(json.loads(space.resolve(address).decode()))
