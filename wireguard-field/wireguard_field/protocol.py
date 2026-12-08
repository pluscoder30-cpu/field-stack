"""The WireGuard protocol surface, re-expressed over the field layer.

Stock WireGuard is a Linux kernel module: peers are rows in a kernel
hash table keyed by a static Curve25519 public key, allowed-IPs are a
radix trie consulted on every packet, sessions are kernel structs
holding ratcheted keys, and the handshake (Noise IK) runs in
softirq context against UDP sockets and a net device.

None of that apparatus exists here, because there is no kernel, no
socket, and no static key table in the field model:

* A peer is a payload in the one holographic address space. It lands
  and gets its dynamic 256-bit hash address as it lands
  (``FieldAddressSpace.land``). Peers are resolved by address, never
  looked up in a stored table.
* TRUST IS LIVE AGREEMENT, NOT A STORED KEY. The epoch key of the
  shared layer IS the dynamic-key trust side: it is derived from the
  epoch's phase on the phi walk and stored nowhere. A peer or
  session is trusted exactly when ``verify_address`` re-derives its
  address from its recorded landing phase and the recomputation
  agrees. There is no static key table to consult or to steal.
* Allowed-IPs become routing *records*: each (peer, prefix) pair
  lands as its own payload. Routing a destination is longest-prefix
  matching over the resolved records, and cryptokey routing's second
  half — a packet's source must fall inside the sending peer's
  allowed set — is the same match run in reverse.
* The handshake/session state machine (Noise IK message flow,
  cookie reply under load, rekey timers) is modelled as a state
  record carried on the dynamic binary waveform: the state is a
  phase track (``land_waveform``), never a static enum at rest and
  never zero — zero does not exist, and there is no null session.
  Session states advance only along the documented transitions.

CRYPTO BOUNDARY, stated plainly: BLAKE2s is genuinely used where the
protocol uses it (the Noise hash chain, construction/identifier
strings, the cookie MAC key derivation shape, keyed hashing of
handshake transcripts) because ``hashlib`` carries BLAKE2s.
Curve25519 and ChaCha20-Poly1305 have NO Python stdlib carrier and
are OMITTED BY NAME as primitives — this module never fakes a DH
exchange or an AEAD seal. Where the protocol would run them, the
record carries an explicit ``"omitted:Curve25519"`` /
``"omitted:ChaCha20-Poly1305"`` marker: the field build models the
protocol state machine and the key-agreement *records*, with those
named primitives as the boundary. See README.md.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json

from .field_layer import (
    COHERENCE_THRESHOLD,
    FieldAddressSpace,
    default_space,
    waveform_bits,
)

# --- The protocol's own constants (WireGuard whitepaper / source) -------------
# drivers/net/wireguard/noise.c, messages.h, cookie.c in the clone.
CONSTRUCTION = b"Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s"
IDENTIFIER = b"WireGuard v1 zx2c4 Jason@zx2c4.com"
LABEL_MAC1 = b"mac1----"
LABEL_COOKIE = b"cookie--"

MSG_HANDSHAKE_INITIATION = 1
MSG_HANDSHAKE_RESPONSE = 2
MSG_COOKIE_REPLY = 3
MSG_TRANSPORT_DATA = 4

# Rekey / session timers, seconds (whitepaper §6.1; timers.c).
REKEY_AFTER_TIME = 120
REJECT_AFTER_TIME = 180
REKEY_TIMEOUT = 5
KEEPALIVE_TIMEOUT = 10

# Session states on the dynamic binary waveform. The bit patterns are
# carried as phase tracks via land_waveform; there is no state 0 and
# no null session — an unstarted session simply has not landed.
STATE_INITIATION_SENT = [1, 0, 0]      # initiator: initiation landed
STATE_RESPONSE_SENT = [1, 1, 0]       # responder: response landed
STATE_ESTABLISHED = [1, 1, 1]         # both sides hold the session record
STATE_COOKIE_REQUIRED = [1, 0, 1]     # responder demands a cookie reply first
STATE_EXPIRED = [0, 1, 0]             # REJECT_AFTER_TIME passed; rekey required
STATE_REKEYING = [0, 1, 1]            # established, REKEY_AFTER_TIME passed

_STATE_NAMES = {
    tuple(STATE_INITIATION_SENT): "initiation_sent",
    tuple(STATE_RESPONSE_SENT): "response_sent",
    tuple(STATE_ESTABLISHED): "established",
    tuple(STATE_COOKIE_REQUIRED): "cookie_required",
    tuple(STATE_EXPIRED): "expired",
    tuple(STATE_REKEYING): "rekeying",
}

# The documented transitions of the handshake/session state machine.
_TRANSITIONS = {
    "initiation_sent": {"response_received": "established",
                        "cookie_reply_received": "cookie_required",
                        "expired": "expired"},
    "cookie_required": {"initiation_with_cookie": "initiation_sent",
                        "expired": "expired"},
    "response_sent": {"first_data_received": "established",
                      "expired": "expired"},
    "established": {"rekey_due": "rekeying", "expired": "expired"},
    "rekeying": {"response_received": "established", "expired": "expired"},
    "expired": {"new_initiation": "initiation_sent"},
}


def _encode(obj) -> bytes:
    return json.dumps(obj, sort_keys=True).encode("utf-8")


def _decode(payload: bytes):
    return json.loads(payload.decode("utf-8"))


def blake2s(data: bytes, digest_size: int = 32, key: bytes = b"") -> bytes:
    """BLAKE2s as the protocol uses it (hashlib is its stdlib carrier)."""
    return hashlib.blake2s(data, digest_size=digest_size, key=key).digest()


def initial_hash_chain() -> tuple[bytes, bytes]:
    """The Noise hash-chain bootstrap, exactly as the whitepaper §5.2:

    H_0 = BLAKE2s(CONSTRUCTION);  H_1 = BLAKE2s(H_0 || IDENTIFIER).
    Both inputs and the hash are genuinely computed here.
    """
    h0 = blake2s(CONSTRUCTION)
    h1 = blake2s(h0 + IDENTIFIER)
    return h0, h1


def mix_hash(chaining: bytes, data: bytes) -> bytes:
    """One Noise mix step: H = BLAKE2s(H || data)."""
    return blake2s(chaining + data)


def cookie_mac_key(static_pubkey_record: bytes) -> bytes:
    """Cookie MAC key derivation shape: BLAKE2s keyed hash over
    LABEL_COOKIE with the peer's public-key *record bytes*.

    In stock WireGuard the input is the raw Curve25519 static public
    key; Curve25519 is omitted by name here, so the input is the
    landed peer record's bytes — the derivation shape (label +
    BLAKE2s) is the protocol's, the key material is a record.
    """
    return blake2s(LABEL_COOKIE + static_pubkey_record, digest_size=32)


class Peer:
    """A peer as a landed field payload, resolved by address.

    Stock: a row in a kernel hashtable keyed by static public key,
    with a preshared-key field, endpoint sockaddr, and timers.
    Field: the peer record lands once; identity is its dynamic
    address and trust is ``verify_address`` live agreement.
    """

    def __init__(self, space: FieldAddressSpace, address: str, record: dict):
        self._space = space
        self.address = address
        self.record = record

    @property
    def name(self) -> str:
        return self.record["name"]

    def is_trusted(self) -> bool:
        """Live agreement: re-derive this peer's address from its
        recorded landing phase. Nothing stored is trusted."""
        return self._space.verify_address(self.address)

    def coherence(self) -> float:
        return self._space.coherence(self.address)

    def is_coherent(self) -> bool:
        return self._space.is_coherent(self.address)

    def dispatch_unit(self) -> dict:
        return self._space.dispatch_unit(self.address)


def create_peer(name: str, public_key_record: bytes,
                preshared_key_present: bool = False,
                persistent_keepalive: int = 0,
                space: FieldAddressSpace | None = None) -> Peer:
    """Land a peer record. ``public_key_record`` is the peer's key
    *record* bytes (an opaque identifier payload); Curve25519 itself
    is omitted by name — no keypair is generated or claimed."""
    space = space or default_space()
    record = {
        "kind": "peer",
        "name": name,
        # The key record is carried by its BLAKE2s digest, the hash
        # the protocol itself would mix into the handshake transcript.
        "public_key_digest": blake2s(public_key_record).hex(),
        "preshared_key": "present" if preshared_key_present else "absent",
        "persistent_keepalive": persistent_keepalive,
        "curve25519": "omitted:Curve25519",
    }
    address = space.land(f"peer:{name}", _encode(record))
    return Peer(space, address, record)


def resolve_peer(address: str, space: FieldAddressSpace | None = None) -> Peer:
    space = space or default_space()
    return Peer(space, address, _decode(space.resolve(address)))


# --- Allowed-IPs: cryptokey routing as landed records -------------------------

def add_allowed_ip(peer: Peer, prefix: str,
                   space: FieldAddressSpace | None = None) -> str:
    """Land one (peer, prefix) routing record; returns its address."""
    space = space or default_space()
    net = ipaddress.ip_network(prefix)
    record = {
        "kind": "allowed_ip",
        "peer_address": peer.address,
        "peer_name": peer.name,
        "prefix": str(net),
        "prefixlen": net.prefixlen,
        "version": net.version,
    }
    return space.land(f"allowed:{peer.name}:{net}", _encode(record))


def _allowed_records(space: FieldAddressSpace) -> list[dict]:
    out = []
    for addr in space.addresses():
        rec = _decode(space.resolve(addr))
        if isinstance(rec, dict) and rec.get("kind") == "allowed_ip":
            out.append(rec)
    return out


def route(destination: str, space: FieldAddressSpace | None = None) -> dict | None:
    """Cryptokey routing, outbound half: longest-prefix match over
    the resolved allowed-IP records. Returns the winning record, or
    None when no peer's set covers the destination (the stock trie
    drops the packet the same way)."""
    space = space or default_space()
    dest = ipaddress.ip_address(destination)
    best = None
    for rec in _allowed_records(space):
        net = ipaddress.ip_network(rec["prefix"])
        if dest.version == net.version and dest in net:
            if best is None or rec["prefixlen"] > best["prefixlen"]:
                best = rec
    return best


def source_allowed(peer: Peer, source: str,
                   space: FieldAddressSpace | None = None) -> bool:
    """Cryptokey routing, inbound half: a packet from ``peer`` is
    accepted only if its source address falls inside that peer's own
    allowed set (the stock lookup in allowedips.c, reversed)."""
    space = space or default_space()
    src = ipaddress.ip_address(source)
    for rec in _allowed_records(space):
        if rec["peer_address"] != peer.address:
            continue
        net = ipaddress.ip_network(rec["prefix"])
        if src.version == net.version and src in net:
            return True
    return False


# --- Handshake / session state machine over the waveform ----------------------

class Session:
    """A session record whose state rides the dynamic binary waveform.

    The state bits land via ``land_waveform`` — a phase track, never
    a resting enum — and the handshake transcript hash is the real
    BLAKE2s Noise chain. Sending/receiving keys are NOT derived:
    Curve25519 (DH) and ChaCha20-Poly1305 (AEAD) are omitted by name,
    so an established session record states that boundary instead of
    carrying key material it cannot honestly hold.
    """

    def __init__(self, space: FieldAddressSpace, record_address: str,
                 state_address: str, record: dict):
        self._space = space
        self.address = record_address
        self.state_address = state_address
        self.record = record

    def state_bits(self) -> list[int]:
        phases = _decode(self._space.resolve(self.state_address))
        return waveform_bits([float(p) for p in phases])

    def state_name(self) -> str:
        return _STATE_NAMES[tuple(self.state_bits())]

    def is_trusted(self) -> bool:
        return (self._space.verify_address(self.address)
                and self._space.verify_address(self.state_address))

    def coherence(self) -> float:
        return min(self._space.coherence(self.address),
                   self._space.coherence(self.state_address))

    def transition(self, event: str) -> "Session":
        """Advance along a documented transition; lands a NEW state
        waveform (the old one stays in the space as history — the
        waveform never rewinds). Unknown events raise."""
        current = self.state_name()
        try:
            nxt = _TRANSITIONS[current][event]
        except KeyError:
            raise ValueError(f"no transition {current} --{event}") from None
        bits = [list(k) for k, v in _STATE_NAMES.items() if v == nxt][0]
        new_state = self._space.land_waveform(
            f"session-state:{self.record['session_index']}:{nxt}", bits)
        record = dict(self.record)
        record["last_event"] = event
        new_addr = self._space.land(
            f"session:{self.record['session_index']}", _encode(record))
        return Session(self._space, new_addr, new_state, record)


def begin_handshake(initiator: Peer, responder: Peer, session_index: int,
                    initiator_ephemeral_record: bytes,
                    timestamp: bytes,
                    space: FieldAddressSpace | None = None) -> Session:
    """Model the handshake initiation (message type 1).

    The transcript hash is genuinely the Noise chain: bootstrap,
    then mix in the ephemeral record and the responder's static key
    record digest, as the whitepaper mixes the corresponding keys.
    The DH operations between them (es, ss) and the AEAD seals of
    the static key and timestamp are omitted by name and marked in
    the record — the message *flow* and hash chain are the model.
    """
    space = space or default_space()
    _, chaining = initial_hash_chain()
    chaining = mix_hash(chaining, initiator_ephemeral_record)
    chaining = mix_hash(
        chaining, bytes.fromhex(responder.record["public_key_digest"]))
    record = {
        "kind": "session",
        "session_index": session_index,
        "initiator": initiator.address,
        "responder": responder.address,
        "message_type": MSG_HANDSHAKE_INITIATION,
        "transcript_hash": chaining.hex(),
        "timestamp_digest": blake2s(timestamp).hex(),
        "dh_es": "omitted:Curve25519",
        "dh_ss": "omitted:Curve25519",
        "aead_seals": "omitted:ChaCha20-Poly1305",
        "rekey_after_time": REKEY_AFTER_TIME,
        "reject_after_time": REJECT_AFTER_TIME,
    }
    addr = space.land(f"session:{session_index}", _encode(record))
    state_addr = space.land_waveform(
        f"session-state:{session_index}:initiation_sent",
        STATE_INITIATION_SENT)
    return Session(space, addr, state_addr, record)


def session_age_action(age_seconds: float) -> str:
    """The documented timer ladder (§6.1): before REKEY_AFTER_TIME
    the session carries data; at/after it, rekey; at/after
    REJECT_AFTER_TIME the session is dead and data is refused."""
    if age_seconds < REKEY_AFTER_TIME:
        return "carry_data"
    if age_seconds < REJECT_AFTER_TIME:
        return "rekey"
    return "reject"


def needs_cookie_reply(mac1_valid: bool, under_load: bool) -> bool:
    """Cookie state rule (§5.4.7 / cookie.c): a responder under load
    answers an initiation whose MAC1 is valid but which carries no
    valid cookie with a cookie reply (message type 3) instead of a
    handshake response. Without load, processing proceeds."""
    return bool(mac1_valid and under_load)


__all__ = [
    "CONSTRUCTION", "IDENTIFIER", "LABEL_COOKIE", "LABEL_MAC1",
    "MSG_COOKIE_REPLY", "MSG_HANDSHAKE_INITIATION", "MSG_HANDSHAKE_RESPONSE",
    "MSG_TRANSPORT_DATA", "REJECT_AFTER_TIME", "REKEY_AFTER_TIME",
    "REKEY_TIMEOUT", "KEEPALIVE_TIMEOUT", "COHERENCE_THRESHOLD",
    "STATE_COOKIE_REQUIRED", "STATE_ESTABLISHED", "STATE_EXPIRED",
    "STATE_INITIATION_SENT", "STATE_RESPONSE_SENT", "STATE_REKEYING",
    "Peer", "Session", "add_allowed_ip", "begin_handshake", "blake2s",
    "cookie_mac_key", "create_peer", "initial_hash_chain", "mix_hash",
    "needs_cookie_reply", "resolve_peer", "route", "session_age_action",
    "source_allowed",
]
