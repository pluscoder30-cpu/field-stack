"""ZeroMQ (libzmq), field-converted — the ZMTP wire shape and the
socket-pattern semantics at record level only.

Stock libzmq carries messages as msg_t part chains through pipe_t
queues between an I/O thread pool (epoll/kqueue/devpoll/select
pollers) and the application, over per-transport engines (tcp, ipc,
tipc, vmci, vsock, ws/wss, pgm, norm, udp) with CURVE/PLAIN/GSSAPI
security machinery. This field version replaces that apparatus with
Chris Ayotte's field layer v2 — one holographic address space, phi
walk, dynamic 256-bit hash addressing, wave carrier at landing,
coherence vs 0.5618, zero does not exist — and ports the portable
core once, in pure Python stdlib: ZMTP frames and the 64-byte
greeting byte-exact, multipart assembly, the REQ/REP envelope, and
PUB/SUB topic-prefix matching over landed payloads. The transport
engines and security machinery are omitted by name. See README.
"""
from .core import (
    COMMAND_FLAG, LONG_FLAG, MORE_FLAG, FieldMessage, PubRouter, RepServer,
    ReqClient, SubscriptionTrie, auto_routing_id, build_greeting,
    build_ready_body, build_ready_frame, decode_frames, decode_message,
    encode_frame, encode_message, parse_greeting, parse_ready_body,
    router_unwrap, router_wrap, send_message,
)
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "MORE_FLAG", "LONG_FLAG", "COMMAND_FLAG",
    "encode_frame", "decode_frames", "encode_message", "decode_message",
    "build_greeting", "parse_greeting",
    "build_ready_body", "parse_ready_body", "build_ready_frame",
    "FieldMessage", "send_message",
    "ReqClient", "RepServer",
    "auto_routing_id", "router_wrap", "router_unwrap",
    "SubscriptionTrie", "PubRouter",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "COHERENCE_THRESHOLD", "default_space",
]
