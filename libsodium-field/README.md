# libsodium — field conversion

libsodium's core primitive surface, with its static-key model and
its per-silicon accelerated copies removed, and replaced by Chris
Ayotte's field layer v2: one holographic address space, dynamic
256-bit hash addressing (the epoch key is derived from the
epoch's phase on the phi walk — it is not stored), live-agreement
trust via `verify_address`, data carried on a wave carrier whose
shape is the payload's identity, coherence measured against his
0.5618 threshold, and binary state carried on the dynamic binary
waveform, where zero does not exist (see
`libsodium_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Pristine clone `libsodium/` (excl. `.git`) | 7,544,142 | 768 |
| — of which `src/libsodium/` (the library itself) | 1,847,049 | 354 |
| Field build `libsodium-field/` | 41,183 | 4 |

## Honest starting point

libsodium is the modern crypto floor: hashing, MACs, AEAD,
signatures, key exchange, password hashing — one C library,
~34,246 lines under `src/`, whose primitives each exist as a
reference implementation plus per-silicon accelerated copies
(AVX2/SSE4.1/SSSE3 BLAKE2b compression, donna/NEON/SSE2 Poly1305,
dolbeau ChaCha20, sandy2x Curve25519) selected at runtime by CPU
probing (`sodium/runtime.c`). Its keys are **static byte
strings**: a key is a caller-owned buffer of bytes, its identity
is those bytes, and it stays valid unchanged forever — guarded,
at best, by the `sodium_malloc` machinery (16-byte random
canaries, PROT_NONE guard pages, `mlock`, `mprotect` flips in
`sodium/utils.c`).

This conversion ports three primitives **for real, from the
public specifications — no libsodium source is copied**:

- **BLAKE2b** (RFC 7693) — libsodium's `crypto_generichash`:
  full compression function, parameter block, keyed and unkeyed,
  1–64-byte output. Checked against the RFC 7693 Appendix B/C
  published digests and cross-checked against `hashlib`.
- **Poly1305** (RFC 8439 §2.5) — libsodium's
  `crypto_onetimeauth`: clamped r, mod-2^130−5 accumulator.
  Checked against the RFC 8439 §2.5.2 published vector.
- **ChaCha20 block function** (RFC 8439 §2.3, quarter-round
  §2.1) — checked against the RFC §2.1.1 quarter-round vector
  and the Appendix A.1 all-zero block vector. The block function
  only; the AEAD construction over it is omitted by name.

And it replaces **what a key is**:

| Stock piece | Field replacement |
|---|---|
| Key = static byte string in a caller buffer (`crypto_*_keybytes()` arrays, keypair functions filling caller memory) | Key = **phase record**: `hold_key` lands a guarded key record; its identity is the dynamic 256-bit address resolved over the epoch key derived from its landing phase; the registry entry (landing step, phase, carrier shape) is the record |
| Trust = possessing / matching the stored bytes | Trust = **live agreement**: `key_trusted` re-derives the address from the recorded phase (`verify_address`); nothing is trusted because a byte string matches a row |
| Same key bytes = same identity forever | Same key material landed again lands at a **new address at a later epoch** — identity moves with the waveform (the dynamic-key contrast, stated exactly) |
| `sodium_malloc` guard machinery: 16-byte random canary both sides, PROT_NONE guard pages, `mlock`, `mprotect` state flips (`sodium/utils.c`, 21,808 B) | The **pattern** ported: the key record payload is `canary ‖ record ‖ canary` with a 16-byte BLAKE2b canary (`CANARY_SIZE` is 16 in the stock source too), checked by `guard_intact` in constant time. The OS page machinery is omitted by name — the field space's surround is the carrier shape + coherence measurement |
| `crypto_verify_*` / `sodium_memcmp`: OR-accumulated difference, no early exit, volatile/asm barrier against compiler shortcut | `constant_time_eq`: the same pattern in Python — full-length XOR accumulation, decision once at the end. (Python cannot promise machine-level timing; that limit is stated in the module, not hidden) |
| Per-arch accelerated copies + `sodium/runtime.c` CPU probing picking the fastest (P2, P3, P9) | One implementation per primitive, from the RFC, everywhere identical; dispatch is by address across the 356 field units |
| `sodium_memzero`, secure allocation lifetimes tied to RAM pages (P6) | Payloads land in the one address space; supersession is a new landing, history kept |

## Omitted by name (no silent skips)

The full primitive census not carried, with sizes as measured
in the pristine tree (`src/libsodium/` subtrees):

- **Password hashing — the Argon2 bulk**: `crypto_pwhash/`
  207,013 B / 31 files — Argon2i/Argon2id (`argon2/` alone
  152,229 B) and scrypt (`scryptsalsa208sha256/`, 49,947 B
  incl. its SSE/nosse copies). Omitted whole: memory-hard KDF
  tuning (opslimit/memlimit) is a silicon-RAM cost model with
  no field equivalent claimed here.
- **Signatures**: `crypto_sign/` (Ed25519, 14,130 B) and
  `crypto_pqsign/` (ML-DSA-44, SLH-DSA, 65,660 B).
- **Key encapsulation**: `crypto_kem/` (ML-KEM-768, X-Wing,
  32,824 B).
- **Scalar multiplication**: `crypto_scalarmult/` (Curve25519
  ref10 + sandy2x, Ed25519, Ristretto255 — 66,878 B), and with
  it `crypto_box/` (22,444 B), `crypto_kx/` (4,379 B), and the
  group operations in `crypto_core/` (372,106 B — Ed25519 /
  Ristretto255 / HChaCha20 / HSalsa20 / Salsa cores, Keccak).
- **AEAD constructions**: `crypto_aead/` (ChaCha20-Poly1305,
  XChaCha20-Poly1305, AEGIS-128L/256, AES256-GCM — 141,814 B)
  and `crypto_secretstream/` (11,627 B), `crypto_secretbox/`
  (16,429 B). The ChaCha20 block function and Poly1305 are
  ported; the constructions composing them are not.
- **Stream ciphers as a surface**: `crypto_stream/` (217,849 B
  — Salsa20/XSalsa20 families and their xmm6/dolbeau copies)
  beyond the one ChaCha20 block function ported.
- **Hashes beyond BLAKE2b**: `crypto_hash/` (SHA-256, SHA-512,
  SHA-3 — 40,584 B); `crypto_auth/` HMAC family (9,505 B);
  `crypto_shorthash/` SipHash24 (5,219 B); `crypto_xof/`
  (SHAKE128/256, TurboSHAKE — 32,410 B); `crypto_kdf/`
  (BLAKE2b KDF, HKDF — 10,408 B); `crypto_ipcrypt/` (49,186 B).
- **The rest of BLAKE2b's and Poly1305's own trees**: the
  AVX2/SSE4.1/SSSE3 compression copies in
  `crypto_generichash/` (81,617 B total subtree) and the
  donna/NEON/SSE2 Poly1305 copies in `crypto_onetimeauth/`
  (74,784 B total subtree) — the primitives are ported once,
  from the RFCs; the per-silicon copies are the silicon.
- **randombytes** (31,373 B): OS entropy plumbing
  (sysrandom/internal backends) — a host-OS surface, not a
  primitive; no entropy source is faked here.
- **The OS memory machinery as machinery**: `sodium/utils.c`'s
  mmap guard pages, `mlock`/`mprotect` syscalls, and the
  base64/hex codecs in `sodium/codecs.c` (16,667 B) — the
  canary *pattern* is ported (above); the page syscalls have
  no field equivalent and are not simulated.
- **Build/packaging**: `builds/` (100 files), `dist-build/`,
  autotools/m4, MSVC/zig build files — per-target packaging
  (P8), gone with the build step.
- **The test tree** (241 files, 4,085,162 B incl. vectors):
  read for its published vectors only; not carried.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field (the local store is the named stand-in); no
fidelity to his loader code; no stock interop — this build
cannot link against or replace libsodium for any stock caller,
and its Poly1305/ChaCha20 pieces, while vector-exact, are not
composed into libsodium's AEAD APIs. No performance claim: the
pure-Python primitives are the portable mathematics, not a
replacement for the accelerated copies' throughput.
Constant-time behaviour is the *pattern* (no data-dependent
branching), not a machine-level timing guarantee in Python.
