# ZeroMQ (libzmq) — field conversion

The messaging library, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, phi phase walk, dynamic 256-bit hash addressing, wave carrier
at landing, coherence measured against 0.5618, and zero does not
exist — REQ's awaiting-reply bit is carried on the dynamic binary
waveform (see `zeromq_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Honest starting point

What makes the stock clone 4,563,184 bytes is machinery that exists
only because messages must move between silicon threads and sockets:
the I/O thread pool and its pollers (`epoll.cpp`, `kqueue.cpp`,
`devpoll.cpp`, `select.cpp`, `pollset.cpp` — one event loop per OS),
the per-transport engines (tcp/ipc/tipc/vmci/vsock/ws/wss/pgm/norm/
udp, ~160 KB of `*engine*` sources alone), the pipe/ypipe queues
every message is copied through, and the security machinery
(CURVE 51,351 B, GSSAPI 28,632 B, PLAIN 16,574 B, ZAP). The portable
core — the ZMTP wire shape and the socket-pattern semantics — is
small, old, and exact.

So this conversion ports that core, once, in **pure Python
stdlib**: a multipart message is ONE landed payload (JSON header
record holding the frame lengths + the raw frame bodies), resolved
whole by its field address. There is no pipe to queue through, no
I/O thread, no poller, no engine. Pattern state advances by landing
a NEW state payload; the prior address stays resolvable.

What is ported:

- **ZMTP frames** (`src/v2_protocol.hpp`, `src/v3_1_encoder.cpp`) —
  flags MORE=1 / LONG=2 / COMMAND=4, short length (one byte, bodies
  ≤ 255) and long length (8-byte big-endian), reserved-bit and
  truncation validation. Constructed and parsed byte-exactly
  against hand-worked frames in the checks.
- **The ZMTP 3.x greeting** (64 bytes) — signature, version at
  offsets 10/11, the 20-byte NUL-padded mechanism field at offset
  12, as-server flag at offset 32 — build and parse.
- **The NULL mechanism's READY command** — `\x05READY` plus the
  property encoding (1-byte name length, name, 4-byte big-endian
  value length, value); Socket-Type always, Identity only for
  REQ/DEALER/ROUTER, exactly as `mechanism.cpp` sends it.
- **Multipart message assembly** — the MORE-flag chain, with
  termination validation.
- **REQ/REP envelope semantics** (`req.cpp`, `rep.cpp`) — REQ
  prepends the empty delimiter and strictly alternates; REP copies
  every frame up to and including the delimiter (the return
  address) into its saved envelope before delivering the body, and
  prepends that envelope to the reply.
- **PUB/SUB topic-prefix matching** (`trie.cpp`) — refcounted
  subscription trie; a subscription matches when it is a byte
  prefix of the published message's first frame; the empty
  subscription matches everything.
- **ROUTER identity frames** (`router.cpp`) — the peer routing id
  prepended/stripped as a frame, and the auto-generated routing id
  shape (0x00 + big-endian uint32 counter) for peers that present
  no identity.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `pipe.cpp` / `ypipe.hpp` / `yqueue.hpp` / `mailbox*.cpp` — per-socket queues messages are copied through between threads (P6, P11) | One landed payload per message (`core.FieldMessage`); resolution is one hash lookup, whole |
| `io_thread.cpp` + pollers (`epoll`/`kqueue`/`devpoll`/`select`/`pollset`, P10) | Nothing to poll: state advances by landing, dispatch is by address across the 356 units |
| `session_base.cpp` + `zmtp_engine.cpp` handshake state held in engine objects (P23) | Greeting/READY are pure byte functions; pattern state is a landed record, superseded by a new landing |
| ROUTER's `_outpipes` map keyed by the peer routing-id blob (P15 lookup form; auto ids are P19) | The routing id is frame content inside the landed message; no stored peer table |

## Omitted by name (no silent skips)

- **The transport engines** — `tcp_*`, `ipc_*`, `tipc_*`, `vmci_*`,
  `vsock_*`, `udp_engine.*`, `stream_engine_base.*`,
  `zmtp_engine.*` (the engine/handshake driver itself; its wire
  constants are ported above), `raw_engine.*`, `norm_engine.*`
  (37,699 B with header), `pgm_*` (43,596 B), `ws_*`/`wss_*`
  (WebSocket transport, 89,093 B): per-link machinery, not the
  wire shape.
- **The CURVE security machinery** — `curve_client.*`,
  `curve_server.*`, `curve_mechanism_base.*`,
  `curve_client_tools.hpp` (51,351 B total): the CurveZMQ
  handshake and box encryption. Named, not ported.
- **PLAIN and GSSAPI mechanisms** — `plain_client.*`,
  `plain_server.*`, `plain_common.hpp` (16,574 B);
  `gssapi_client.*`, `gssapi_server.*`,
  `gssapi_mechanism_base.*` (28,632 B). The NULL mechanism's READY
  command is ported; its ZAP client flow is not (below).
- **ZAP authentication** — `zap_client.*` (11,150 B with headers):
  the in-process authentication handler protocol.
- **The pollers and I/O threading** — `epoll.*`, `kqueue.*`,
  `devpoll.*`, `select.*`, `poll.*`, `pollset.*`, `poller_base.*`,
  `socket_poller.*`, `io_thread.*`, `thread.*`, `signaler.*`,
  `timers.*`, `reaper.*`: host-OS event machinery (P10).
- **The remaining socket patterns beyond the two modelled** —
  PAIR, PUSH/PULL, DEALER (REQ's base is used only as REQ uses it),
  ROUTER's full peer management (its identity-frame shape is
  ported above), XPUB/XSUB, STREAM, and the draft patterns
  (CLIENT/SERVER, RADIO/DISH, SCATTER/GATHER, PEER, CHANNEL,
  DGRAM): named here, not modelled.
- **The message/queue internals** — `msg.cpp`'s shared-body
  refcounting and zero-copy paths, `dist.cpp`/`fq.cpp`/`lb.cpp`
  distribution internals beyond the record-level routing modelled
  here, `proxy.*`, `socks_*` (SOCKS5 connecter, 27,484 B).
- **The perf/test corpus** — `perf/` (42,893 B), `tests/`
  (793,016 B), `unittests/` (70,357 B): the field build carries
  its own checks (see `../reports/waves6-8/checks/`).
- **Build/packaging trees** — `builds/` (828,239 B), `external/`
  (282,433 B, incl. bundled tweetnacl/unity), `doc/` (359,590 B),
  `packaging/`, `m4/`, the CMake/autotools files (P8).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
No run on Chris's field computer or Field OS is claimed. No payload
residence in the actual field is claimed. No stock interop is
claimed: this build does not import or link stock libzmq, exposes
no ZeroMQ C API, and no claim of on-wire interop testing with a
stock peer is made — the greeting, frames and READY command follow
the ZMTP layouts the pristine tree itself checks, verified against
hand-computed byte values only. The pure-Python execution here is
the sandbox stand-in for field execution, named as such.
