"""lwIP TCP/IP core surface, field-converted.

Stock lwIP carries every packet as a chain of `struct pbuf` nodes
(`src/core/pbuf.c`, `src/include/lwip/pbuf.h`): each node holds a
pointer into a local RAM/ROM buffer, a `next` pointer, refcounts, and
per-layer header offsets — the zero-copy buffer machinery. Protocol
state (TCP PCBs, DHCP/DNS client state) lives in C structs allocated
from fixed memory pools (`src/core/memp.c`).

Here that machinery is REPLACED, not ported: a packet is ONE landed
payload in the one holographic address space — JSON header record +
raw body bytes — resolved whole by its dynamic 256-bit address.
There are no pbuf chains, no refcounts, no pools. Protocol state
machines advance by landing a NEW state payload; the prior address
stays resolvable (the record), the new address is the current state.
Binary protocol state is carried as waveform phases via the shared
layer (`land_waveform`/`waveform_bits`) where a state is binary.

Ported for real (portable math): the internet checksum
(`src/core/inet_chksum.c`), IPv4/IPv6/UDP/TCP/ICMP header
pack/parse per `src/include/lwip/prot/*.h`, and the TCP, DHCP and
DNS state models per `src/core/tcp*.c`, `src/core/ipv4/dhcp.c`,
`src/core/dns.c`. Pure Python stdlib only.
"""
from __future__ import annotations

import ipaddress
import json
import struct

from .field_layer import default_space, waveform_bits, waveform_phases

# ---------------------------------------------------------------- checksum

def internet_checksum(data: bytes) -> int:
    """RFC 1071 ones-complement checksum (lwIP inet_chksum)."""
    if len(data) % 2:
        data = data + b"\x00"
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) + data[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def _pseudo_header_checksum(src: bytes, dst: bytes, proto: int, segment: bytes, v6: bool = False) -> int:
    if v6:
        pseudo = src + dst + struct.pack("!I3xB", len(segment), proto)
    else:
        pseudo = src + dst + struct.pack("!BBH", 0, proto, len(segment))
    return internet_checksum(pseudo + segment)


# ---------------------------------------------------------------- payload

def _land(name: str, header: dict, body: bytes, space=None) -> str:
    sp = space if space is not None else default_space()
    hj = json.dumps(header, sort_keys=True).encode("utf-8")
    payload = struct.pack("<Q", len(hj)) + hj + body
    return sp.land(name, payload)


def _resolve(address: str, space=None):
    sp = space if space is not None else default_space()
    payload = sp.resolve(address)
    (hlen,) = struct.unpack("<Q", payload[:8])
    header = json.loads(payload[8:8 + hlen].decode("utf-8"))
    return header, payload[8 + hlen:]


class FieldPacket:
    """One packet = one landed payload (header record + body), resolved whole."""

    def __init__(self, address, space=None):
        self.address = address
        self._space = space if space is not None else default_space()
        self.header, self.body = _resolve(address, self._space)

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)


# ---------------------------------------------------------------- IPv4 / IPv6

def build_ipv4(src: str, dst: str, proto: int, body: bytes, ttl: int = 64,
               ident: int = 1, dont_fragment: bool = True, space=None) -> FieldPacket:
    src_b, dst_b = ipaddress.IPv4Address(src).packed, ipaddress.IPv4Address(dst).packed
    total = 20 + len(body)
    flags_frag = 0x4000 if dont_fragment else 0
    hdr = struct.pack("!BBHHHBBH", 0x45, 0, total, ident, flags_frag, ttl, proto, 0) + src_b + dst_b
    cksum = internet_checksum(hdr)
    hdr = struct.pack("!BBHHHBBH", 0x45, 0, total, ident, flags_frag, ttl, proto, cksum) + src_b + dst_b
    header = {"kind": "ipv4", "src": src, "dst": dst, "proto": proto, "ttl": ttl,
              "ident": ident, "total_length": total, "checksum": cksum}
    return FieldPacket(_land("ipv4", header, hdr + body, space), space)


def build_ipv6(src: str, dst: str, next_header: int, body: bytes, hop_limit: int = 64,
               flow_label: int = 0, space=None) -> FieldPacket:
    src_b, dst_b = ipaddress.IPv6Address(src).packed, ipaddress.IPv6Address(dst).packed
    vtf = (6 << 28) | flow_label
    hdr = struct.pack("!IHBB", vtf, len(body), next_header, hop_limit) + src_b + dst_b
    header = {"kind": "ipv6", "src": src, "dst": dst, "next_header": next_header,
              "hop_limit": hop_limit, "payload_length": len(body)}
    return FieldPacket(_land("ipv6", header, hdr + body, space), space)


def parse_ip(packet: FieldPacket) -> dict:
    raw = packet.body
    version = raw[0] >> 4
    if version == 4:
        ihl = (raw[0] & 0x0F) * 4
        total = struct.unpack("!H", raw[2:4])[0]
        ident = struct.unpack("!H", raw[4:6])[0]
        ttl, proto = raw[8], raw[9]
        cksum = struct.unpack("!H", raw[10:12])[0]
        return {"version": 4, "src": str(ipaddress.IPv4Address(raw[12:16])),
                "dst": str(ipaddress.IPv4Address(raw[16:20])), "proto": proto, "ttl": ttl,
                "ident": ident, "total_length": total, "checksum": cksum,
                "checksum_valid": internet_checksum(raw[:ihl]) == 0,
                "payload": raw[ihl:total]}
    if version == 6:
        plen, nxt, hop = struct.unpack("!HBB", raw[4:8])
        return {"version": 6, "src": str(ipaddress.IPv6Address(raw[8:24])),
                "dst": str(ipaddress.IPv6Address(raw[24:40])), "next_header": nxt,
                "hop_limit": hop, "payload_length": plen, "payload": raw[40:40 + plen]}
    raise ValueError(f"unknown IP version {version}")


# ---------------------------------------------------------------- UDP / ICMP

IPPROTO_ICMP, IPPROTO_TCP, IPPROTO_UDP, IPPROTO_ICMPV6 = 1, 6, 17, 58


def build_udp(src: str, dst: str, src_port: int, dst_port: int, body: bytes,
              v6: bool = False, space=None) -> FieldPacket:
    seg = struct.pack("!HHHH", src_port, dst_port, 8 + len(body), 0) + body
    if v6:
        cksum = _pseudo_header_checksum(ipaddress.IPv6Address(src).packed,
                                        ipaddress.IPv6Address(dst).packed, IPPROTO_UDP, seg, True)
    else:
        cksum = _pseudo_header_checksum(ipaddress.IPv4Address(src).packed,
                                        ipaddress.IPv4Address(dst).packed, IPPROTO_UDP, seg)
    if cksum == 0:
        cksum = 0xFFFF  # zero does not exist on the wire for UDP/IPv4 either: 0 sent as all-ones
    seg = struct.pack("!HHHH", src_port, dst_port, 8 + len(body), cksum) + body
    header = {"kind": "udp", "src": src, "dst": dst, "src_port": src_port,
              "dst_port": dst_port, "length": 8 + len(body), "checksum": cksum, "v6": v6}
    return FieldPacket(_land("udp", header, seg, space), space)


def parse_udp(segment: bytes) -> dict:
    sp, dp, length, cksum = struct.unpack("!HHHH", segment[:8])
    return {"src_port": sp, "dst_port": dp, "length": length, "checksum": cksum,
            "payload": segment[8:length]}


def build_icmp(icmp_type: int, code: int, rest: bytes, body: bytes, space=None) -> FieldPacket:
    msg = struct.pack("!BBH", icmp_type, code, 0) + rest + body
    cksum = internet_checksum(msg)
    msg = struct.pack("!BBH", icmp_type, code, cksum) + rest + body
    header = {"kind": "icmp", "type": icmp_type, "code": code, "checksum": cksum}
    return FieldPacket(_land("icmp", header, msg, space), space)


def icmp_echo_request(identifier: int, sequence: int, body: bytes = b"", space=None) -> FieldPacket:
    return build_icmp(8, 0, struct.pack("!HH", identifier, sequence), body, space)


def parse_icmp(msg: bytes) -> dict:
    t, code, cksum = struct.unpack("!BBH", msg[:4])
    return {"type": t, "code": code, "checksum": cksum,
            "checksum_valid": internet_checksum(msg) == 0, "rest": msg[4:8], "payload": msg[8:]}


# ---------------------------------------------------------------- TCP

TCP_STATES = ["CLOSED", "LISTEN", "SYN_SENT", "SYN_RECEIVED", "ESTABLISHED",
              "FIN_WAIT_1", "FIN_WAIT_2", "CLOSE_WAIT", "CLOSING", "LAST_ACK", "TIME_WAIT"]
TCP_FLAGS = {"FIN": 0x01, "SYN": 0x02, "RST": 0x04, "PSH": 0x08, "ACK": 0x10, "URG": 0x20}

# Event -> (from_state, to_state); the lwIP tcp.c state machine, modelled.
_TCP_TRANSITIONS = {
    ("CLOSED", "passive_open"): "LISTEN",
    ("CLOSED", "active_open"): "SYN_SENT",
    ("LISTEN", "syn"): "SYN_RECEIVED",
    ("LISTEN", "close"): "CLOSED",
    ("SYN_SENT", "syn_ack"): "ESTABLISHED",
    ("SYN_SENT", "close"): "CLOSED",
    ("SYN_RECEIVED", "ack"): "ESTABLISHED",
    ("ESTABLISHED", "close"): "FIN_WAIT_1",
    ("ESTABLISHED", "fin"): "CLOSE_WAIT",
    ("FIN_WAIT_1", "ack"): "FIN_WAIT_2",
    ("FIN_WAIT_1", "fin"): "CLOSING",
    ("FIN_WAIT_1", "fin_ack"): "TIME_WAIT",
    ("FIN_WAIT_2", "fin"): "TIME_WAIT",
    ("CLOSE_WAIT", "close"): "LAST_ACK",
    ("CLOSING", "ack"): "TIME_WAIT",
    ("LAST_ACK", "ack"): "CLOSED",
    ("TIME_WAIT", "timeout"): "CLOSED",
}


def build_tcp(src: str, dst: str, src_port: int, dst_port: int, seq: int, ack: int,
              flags, body: bytes = b"", window: int = 65535, v6: bool = False,
              space=None) -> FieldPacket:
    flag_bits = 0
    for f in flags:
        flag_bits |= TCP_FLAGS[f]
    seg = struct.pack("!HHIIHHHH", src_port, dst_port, seq, ack,
                      (5 << 12) | flag_bits, window, 0, 0) + body
    if v6:
        cksum = _pseudo_header_checksum(ipaddress.IPv6Address(src).packed,
                                        ipaddress.IPv6Address(dst).packed, IPPROTO_TCP, seg, True)
    else:
        cksum = _pseudo_header_checksum(ipaddress.IPv4Address(src).packed,
                                        ipaddress.IPv4Address(dst).packed, IPPROTO_TCP, seg)
    seg = struct.pack("!HHIIHHHH", src_port, dst_port, seq, ack,
                      (5 << 12) | flag_bits, window, cksum, 0) + body
    header = {"kind": "tcp", "src": src, "dst": dst, "src_port": src_port, "dst_port": dst_port,
              "seq": seq, "ack": ack, "flags": sorted(flags), "window": window, "checksum": cksum, "v6": v6}
    return FieldPacket(_land("tcp", header, seg, space), space)


def parse_tcp(segment: bytes) -> dict:
    sp, dp, seq, ack, off_flags, window, cksum, _urg = struct.unpack("!HHIIHHHH", segment[:20])
    hlen = (off_flags >> 12) * 4
    bits = off_flags & 0x3F
    return {"src_port": sp, "dst_port": dp, "seq": seq, "ack": ack,
            "flags": sorted(n for n, b in TCP_FLAGS.items() if bits & b),
            "window": window, "checksum": cksum, "payload": segment[hlen:]}


class TcpConnection:
    """TCP state carried as a landed state payload; each event lands a new one."""

    def __init__(self, state: str = "CLOSED", space=None, _address=None):
        self._space = space if space is not None else default_space()
        if _address is not None:
            self.address = _address
            self.state = _resolve(_address, self._space)[0]["tcp_state"]
            return
        if state not in TCP_STATES:
            raise ValueError(f"unknown TCP state {state!r}")
        self.state = state
        self.address = self._land_state(state, prior=None)

    def _land_state(self, state, prior):
        # state index carried on the dynamic binary waveform (state != CLOSED
        # is a binary fact, carried as phases, never a resting 0/1 value)
        bits = [1 if state != "CLOSED" else 0]
        header = {"kind": "tcp_state", "tcp_state": state,
                  "open_waveform": [round(p, 12) for p in waveform_phases(bits)],
                  "prior": prior}
        return _land("tcp_state", header, json.dumps(header).encode("utf-8"), self._space)

    @classmethod
    def from_address(cls, address, space=None):
        return cls(_address=address, space=space)

    def is_open(self) -> bool:
        header, _ = _resolve(self.address, self._space)
        return waveform_bits(header["open_waveform"]) == [1]

    def advance(self, event: str) -> "TcpConnection":
        key = (self.state, event)
        if key not in _TCP_TRANSITIONS:
            raise ValueError(f"no TCP transition {self.state} --{event}-->")
        nxt = _TCP_TRANSITIONS[key]
        new = TcpConnection.__new__(TcpConnection)
        new._space = self._space
        new.state = nxt
        new.address = new._land_state(nxt, prior=self.address)
        return new


# ---------------------------------------------------------------- DHCP / DNS state models

DHCP_STATES = ["INIT", "SELECTING", "REQUESTING", "BOUND", "RENEWING", "REBINDING"]
_DHCP_TRANSITIONS = {
    ("INIT", "discover"): "SELECTING",
    ("SELECTING", "offer"): "REQUESTING",
    ("REQUESTING", "ack"): "BOUND",
    ("BOUND", "t1_expire"): "RENEWING",
    ("RENEWING", "t2_expire"): "REBINDING",
    ("RENEWING", "ack"): "BOUND",
    ("REBINDING", "ack"): "BOUND",
    ("BOUND", "release"): "INIT",
}


class _StateModel:
    _states: list = []
    _transitions: dict = {}
    _kind = "state"

    def __init__(self, state, fields=None, space=None, _address=None):
        self._space = space if space is not None else default_space()
        self.fields = dict(fields or {})
        if _address is not None:
            self.address = _address
            header, _ = _resolve(_address, self._space)
            self.state = header["state"]
            self.fields = header.get("fields", {})
            return
        if state not in self._states:
            raise ValueError(f"unknown {self._kind} state {state!r}")
        self.state = state
        self.address = self._land_state(state, prior=None)

    def _land_state(self, state, prior):
        header = {"kind": self._kind, "state": state, "fields": self.fields, "prior": prior}
        return _land(self._kind, header, json.dumps(header).encode("utf-8"), self._space)

    @classmethod
    def from_address(cls, address, space=None):
        return cls(None, space=space, _address=address)

    def advance(self, event: str, **fields) -> "_StateModel":
        key = (self.state, event)
        if key not in self._transitions:
            raise ValueError(f"no {self._kind} transition {self.state} --{event}-->")
        new = self.__class__.__new__(self.__class__)
        new._space = self._space
        new.fields = {**self.fields, **fields}
        new.state = self._transitions[key]
        new.address = new._land_state(new.state, prior=self.address)
        return new


class DhcpClient(_StateModel):
    _states, _transitions, _kind = DHCP_STATES, _DHCP_TRANSITIONS, "dhcp_state"


DNS_STATES = ["IDLE", "QUERY_SENT", "RESOLVED", "FAILED"]
_DNS_TRANSITIONS = {
    ("IDLE", "query"): "QUERY_SENT",
    ("QUERY_SENT", "response"): "RESOLVED",
    ("QUERY_SENT", "timeout"): "FAILED",
    ("FAILED", "query"): "QUERY_SENT",
    ("RESOLVED", "query"): "QUERY_SENT",
}


class DnsClient(_StateModel):
    _states, _transitions, _kind = DNS_STATES, _DNS_TRANSITIONS, "dns_state"


def build_dns_query(name: str, qtype: int = 1, transaction_id: int = 1, space=None) -> FieldPacket:
    labels = b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\x00"
    query = struct.pack("!HHHHHH", transaction_id, 0x0100, 1, 0, 0, 0) + labels + struct.pack("!HH", qtype, 1)
    header = {"kind": "dns_query", "name": name, "qtype": qtype, "transaction_id": transaction_id}
    return FieldPacket(_land("dns_query", header, query, space), space)


def parse_dns_query(msg: bytes) -> dict:
    tid, _flags, qd = struct.unpack("!HHH", msg[:6])
    labels, i = [], 12
    while msg[i] != 0:
        n = msg[i]
        labels.append(msg[i + 1:i + 1 + n].decode("ascii"))
        i += 1 + n
    qtype, qclass = struct.unpack("!HH", msg[i + 1:i + 5])
    return {"transaction_id": tid, "qdcount": qd, "name": ".".join(labels),
            "qtype": qtype, "qclass": qclass}
