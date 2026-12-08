"""Ethernet field core — net-core devices/queues + phylib link state.

Stock model (pristine linux-eth, read-only): a network device is a
`struct net_device` in kernel memory, its queues are DMA descriptor
rings in silicon memory, a frame is an `sk_buff` — a buffer chained
through memory tiers with head/data/tail pointers — and a PHY is a
chip on an MDIO bus whose registers are polled for link state.

Field model: everything is a payload that lands in the one
holographic address space and resolves by its dynamic 256-bit
address. A device is a landed record. A queue is a landed record
holding frame addresses in order (updates land a new record; the
address returned is the queue's current address). A frame is a
payload with a header (dst, src, ethertype, FCS) plus its bytes —
never a buffer, never chained. PHY link state (up/down, duplex) is
carried on the dynamic binary waveform via the layer's
`waveform_phases`/`waveform_bits` — no static 0/1 resting values.

All state lives in the field address space; logic operates on
resolved payloads only. Pure Python stdlib only.
"""
from __future__ import annotations
import binascii, json, struct
from .field_layer import default_space, waveform_phases, waveform_bits

def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode())
def _resolve_obj(space, addr):
    return json.loads(space.resolve(addr).decode())

def _norm_mac(mac):
    parts = mac.split(":")
    if len(parts) != 6 or any(len(p) != 2 for p in parts):
        raise ValueError(f"bad MAC address: {mac!r}")
    bytes(int(p, 16) for p in parts)  # validates hex
    return mac.lower()

# --- devices ---------------------------------------------------------------
class NetDevice:
    def __init__(self, name, mac, mtu=1500, num_queues=1, space=None):
        if num_queues < 1: raise ValueError("num_queues must be >= 1")
        if mtu < 1: raise ValueError("mtu must be positive")
        self._space = space or default_space()
        self.name, self.mac, self.mtu, self.num_queues = name, _norm_mac(mac), int(mtu), int(num_queues)
        rec = {"kind": "net_device", "name": name, "mac": self.mac, "mtu": self.mtu, "num_queues": self.num_queues}
        self.address = _land(self._space, f"netdev:{name}", rec)
    @classmethod
    def from_address(cls, address, space=None):
        sp = space or default_space(); rec = _resolve_obj(sp, address)
        if rec.get("kind") != "net_device": raise ValueError("address is not a net device")
        o = cls.__new__(cls); o._space = sp; o.address = address
        o.name, o.mac, o.mtu, o.num_queues = rec["name"], rec["mac"], rec["mtu"], rec["num_queues"]
        return o
    def record(self): return _resolve_obj(self._space, self.address)
    def dispatch_unit(self): return self._space.dispatch_unit(self.address)

def register_device(name, mac, mtu=1500, num_queues=1, space=None):
    return NetDevice(name, mac, mtu=mtu, num_queues=num_queues, space=space)

# --- frames (the sk_buff counterpart) ---------------------------------------
def fcs(data: bytes) -> int:
    return binascii.crc32(data) & 0xFFFFFFFF

def land_frame(dst, src, ethertype, payload: bytes, space=None):
    """Land a frame: header + payload bytes + FCS over header fields+payload."""
    sp = space or default_space()
    dst, src = _norm_mac(dst), _norm_mac(src)
    if not (0 <= int(ethertype) <= 0xFFFF): raise ValueError("ethertype out of range")
    hdr = {"kind": "frame", "dst": dst, "src": src, "ethertype": int(ethertype)}
    crc_input = f"{dst}:{src}:{int(ethertype)}:".encode() + payload
    hdr["fcs"] = fcs(crc_input)
    hb = json.dumps(hdr, sort_keys=True).encode()
    blob = struct.pack("<Q", len(hb)) + hb + payload
    return sp.land(f"frame:{src}->{dst}", blob)

def resolve_frame(address, space=None):
    sp = space or default_space(); blob = sp.resolve(address)
    (hlen,) = struct.unpack("<Q", blob[:8])
    hdr = json.loads(blob[8:8+hlen].decode()); payload = blob[8+hlen:]
    crc_input = f"{hdr['dst']}:{hdr['src']}:{hdr['ethertype']}:".encode() + payload
    if fcs(crc_input) != hdr["fcs"]: raise ValueError("frame FCS mismatch")
    return hdr, payload

# --- queues ------------------------------------------------------------------
class Queue:
    """A device queue as a landed record of frame addresses (FIFO)."""
    def __init__(self, device: NetDevice, index=0, space=None):
        self._space = space or (device._space if device else default_space())
        if device is not None and not (0 <= index < device.num_queues):
            raise ValueError("queue index out of range for device")
        self.device_name = device.name if device else None
        self.index = int(index)
        rec = {"kind": "queue", "device": self.device_name, "index": self.index, "frames": []}
        self.address = _land(self._space, f"queue:{self.device_name}:{self.index}", rec)
    @classmethod
    def from_address(cls, address, space=None):
        sp = space or default_space(); rec = _resolve_obj(sp, address)
        if rec.get("kind") != "queue": raise ValueError("address is not a queue")
        o = cls.__new__(cls); o._space = sp; o.address = address
        o.device_name, o.index = rec["device"], rec["index"]; return o
    def _frames(self): return list(_resolve_obj(self._space, self.address)["frames"])
    def __len__(self): return len(self._frames())
    def peek(self): 
        f = self._frames(); return f[0] if f else None
    def enqueue(self, frame_address):
        resolve_frame(frame_address, space=self._space)  # validates FCS/kind by resolution
        rec = {"kind": "queue", "device": self.device_name, "index": self.index, "frames": self._frames() + [frame_address]}
        self.address = _land(self._space, f"queue:{self.device_name}:{self.index}", rec)
        return self.address
    def dequeue(self):
        frames = self._frames()
        if not frames: return None
        head, rest = frames[0], frames[1:]
        rec = {"kind": "queue", "device": self.device_name, "index": self.index, "frames": rest}
        self.address = _land(self._space, f"queue:{self.device_name}:{self.index}", rec)
        return head

def transmit(tx_queue: Queue, rx_queue: Queue):
    """Move the head frame from tx queue to rx queue; returns frame address or None."""
    addr = tx_queue.dequeue()
    if addr is None: return None
    rx_queue.enqueue(addr); return addr

# --- PHY link state (phylib counterpart) --------------------------------------
def land_phy(device_name, speed_mbps, duplex_full: bool, link_up: bool, autoneg=True, space=None):
    """Land PHY link state; link/duplex bits ride the dynamic binary waveform."""
    sp = space or default_space()
    bits = [1 if link_up else 0, 1 if duplex_full else 0]
    rec = {"kind": "phy", "device": device_name, "speed_mbps": int(speed_mbps),
           "autoneg": bool(autoneg), "waveform": [round(p, 12) for p in waveform_phases(bits)]}
    return _land(sp, f"phy:{device_name}", rec)

def resolve_phy(address, space=None):
    sp = space or default_space(); rec = _resolve_obj(sp, address)
    if rec.get("kind") != "phy": raise ValueError("address is not a phy record")
    bits = waveform_bits(rec["waveform"])
    return {"device": rec["device"], "speed_mbps": rec["speed_mbps"], "autoneg": rec["autoneg"],
            "link_up": bool(bits[0]), "duplex_full": bool(bits[1])}
