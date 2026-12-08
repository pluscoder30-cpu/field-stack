"""Dropbear's SSH transport/session surface, field-converted.

Stock reference points (pristine clone, read-only): message numbers
in `src/ssh.h`; the connection state held in `struct sshsession`
(`src/session.h`) and driven by `src/common-session.c`; the channel
table `struct Channel` (`src/channel.h`, MAX_CHANNELS 1000 in
`src/sysoptions.h`); host keys as `sign_key` records (`src/signkey.h`);
auth state `struct AuthState` (`src/auth.h`, MAX_AUTH_TRIES 10);
the binary packet protocol framed in `src/packet.c` (uint32 length,
padding-length byte, payload, padding, MAC; RECV_MAX_PAYLOAD_LEN
32768 / TRANS_MAX_PAYLOAD_LEN 16384 in `src/default_options.h`).

Here every one of those is a landed payload in the one field address
space. Objects below hold only the address of their current record;
every state change lands a new record (there is no deletion and no
null resting value — zero does not exist, so sequence steps, channel
indexes and attempt counts all start at 1, a named divergence from
stock's 0-based counters, and one more reason no wire-compat with
stock SSH is claimed).

Trust: a peer is accepted by live agreement — `verify_address`
re-derives its address from the recorded phi-walk phase and
`is_coherent` measures its carrier shape against 0.5618 — not by
lookup in a stored known-hosts table. There is no such table here.
"""
from __future__ import annotations

import base64
import hashlib
import hmac as hmac_mod
import json

from .field_layer import default_space

# --- SSH message numbers (src/ssh.h, verbatim values) ------------------------
MSG_DISCONNECT = 1
MSG_SERVICE_REQUEST = 5
MSG_SERVICE_ACCEPT = 6
MSG_KEXINIT = 20
MSG_NEWKEYS = 21
MSG_KEXDH_INIT = 30
MSG_KEXDH_REPLY = 31
MSG_USERAUTH_REQUEST = 50
MSG_USERAUTH_FAILURE = 51
MSG_USERAUTH_SUCCESS = 52
MSG_GLOBAL_REQUEST = 80
MSG_REQUEST_SUCCESS = 81
MSG_REQUEST_FAILURE = 82
MSG_CHANNEL_OPEN = 90
MSG_CHANNEL_OPEN_CONFIRMATION = 91
MSG_CHANNEL_OPEN_FAILURE = 92
MSG_CHANNEL_WINDOW_ADJUST = 93
MSG_CHANNEL_DATA = 94
MSG_CHANNEL_EXTENDED_DATA = 95
MSG_CHANNEL_EOF = 96
MSG_CHANNEL_CLOSE = 97
MSG_CHANNEL_REQUEST = 98
MSG_CHANNEL_SUCCESS = 99
MSG_CHANNEL_FAILURE = 100

# Stock payload ceilings (src/default_options.h), carried as record limits.
RECV_MAX_PAYLOAD_LEN = 32768
TRANS_MAX_PAYLOAD_LEN = 16384
MAX_AUTH_TRIES = 10          # src/default_options.h
MAX_CHANNELS = 1000          # src/sysoptions.h


def _land(space, name, obj):
    return space.land(name, json.dumps(obj, sort_keys=True).encode())


def _get(space, addr):
    return json.loads(space.resolve(addr).decode())


# --- Packet framing model (src/packet.c) --------------------------------------
def frame_packet(payload: bytes, block_size: int = 8) -> bytes:
    """Frame one SSH binary packet (the framing model, unencrypted).

    Layout, as in stock `encrypt_packet`: uint32 packet_length,
    byte padding_length, payload, padding. packet_length counts
    everything after itself. Padding is at least 4 bytes and brings
    (packet_length + 4) to a multiple of block_size. Padding bytes
    are deterministic here (the phi-walk phase bytes of the shared
    layer are the model's carrier; stock uses random padding — the
    framing *shape* is what is ported, and no wire-compat is
    claimed). The MAC, when used, is appended by the caller via
    `packet_mac` — it is not part of packet_length.
    """
    if not (1 <= len(payload) <= TRANS_MAX_PAYLOAD_LEN):
        raise ValueError("payload length outside the trans ceiling (and never zero)")
    pad_len = block_size - ((len(payload) + 5) % block_size)
    if pad_len < 4:
        pad_len += block_size
    packet_length = 1 + len(payload) + pad_len
    padding = bytes(((i + 1) * 37) % 256 or 1 for i in range(pad_len))
    return packet_length.to_bytes(4, "big") + bytes([pad_len]) + payload + padding


def parse_packet(frame: bytes) -> bytes:
    """Inverse of `frame_packet`: returns the payload, checking shape."""
    if len(frame) < 5:
        raise ValueError("frame too short")
    packet_length = int.from_bytes(frame[:4], "big")
    if packet_length != len(frame) - 4:
        raise ValueError("packet_length does not match the frame")
    pad_len = frame[4]
    if pad_len < 4 or 5 + pad_len > len(frame):
        raise ValueError("bad padding length")
    return frame[5:len(frame) - pad_len]


def packet_mac(mac_key: bytes, sequence_step: int, frame: bytes) -> bytes:
    """HMAC-SHA256 over (sequence step || frame), genuinely carried.

    SSH's MAC input is the packet sequence number followed by the
    (encrypted) packet; the field model carries the sequence as a
    phi-walk step starting at 1 (zero does not exist). hashlib/hmac
    are the stdlib carrier — this piece is real, not modelled.
    """
    if sequence_step < 1:
        raise ValueError("zero does not exist: sequence steps start at 1")
    mac = hmac_mod.new(mac_key, digestmod=hashlib.sha256)
    mac.update(sequence_step.to_bytes(4, "big"))
    mac.update(frame)
    return mac.digest()


def verify_packet_mac(mac_key: bytes, sequence_step: int, frame: bytes, mac: bytes) -> bool:
    return hmac_mod.compare_digest(packet_mac(mac_key, sequence_step, frame), mac)


# --- Host-key records and the dynamic-key trust side ---------------------------
def host_key_fingerprint(public_blob: bytes) -> str:
    """OpenSSH-style SHA256 fingerprint of a host key's public blob."""
    digest = hashlib.sha256(public_blob).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def land_host_key(space, key_type: str, public_blob: bytes) -> str:
    """Land a host-key *record* (src/signkey.h's sign_key, re-expressed).

    Only the public record lands: key type name (e.g. ssh-ed25519 —
    the type is a name here; the signing primitive itself is omitted
    by name in the README) and the public blob. No private key
    material is held anywhere in this build.
    """
    rec = {
        "kind": "host-key",
        "key_type": key_type,
        "public_blob_hex": public_blob.hex(),
        "fingerprint": host_key_fingerprint(public_blob),
    }
    return _land(space, f"hostkey:{key_type}", rec)


def accept_peer(space, host_key_address: str) -> bool:
    """Trust by live agreement, not by a stored host-key table.

    A peer (its host-key record, landed as a payload) is trusted
    when the whole system can recompute its address from the
    recorded phase (`verify_address`) and its carrier shape still
    measures coherent against Chris's 0.5618 threshold. Nothing is
    trusted because it is written down in a table.
    """
    try:
        rec = _get(space, host_key_address)
    except Exception:
        return False
    if rec.get("kind") != "host-key":
        return False
    return bool(space.verify_address(host_key_address)) and bool(space.is_coherent(host_key_address))


# --- Connection state machine (src/common-session.c, re-expressed) -------------
# Stock order: banner exchange -> KEXINIT -> key exchange -> NEWKEYS ->
# service request/accept -> userauth -> session open -> closed.
SESSION_STATES = ("banner", "kexinit", "kex", "newkeys", "service", "auth", "open", "closed")
_TRANSITIONS = {
    "banner": {"kexinit"},
    "kexinit": {"kex"},
    "kex": {"newkeys"},
    "newkeys": {"service"},
    "service": {"auth"},
    "auth": {"open"},
    "open": {"closed", "kexinit"},   # rekey returns an open session to kexinit
    "closed": set(),
}


class Session:
    """One connection. Holds only the address of its current record."""

    def __init__(self, peer: str, space=None):
        self.space = space or default_space()
        self.record_address = _land(self.space, f"session:{peer}", {
            "kind": "session", "peer": peer, "state": "banner",
            "sequence_step": 1, "history": ["banner"],
        })

    @classmethod
    def from_record_address(cls, addr, space=None):
        obj = cls.__new__(cls)
        obj.space = space or default_space()
        obj.record_address = addr
        return obj

    def record(self):
        return _get(self.space, self.record_address)

    @property
    def state(self):
        return self.record()["state"]

    def transition(self, new_state: str):
        rec = self.record()
        if new_state not in _TRANSITIONS[rec["state"]]:
            raise ValueError(f"illegal session transition {rec['state']} -> {new_state}")
        rec = dict(rec)
        rec["state"] = new_state
        rec["history"] = rec["history"] + [new_state]
        rec["sequence_step"] = rec["sequence_step"] + 1
        self.record_address = _land(self.space, f"session:{rec['peer']}", rec)
        return rec

    def next_sequence_step(self):
        """Advance the packet sequence (a phi-walk step; starts at 1)."""
        rec = dict(self.record())
        rec["sequence_step"] = rec["sequence_step"] + 1
        self.record_address = _land(self.space, f"session:{rec['peer']}", rec)
        return rec["sequence_step"]


# --- Auth records (src/auth.h / svr-auth*.c, records only) ----------------------
class AuthLog:
    """Authentication attempts as landed records for one session.

    Records carry the method name and outcome only. The backends
    that would check a password or a signature (PAM, shadow file,
    public-key signature verification) are omitted by name in the
    README — an attempt record states what was presented and whether
    the (external, unported) check passed, as reported to this log.
    Attempts count from 1; MAX_AUTH_TRIES (10) locks the log.
    """

    def __init__(self, session_peer: str, space=None):
        self.space = space or default_space()
        self.index_address = _land(self.space, f"authlog:{session_peer}", {
            "kind": "auth-index", "peer": session_peer, "attempts": [],
        })

    @classmethod
    def from_index_address(cls, addr, space=None):
        obj = cls.__new__(cls)
        obj.space = space or default_space()
        obj.index_address = addr
        return obj

    def _index(self):
        return _get(self.space, self.index_address)

    def record_attempt(self, username: str, method: str, success: bool):
        idx = self._index()
        if len(idx["attempts"]) >= MAX_AUTH_TRIES:
            raise ValueError("auth tries exhausted (MAX_AUTH_TRIES = 10)")
        rec = {
            "kind": "auth-attempt", "peer": idx["peer"], "username": username,
            "method": method, "success": bool(success),
            "attempt_number": len(idx["attempts"]) + 1,
        }
        addr = _land(self.space, f"auth:{idx['peer']}:{rec['attempt_number']}", rec)
        idx = dict(idx)
        idx["attempts"] = idx["attempts"] + [addr]
        self.index_address = _land(self.space, f"authlog:{idx['peer']}", idx)
        return rec

    def attempts(self):
        return [_get(self.space, a) for a in self._index()["attempts"]]

    def authenticated_user(self):
        for rec in self.attempts():
            if rec["success"]:
                return rec["username"]
        return None


# --- Channel model (src/channel.h, re-expressed) --------------------------------
class ChannelSet:
    """Channels of one session: open/confirm, window accounting, data
    byte counts, EOF and close — all as landed records.

    Stock's `struct Channel` carries file descriptors and circular
    buffers bound to the local process; those do not land here (the
    socket/process machinery is omitted by name). What lands is the
    channel *model*: local index (from 1), remote channel number,
    channel type name, receive/transmit windows and max packet, and
    the eof/close state — close lands a new record whose state is
    "closed"; nothing is deleted and nothing rests at null.
    """

    def __init__(self, session_peer: str, space=None):
        self.space = space or default_space()
        self.index_address = _land(self.space, f"channels:{session_peer}", {
            "kind": "channel-index", "peer": session_peer, "channels": {},
        })

    @classmethod
    def from_index_address(cls, addr, space=None):
        obj = cls.__new__(cls)
        obj.space = space or default_space()
        obj.index_address = addr
        return obj

    def _index(self):
        return _get(self.space, self.index_address)

    def _save(self, idx):
        self.index_address = _land(self.space, f"channels:{idx['peer']}", idx)

    def _channel(self, idx, local_index):
        return _get(self.space, idx["channels"][str(local_index)])

    def open(self, channel_type: str, remotechan: int, recvwindow: int, recvmaxpacket: int):
        idx = self._index()
        if len(idx["channels"]) >= MAX_CHANNELS:
            raise ValueError("channel table full (MAX_CHANNELS = 1000)")
        local_index = len(idx["channels"]) + 1   # indexes start at 1
        rec = {
            "kind": "channel", "peer": idx["peer"], "index": local_index,
            "remotechan": int(remotechan), "type": channel_type,
            "state": "open", "recvwindow": int(recvwindow),
            "transwindow": int(recvwindow), "recvmaxpacket": int(recvmaxpacket),
            "transmaxpacket": int(recvmaxpacket),
            "bytes_in": 0, "bytes_out": 0, "eof_in": False, "eof_out": False,
        }
        addr = _land(self.space, f"channel:{idx['peer']}:{local_index}", rec)
        idx = dict(idx)
        idx["channels"] = dict(idx["channels"])
        idx["channels"][str(local_index)] = addr
        self._save(idx)
        return rec

    def _update(self, local_index, **changes):
        idx = self._index()
        rec = dict(self._channel(idx, local_index))
        if rec["state"] == "closed":
            raise ValueError("channel is closed")
        rec.update(changes)
        addr = _land(self.space, f"channel:{idx['peer']}:{local_index}", rec)
        idx = dict(idx)
        idx["channels"] = dict(idx["channels"])
        idx["channels"][str(local_index)] = addr
        self._save(idx)
        return rec

    def get(self, local_index):
        return self._channel(self._index(), local_index)

    def window_adjust(self, local_index, bytes_to_add: int):
        rec = self.get(local_index)
        return self._update(local_index, transwindow=rec["transwindow"] + int(bytes_to_add))

    def send_data(self, local_index, data: bytes):
        """Account one CHANNEL_DATA payload against the transmit window."""
        if not (1 <= len(data) <= TRANS_MAX_PAYLOAD_LEN):
            raise ValueError("channel data length outside the trans ceiling (and never zero)")
        rec = self.get(local_index)
        if len(data) > rec["transwindow"]:
            raise ValueError("channel data exceeds the transmit window")
        return self._update(local_index,
                             transwindow=rec["transwindow"] - len(data),
                             bytes_out=rec["bytes_out"] + len(data))

    def receive_data(self, local_index, data: bytes):
        rec = self.get(local_index)
        if len(data) > rec["recvwindow"]:
            raise ValueError("channel data exceeds the receive window")
        return self._update(local_index,
                             recvwindow=rec["recvwindow"] - len(data),
                             bytes_in=rec["bytes_in"] + len(data))

    def eof(self, local_index):
        return self._update(local_index, eof_in=True)

    def close(self, local_index):
        return self._update(local_index, state="closed")

    def __len__(self):
        return len(self._index()["channels"])
