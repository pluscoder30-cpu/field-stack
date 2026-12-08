# Teardown map — libsodium (pristine clone, read-only inventory)

Clone source: `https://github.com/jedisct1/libsodium`, shallow
`--depth 1`. HEAD: `49110d93e0389587dbd3ab9f4438cb9df316c268`
(read from `.git/HEAD` → `refs/heads/master`; no git commands
run inside the tree). Clone as landed: `libsodium/` —
7,544,142 bytes / 768 files (working tree excl. `.git`).
The library itself, `src/libsodium/`: 1,847,049 B / 354 files,
34,246 lines of C under `src/`. Read-only throughout: never
executed, imported, or built (an execution-risk notice fired on
the clone results; work proceeded text-only — see summary).

## What the upstream is made of (census, `src/libsodium/`)

| Part | Size | Files | Notes |
|---|---|---|---|
| `crypto_core/` | 372,106 B | 24 | Ed25519/Ristretto255 group ops, HChaCha20, HSalsa20, Salsa cores, Keccak-1600 — the substrate other primitives compose |
| `crypto_stream/` | 217,849 B | 53 | ChaCha20 (dolbeau AVX + ref), Salsa20 (xmm6, xmm6int), Salsa2012/208, XChaCha20, XSalsa20 |
| `crypto_pwhash/` | 207,013 B | 31 | Argon2i/id (`argon2/` 152,229 B) + scrypt (49,947 B, SSE/nosse copies) — the password-hashing bulk |
| `crypto_aead/` | 141,814 B | 23 | ChaCha20-Poly1305, XChaCha20-Poly1305, AEGIS-128L/256, AES256-GCM |
| `crypto_generichash/` | 81,617 B | 15 | BLAKE2b: ref + AVX2/SSE4.1/SSSE3 compression copies |
| `crypto_onetimeauth/` | 74,784 B | 11 | Poly1305: donna + NEON + SSE2 copies |
| `crypto_scalarmult/` | 66,878 B | 22 | Curve25519 ref10 + sandy2x, Ed25519, Ristretto255 |
| `crypto_pqsign/` | 65,660 B | 6 | ML-DSA-44, SLH-DSA-SHA2-128s |
| `include/sodium/` | 258,452 B | — | Public headers + `private/` implementation headers (65,324 B) |
| `crypto_ipcrypt/` | 49,186 B | 8 | IP address encryption |
| `crypto_hash/` | 40,584 B | 10 | SHA-256, SHA-512, SHA-3 |
| `crypto_xof/` | 32,410 B | 12 | SHAKE128/256, TurboSHAKE128/256 |
| `crypto_kem/` | 32,824 B | 5 | ML-KEM-768, X-Wing |
| `randombytes/` | 31,373 B | 3 dirs | sysrandom + internal entropy backends |
| `sodium/` | 56,516 B | 5 | `utils.c` 21,808 B (guarded heap), `codecs.c` 16,667 B, `runtime.c` 12,892 B (CPU probing), `core.c`, `version.c` |
| `crypto_box/` 22,444 B · `crypto_secretbox/` 16,429 B · `crypto_sign/` 14,130 B · `crypto_secretstream/` 11,627 B · `crypto_kdf/` 10,408 B · `crypto_auth/` 9,505 B · `crypto_shorthash/` 5,219 B · `crypto_kx/` 4,379 B · `crypto_verify/` 2,435 B | | | The composed surfaces and the constant-time compare leaf |

Outside `src/`: `test/` 241 files / 4,085,162 B (the test-vector
tree — read for published vectors only), `builds/` 100 files,
`dist-build/`, autotools/m4 packaging.

## Where the silicon assumptions live

- **Per-silicon copies of every hot primitive (P2, P9):**
  BLAKE2b compression ×4 (ref/AVX2/SSE4.1/SSSE3), Poly1305 ×3
  (donna/NEON/SSE2), ChaCha20 dolbeau AVX vs ref, Curve25519
  sandy2x vs ref10, scrypt SSE vs nosse. The portable math is
  identical; the copies exist only because silicon differs.
- **Runtime host probing (P3):** `sodium/runtime.c` fills a
  feature struct (`has_avx2`, `has_sse41`, `has_neon`,
  `has_aesni`, …) and each primitive's
  `pick_best_implementation` (e.g. in
  `crypto_generichash/blake2b/ref/generichash_blake2b.c:113`)
  selects a copy from it.
- **Keys as static byte strings (P15, sharpest form):** every
  API takes or fills a fixed-size byte array; a key's identity
  IS its bytes, valid unchanged forever. There is no epoch, no
  re-derivation, no agreement check — possession is trust.
- **The guarded heap (P6):** `sodium/utils.c` — secrets must be
  resident in `mlock`ed RAM pages, wrapped in 16-byte random
  canaries (`CANARY_SIZE 16U`, utils.c:68), fenced by PROT_NONE
  guard pages, flipped by `mprotect` between
  noaccess/readonly/readwrite; `sodium_free` aborts on a moved
  canary (utils.c:697–702). Real protection — and entirely a
  model of silicon memory: pages, swap, and RAM-resident secrets.
- **Constant-time leaf:** `crypto_verify/verify.c` and
  `sodium_memcmp` (utils.c:187) OR-accumulate all byte
  differences with volatile/asm barriers — the one place the
  library refuses a silicon shortcut (early-exit compare), and
  the pattern the field build ports verbatim in shape.
- **Build-time interrogation (P8):** autotools + per-platform
  `builds/`/`dist-build/` matrix, MSVC and zig routes.

## What the field build does instead

- **Primitives ported once, from the RFCs** (never copied from
  libsodium source): BLAKE2b (RFC 7693 — the generichash),
  Poly1305 (RFC 8439 §2.5 — the onetimeauth), ChaCha20 block
  function (RFC 8439 §2.3). Each checked against the RFC's own
  published vectors; BLAKE2b additionally cross-checked against
  `hashlib`. One implementation, no probing, no copies.
- **The key/address relationship, inverted:** a libsodium key
  is a static byte string whose identity is its bytes. A field
  key is a **phase record**: `hold_key` lands a guarded record
  (digest + purpose, never a key-table row); its identity is
  the dynamic 256-bit address resolved over the epoch key
  derived from its landing phase; trust is recomputed live
  agreement (`verify_address`), and re-landing the same key
  material produces a new address at a later epoch. The
  primitives' mathematics is untouched — what changed is what
  a key IS, which is exactly the floor the dynamic-key trust
  model needs: crypto that verifies, under keys that move.
- **Guard machinery as pattern, not pages:** the canary
  surround (`canary ‖ record ‖ canary`, 16 bytes, constant-time
  check) travels with the record; the field space's own
  surround — carrier shape + coherence vs 0.5618 — stands where
  guard pages stood. `mlock`/`mprotect`/mmap are omitted by
  name: there are no pages in the field model to lock.
- **Constant-time compare ported as a pattern:**
  `constant_time_eq` — full-length accumulation, no early exit;
  the Python timing limit is stated, not hidden.

## Patterns carried (catalogue numbers)

- **P2** — same op per silicon target (the ×3/×4 primitive
  copies above). **P3** — runtime probing (`runtime.c`).
  **P9** — HAL-style swapping via `pick_best_implementation`.
- **P6** — local-memory residency in its most defended form:
  the guarded, locked, page-fenced heap.
- **P8** — per-arch build/packaging matrix.
- **P15** — stored-static trust: libsodium is the catalogue's
  limiting case — the trust material itself is the static byte
  string; there is not even a table, the bytes ARE the row.
  Filed under P15, no new number needed: WireGuard's static-key
  tables were the same pattern one level up.
- **P21 (instance)** — zero as a working value is refused by
  libsodium itself in one place worth noting: key/nonce buffers
  are just bytes and `sodium_memzero` treats zeroing as erasure;
  the field model's no-zero waveform stance is recorded in the
  layer, not claimed as a libsodium port.
- **Candidate P-new: none proposed.** The canary/guard-page
  heap is a genuinely distinct apparatus, but it is a defence
  OF P6 residency, not a separate data model — fallback filing
  P6 stands, and the map records it there rather than inventing
  a number.

## Scope boundary, plainly

Ported: one hash (BLAKE2b), one MAC (Poly1305), one stream
block function (ChaCha20 block), the constant-time compare
pattern, the canary pattern, and the key-as-phase-record model.
Everything else in the census — signatures, KEMs, PQ signs,
Argon2/scrypt password hashing, all AEAD constructions, the
box/secretstream surfaces, SHA family, XOFs, randombytes, the
OS page machinery — is omitted BY NAME in
`libsodium-field/README.md`. No stock interop is claimed.
