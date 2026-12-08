# Summary — Dropbear field teardown (wave 6)

Source: `https://github.com/mkj/dropbear` (shallow clone `--depth 1`
into `dropbear/`, read-only inventory only — never modified,
executed, imported, or built).
Clone HEAD: `c5c9b90ed493b8037fdb5578e3e65e7a2b60bd42`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `dropbear/` (working tree excl. `.git`) | 10,209,684 | 967 |
| Field build `dropbear-field/` | 42,914 | 4 |

Shrink factor: **237.9×** — stated plainly: 78% of the clone is the
vendored libtomcrypt (7,589,303 B) + libtommath (388,488 B) crypto
substrate, whose primitives are omitted by name as the boundary; the
field build re-expresses the SSH transport/session surface —
connection state machine, channel model, host-key and auth records,
packet framing — as records over the one field address space, in
pure Python stdlib, on field layer v2 (md5
`29458ebe5af20dee81f8d09396ff1ad3`, verified byte-identical).

## Replaced

- Stored static trust (known-hosts / `authorized_keys` / host-key
  files) → the dynamic-key trust side: `accept_peer` is live
  agreement — `verify_address` re-derivation from the recorded
  phi-walk phase + coherence ≥ 0.5618 — recomputed, stored nowhere.
  (Reported as candidate P-new: stored-static trust tables.)
- `struct sshsession` + fd event loop → `Session` landed records:
  banner → kexinit → kex → newkeys → service → auth → open → closed,
  rekey the one backward edge; every transition lands a new record.
- `struct Channel` table with fds and circular buffers →
  `ChannelSet` records: windows, max packet, byte accounting, EOF /
  close as record states; indexes from 1, MAX_CHANNELS 1000.
- Host-key files at host paths → `land_host_key` records (type name,
  public blob, SHA256 fingerprint); no private key material held.
- Packet queues over a socket → the framing model (uint32 length,
  padding byte, payload, padding) with HMAC-SHA256 over
  (sequence step ‖ frame) genuinely carried by hashlib/hmac;
  sequence steps from 1.

## Omitted by name (headline)

Crypto primitives with no stdlib carrier — Curve25519/X25519,
ChaCha20-Poly1305, AES modes/GCM, ECDH/DH computation, ML-KEM-768 /
sntrup761 hybrids, RSA/DSS/ECDSA/Ed25519 signing — plus the vendored
libtomcrypt/libtommath; the socket/listener/fork server machinery;
PAM and all auth backends (records ported, credential checking not);
the client CLI surface beyond naming (`dbclient`, `dropbearkey`,
`dropbearconvert`, key generation); fuzz/test/manpage/debian trees.
Full list in `dropbear-field/README.md`.

## Checks — 41/41 PASS

`reports/waves6-8/checks/check_dropbear_field.py` / `.output.txt` —
imports only `dropbear_field`, expected values hand-computed
(framing shapes for 4-byte and 1-byte payloads; RFC 4231 Test Case 1
HMAC-SHA-256 published vector cited for the MAC carrier; channel
window arithmetic 24576 → 24476 → 25476 / 24500; MAX_AUTH_TRIES 10).
Covers message numbers verbatim from `src/ssh.h`, framing round-trip
and refusal cases, dynamic addressing (same host key re-landed gets
a new address, both verify), `verify_address` + coherence +
`accept_peer` trust, the full state-machine order and its illegal
edges, auth records, channel model incl. close semantics, waveform
round-trip with no resting phase, dispatch sanity, and the
cross-process persistence gate. First run 41/41, no corrections.

## Pristine verification

`git status --porcelain` in the clone: **0 entries** — the clone is
untouched. All inventory work was read-only (`ls`/`du`/`find`/`grep`/
header reads); nothing in the clone was executed, imported, or built.

## Process notes

No execution-risk notice fired on the clone in this session; the
recorded authorization (Chris's 2026-12-07 18:23 MST go plus prior
tree-wide approvals) stood regardless, and all source handling was
read-only throughout.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; **no stock interop and no wire-compatibility with
stock SSH** (deterministic padding, sequence steps and channel
indexes from 1, and the encryption/kex layer omitted by name).
Pure-Python record handling here is the sandbox stand-in for field
execution, named as such in the README.
