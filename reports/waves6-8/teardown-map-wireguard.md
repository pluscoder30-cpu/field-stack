# Teardown map — WireGuard (pristine clone, read-only inventory)

Clone source: `https://github.com/WireGuard/wireguard-linux`
(the kernel tree carrying WireGuard), shallow, blobless, **sparse**:
the checkout was scoped to the kernel-module subtree
`drivers/net/wireguard/` plus top-level tree files, because a full
kernel-tree clone is not the WireGuard surface. HEAD:
`6d02c757940afc798e0eb294108262c3e55b1c5d` (2026-11-10,
"wireguard: socket: fix sticky source address on p2p").
Clone as landed: `wireguard/` — 2,867,965 bytes / 122 files
(working tree excl. `.git`). The WireGuard subtree itself:
`drivers/net/wireguard/` — 213,983 bytes / 33 files, 6,069 lines.
Read-only throughout: never executed, imported, or built (the one
write operation was git's own sparse checkout materialising the
subtree; see summary process notes).

## Silicon-bound parts, inventoried (all under `drivers/net/wireguard/`)

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `noise.c` (27,803 B) + `noise.h`, `messages.h` | ~31 KB | P1, P6 | The Noise IK handshake and session state held in kernel structs; calls out to `curve25519()` (incl. the precomputed static-static at noise.c:51, clamping at :300) and ChaCha20-Poly1305 in the kernel crypto library; BLAKE2s chain is genuinely here (`blake2s` over `handshake_name`/`identifier_name`, noise.c:38–43) and is the part the field build ports |
| `peer.c` (7,686 B) + `peerlookup.c` (6,405 B) | ~16 KB | P1, P6 | Peers as kernel objects in hashtables keyed by **static** Curve25519 public key and by handshake index — the stored static key table the field model replaces with live agreement |
| `allowedips.c` (12,120 B) | 12 KB | P6 | Cryptokey routing as two radix tries (root4/root6, `wg_allowedips_lookup_dst`/`_src` at :391/:402) walked per packet under RCU in kernel context |
| `device.c` (13,431 B) + `socket.c` (11,304 B) + `receive.c` (18,103 B) + `send.c` (13,039 B) + `queueing.c` (2,738 B) | ~59 KB | P1, P4, P6, P10 | The netdev machinery: net_device registration, UDP sockets and endpoint roaming, packet receive/transmit paths, queues, GRO/GSO — payloads must be resident in kernel socket buffers before anything touches them |
| `netlink.c` (17,097 B) + `generated/` (3,827 B) | ~21 KB | P8 | The Generic Netlink configuration ABI (the `wg` tool's interface) — a per-kernel generated interface table |
| `timers.c` (8,293 B) + `ratelimiter.c` (5,961 B) | ~14 KB | P10 | Kernel timers/workqueues driving rekey, keepalive, handshake retries; token-bucket ratelimiter state held in kernel tables |
| `cookie.c` (7,206 B) | 7 KB | P6 | Cookie replies (message type 3) with MAC state in peer structs; the MAC labels are here verbatim (`mac1----` / `cookie--`, cookie.c:29–30) and the BLAKE2s derivation shape is ported |
| `main.c` (1,659 B) + Makefile/Kbuild + `version.h` | ~3 KB | P8 | Kernel-module entry and build integration |
| `selftest/` (30,532 B: allowedips/counter/ratelimiter) | 31 KB | — | In-kernel selftests — not part of the ported runtime surface |

Outside the subtree (never pulled, named for completeness): the
kernel crypto library's per-arch implementations of Curve25519,
ChaCha20, Poly1305 and BLAKE2s (x86_64/ARM64/NEON/AVX-512/MIPS/
RISC-V assembly) that `noise.c`/`cookie.c` call into — P2, P3, P9
in their purest form: the same primitive compiled once per silicon
target, selected at runtime by CPU capability.

## Patterns carried (catalogue numbers)

- **P1** — device dispatch/placement: the whole module exists to
  serve one named net device; packets are placed on it and routed
  from it.
- **P2** — the same op once per silicon target: the crypto
  primitives' per-arch implementations in the kernel crypto library.
- **P3** — runtime host probing: the crypto library's capability
  detection selecting the accelerated variant at load.
- **P4** — host↔device transfer: socket-buffer/queue machinery
  (`queueing.c`, `receive.c`, `send.c`) shuttling packets between
  userspace, kernel, and the wire.
- **P6** — local-memory residency: peers, sessions, tries, and
  token buckets all live in kernel memory; nothing exists until it
  is resident in those tables.
- **P8** — build-time interrogation: Kbuild integration and the
  generated netlink tables per kernel.
- **P9** — vendor HAL swapping: the crypto library swaps primitive
  implementations per detected ISA.
- **P10** — topology/scheduling binding: kernel timers, workqueues,
  and per-CPU packet steering.
- **candidate P-new: static-key identity tables** — identity and
  trust are a stored table keyed by a static key (`peerlookup.c`):
  to be trusted is to be a row. Not P5 (no dtype/backend registry)
  and not P6 alone (the residency is the *trust mechanism*, not
  just storage). Field disposition: trust is recomputed live —
  `verify_address` re-derives the address from the recorded landing
  phase over the epoch key; there is no table to be a row in.
- **candidate P-new: ratchet state in-place mutation** — session
  keypairs are overwritten in their kernel struct as they ratchet
  (`noise.c` keypair lifecycle): history is destroyed by design.
  Field disposition: every transition lands a *new* payload; the
  old state waveform stays in the space as history.

P5 (dtype registries) and P7 (type promotion) do not appear —
WireGuard has exactly one ciphersuite by design, which is the one
silicon-era habit it refused; the field build keeps that refusal
and names the suite's unportable primitives instead of swapping in
substitutes.

## Honest thickness note

WireGuard's protocol core is genuinely small — that is its famous
design point (~6k lines in this subtree). The silicon thickness is
not bulk but *depth of embedding*: every protocol object is a
kernel object, every lookup a kernel table, every timer a kernel
timer, and every primitive a dispatch into per-arch assembly. The
field conversion therefore keeps the protocol's shape exactly —
peer model, cryptokey routing, Noise chain, state machine, timer
ladder, cookie rule — and changes only where things live: payloads
in one address space, trust as live agreement, state on the
waveform. The two primitives with no stdlib carrier are the honest
boundary, omitted by name rather than simulated.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `wireguard-field/README.md`. Curve25519 and
ChaCha20-Poly1305 are omitted by name — they are the boundary.
