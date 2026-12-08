"""WireGuard — field conversion.

The protocol surface of WireGuard (peer model, allowed-IPs
cryptokey routing, Noise handshake/session state machine),
re-expressed over Chris Ayotte's field layer v2: peers and sessions
land as payloads in one holographic address space under dynamic
256-bit hash addressing, trust is live agreement via
``verify_address`` (the epoch key IS the dynamic-key trust side —
no stored static key table), and session state rides the dynamic
binary waveform, where zero does not exist.

BLAKE2s is genuinely computed (hashlib carries it). Curve25519 and
ChaCha20-Poly1305 have no stdlib carrier and are omitted by name as
primitives: this build models the protocol state machine and
key-agreement records, with those primitives as the boundary.
See README.md for the replaced/omitted tables and what is NOT
claimed.
"""

from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
)
from .protocol import (
    CONSTRUCTION,
    IDENTIFIER,
    MSG_COOKIE_REPLY,
    MSG_HANDSHAKE_INITIATION,
    MSG_HANDSHAKE_RESPONSE,
    MSG_TRANSPORT_DATA,
    REJECT_AFTER_TIME,
    REKEY_AFTER_TIME,
    Peer,
    Session,
    add_allowed_ip,
    begin_handshake,
    blake2s,
    cookie_mac_key,
    create_peer,
    initial_hash_chain,
    mix_hash,
    needs_cookie_reply,
    resolve_peer,
    route,
    session_age_action,
    source_allowed,
)

__all__ = [
    "COHERENCE_THRESHOLD", "CONSTRUCTION", "FIELD_UNITS_TOTAL",
    "FieldAddressSpace", "IDENTIFIER", "MSG_COOKIE_REPLY",
    "MSG_HANDSHAKE_INITIATION", "MSG_HANDSHAKE_RESPONSE",
    "MSG_TRANSPORT_DATA", "Peer", "REJECT_AFTER_TIME",
    "REKEY_AFTER_TIME", "Session", "add_allowed_ip", "begin_handshake",
    "blake2s", "cookie_mac_key", "create_peer", "initial_hash_chain",
    "mix_hash", "needs_cookie_reply", "resolve_peer", "route",
    "session_age_action", "source_allowed",
]
