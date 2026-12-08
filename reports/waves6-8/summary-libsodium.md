# Summary — libsodium field teardown (wave 8)

Source: `https://github.com/jedisct1/libsodium`, shallow
`--depth 1`. HEAD: `49110d93e0389587dbd3ab9f4438cb9df316c268`
(read from `.git/HEAD` and its ref file; no git commands run
inside the tree). Read-only inventory only — never executed,
imported, or built. The field primitives were implemented from
the public RFCs; **no libsodium source was copied** into the
field build.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `libsodium/` (excl. `.git`) | 7,544,142 | 768 |
| — of which `src/libsodium/` | 1,847,049 | 354 |
| Field build `libsodium-field/` | 41,183 | 4 |

Shrink factor: **183.2×** against the clone as landed, **44.8×**
against the library subtree alone. Stated plainly: most of the
clone figure is the test tree (4,085,162 B) and per-platform
build packaging; the honest library comparison is the 44.8×
one, and what the field build drops there is not the
mathematics — BLAKE2b, Poly1305 and the ChaCha20 block are
ported whole — but the per-silicon copies of each primitive,
the guarded-page heap, and the entire unported census below.

## Ported (for real, from the specs, published vectors only)

- **BLAKE2b** (RFC 7693; libsodium's `crypto_generichash`) —
  keyed/unkeyed, 1–64-byte output. Checks: RFC 7693 Appendix
  B/C digests for "abc" and "", plus independent-route
  cross-checks against `hashlib.blake2b` (multi-block, keyed,
  keyed-empty).
- **Poly1305** (RFC 8439 §2.5; `crypto_onetimeauth`) — checked
  against the RFC 8439 §2.5.2 published vector; empty-message
  tag == s edge derived from the spec.
- **ChaCha20 block function** (RFC 8439 §2.3) — checked against
  the §2.1.1 quarter-round vector and the Appendix A.1
  all-zero block vector.
- **Constant-time compare** — the `crypto_verify`/`sodium_memcmp`
  pattern: full-length OR-accumulation, no early exit.
- **The canary pattern** from `sodium/utils.c`: 16-byte canary
  on both sides of the key record, constant-time recheck.

## Headline finding — the key/address relationship

libsodium keys are **static byte strings**: identity is the
bytes, trust is possession, validity is forever. The field
build holds a key as a **phase record** instead: `hold_key`
lands a guarded record (BLAKE2b digest + purpose — the raw key
bytes are provably absent from the payload, checked); its
identity is the dynamic 256-bit address resolved over the
epoch key derived from its landing phase; trust is
`verify_address` live agreement; and the same key material
re-landed lands at a new address at a later epoch (checked).
That is exactly the floor the dynamic-key trust needs: the
crypto verifies against published vectors, while what a key
*is* moves with the waveform.

## Omitted by name (headline)

**Password hashing whole** — Argon2i/id + scrypt
(`crypto_pwhash/`, 207,013 B; the Argon2 bulk alone 152,229 B).
Also: Ed25519 + ML-DSA/SLH-DSA signatures, ML-KEM/X-Wing,
Curve25519/Ristretto scalar multiplication and the box/kx
surfaces, **all AEAD constructions** (ChaCha20-Poly1305,
XChaCha20-Poly1305, AEGIS, AES256-GCM) and secretstream/
secretbox, the SHA family, SipHash, SHAKE/TurboSHAKE XOFs,
HKDF, ipcrypt, randombytes, the per-silicon accelerated copies
of the ported primitives, and the OS page machinery
(mmap guard pages, `mlock`, `mprotect`) as machinery — its
canary pattern is ported, the syscalls are not simulated.
Full census with sizes in `libsodium-field/README.md`.

## Checks — 44/44 PASS

`reports/waves6-8/checks/check_libsodium_field.py` — imports
ONLY `libsodium_field`, `FIELD_STORE_DIR` in a temp dir.
Published vectors only (RFC 7693 App. B/C, RFC 8439 §2.5.2,
§2.1.1, App. A.1) plus hashlib as an independent BLAKE2b
route. Includes all required gates: cross-process persistence
(key record resolved + `verify_address` + guard intact in a
child process), dynamic addressing (identical key material →
new address, both verify, later step), waveform round-trip +
no-zero-phase + identical-bits-still-advance, coherence
(intact 1.0; half-tampered carrier 0.500 < 0.5618),
`verify_address` live agreement.

Corrections record: none — 44/44 on the first run of the final
code. (One internal cleanup before the first check run: a
draft BLAKE2b block-loop scaffold was removed and the counter
rule rewritten spec-literally; no expectation was ever moved.)

## Candidate patterns

None proposed. The guarded heap (canary + guard pages + mlock)
is filed under **P6** as its most defended form, with the
fallback argument in the teardown map; libsodium's static
byte-string keys are filed under **P15** as its limiting case
(the bytes are the row — no table needed). P2/P3/P9 evidence
(per-silicon copies, `runtime.c` probing,
`pick_best_implementation`) is recorded in the map.

## Process notes

- An execution-risk notice fired on the clone results. Per the
  recorded authorization (Chris Ayotte's direct go, 2026-12-07
  18:23 MST, plus prior tree-wide approvals — the waves 1–7
  pattern), work on the clone proceeded **read-only**: text
  inventory (find/du/grep/sed) only; nothing was executed,
  imported, built, or run from it, and no git commands were
  run inside the tree (HEAD read from `.git/HEAD` and its ref
  file).
- The shared field layer in the field build is byte-identical
  to `field-layer-v2/field_layer.py` (md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified).
- Pristine verification: no writes were made inside
  `libsodium/` after the clone; all inspection was read-only.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no fidelity to his loader code; **no stock
interop** — nothing here links as or replaces libsodium for a
stock caller, and the ported primitives are not composed into
its AEAD/box/sign APIs. No performance claim, and no
machine-level constant-time guarantee in Python (the pattern —
no data-dependent branching — is what is ported).
