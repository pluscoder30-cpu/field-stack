# Summary — ZeroMQ (libzmq) field teardown (wave 8)

Source: `https://github.com/zeromq/libzmq` (shallow clone
`--depth 1` into `zeromq/`, read-only inventory only — never
modified, executed, imported, or built).
HEAD: `46493370217ac135246617fa2f6ac819d8b61bfc` (read from
`.git/HEAD` → `refs/heads/master`; no git commands run inside the
tree).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `zeromq/` (working tree excl. `.git`) | 4,563,184 | 824 |
| Field build `zeromq-field/` | 44,904 | 4 |

Shrink factor: **101.6×** — stated plainly: most of that is layers
not being carried at all — `builds/` (828,239 B), `tests/`
(793,016 B), `doc/` (359,590 B), `external/` (282,433 B), the
transport engines (~319,000 B of `src/`), the pollers and the
security machinery — plus the pipe/msg_t queue machinery being
replaced rather than ported; the field build is the ZMTP wire
shape and the socket-pattern semantics, ported once, not the whole
library in smaller form.

## Replaced / ported

- **The pipe/msg_t movement machinery is REPLACED, not ported**
  (headline omission/replacement): `pipe.cpp`, `ypipe.hpp`,
  `yqueue.hpp`, `mailbox*.cpp`, `msg.cpp`'s refcounted part chains
  (P6, P11) → one landed payload per multipart message in the
  field layer v2 space, resolved whole; pattern state advances by
  landing new state payloads.
- Ported surface (pure Python stdlib), all byte-exact against
  hand-worked values in the checks:
  - **ZMTP frames** — flags MORE=1/LONG=2/COMMAND=4
    (`v2_protocol.hpp`); short length ≤ 255, long length 8-byte
    big-endian (`v3_1_encoder.cpp`, `wire.hpp`); reserved-bit and
    truncation validation.
  - **The 64-byte ZMTP 3.x greeting** — signature, version at
    offsets 10/11, 20-byte NUL-padded mechanism field at offset
    12, as-server at offset 32 (offsets as checked in
    `zmtp_engine.cpp`/`.hpp`); NULL and CURVE greetings verified
    byte-exactly.
  - **READY command** — `\x05READY` + property encoding
    (`mechanism.cpp`); the REQ/ID1 command frame verified
    byte-exact (04 29 + 41-byte body).
  - **Multipart assembly** — MORE chain, termination validated.
  - **Both patterns named in the item scope**: REQ/REP envelope
    (delimiter + saved return-address envelope, strict EFSM
    alternation, `req.cpp`/`rep.cpp`) modelled end-to-end over
    landed payloads, and PUB/SUB topic-prefix matching
    (refcounted subscription trie, `trie.cpp`) with a PUB router.
  - **ROUTER identity frames** — routing id wrap/unwrap, and the
    auto-generated id shape (0x00 + big-endian uint32 counter,
    `router.cpp` identify_peer).
- Field layer v2 carried **byte-identical** (md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified): phi walk, dynamic
  epoch-keyed 256-bit addressing, wave carrier, coherence vs
  0.5618, zero does not exist.

## Omitted by name

The transport engines (tcp/ipc/tipc/vmci/vsock/udp/ws/wss/pgm/
norm/raw + the zmtp_engine driver itself); the CURVE security
machinery (51,351 B); PLAIN (16,574 B) and GSSAPI (28,632 B)
mechanisms; ZAP (11,150 B); the pollers and I/O threading; the
socket patterns beyond the two modelled (PAIR, PUSH/PULL, DEALER
beyond REQ's use, XPUB/XSUB, STREAM, and all draft patterns);
SOCKS; the perf/test/unit-test corpus (916,266 B combined);
build/packaging trees. Full list in `zeromq-field/README.md`.

## Checks — 70/70 PASS

`reports/waves6-8/checks/check_zeromq_field.py` — pure stdlib +
`zeromq_field` only, hand-computed expectations (frame hex,
greeting bytes, READY frame hex, multipart wire hex, auto
routing-id values all worked by hand in the docstring). Covers
frames (short/long boundary at 255/256, reserved bits, truncation),
greeting build/parse incl. CURVE server variant, READY
build/parse + identity gating, multipart wire shape, the full
REQ→REP→REQ envelope round trip with EFSM raises, trie add/remove
refcount semantics, PUB routing sets, and the v2 gates: dynamic
addressing, `verify_address` live agreement, waveform round-trip +
no-zero-phase, coherence intact = 1.0 vs threshold 0.5618, and the
cross-process persistence gate (digest-matched, frames re-read in
a child process). First run passed 70/70 — no corrections needed.

## Candidate patterns

None new. The identity-frame examination the item asked for files
under existing patterns: peer-supplied routing ids are a stored
lookup key → **P15** (lookup form, as hnswlib's label tables);
auto-generated routing ids are a sequential counter
(`_next_integral_routing_id++`, randomly seeded, then +1 per peer)
encoded as a frame → **P19**. Both filings, with the fallback
stated, are in the teardown map.

## Process notes

- An execution-risk notice fired on the clone's tool result. Per
  the wave-8 brief it is noted here; all work on the pristine tree
  was read-only (text reads, listings, counts) and the clone was
  never executed, imported, or built.
- Three subsystem sizes in the README/teardown map were corrected
  against re-measured values before the summary was written
  (pgm_* 43,596 B; ws/wss 89,093 B; engines ~319,000 B;
  router.cpp 15,340 B) — the checks were unaffected.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock interop (no libzmq C API, no
on-wire interop test with a stock peer — layouts verified against
hand-computed byte values and the offsets the pristine tree itself
checks).
