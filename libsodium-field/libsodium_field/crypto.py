"""libsodium core primitives, ported for real from the public specs.

Implemented here FROM THE RFCs (not copied from libsodium source,
which was read only for census, test vectors, and pattern
examination):

* BLAKE2b — RFC 7693 §2-3: IV, sigma permutation schedule, G mixing
  function, parameter block (digest length, key length, fanout 1,
  depth 1), 12 rounds, final-block flag. Supports 1..64-byte output
  and optional keyed hashing (libsodium's crypto_generichash is
  exactly this: BLAKE2b with default 32-byte output).
* Poly1305 — RFC 8439 §2.5: r clamped per §2.5.1, accumulator over
  16-byte blocks modulo 2^130 - 5, tag = (acc + s) mod 2^128.
  libsodium's crypto_onetimeauth.
* ChaCha20 block function — RFC 8439 §2.3 (quarter-round §2.1):
  constants "expand 32-byte k", 8 key words, counter, 3 nonce
  words, 20 rounds (10 column/diagonal double rounds). The block
  function only — the AEAD construction on top of it is omitted
  by name (see README).

THE KEY / ADDRESS RELATIONSHIP — the point of this item.
In libsodium a key is a STATIC BYTE STRING: `crypto_generichash`
takes `const unsigned char *key`, keypair functions fill caller
buffers (`crypto_sign_keypair` writes 32/64-byte arrays), secret
keys live in caller memory for their whole lifetime, guarded at
best by the sodium_malloc canary/mlock machinery. Identity and
trust ARE the bytes: whoever holds the same bytes holds the key,
forever, unchanged.

The field build holds a key differently — as a PHASE RECORD:

* `hold_key` lands a key record payload in the field address
  space. The record carries the key's BLAKE2b digest and its
  purpose — NOT a key table entry keyed by the bytes.
* The record's identity is its dynamic 256-bit address, resolved
  over the epoch key derived from the LANDING PHASE on the phi
  walk (field_layer._epoch_key). The epoch key is stored nowhere;
  it is recomputed from the recorded phase.
* Trust is therefore not "these bytes match a stored row" but
  LIVE AGREEMENT: `key_trusted` re-derives the address from the
  recorded phase and checks it (`verify_address`), and the
  carrier-shape coherence of the record is measured against the
  0.5618 threshold.
* The same key material landed again lands at a NEW address at a
  later epoch — libsodium's static byte string has one identity
  for all time; the field key record's identity moves with the
  waveform, exactly as the dynamic-key trust model requires.
  The crypto primitives themselves are unchanged mathematics —
  BLAKE2b and Poly1305 do not care where their key bytes came
  from; what changed is what a key IS in the system.

MEMORY-GUARD MACHINERY, examined (sodium/utils.c):
libsodium wraps secret allocations with a 16-byte random canary
on both sides, PROT_NONE guard pages before and after, mlock to
keep pages out of swap, and mprotect state flips
(noaccess/readonly/readwrite); sodium_free aborts if a canary
moved. The PATTERN — a secret is never a bare buffer; it travels
with a checkable surround that screams on tamper — is ported
here as `guarded_key_payload` / `guard_intact`: the key record
payload carries a BLAKE2b canary (16 bytes, derived from the key
material) on both sides of the digest, and `guard_intact`
recomputes and compares in constant time. The OS page machinery
itself (mmap guard pages, mlock, mprotect) is omitted by name —
the field space has no pages; its equivalent surround is the
carrier shape + coherence measurement, named as such.

CONSTANT-TIME COMPARISON (crypto_verify/verify.c, sodium_memcmp):
libsodium never compares secrets with memcmp: it OR-accumulates
every byte difference with no early exit and returns through a
volatile/asm-barrier dance so the compiler cannot shortcut it.
`constant_time_eq` ports that pattern faithfully in Python:
full-length XOR accumulation, no early exit, result decided once
at the end. (Python cannot promise machine-level timing; the
pattern — no data-dependent branching on secret bytes — is what
is ported, and that limit is stated, not hidden.)
"""

from __future__ import annotations

import json
import struct

from .field_layer import default_space

# ---------------------------------------------------------------- BLAKE2b
# RFC 7693 §2.1: IV (fractional parts of sqrt of first 8 primes, as in SHA-512)
_B2_IV = [
    0x6A09E667F3BCC908, 0xBB67AE8584CAA73B,
    0x3C6EF372FE94F82B, 0xA54FF53A5F1D36F1,
    0x510E527FADE682D1, 0x9B05688C2B3E6C1F,
    0x1F83D9ABFB41BD6B, 0x5BE0CD19137E2179,
]

# RFC 7693 §2.6: sigma, the message-word permutation schedule (12 rounds,
# rounds 11-12 reuse rows 1-2)
_B2_SIGMA = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15],
    [14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3],
    [11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4],
    [7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8],
    [9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13],
    [2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9],
    [12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11],
    [13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10],
    [6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5],
    [10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0],
]

_MASK64 = (1 << 64) - 1


def _rotr64(x: int, n: int) -> int:
    return ((x >> n) | (x << (64 - n))) & _MASK64


def _b2_g(v, a, b, c, d, x, y):
    v[a] = (v[a] + v[b] + x) & _MASK64
    v[d] = _rotr64(v[d] ^ v[a], 32)
    v[c] = (v[c] + v[d]) & _MASK64
    v[b] = _rotr64(v[b] ^ v[c], 24)
    v[a] = (v[a] + v[b] + y) & _MASK64
    v[d] = _rotr64(v[d] ^ v[a], 16)
    v[c] = (v[c] + v[d]) & _MASK64
    v[b] = _rotr64(v[b] ^ v[c], 63)
    return v


def _b2_compress(h, block: bytes, count: int, is_last: bool):
    m = list(struct.unpack("<16Q", block))
    v = h[:] + _B2_IV[:]
    v[12] ^= count & _MASK64
    v[13] ^= (count >> 64) & _MASK64
    if is_last:
        v[14] ^= _MASK64
    for r in range(12):
        s = _B2_SIGMA[r % 10]
        v = _b2_g(v, 0, 4, 8, 12, m[s[0]], m[s[1]])
        v = _b2_g(v, 1, 5, 9, 13, m[s[2]], m[s[3]])
        v = _b2_g(v, 2, 6, 10, 14, m[s[4]], m[s[5]])
        v = _b2_g(v, 3, 7, 11, 15, m[s[6]], m[s[7]])
        v = _b2_g(v, 0, 5, 10, 15, m[s[8]], m[s[9]])
        v = _b2_g(v, 1, 6, 11, 12, m[s[10]], m[s[11]])
        v = _b2_g(v, 2, 7, 8, 13, m[s[12]], m[s[13]])
        v = _b2_g(v, 3, 4, 9, 14, m[s[14]], m[s[15]])
    return [(h[i] ^ v[i] ^ v[i + 8]) & _MASK64 for i in range(8)]


def blake2b(data: bytes, outlen: int = 64, key: bytes = b"") -> bytes:
    """BLAKE2b per RFC 7693. libsodium's crypto_generichash is this
    function with outlen defaulting to 32 (crypto_generichash_BYTES)
    and an optional key of up to 64 bytes."""
    if not 1 <= outlen <= 64:
        raise ValueError("BLAKE2b output length must be 1..64 bytes")
    if len(key) > 64:
        raise ValueError("BLAKE2b key must be at most 64 bytes")
    # Parameter block (RFC 7693 §2.5): digest_length, key_length,
    # fanout=1, depth=1 XORed into h[0].
    h = _B2_IV[:]
    h[0] ^= 0x01010000 ^ (len(key) << 8) ^ outlen
    # Block sequence (RFC 7693 §2.7): a keyed hash starts with the
    # zero-padded key block (counted as 128 bytes); the message
    # follows in 128-byte blocks, zero-padded only in the final
    # block, which is compressed with the last-block flag. The
    # counter is the number of bytes compressed so far, counting
    # the key block as 128 when a key is present.
    blocks = []
    if key:
        blocks.append(key + b"\x00" * (128 - len(key)))
    for i in range(0, len(data), 128):
        blocks.append(data[i:i + 128])
    if not blocks:
        blocks = [b""]
    count = 0
    for i, blk in enumerate(blocks):
        is_last = i == len(blocks) - 1
        count += len(blk)  # key block is pre-padded: len == 128
        h = _b2_compress(h, blk + b"\x00" * (128 - len(blk)), count, is_last)
    return struct.pack("<8Q", *h)[:outlen]


def generichash(data: bytes, outlen: int = 32, key: bytes = b"") -> bytes:
    """libsodium crypto_generichash shape: BLAKE2b, 32-byte default out."""
    return blake2b(data, outlen=outlen, key=key)


# ---------------------------------------------------------------- Poly1305
# RFC 8439 §2.5
_P1305_P = (1 << 130) - 5


def poly1305_mac(msg: bytes, key: bytes) -> bytes:
    """One-time authenticator per RFC 8439 §2.5.2. `key` is 32 bytes:
    r (clamped) || s. libsodium's crypto_onetimeauth."""
    if len(key) != 32:
        raise ValueError("Poly1305 key must be 32 bytes")
    r = int.from_bytes(key[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:], "little")
    acc = 0
    for i in range(0, len(msg), 16):
        block = msg[i:i + 16]
        n = int.from_bytes(block, "little") + (1 << (8 * len(block)))
        acc = ((acc + n) * r) % _P1305_P
    tag = (acc + s) % (1 << 128)
    return tag.to_bytes(16, "little")


# ---------------------------------------------------------------- ChaCha20
# RFC 8439 §2.1 / §2.3
def _rotl32(x: int, n: int) -> int:
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def quarter_round(a: int, b: int, c: int, d: int):
    """RFC 8439 §2.1 quarter-round on four 32-bit words."""
    a = (a + b) & 0xFFFFFFFF; d = _rotl32(d ^ a, 16)
    c = (c + d) & 0xFFFFFFFF; b = _rotl32(b ^ c, 12)
    a = (a + b) & 0xFFFFFFFF; d = _rotl32(d ^ a, 8)
    c = (c + d) & 0xFFFFFFFF; b = _rotl32(b ^ c, 7)
    return a, b, c, d


def chacha20_block(key: bytes, counter: int, nonce: bytes) -> bytes:
    """RFC 8439 §2.3 block function: 64-byte block. `nonce` is the
    12-byte (IETF) form libsodium exposes as crypto_stream_chacha20_ietf."""
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("ChaCha20 needs a 32-byte key and 12-byte nonce")
    constants = b"expand 32-byte k"
    state = list(struct.unpack("<4I", constants) +
                 struct.unpack("<8I", key) +
                 (counter & 0xFFFFFFFF,) +
                 struct.unpack("<3I", nonce))
    work = state[:]
    for _ in range(10):
        # column rounds
        work[0], work[4], work[8], work[12] = quarter_round(work[0], work[4], work[8], work[12])
        work[1], work[5], work[9], work[13] = quarter_round(work[1], work[5], work[9], work[13])
        work[2], work[6], work[10], work[14] = quarter_round(work[2], work[6], work[10], work[14])
        work[3], work[7], work[11], work[15] = quarter_round(work[3], work[7], work[11], work[15])
        # diagonal rounds
        work[0], work[5], work[10], work[15] = quarter_round(work[0], work[5], work[10], work[15])
        work[1], work[6], work[11], work[12] = quarter_round(work[1], work[6], work[11], work[12])
        work[2], work[7], work[8], work[13] = quarter_round(work[2], work[7], work[8], work[13])
        work[3], work[4], work[9], work[14] = quarter_round(work[3], work[4], work[9], work[14])
    out = [(work[i] + state[i]) & 0xFFFFFFFF for i in range(16)]
    return struct.pack("<16I", *out)


# ------------------------------------------------------- constant-time eq
def constant_time_eq(a: bytes, b: bytes) -> bool:
    """The crypto_verify / sodium_memcmp pattern: OR-accumulate every
    byte difference, no early exit, decide once at the end. Returns
    False for differing lengths only after touching every byte of the
    shorter input's span against the length difference folded in."""
    d = len(a) ^ len(b)
    for i in range(min(len(a), len(b))):
        d |= a[i] ^ b[i]
    return d == 0


def poly1305_verify(tag: bytes, msg: bytes, key: bytes) -> bool:
    """Verify a Poly1305 tag the libsodium way: recompute, then
    constant-time compare (crypto_onetimeauth_verify's shape)."""
    return constant_time_eq(tag, poly1305_mac(msg, key))


# ------------------------------------------- keys as phase records (field)
CANARY_LEN = 16  # sodium/utils.c: CANARY_SIZE 16U — same size, ported pattern


def _canary(key_material: bytes) -> bytes:
    return blake2b(b"field-canary" + key_material, outlen=CANARY_LEN)


def guarded_key_payload(key_material: bytes, purpose: str) -> bytes:
    """A key record payload with the sodium_malloc surround pattern:
    canary || digest-record || canary. The record itself carries the
    key's BLAKE2b digest and purpose — the key bytes are the input to
    the digest and the canary, never a stored table row."""
    digest = blake2b(key_material, outlen=32)
    record = json.dumps({
        "purpose": purpose,
        "key_digest": digest.hex(),
        "key_length": len(key_material),
        "held_as": "phase_record",
    }, sort_keys=True).encode("utf-8")
    c = _canary(key_material)
    return c + record + c


def guard_intact(payload: bytes, key_material: bytes) -> bool:
    """Recompute the canary and constant-time-compare both sides —
    the sodium_free canary check, ported as a pattern."""
    if len(payload) < 2 * CANARY_LEN:
        return False
    expected = _canary(key_material)
    return (constant_time_eq(payload[:CANARY_LEN], expected)
            and constant_time_eq(payload[-CANARY_LEN:], expected))


def hold_key(name: str, key_material: bytes, purpose: str, space=None) -> str:
    """Land a key in the field as a phase record; returns its dynamic
    256-bit address. Contrast libsodium: no static byte-string key in
    a caller buffer, no key table — the record's identity is the
    address resolved over the epoch key derived from its landing
    phase, and the registry entry IS the phase record (landing step,
    phase, carrier shape)."""
    space = space or default_space()
    return space.land("key:" + name, guarded_key_payload(key_material, purpose))


def key_trusted(address: str, space=None) -> bool:
    """Trust by live agreement: re-derive the address from the
    recorded landing phase (verify_address) — nothing is trusted
    because a stored byte string matches."""
    space = space or default_space()
    return space.verify_address(address)


def key_phase_record(address: str, space=None) -> dict:
    """The phase record of a held key: landing step, phase on the phi
    walk, and carrier shape — what the field build holds INSTEAD of a
    static key row."""
    space = space or default_space()
    e = space.entry(address)
    return {
        "landing_step": e["landing_step"],
        "phase": e["phase"],
        "carrier_shape": e["carrier_shape"],
        "dispatch": space.dispatch_unit(address),
    }
