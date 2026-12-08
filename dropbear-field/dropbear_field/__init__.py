"""Dropbear SSH — field conversion (wave 6, field layer v2).

The SSH transport/session surface Dropbear documents — connection
state machine, channel model, host-key and auth records, packet
framing — re-expressed over one holographic field address space.
Sessions, peers, channels and keys are landed payloads; trust is
live agreement (`verify_address` + coherence vs 0.5618), never a
stored static host-key table. Crypto primitives with no stdlib
carrier (Curve25519, ChaCha20-Poly1305, AES modes, RSA/DSS/ECDSA/
Ed25519 signing) are omitted by name in the README, not faked;
SHA-256 / HMAC-SHA256 are genuinely carried by hashlib/hmac.
"""
from .ssh import (
    MSG_CHANNEL_CLOSE,
    MSG_CHANNEL_DATA,
    MSG_CHANNEL_EOF,
    MSG_CHANNEL_OPEN,
    MSG_CHANNEL_OPEN_CONFIRMATION,
    MSG_CHANNEL_OPEN_FAILURE,
    MSG_CHANNEL_REQUEST,
    MSG_CHANNEL_WINDOW_ADJUST,
    MSG_DISCONNECT,
    MSG_KEXINIT,
    MSG_NEWKEYS,
    MSG_SERVICE_ACCEPT,
    MSG_SERVICE_REQUEST,
    MSG_USERAUTH_FAILURE,
    MSG_USERAUTH_REQUEST,
    MSG_USERAUTH_SUCCESS,
    SESSION_STATES,
    AuthLog,
    ChannelSet,
    Session,
    accept_peer,
    frame_packet,
    host_key_fingerprint,
    land_host_key,
    packet_mac,
    parse_packet,
    verify_packet_mac,
)
from .field_layer import COHERENCE_THRESHOLD, default_space

__all__ = [
    "SESSION_STATES", "Session", "ChannelSet", "AuthLog",
    "land_host_key", "host_key_fingerprint", "accept_peer",
    "frame_packet", "parse_packet", "packet_mac", "verify_packet_mac",
    "COHERENCE_THRESHOLD", "default_space",
    "MSG_DISCONNECT", "MSG_SERVICE_REQUEST", "MSG_SERVICE_ACCEPT",
    "MSG_KEXINIT", "MSG_NEWKEYS", "MSG_USERAUTH_REQUEST",
    "MSG_USERAUTH_FAILURE", "MSG_USERAUTH_SUCCESS", "MSG_CHANNEL_OPEN",
    "MSG_CHANNEL_OPEN_CONFIRMATION", "MSG_CHANNEL_OPEN_FAILURE",
    "MSG_CHANNEL_WINDOW_ADJUST", "MSG_CHANNEL_DATA", "MSG_CHANNEL_EOF",
    "MSG_CHANNEL_CLOSE", "MSG_CHANNEL_REQUEST",
]
