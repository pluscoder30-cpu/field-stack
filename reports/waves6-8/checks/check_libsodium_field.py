"""Wave 8 runnable checks — libsodium-field.

Runs the FIELD package only (imports ONLY libsodium_field; never
imports, executes, or builds the pristine clone). Pure Python
stdlib. Every crypto expectation is a PUBLISHED vector or an
independent-route recomputation — no hand-invented crypto values:

* BLAKE2b-512("abc") and BLAKE2b-512("") are the RFC 7693
  Appendix B/C published digests, cited inline.
* BLAKE2b multi-block and keyed cases are cross-checked against
  hashlib.blake2b — an independent implementation of the same RFC.
* Poly1305 is the RFC 8439 §2.5.2 published vector.
* ChaCha20 quarter-round is RFC 8439 §2.1.1; the block function
  is checked against the RFC 8439 Appendix A.1 all-zero test
  vector (key 0, nonce 0, counter 0).

Includes the required gates: cross-process persistence (key
record resolved + verify_address in a child process), dynamic
addressing (same key material -> new address, both verify),
waveform round-trip + no-zero-phase, coherence vs 0.5618, and
verify_address live agreement.

Corrections record: none needed so far — see summary.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="libsodium-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "libsodium-field"))

from libsodium_field import (
    CANARY_LEN, COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL,
    FieldAddressSpace, blake2b, chacha20_block, constant_time_eq,
    generichash, guard_intact, guarded_key_payload, hold_key,
    key_phase_record, key_trusted, poly1305_mac, poly1305_verify,
    quarter_round,
)
from libsodium_field.field_layer import (
    default_space, phase_at, waveform_bits, waveform_phases,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


space = default_space()

# --- 1. BLAKE2b against published vectors (RFC 7693) --------------------------
# RFC 7693 App. B/C: BLAKE2b-512("abc")
check("blake2b-512 RFC7693 'abc'",
      blake2b(b"abc").hex()
      == "ba80a53f981c4d0d6a2797b69f12f6e94c212f14685ac4b74b12bb6fdbffa2d1"
         "7d87c5392aab792dc252d5de4533cc9518d38aa8dbf1925ab92386edd4009923")
# RFC 7693 App. B/C: BLAKE2b-512("")
check("blake2b-512 RFC7693 empty",
      blake2b(b"").hex()
      == "786a02f742015903c6c6fd852552d272912f4740e15847618a86e217f71f5419"
         "d25e1031afee585313896444934eb04b903a685b1448b755d56f701afe9be2ce")
# Independent route: hashlib (separate implementation of the same RFC).
data300 = bytes(range(256)) * 3
check("blake2b multi-block vs hashlib",
      blake2b(data300, 32) == hashlib.blake2b(data300, digest_size=32).digest())
check("blake2b keyed vs hashlib",
      blake2b(b"data", 32, key=b"k" * 32)
      == hashlib.blake2b(b"data", digest_size=32, key=b"k" * 32).digest())
check("blake2b keyed empty vs hashlib",
      blake2b(b"", 64, key=b"\x00" * 64)
      == hashlib.blake2b(b"", digest_size=64, key=b"\x00" * 64).digest())
check("generichash default is blake2b-32",
      generichash(b"abc") == hashlib.blake2b(b"abc", digest_size=32).digest())
check("blake2b rejects outlen 65", raises(lambda: blake2b(b"x", 65), ValueError))

# --- 2. Poly1305 against the published vector (RFC 8439 §2.5.2) ---------------
P_KEY = bytes.fromhex(
    "85d6be7857556d337f4452fe42d506a80103808afb0db2fd4abff6af4149f51b")
P_MSG = b"Cryptographic Forum Research Group"
check("poly1305 RFC8439 vector",
      poly1305_mac(P_MSG, P_KEY).hex() == "a8061dc1305136c6c22b8baf0c0127a9")
# Empty message: accumulator stays 0, so the tag is exactly s (key[16:]).
check("poly1305 empty message tag == s",
      poly1305_mac(b"", P_KEY) == P_KEY[16:])
check("poly1305_verify accepts its tag",
      poly1305_verify(poly1305_mac(P_MSG, P_KEY), P_MSG, P_KEY))
check("poly1305_verify rejects a flipped tag byte",
      not poly1305_verify(bytes([poly1305_mac(P_MSG, P_KEY)[0] ^ 1])
                            + poly1305_mac(P_MSG, P_KEY)[1:], P_MSG, P_KEY))
check("poly1305 rejects short key",
      raises(lambda: poly1305_mac(b"x", b"short"), ValueError))

# --- 3. ChaCha20 block function (RFC 8439) --------------------------------------
check("quarter-round RFC8439 §2.1.1",
      quarter_round(0x11111111, 0x01020304, 0x9B8D6F43, 0x01234567)
      == (0xEA2A92F4, 0xCB1CF8CE, 0x4581472E, 0x5881C4BB))
# RFC 8439 App. A.1 vector #1: key 0, nonce 0, counter 0.
check("chacha20 block RFC8439 A.1 zero vector",
      chacha20_block(b"\x00" * 32, 0, b"\x00" * 12).hex()
      == "76b8e0ada0f13d90405d6ae55386bd28bdd219b8a08ded1aa836efcc8b770dc7"
         "da41597c5157488d7724e03fb8d84a376a43b8f41518a11cc387b669b2ee6586")
check("chacha20 counter changes the block",
      chacha20_block(b"\x00" * 32, 1, b"\x00" * 12)
      != chacha20_block(b"\x00" * 32, 0, b"\x00" * 12))

# --- 4. Constant-time comparison pattern ---------------------------------------
check("constant_time_eq equal", constant_time_eq(b"abc", b"abc"))
check("constant_time_eq first byte differs",
      not constant_time_eq(b"xbc", b"abc"))
check("constant_time_eq last byte differs",
      not constant_time_eq(b"abx", b"abc"))
check("constant_time_eq length differs",
      not constant_time_eq(b"abcd", b"abc"))

# --- 5. Keys held as phase records (the key/address relationship) --------------
KEYMAT = bytes(range(1, 33))
addr = hold_key("signing", KEYMAT, "message-signing", space=space)
check("key address is 256-bit hex",
      len(addr) == 64 and all(c in "0123456789abcdef" for c in addr))
check("key trusted by live agreement", key_trusted(addr, space=space))
rec = key_phase_record(addr, space=space)
check("phase record carries landing step >= 1", rec["landing_step"] >= 1)
check("phase record phase in (0, 2pi]",
      0.0 < rec["phase"] <= 2.0 * 3.141592653589793)
check("phase record phase == phase_at(step)",
      rec["phase"] == phase_at(rec["landing_step"]))
unit = rec["dispatch"]
check("dispatch within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356
      and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
payload = space.resolve(addr)
check("record payload resolves and guard is intact",
      guard_intact(payload, KEYMAT))
check("guard rejects wrong key material",
      not guard_intact(payload, bytes(range(2, 34))))
check("canary size is libsodium's 16", CANARY_LEN == 16)
import json as _json
record = _json.loads(payload[CANARY_LEN:-CANARY_LEN])
check("record holds the key digest, held_as phase_record",
      record["key_digest"] == blake2b(KEYMAT, outlen=32).hex()
      and record["held_as"] == "phase_record"
      and record["purpose"] == "message-signing")
check("record does NOT hold the raw key bytes",
      KEYMAT.hex() not in payload.hex())
# A MAC computed under a held key still verifies — primitives unchanged.
tag = poly1305_mac(b"field message", KEYMAT)
check("poly1305 under a held key verifies", poly1305_verify(tag, b"field message", KEYMAT))

# --- 6. Dynamic addressing: same key material, later epoch, new address --------
addr2 = hold_key("signing", KEYMAT, "message-signing", space=space)
check("dynamic: identical key material lands at a new address", addr2 != addr)
check("dynamic: both key records verify live",
      key_trusted(addr, space=space) and key_trusted(addr2, space=space))
check("dynamic: later landing has a later step",
      key_phase_record(addr2, space=space)["landing_step"]
      > key_phase_record(addr, space=space)["landing_step"])

# --- 7. Waveform: round-trip, no zero, always moving ----------------------------
bits = [1, 0, 1, 1, 0, 0, 1]
phases = waveform_phases(bits)
check("waveform round-trip", waveform_bits(phases) == bits)
check("waveform never at zero phase",
      all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases))
same = waveform_phases([0, 0, 0])
check("identical bits still advance (dynamic waveform)",
      same[0] != same[1] != same[2])
check("phase_at rejects step 0 (zero does not exist)",
      raises(lambda: phase_at(0), ValueError))

# --- 8. Coherence vs his threshold ----------------------------------------------
check("threshold is his number", COHERENCE_THRESHOLD == 0.5618)
check("intact key record coherence == 1.0", space.coherence(addr) == 1.0)
check("intact key record is_coherent", space.is_coherent(addr))
big_addr = space.land("tamper-target", bytes(range(256)) * 40)
entry = space.entry(big_addr)
pfile = os.path.join(os.environ["FIELD_STORE_DIR"], "field_payloads.bin")
with open(pfile, "r+b") as fh:
    fh.seek(entry["offset"] + 5120)
    fh.write(b"\xff" * 5120)
c = space.coherence(big_addr)
check("tampered coherence in (0,1) and below threshold",
      0.0 < c < COHERENCE_THRESHOLD, f"(measured {c:.3f})")
check("tampered payload is not coherent", not space.is_coherent(big_addr))

# --- 9. Cross-process persistence gate -------------------------------------------
store = os.environ["FIELD_STORE_DIR"]
pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "..", "..", "libsodium-field")
code = (
    "import sys; sys.path.insert(0, %r);"
    "from libsodium_field import FieldAddressSpace, key_trusted, guard_intact;"
    "s = FieldAddressSpace(%r);"
    "p = s.resolve(%r);"
    "print(key_trusted(%r, space=s)); print(guard_intact(p, bytes(range(1, 33))));"
    "print(s.verify_address(%r))"
) % (pkg_dir, store, addr, addr, addr)
out = subprocess.run([sys.executable, "-c", code],
                     capture_output=True, text=True)
check("persistence gate cross-process (key + live agreement + guard)",
      out.stdout.split() == ["True", "True", "True"],
      out.stderr.strip()[:160])

print()
print(f"FAILURES: {failures if failures else 'none'}")
sys.exit(1 if failures else 0)
