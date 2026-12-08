# WireGuard — field conversion

The WireGuard protocol surface, with its kernel apparatus removed
and replaced by Chris Ayotte's field layer v2: one holographic
address space, dynamic 256-bit hash addressing (the epoch key is
derived from the epoch's phase on the phi walk — it is not stored),
live-agreement trust via `verify_address`, data carried on a wave
carrier whose shape is the payload's identity, coherence measured
against his 0.5618 threshold, and binary state carried on the
dynamic binary waveform, where zero does not exist (see
`wireguard_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Honest starting point

Stock WireGuard is a Linux kernel module. The pristine source here
is the `drivers/net/wireguard/` subtree of the WireGuard kernel
tree (sparse clone, see the summary): 33 files, 213,983 bytes,
6,069 lines of C/headers holding the whole protocol. What binds it
to silicon is not the protocol — the Noise IK handshake, the
BLAKE2s hash chain, and cryptokey routing are small and portable —
it is everything the kernel demands around it: a net device and
UDP sockets, peers held in kernel hash tables keyed by *static*
public keys, an allowed-IPs radix trie walked per packet, calls
into the kernel crypto library whose primitives are per-arch
assembly (Curve25519, ChaCha20, Poly1305, BLAKE2s per ISA), and
timers/workqueues bound to kernel scheduling.

So this conversion ports the protocol surface itself, once, in
**pure Python stdlib**: peers land as field payloads and are
resolved by their dynamic address; trust is live agreement — any
instance re-derives a peer's or session's address from its recorded
landing phase (`verify_address`) — **there is no stored static key
table**, because the epoch key IS the dynamic-key trust side.
Allowed-IPs land as routing records and routing is longest-prefix
matching over resolved records. The handshake/session state
machine is a record whose state rides the dynamic binary waveform
(a phase track, never a resting enum, never zero).

**Crypto boundary, plainly:** BLAKE2s is genuinely computed where
the protocol uses it (Noise hash chain, construction/identifier
bootstrap, cookie MAC key derivation shape, transcript hashing) —
`hashlib` carries BLAKE2s. Curve25519 and ChaCha20-Poly1305 have
**no Python stdlib carrier** and are **omitted by name as
primitives** — nothing here fakes a Diffie–Hellman exchange or an
AEAD seal. The field build models the protocol state machine and
the key-agreement *records*, with those named primitives as the
boundary; session records carry explicit
`"omitted:Curve25519"` / `"omitted:ChaCha20-Poly1305"` markers where
the stock protocol would run them.

What is ported:

- **Peer model** — `create_peer` / `resolve_peer`: peer records
  (key-record BLAKE2s digest, preshared-key presence, keepalive)
  landed as payloads; trust = `verify_address` live agreement.
- **Allowed-IPs cryptokey routing** — `add_allowed_ip`, `route`
  (outbound longest-prefix match, v4 and v6), `source_allowed`
  (inbound half: a source must fall inside the sending peer's own
  set).
- **Handshake/session state machine** — `begin_handshake` with the
  genuine BLAKE2s Noise bootstrap and transcript chain
  (`initial_hash_chain`, `mix_hash`), the documented state
  transitions (initiation → established → rekeying → expired,
  cookie-required branch), the §6.1 timer ladder
  (`session_age_action`: 120 s rekey / 180 s reject), and the
  cookie rule (`needs_cookie_reply`: valid MAC1 + under load →
  cookie reply, message type 3).
- **Session state on the waveform** — states are bit patterns
  landed via `land_waveform`; decoding is `waveform_bits`; no
  state is zero and there is no null session.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `peer.c` + `peerlookup.c` — peer hashtables keyed by static Curve25519 public key and by handshake index | Peers as landed payloads (`protocol.Peer`); identity is the dynamic 256-bit address; trust is `verify_address` live agreement, not a stored key table |
| `allowedips.c` — per-peer radix trie (root4/root6) walked per packet in kernel context | Routing records landed per (peer, prefix); `route` / `source_allowed` are longest-prefix matches over resolved payloads |
| `noise.c` session/keypair structs held in kernel memory | Session records as payloads; state carried on the dynamic binary waveform (`land_waveform` phase tracks); transcript hash is the real BLAKE2s chain |
| `timers.c` — kernel timers, workqueues, handshake retries | The timer *ladder* as a pure rule (`session_age_action` over the documented 120/180 s constants); no kernel clock is read |
| `ratelimiter.c` token-bucket state + `cookie.c` cookie state | The cookie *rule* as a pure predicate (`needs_cookie_reply`) and the cookie MAC key derivation shape in BLAKE2s (`cookie_mac_key`); no token buckets held in tables |
| Crypto-library dispatch from `noise.c`/`cookie.c` into per-arch primitive implementations (P2, P3, P9) | BLAKE2s via `hashlib`, once; Curve25519/ChaCha20-Poly1305 omitted by name (below) — no variant picker remains |
| `device.c`, `socket.c`, `netlink.c`, `receive.c`, `send.c`, `queueing.c` — netdev, UDP sockets, netlink config ABI, packet queues (P1, P4, P6, P10) | Nothing to bind: no device, no socket, no queue. Peers/sessions are payloads in one address space; dispatch is by address across the 356 field units |
| `main.c`, the subtree Makefile/Kbuild, `generated/` netlink tables — kernel-module build (P8) | Nothing to build: source-only pure Python; no kernel to load into |

## Omitted by name (no silent skips)

- **Curve25519** — the Diffie–Hellman primitive called throughout
  `noise.c` (the DH steps `es`/`ss`, the precomputed
  static-static, key clamping). Its implementations are per-arch
  assembly in the kernel crypto library. No stdlib carrier; NOT
  faked. Session records mark the DH steps `omitted:Curve25519`.
- **ChaCha20-Poly1305** — the AEAD called by `noise.c` for the
  handshake seals and all transport data. No stdlib carrier; NOT
  faked. Session records mark the seals
  `omitted:ChaCha20-Poly1305`. Consequences stated plainly: no
  transport data is encrypted or decrypted by this build, and no
  session keys are derived.
- **The kernel netdev machinery** — `device.c` (net_device
  registration, xmit/rcv hooks), `socket.c` (UDP sockets, endpoint
  roaming), `netlink.c` + `generated/` (the `wg` configuration
  ABI), `receive.c`, `send.c`, `queueing.c` (packet queues,
  GRO/GSO handling), `peerlookup.c` hashtables, `timers.c` kernel
  timers, `ratelimiter.c`, and the `selftest/` tree.
- **The UDP socket layer** as a whole — endpoints, binding,
  roaming, under-load handshake queueing: there is no network I/O
  in this build at all; it models the protocol, it does not move
  packets.
- **Per-arch accelerated crypto** — the kernel crypto library's
  architecture trees behind the primitives above (x86_64, ARM64
  NEON, AVX-512, MIPS, RISC-V variants) and its runtime selection
  machinery: one BLAKE2s via `hashlib` replaces the BLAKE2s
  copies; the rest is omitted with its primitives, above.
- **BLAKE2s's accelerated copies** — replaced, not omitted: the
  hash itself is ported via `hashlib` (checked against the RFC 7693
  Appendix A vectors).
- **The rest of the kernel tree** — the sparse clone carries only
  the top-level tree files plus this subtree and the wireguard
  selftests path; everything else in the kernel is outside the
  WireGuard protocol surface and was never pulled.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not
establishable here and are not claimed. **No stock interop and no
wire-compatibility with stock WireGuard is claimed**: with
Curve25519 and ChaCha20-Poly1305 omitted by name, this build cannot
complete a real handshake with a stock peer, encrypt transport
data, or be configured by `wg`/`wg-quick`. It is a model of the
protocol's peer, routing, and state-machine surface over the field
layer — named as that, nothing more.
