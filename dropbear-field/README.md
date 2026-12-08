# Dropbear — field conversion (wave 6, field layer v2)

The small SSH server/client, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, dynamic 256-bit hash addressing whose trust side is live
agreement, the phi walk, the dynamic binary waveform (zero does not
exist), wave carriers, and coherence measured against 0.5618 (see
`dropbear_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point

Dropbear's SSH *model* is small and portable: a connection state
machine, a channel table, host-key and auth records, and a binary
packet framing. What makes the stock clone 10,209,684 bytes is
everything around that model: the vendored libtomcrypt (7,589,303 B)
and libtommath (388,488 B) crypto implementations, the per-algorithm
C files for every key-exchange, cipher and signature scheme, the
socket/listener/fork server machinery that binds the model to a
host's network and process topology, and the client program wrapped
around the same core.

So this conversion ports the SSH transport/session surface itself,
once, in **pure Python stdlib**: sessions, peers, channels, host keys
and auth attempts land as field payloads; trust is live agreement —
`verify_address` re-derives a peer record's address from its recorded
phi-walk phase and `is_coherent` measures its carrier shape — never a
stored static host-key table. The pieces hashlib/hmac genuinely carry
(SHA-256, HMAC-SHA256) are genuinely used; the crypto primitives with
no stdlib carrier are omitted by name below, not faked.

What is ported:

- **Packet framing model** (`src/packet.c`) — `frame_packet` /
  `parse_packet`: uint32 packet_length, padding-length byte, payload,
  padding (≥ 4 bytes, block-aligned), with stock's payload ceilings
  (TRANS_MAX_PAYLOAD_LEN 16384 / RECV_MAX_PAYLOAD_LEN 32768,
  `src/default_options.h`) carried as record limits. The MAC is
  HMAC-SHA256 over (sequence step ‖ frame), genuinely computed by
  hashlib/hmac; the sequence is a phi-walk step starting at 1.
- **Connection state machine** (`src/common-session.c`,
  `struct sshsession` in `src/session.h`) — `Session`: banner →
  kexinit → kex → newkeys → service → auth → open → closed, with
  rekey (open → kexinit) as the one backward edge. Every transition
  lands a new record; history is carried on the record.
- **Channel model** (`struct Channel`, `src/channel.h`) —
  `ChannelSet`: open with type name / remote channel / windows /
  max packet, window-adjust, data byte accounting against the
  windows, EOF and close as landed record states. Local indexes
  start at 1; MAX_CHANNELS 1000 (`src/sysoptions.h`) caps the table.
- **Host-key records** (`sign_key`, `src/signkey.h`) —
  `land_host_key`: key-type name + public blob + OpenSSH-style
  SHA256 fingerprint, landed as a payload. Private key material is
  held nowhere in this build.
- **Auth records** (`struct AuthState`, `src/auth.h`) — `AuthLog`:
  attempts as landed records (username, method name, outcome,
  attempt number from 1), capped at MAX_AUTH_TRIES 10
  (`src/default_options.h`). Records only — the backends are omitted
  by name below.
- **Message numbers** verbatim from `src/ssh.h` (DISCONNECT 1 …
  CHANNEL_FAILURE 100).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `known_hosts` / static host-key verification — trust as a stored table consulted at connect time | The dynamic-key trust side of the layer: a peer record is accepted by live agreement (`accept_peer` = `verify_address` re-derivation + coherence ≥ 0.5618), recomputed at accept time, stored nowhere |
| `struct sshsession` + `common-session.c` — one mutable C struct per connection, freed at exit | `Session` records landed in the one address space; a transition lands a new record, the old state remains in the record's history — nothing is freed to a null resting value |
| `struct Channel` table with file descriptors and circular buffers (`channel.h`, `circbuffer.c`) | `ChannelSet` records: the channel model (windows, max packet, byte counts, eof/close state) over resolved payloads; no descriptors, no buffers |
| `signkey.c` host-key files read from disk paths (`/etc/dropbear/`, `~/.ssh/`) | Host-key records landed by address; the fingerprint is computed from the blob at landing |
| `packet.c` write/read queues over a socket fd, sequence counters starting at 0 | The framing model over payloads; sequence as a phi-walk step starting at 1 (zero does not exist) |
| The vendored crypto registries (`algo.c`/`common-algo.c` tables of ciphers, hashes, kex and signature schemes — P5) | Only what hashlib/hmac carry is used (SHA-256, HMAC-SHA256); every other registered scheme is omitted by name, so there is no registry to dispatch through |
| The autoconf build (`configure`, `Makefile.in`, per-platform `config.h`) (P8) | Nothing to build: source-only pure Python, loads identically everywhere |

## Omitted by name (no silent skips)

- **Crypto primitives with no stdlib carrier** — Curve25519 /
  X25519 key exchange (`src/curve25519.c`, `src/kex-x25519.c`),
  ChaCha20-Poly1305 (`src/chachapoly.c`), AES modes and GCM
  (`src/gcm.c`, libtomcrypt's cipher modes), ECDH/DH group exchange
  as computation (`src/kex-ecdh.c`, `src/kex-dh.c`, `src/dh_groups.c`),
  the post-quantum hybrids (`src/kex-pqhybrid.c`, ML-KEM-768,
  sntrup761), and all signature primitives: RSA, DSS, ECDSA, Ed25519
  signing and verification (`src/rsa.c`, `src/dss.c`, `src/ecdsa.c`,
  `src/ed25519.c`, `src/signkey.c`'s verify path, security-key
  `sk-*` variants). Omitted as the boundary: the *records* of keys
  and kex states land here; the mathematics of agreement and
  signing does not, and is not faked.
- **The vendored crypto libraries** — `libtomcrypt/` (7,589,303 B)
  and `libtommath/` (388,488 B): the bignum and cipher substrate the
  omitted primitives stand on.
- **The socket/forking server machinery** — `src/svr-main.c`
  (listener + `fork()` per connection), `src/listener.c`,
  `src/netio.c`, `src/svr-session.c`, the select/poll event loop in
  `src/common-session.c`, TCP/X11/agent forwarding listeners
  (`src/svr-tcpfwd.c`, `src/svr-x11fwd.c`, `src/svr-agentfwd.c`,
  `src/svr-forward.c`, `src/svr-streamfwd.c`). No sockets, no
  processes, no topology in the field build.
- **PAM and the auth backends** — `src/svr-authpam.c` (PAM),
  `src/svr-authpasswd.c` (shadow-file password checking),
  `src/svr-authpubkey.c` / `svr-authpubkeyoptions.c` (signature
  checking against `authorized_keys`), login recording
  (`src/loginrec.c`), and the shell/session execution side
  (`src/svr-chansession.c`, `src/sshpty.c`). The auth *records* are
  ported; what would check a credential is not.
- **The client CLI surface beyond naming** — the `dbclient` program:
  `src/cli-main.c`, `cli-session.c`, `cli-runopts.c`, `cli-readconf.c`
  (config files), `cli-auth*.c`, `cli-agentfwd.c`, `cli-tcpfwd.c`,
  plus the sibling tools `dropbearkey`, `dropbearconvert`,
  `gensignkey`/`genrsa`/`gendss`/`gened25519` key generation and
  `keyimport.c` format conversion. Named here; no command line is
  ported.
- **The clone's fuzz/test/manpage/debian trees** — `fuzz/`, `test/`,
  `manpages/`, `debian/` — not part of the ported surface; the field
  build carries its own checks (see
  `../reports/waves6-8/checks/check_dropbear_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. This
build does not import or link stock Dropbear anywhere, opens no
socket, and claims **no stock interop and no wire-compatibility with
stock SSH**: the framing shape and message numbers follow the stock
documents, but padding here is deterministic, sequence steps start
at 1, channel indexes start at 1, and the encryption/MAC/key-exchange
layer that would make a frame a real SSH packet is omitted by name
above. Pure-Python record handling here is the sandbox stand-in for
field execution, named as such.
