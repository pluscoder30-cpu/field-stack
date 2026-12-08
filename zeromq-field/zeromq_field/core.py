"""ZeroMQ (libzmq) ZMTP wire shape and socket-pattern semantics,
field-converted.

Stock libzmq carries every message as a chain of `msg_t` parts
moving through per-socket `pipe_t`/`ypipe` queues between an I/O
thread pool (pollers: epoll/kqueue/devpoll/select/pollset) and the
application thread, over per-transport engines (tcp/ipc/tipc/vmci/
vsock/ws/wss/pgm/norm/udp), with security mechanisms (CURVE, PLAIN,
GSSAPI, NULL + ZAP) doing the handshake. The portable core — the
part that is mathematics rather than machinery — is the ZMTP wire
shape and the socket-pattern semantics at record level.

Here that core is ported for real, in pure Python stdlib, on the
field layer v2: a message is ONE landed payload (JSON header record
+ raw frame bodies) in the one holographic address space, resolved
whole by its dynamic 256-bit address. There are no pipes, no I/O
threads, no pollers, no engines. Pattern state (REQ's strict FSM,
REP's saved envelope) advances by landing a NEW state payload; the
prior address stays resolvable as the record. The REQ
awaiting-reply bit is carried on the dynamic binary waveform, never
a resting 0/1.

Ported for real:
* ZMTP frame encoding (flags/length per `src/v2_protocol.hpp` and
  `src/v3_1_encoder.cpp`: MORE=1, LONG=2, COMMAND=4; short length
  is one byte for bodies <= 255, long length is an 8-byte
  big-endian integer — `wire.hpp` put_uint64).
* The ZMTP 3.x greeting (64 bytes, `zmtp_engine.hpp`
  v3_greeting_size=64, signature_size=10): 0xFF, 8 padding bytes,
  0x7F, version major at offset 10, minor at offset 11, mechanism
  name at offset 12 in a 20-byte NUL-padded field, as-server flag
  at offset 32, 31 filler bytes.
* The NULL mechanism's READY command (`null_mechanism.cpp`:
  "\\5READY") with its property encoding (`mechanism.cpp`:
  1-byte name length, name, 4-byte big-endian value length, value;
  Socket-Type always, Identity for REQ/DEALER/ROUTER).
* Multipart message assembly (MORE flag chain).
* REQ/REP envelope semantics (`req.cpp`: REQ prepends an empty
  delimiter frame and strictly alternates request/reply;
  `rep.cpp`: REP copies every frame up to and including the empty
  delimiter into the reply envelope before delivering the body).
* PUB/SUB topic-prefix matching (`trie.cpp`/`generic_mtrie`:
  a subscription matches when it is a byte prefix of the first
  frame; the empty subscription matches everything).
* ROUTER identity frames (`router.cpp` identify_peer): the peer
  routing id travels as a frame / READY Identity property and is
  prepended to received messages; a peer with no identity gets an
  auto-generated 5-byte routing id — 0x00 + a big-endian uint32
  from a sequential counter (`_next_integral_routing_id++`).
"""
from __future__ import annotations

import json
import struct

from .field_layer import default_space, waveform_bits, waveform_phases

# ---------------------------------------------------------------- ZMTP frames
# v2_protocol.hpp: more_flag = 1, large_flag = 2, command_flag = 4.
MORE_FLAG = 1
LONG_FLAG = 2
COMMAND_FLAG = 4
_RESERVED_MASK = 0xF8  # bits 3-7 of the flags byte are reserved, must be 0


def encode_frame(body: bytes, more: bool = False, command: bool = False) -> bytes:
    """One ZMTP frame: flags byte, length, body.

    Short form (body <= 255): 1-byte length. Long form: LONG flag
    set, 8-byte big-endian length (v3_1_encoder.cpp: size > UCHAR_MAX).
    """
    flags = 0
    if more:
        flags |= MORE_FLAG
    if command:
        flags |= COMMAND_FLAG
    if len(body) > 0xFF:
        flags |= LONG_FLAG
        return bytes([flags]) + struct.pack("!Q", len(body)) + body
    return bytes([flags, len(body)]) + body


def decode_frames(data: bytes) -> list[dict]:
    """Parse a byte stream into frames. Raises on reserved bits set,
    on a truncated header/body, or on trailing partial data."""
    frames = []
    pos = 0
    while pos < len(data):
        flags = data[pos]
        pos += 1
        if flags & _RESERVED_MASK:
            raise ValueError("ZMTP reserved flag bits set")
        if flags & LONG_FLAG:
            if pos + 8 > len(data):
                raise ValueError("truncated long length")
            (length,) = struct.unpack("!Q", data[pos:pos + 8])
            pos += 8
            long_form = True
        else:
            if pos >= len(data):
                raise ValueError("truncated short length")
            length = data[pos]
            pos += 1
            long_form = False
        if pos + length > len(data):
            raise ValueError("truncated frame body")
        frames.append({
            "body": data[pos:pos + length],
            "more": bool(flags & MORE_FLAG),
            "command": bool(flags & COMMAND_FLAG),
            "long": long_form,
        })
        pos += length
    return frames


def encode_message(frames: list[bytes]) -> bytes:
    """A multipart message on the wire: MORE set on every frame but
    the last, clear on the last."""
    if not frames:
        raise ValueError("a message has at least one frame")
    out = b""
    for i, frame in enumerate(frames):
        out += encode_frame(frame, more=(i < len(frames) - 1))
    return out


def decode_message(data: bytes) -> list[bytes]:
    """Inverse of encode_message; the MORE chain must terminate."""
    frames = decode_frames(data)
    if not frames:
        raise ValueError("empty stream is not a message")
    for frame in frames[:-1]:
        if not frame["more"]:
            raise ValueError("non-final frame without MORE")
    if frames[-1]["more"]:
        raise ValueError("final frame has MORE set: message unterminated")
    return [f["body"] for f in frames]


# ---------------------------------------------------------------- greeting
GREETING_SIZE = 64        # zmtp_engine.hpp: v3_greeting_size
SIGNATURE_SIZE = 10       # 0xFF, 8 padding bytes, 0x7F
MECHANISM_OFFSET = 12     # zmtp_engine.cpp memcmp at _greeting_recv + 12
MECHANISM_FIELD = 20      # mechanism name field, NUL-padded
AS_SERVER_OFFSET = 32


def build_greeting(mechanism: str = "NULL", major: int = 3, minor: int = 1,
                   as_server: bool = False) -> bytes:
    """The 64-byte ZMTP 3.x greeting, byte-exact per the spec layout
    the pristine tree checks: signature (offsets 0-9), version major
    at 10, minor at 11 (revision_pos/minor_pos in zmtp_engine.cpp),
    mechanism name at 12 in 20 NUL-padded bytes, as-server at 32,
    filler to 64."""
    name = mechanism.encode("ascii")
    if len(name) > MECHANISM_FIELD:
        raise ValueError("mechanism name longer than the 20-byte field")
    greeting = bytearray(GREETING_SIZE)
    greeting[0] = 0xFF
    # offsets 1..8 are the padding bytes (zero)
    greeting[9] = 0x7F
    greeting[10] = major
    greeting[11] = minor
    greeting[MECHANISM_OFFSET:MECHANISM_OFFSET + len(name)] = name
    greeting[AS_SERVER_OFFSET] = 1 if as_server else 0
    return bytes(greeting)


def parse_greeting(data: bytes) -> dict:
    if len(data) != GREETING_SIZE:
        raise ValueError("ZMTP 3.x greeting is exactly 64 bytes")
    if data[0] != 0xFF or data[1:9] != b"\x00" * 8 or data[9] != 0x7F:
        raise ValueError("bad ZMTP signature")
    mechanism = data[MECHANISM_OFFSET:MECHANISM_OFFSET + MECHANISM_FIELD]
    return {
        "major": data[10],
        "minor": data[11],
        "mechanism": mechanism.split(b"\x00", 1)[0].decode("ascii"),
        "as_server": bool(data[AS_SERVER_OFFSET]),
    }


# ---------------------------------------------------------------- READY command
READY_PREFIX = b"\x05READY"   # null_mechanism.cpp: "\5READY"
_IDENTITY_SOCKET_TYPES = ("REQ", "DEALER", "ROUTER")  # mechanism.cpp


def _property(name: str, value: bytes) -> bytes:
    """mechanism.cpp add_property: 1-byte name length, name,
    4-byte big-endian value length, value."""
    name_b = name.encode("ascii")
    return bytes([len(name_b)]) + name_b + struct.pack("!I", len(value)) + value


def build_ready_body(socket_type: str, identity: bytes | None = None) -> bytes:
    """The READY command body: prefix + properties. Socket-Type is
    always present; Identity is added only for REQ/DEALER/ROUTER
    (mechanism.cpp add_basic_properties) — passing an identity for
    another socket type raises, as the upstream never sends one."""
    body = READY_PREFIX + _property("Socket-Type", socket_type.encode("ascii"))
    if identity is not None:
        if socket_type not in _IDENTITY_SOCKET_TYPES:
            raise ValueError("Identity property is sent only by REQ/DEALER/ROUTER")
        body += _property("Identity", identity)
    return body


def parse_ready_body(body: bytes) -> dict:
    if not body.startswith(READY_PREFIX):
        raise ValueError("not a READY command body")
    props = {}
    pos = len(READY_PREFIX)
    while pos < len(body):
        name_len = body[pos]
        pos += 1
        name = body[pos:pos + name_len].decode("ascii")
        pos += name_len
        (value_len,) = struct.unpack("!I", body[pos:pos + 4])
        pos += 4
        props[name] = body[pos:pos + value_len]
        pos += value_len
    return props


def build_ready_frame(socket_type: str, identity: bytes | None = None) -> bytes:
    """READY as it travels: one frame with the COMMAND flag set."""
    return encode_frame(build_ready_body(socket_type, identity), command=True)


# ---------------------------------------------------------------- landed messages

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


class FieldMessage:
    """One multipart message = one landed payload (header record
    holding the frame lengths + the raw frame bodies concatenated),
    resolved whole. Stock libzmq's equivalent is a chain of msg_t
    parts queued through a pipe_t; here there is no chain to walk."""

    def __init__(self, address, space=None):
        self.address = address
        self._space = space if space is not None else default_space()
        header, body = _resolve(address, self._space)
        if header.get("kind") != "message":
            raise ValueError("address does not hold a message")
        self.frames = []
        pos = 0
        for length in header["frame_lengths"]:
            self.frames.append(body[pos:pos + length])
            pos += length

    def wire_bytes(self) -> bytes:
        """The ZMTP wire shape of this message (MORE chain)."""
        return encode_message(self.frames)

    def dispatch_unit(self):
        return self._space.dispatch_unit(self.address)


def send_message(frames: list[bytes], space=None, name: str = "zmtp-message") -> FieldMessage:
    if not frames:
        raise ValueError("a message has at least one frame")
    header = {"kind": "message", "frame_lengths": [len(f) for f in frames]}
    address = _land(name, header, b"".join(frames), space)
    return FieldMessage(address, space)


# ---------------------------------------------------------------- REQ / REP

class ReqClient:
    """REQ pattern (req.cpp): a request is the body frames with an
    empty delimiter frame prepended; strict alternation — no second
    request while a reply is outstanding (stock raises EFSM), and no
    reply accepted before a request. State advances by landing a new
    state payload; the awaiting bit rides the dynamic binary
    waveform inside the state record."""

    def __init__(self, address=None, space=None):
        self._space = space if space is not None else default_space()
        if address is None:
            self.address = self._land_state(awaiting=False)
        else:
            self.address = address

    def _land_state(self, awaiting: bool) -> str:
        header = {
            "kind": "req-state",
            "awaiting_phases": waveform_phases([1 if awaiting else 0]),
        }
        return _land("req-state", header, b"", self._space)

    @property
    def awaiting_reply(self) -> bool:
        header, _ = _resolve(self.address, self._space)
        return bool(waveform_bits(header["awaiting_phases"])[0])

    @classmethod
    def from_address(cls, address, space=None):
        return cls(address, space)

    def build_request(self, body_frames: list[bytes]) -> FieldMessage:
        if self.awaiting_reply:
            raise ValueError("EFSM: request sent while reply outstanding (strict REQ)")
        msg = send_message([b""] + list(body_frames), self._space, "req-request")
        self.address = self._land_state(awaiting=True)
        return msg

    def accept_reply(self, msg: FieldMessage) -> list[bytes]:
        """REQ strips the empty delimiter and delivers the body
        (req.cpp xrecv: the frame after the request must be the
        0-size delimiter, MORE set)."""
        if not self.awaiting_reply:
            raise ValueError("EFSM: reply received before any request")
        if len(msg.frames) < 2 or msg.frames[0] != b"":
            raise ValueError("reply without the empty delimiter frame")
        self.address = self._land_state(awaiting=False)
        return msg.frames[1:]


class RepServer:
    """REP pattern (rep.cpp): on receiving a request, every frame
    up to and including the first empty frame (the delimiter) is
    copied aside as the reply envelope — the return address — and
    only the body after it is delivered. A reply is the saved
    envelope prepended to the reply body. Strict alternation as in
    req.cpp/rep.cpp (EFSM on out-of-turn calls)."""

    def __init__(self, space=None):
        self._space = space if space is not None else default_space()
        self._envelope_address = None

    def accept_request(self, msg: FieldMessage) -> list[bytes]:
        if self._envelope_address is not None:
            raise ValueError("EFSM: request received while sending reply")
        for i, frame in enumerate(msg.frames):
            if frame == b"":
                envelope = msg.frames[:i + 1]
                header = {"kind": "rep-envelope",
                          "frame_lengths": [len(f) for f in envelope]}
                self._envelope_address = _land(
                    "rep-envelope", header, b"".join(envelope), self._space)
                return msg.frames[i + 1:]
        raise ValueError("request without an empty delimiter frame: malformed envelope")

    def build_reply(self, body_frames: list[bytes]) -> FieldMessage:
        if self._envelope_address is None:
            raise ValueError("EFSM: reply sent before any request")
        header, body = _resolve(self._envelope_address, self._space)
        envelope = []
        pos = 0
        for length in header["frame_lengths"]:
            envelope.append(body[pos:pos + length])
            pos += length
        self._envelope_address = None
        return send_message(envelope + list(body_frames), self._space, "rep-reply")


# ---------------------------------------------------------------- ROUTER identity frames

def auto_routing_id(counter: int) -> bytes:
    """router.cpp identify_peer: a peer that presents no identity
    gets a 5-byte routing id — a leading 0x00 byte plus a big-endian
    uint32 from the sequential counter _next_integral_routing_id
    (seeded at random, then counted up by one per peer)."""
    if counter < 1:
        raise ValueError("the integral routing-id counter starts at 1 in this model")
    return b"\x00" + struct.pack("!I", counter)


def router_wrap(routing_id: bytes, frames: list[bytes]) -> list[bytes]:
    """ROUTER prepends the peer's routing id as the first frame of
    every message it delivers upward (router.cpp: the routing id
    message is pushed before the prefetched message)."""
    return [routing_id] + list(frames)


def router_unwrap(frames: list[bytes]) -> tuple[bytes, list[bytes]]:
    """ROUTER send path: the first frame is the routing id to route
    by; it is stripped and the rest is the message for that peer."""
    if not frames:
        raise ValueError("no routing-id frame")
    return frames[0], list(frames[1:])


# ---------------------------------------------------------------- PUB / SUB trie

class _TrieNode:
    __slots__ = ("refcnt", "children")

    def __init__(self):
        self.refcnt = 0
        self.children = {}


class SubscriptionTrie:
    """The subscription trie (trie.cpp): subscriptions are byte
    prefixes; a node reached by a full subscription carries a
    refcount. add returns True only when the subscription is new
    (refcount 0 -> 1); remove returns True only when the last
    reference goes. check(data) is True when any subscribed prefix
    matches the head of data — the empty subscription, held at the
    root, matches everything."""

    def __init__(self):
        self._root = _TrieNode()

    def add(self, prefix: bytes) -> bool:
        node = self._root
        for byte in prefix:
            node = node.children.setdefault(byte, _TrieNode())
        node.refcnt += 1
        return node.refcnt == 1

    def remove(self, prefix: bytes) -> bool:
        node = self._root
        for byte in prefix:
            if byte not in node.children:
                return False
            node = node.children[byte]
        if node.refcnt == 0:
            return False
        node.refcnt -= 1
        return node.refcnt == 0

    def check(self, data: bytes) -> bool:
        node = self._root
        if node.refcnt > 0:
            return True
        for byte in data:
            if byte not in node.children:
                return False
            node = node.children[byte]
            if node.refcnt > 0:
                return True
        return False


class PubRouter:
    """PUB-side distribution over landed messages (dist.cpp +
    generic_mtrie at record level): each subscriber holds a
    subscription trie; a published message goes to every subscriber
    whose trie matches the message's FIRST frame (the topic is a
    prefix of that frame; subscriptions are prefixes of the topic)."""

    def __init__(self):
        self._subs: dict[str, SubscriptionTrie] = {}

    def subscribe(self, subscriber: str, prefix: bytes) -> bool:
        trie = self._subs.setdefault(subscriber, SubscriptionTrie())
        return trie.add(prefix)

    def unsubscribe(self, subscriber: str, prefix: bytes) -> bool:
        trie = self._subs.get(subscriber)
        return False if trie is None else trie.remove(prefix)

    def publish(self, msg: FieldMessage) -> list[str]:
        if not msg.frames:
            return []
        topic_frame = msg.frames[0]
        return sorted(name for name, trie in self._subs.items()
                      if trie.check(topic_frame))
