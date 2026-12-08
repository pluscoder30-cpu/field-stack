"""libsodium — field conversion.

The core primitive surface of libsodium, ported for real from the
public specifications (RFC 7693 BLAKE2b, RFC 8439 Poly1305 and the
ChaCha20 block function — implemented from the RFCs, never copied
from libsodium source) and re-expressed over Chris Ayotte's field
layer v2: keys land as phase records under dynamic 256-bit hash
addressing, trust is live agreement via ``verify_address`` (the
epoch key derived from the landing phase — not a static byte
string in a caller buffer), coherence is measured against his
0.5618 threshold, and the sodium_malloc canary pattern travels
with the key record instead of an OS guard page.

The rest of libsodium's primitive census — signatures, KEMs,
password hashing (Argon2/scrypt), the AEAD constructions, the
full stream/box/secretstream surface, randombytes, and the OS
memory machinery — is omitted BY NAME in README.md, not faked.
"""

from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
)
from .crypto import (
    CANARY_LEN,
    blake2b,
    chacha20_block,
    constant_time_eq,
    generichash,
    guard_intact,
    guarded_key_payload,
    hold_key,
    key_phase_record,
    key_trusted,
    poly1305_mac,
    poly1305_verify,
    quarter_round,
)

__all__ = [
    "CANARY_LEN", "COHERENCE_THRESHOLD", "FIELD_UNITS_TOTAL",
    "FieldAddressSpace", "blake2b", "chacha20_block",
    "constant_time_eq", "generichash", "guard_intact",
    "guarded_key_payload", "hold_key", "key_phase_record",
    "key_trusted", "poly1305_mac", "poly1305_verify",
    "quarter_round",
]
