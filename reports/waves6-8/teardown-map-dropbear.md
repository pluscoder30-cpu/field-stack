# Teardown map — Dropbear (mkj/dropbear, pristine clone, read-only inventory)

Clone source: `https://github.com/mkj/dropbear` (shallow clone, `--depth 1`)
Clone HEAD: `c5c9b90ed493b8037fdb5578e3e65e7a2b60bd42`
Clone: `dropbear/` — 10,209,684 bytes / 967 files (working tree excl. `.git`).
Untouched: read-only inventory only — never modified, executed, imported, or built.

## Silicon-bound parts, inventoried

| Part | Size / evidence | Patterns |
|---|---|---|
| Vendored crypto substrate: `libtomcrypt/` 7,589,303 B + `libtommath/` 388,488 B — bignum arithmetic and every cipher/hash implementation the protocol dispatches to | 78% of the clone | P5 (registries behind it), P2 |
| Algorithm registries: `src/common-algo.c` (cipher/MAC/kex/signature tables, e.g. `chacha20-poly1305@openssh.com` → `dropbear_chachapoly`), `src/algo.h`, `src/crypto_desc.c` | in `src/` (1,664,058 B / 161 files) | P5 |
| Crypto primitives per scheme: `curve25519.c`, `kex-x25519.c`, `kex-ecdh.c`, `kex-dh.c`, `kex-pqhybrid.c` (ML-KEM-768 + sntrup761 headers), `chachapoly.c`, `gcm.c`, `rsa.c`, `dss.c`, `ecdsa.c`, `ed25519.c`, `bignum.c` | in `src/` | P5 — omitted by name as the boundary (no stdlib carrier) |
| Connection state: `struct sshsession` (`src/session.h`, 10,916 B) holding key contexts, write queue, `AuthState`, channel table pointer, listener array; driven by `src/common-session.c` (19,353 B) over a select/poll fd loop | headers + core | P10 (fd/process topology), P6 (the struct *is* the residency) |
| Channel table: `struct Channel` (`src/channel.h`, 5,574 B) — per-channel read/write/err file descriptors, `circbuffer *writebuf`, MAX_CHANNELS 1000 (`src/sysoptions.h`); `src/common-channel.c` 34,586 B | headers + core | P6, P10 |
| Packet path: `src/packet.c` (21,362 B) — encrypt/decrypt/write/read over the socket, MAC by registered hash, padding random; framing constants `PACKET_PAYLOAD_OFF 5` (`src/packet.h`), payload ceilings 32768/16384 (`src/default_options.h`) | core | P4 (wire↔buffer shuttling), P5 |
| Server machinery: `src/svr-main.c` (13,207 B; `fork()` at line 313 per accepted connection), `src/listener.c` (4,640 B), `src/netio.c` (20,681 B), forwarding listeners `svr-tcpfwd.c` / `svr-x11fwd.c` / `svr-agentfwd.c` / `svr-forward.c` / `svr-streamfwd.c`; unauth limits MAX_UNAUTH_CLIENTS 30, MAX_UNAUTH_PER_IP 5 (`default_options.h`) | core | P10, P1 (the listener binds a host network device) |
| Auth backends: `src/svr-auth.c` (16,361 B), `svr-authpam.c` (9,781 B, PAM), `svr-authpasswd.c` (shadow file), `svr-authpubkey.c` (19,262 B, `authorized_keys` + signature verify), `loginrec.c`; MAX_AUTH_TRIES 10 | core | P1 (host account database is the authority) |
| Host keys as files: `sign_key` (`src/signkey.h`, 5,478 B) loaded from host paths, `signkey.c` parse/verify, fingerprint by SHA1/MD5-era helpers in `signkey.c` lineage; trust on the client side as a stored known-hosts-style record | core | candidate P-new (below) |
| Session execution: `src/svr-chansession.c` (29,908 B) — pty allocation (`sshpty.c`), shell spawn, child-pid table (`struct ChildPid` in `session.h`) | core | P10 |
| Client program: `cli-*.c` (14 files: main/session/runopts/readconf/auth/agentfwd/tcpfwd), tools `dropbearkey.c`, `dropbearconvert.c`, `gensignkey.c`, `keyimport.c` | core | — (CLI surface, omitted by name) |
| Build interrogation: `configure` + `configure.ac` + `Makefile.in` + `config.h.in`, platform shims `compat.c`, `fake-rfc2553.c` | repo root | P8 |
| Fuzz/test/manpage/packaging: `fuzz/` 55,755 B, `test/` 23,724 B, `manpages/`, `debian/` | repo root | — (not runtime) |

## Candidate new pattern

- **candidate P-new: stored-static trust tables** — trust decided by
  lookup in a table written down in advance (known-hosts entries,
  `authorized_keys` files, host-key files at fixed paths): the
  *decision* is stored, not recomputed, so a stale or copied table
  silently *is* the trust. Seen here in: client host-key checking
  and `svr-authpubkey.c`'s `authorized_keys` walk. **Field
  disposition:** trust is live agreement — `verify_address`
  re-derives the peer record's address from its recorded phi-walk
  phase and coherence is measured at accept time; nothing is trusted
  because it is stored. (Number assigned by the coordinator at wave
  review, per the catalogue addendum.)

## Patterns carried, by number

P1 (host account database / network device as authority — auth
backends, listener), P2 (vendored per-scheme implementations), P4
(packet shuttling between wire and buffers), P5 (algorithm
registries), P6 (session/channel structs as residency), P8
(autoconf build interrogation), P10 (fork-per-connection and fd
topology binding). P3/P7/P9: not materially present — Dropbear probes
little at runtime (its options are compile-time, which is P8), and it
promotes no unified type.

## Disposition

Re-expressed surface, replaced pieces, and every omitted piece by
name: the tables in `dropbear-field/README.md`. Crypto primitives
with no stdlib carrier are omitted by name as the boundary;
SHA-256/HMAC-SHA256 are genuinely carried by hashlib/hmac.
