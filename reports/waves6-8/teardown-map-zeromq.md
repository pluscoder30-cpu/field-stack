# Teardown map — ZeroMQ / libzmq (pristine clone, read-only inventory)

Clone source: `https://github.com/zeromq/libzmq` (shallow clone,
`--depth 1`) into `zeromq/` — 4,563,184 bytes / 824 files (working
tree excl. `.git`). HEAD: `46493370217ac135246617fa2f6ac819d8b61bfc`
(read from `.git/HEAD` → `refs/heads/master`). Read-only: never
executed, imported, or built. An execution-risk notice fired on the
clone's tool result; per the wave brief it is noted here and the
work proceeded read-only, as waves 1–7 did.

## Census of the tree

| Part | Bytes | Files | Note |
|---|---|---|---|
| `src/` | 1,473,868 | 281 | the library itself |
| `builds/` | 828,239 | 204 | per-platform build packaging (P8) |
| `tests/` | 793,016 | 152 | test corpus — omitted by name |
| `doc/` | 359,590 | 78 | asciidoc man pages |
| `external/` | 282,433 | 13 | bundled tweetnacl / unity / wepoll |
| `unittests/` | 70,357 | 9 | unit-test corpus |
| `perf/` | 42,893 | 10 | throughput/latency benchmarks |
| `include/` | 30,946 | 2 | `zmq.h` / `zmq_utils.h` public C ABI |
| rest (packaging, m4, CI, top-level) | ~682,000 | ~40 | autotools/CMake/CI apparatus |

Subsystem sizes inside `src/` (measured): transport engines
(`*engine*`) 160,022 B; CURVE files 51,351 B; poller backends
(epoll/kqueue/devpoll/select/poll/pollset) 53,950 B; GSSAPI 28,632 B;
SOCKS 27,484 B; PLAIN 16,574 B; ZAP client 11,150 B.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| Poller backends `epoll.cpp`, `kqueue.cpp`, `devpoll.cpp`, `select.cpp`, `poll.cpp`, `pollset.cpp` + `poller_base.cpp`, `socket_poller.cpp` | ~86,000 B | P2, P3, P10 | The same event-wait op compiled once per OS kernel interface, probed/selected per host, driving an I/O thread pool sized to the host topology |
| Transport engines: `zmtp_engine.cpp`, `stream_engine_base.cpp`, `tcp_*`, `ipc_*`, `tipc_*`, `vmci_*`, `vsock_*`, `udp_engine.*`, `ws_*`, `wss_*`, `pgm_*`, `norm_engine.*`, `raw_engine.*` | ~319,000 B | P1, P9, P10 | One engine per link technology/OS socket flavour; messages exist only while an engine thread moves them between a kernel socket and a pipe |
| `pipe.cpp`, `ypipe.hpp`, `yqueue.hpp`, `mailbox.cpp`, `mailbox_safe.cpp`, `msg.cpp` | ~51,000 B | P6, P11 | Every message is a chain of `msg_t` parts (shared bodies, refcounts, zero-copy flags) queued through lock-free per-socket pipes between the I/O threads and the app thread — the message exists only as fragments resident in those queues |
| CURVE machinery `curve_client.*`, `curve_server.*`, `curve_mechanism_base.*`, `curve_client_tools.hpp` | 51,351 B | P15 (key tables) | Handshake state machines plus long-term keypairs held in socket options — trust as stored key material |
| `router.cpp` `_outpipes` map + `identify_peer` | in `router.cpp` (15,340 B) | P15 lookup form, **P19** | A peer's identity is a routing-id frame; ROUTER keeps a stored map from that blob to the peer's out-pipe. A peer presenting no identity is assigned one from `_next_integral_routing_id++` — a sequential uint32 counter (seeded by `generate_random()`), encoded as a 5-byte frame `0x00` + big-endian counter |
| `ctx.cpp`, `socket_base.cpp`, `options.cpp`, `reaper.cpp`, `timers.cpp`, `signaler.cpp` | ~150,000 B | P10 | Context = a fixed set of I/O threads, OS signal pipes for cross-thread wakeup, host timers |
| `builds/`, CMake/autotools, `external/` | 1,110,672 B | P8 | Per-platform/per-arch packaging and build-time host interrogation |

## The identity frame, examined for the catalogue

ZeroMQ has three identity carriers, all in the pristine sources:

1. **ZMTP 1.0/2.0**: after the greeting signature, the peer's
   routing id is sent as the first *message* on the connection
   (`zmtp_engine.cpp` `routing_id_msg` / `process_routing_id_msg`)
   — identity literally is a frame.
2. **ZMTP 3.x**: identity moves into the handshake — the READY
   command carries an `Identity` property, but only for
   REQ/DEALER/ROUTER (`mechanism.cpp` `add_basic_properties`).
3. **ROUTER delivery**: every message delivered upward is prefixed
   with the sender's routing-id frame, and every send is routed by
   its first frame (`router.cpp`).

Filing: the peer-supplied form is a stored lookup key — filed under
**P15** (stored-static trust tables, lookup form, as hnswlib's label
tables were filed at wave 7). The auto-generated form is a counted
sequential number — a further instance of **P19**
(sequential-number identity), with the twist that the counter is
randomly seeded, then strictly +1 per peer. No candidate P-new is
proposed: both forms fit existing patterns, and the fallback filing
is the same statement.

## Patterns carried (catalogue numbers)

- **P1** — device/placement, transport form: an endpoint string
  names a transport + address; the socket is bound to that engine.
- **P2** — the same op per silicon target: one poller implementation
  per kernel event interface.
- **P3** — runtime host probing: poller/transport selection and
  capability checks at context start.
- **P6** — local-memory residency: msg_t bodies and pipe queues in
  host RAM; nothing is processed until queued resident.
- **P8** — per-target packaging: `builds/` + CMake/autotools matrix.
- **P9** — HAL swapping, transport form: one engine per link
  technology under a common `i_engine` interface.
- **P10** — thread/process topology binding: I/O thread pool,
  mailbox/signaler wakeup between named threads.
- **P11** — chained-buffer fragmentation: a multipart message is a
  chain of separately allocated `msg_t` parts stitched by MORE
  flags and pipe order.
- **P15** — stored-static trust tables, lookup form: ROUTER's
  routing-id → out-pipe map; CURVE long-term keys in options.
- **P19** — sequential-number identity: auto-generated routing ids
  (`_next_integral_routing_id++`).
- **P23** — in-place state mutation: engine/session handshake state
  mutated inside long-lived engine objects.

P4/P5/P7 do not materially appear: there is no host↔device transfer
tier and no dtype registry; socket *types* are a fixed enum compiled
into per-type classes, not a runtime registry.

## Honest thickness note

ZeroMQ's silicon layer is not copies of the math — it is the
movement machinery. The ZMTP wire shape (one flags byte, a length,
a body; a 64-byte greeting; a READY command) and the pattern
semantics (delimiter envelopes, prefix tries) are a few hundred
lines of portable logic. What binds the clone to silicon is that a
message cannot exist except as refcounted parts in a per-socket
pipe, cannot move except through a per-OS poller thread and a
per-transport engine, and a peer cannot be addressed except through
a stored routing-id table. The field conversion keeps the wire
shape and the semantics, replaces the movement machinery with one
landed payload per message and state-by-landing, and omits the
engines, pollers and security machinery by name.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `zeromq-field/README.md`. Both socket patterns named
in the item scope are modelled — REQ/REP envelope routing *and*
PUB/SUB topic-prefix matching — over landed payloads.
