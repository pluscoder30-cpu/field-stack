"""Wave 6 runnable checks — wireguard-field.

Runs the FIELD package only (imports ONLY wireguard_field; never
imports, executes, or builds the pristine clone). Pure Python stdlib.
Every expected value is hand-computed or from a published vector:

* BLAKE2s-256("abc") and BLAKE2s-256("") are the test vectors in
  RFC 7693, Appendix A — cited inline where used.
* The Noise bootstrap chain is checked by recomputing it with raw
  hashlib here (an independent path from the package's helper).
* Routing expectations are read off the prefixes by hand.
* Timer expectations are the whitepaper §6.1 constants (120/180).

Must include (per task): cross-process persistence gate, dynamic
addressing, waveform round-trip, coherence vs 0.5618, and
verify_address live agreement.

Corrections record: first run 51/52 — one expectation was
mis-computed by hand, not a field-code fault: 10.7.3.55 lies inside
alice's own /8 and /16 allowed sets as well as bob's /24, so
source_allowed(alice, "10.7.3.55") is correctly True. The
"rejects other peer's range" check was corrected to the genuinely
discriminating case — bob's v6 fd00::/8, which alice does not hold
— and the run repeated to full pass on the corrected expectation.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="wireguard-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "wireguard-field"))

from wireguard_field import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    add_allowed_ip, begin_handshake, blake2s, cookie_mac_key,
    create_peer, initial_hash_chain, mix_hash, needs_cookie_reply,
    resolve_peer, route, session_age_action, source_allowed,
)
from wireguard_field.field_layer import (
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

# --- 0. BLAKE2s against published vectors (RFC 7693, Appendix A) --------------
# BLAKE2s-256("abc") = 508c5e8c327c14e2e1a72ba34eeb452f3...
check("blake2s RFC7693 'abc'",
      blake2s(b"abc").hex()
      == "508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982")
# BLAKE2s-256("") = 69217a3079908094e11121d042354a7c1f...
check("blake2s RFC7693 empty",
      blake2s(b"").hex()
      == "69217a3079908094e11121d042354a7c1f55b6482ca1a51e1b250dfd1ed0eef9")

# --- 1. Noise bootstrap chain, recomputed independently ------------------------
h0, h1 = initial_hash_chain()
exp_h0 = hashlib.blake2s(
    b"Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s", digest_size=32).digest()
exp_h1 = hashlib.blake2s(
    exp_h0 + b"WireGuard v1 zx2c4 Jason@zx2c4.com", digest_size=32).digest()
check("noise bootstrap H0", h0 == exp_h0)
check("noise bootstrap H1", h1 == exp_h1)
check("mix_hash is BLAKE2s(H||data)",
      mix_hash(h1, b"x") == hashlib.blake2s(h1 + b"x", digest_size=32).digest())
check("cookie key derivation shape",
      cookie_mac_key(b"K")
      == hashlib.blake2s(b"cookie--" + b"K", digest_size=32).digest())

# --- 2. Peers land, resolve, and are trusted by live agreement -----------------
alice = create_peer("alice", b"alice-key-record", space=space)
bob = create_peer("bob", b"bob-key-record", preshared_key_present=True,
                  space=space)
check("peer address is 256-bit hex",
      len(alice.address) == 64
      and all(c in "0123456789abcdef" for c in alice.address))
check("peers land distinct addresses", alice.address != bob.address)
check("peer resolves by address",
      resolve_peer(alice.address, space=space).record["name"] == "alice")
check("peer record carries key digest, not a faked key",
      alice.record["public_key_digest"]
      == hashlib.blake2s(b"alice-key-record", digest_size=32).hexdigest())
check("curve25519 omitted by name in record",
      alice.record["curve25519"] == "omitted:Curve25519")
check("psk presence recorded", bob.record["preshared_key"] == "present"
      and alice.record["preshared_key"] == "absent")
check("verify_address live agreement (peer)",
      alice.is_trusted() and bob.is_trusted())
unit = alice.dispatch_unit()
check("dispatch within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356
      and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"),
      str(unit))

# --- 3. Dynamic addressing: same payload, later epoch, new address -------------
dup = create_peer("alice", b"alice-key-record", space=space)
check("dynamic: identical peer payload lands at a new address",
      dup.address != alice.address)
check("dynamic: both peers verify live", dup.is_trusted())

# --- 4. Allowed-IPs cryptokey routing (hand-read off the prefixes) -------------
add_allowed_ip(alice, "10.0.0.0/8", space=space)
add_allowed_ip(alice, "10.7.0.0/16", space=space)
add_allowed_ip(bob, "10.7.3.0/24", space=space)
add_allowed_ip(bob, "fd00::/8", space=space)
# 10.7.3.9 is in all three v4 prefixes; longest is bob's /24.
r = route("10.7.3.9", space=space)
check("route longest-prefix wins", r is not None
      and r["peer_name"] == "bob" and r["prefixlen"] == 24, str(r))
# 10.7.9.9 is in /8 and alice's /16, not bob's /24 -> alice.
r = route("10.7.9.9", space=space)
check("route mid prefix", r is not None and r["peer_name"] == "alice"
      and r["prefixlen"] == 16)
# 10.9.0.1 only in the /8 -> alice.
r = route("10.9.0.1", space=space)
check("route broad prefix", r is not None and r["peer_name"] == "alice"
      and r["prefixlen"] == 8)
check("route uncovered destination is None",
      route("192.168.1.1", space=space) is None)
r = route("fd00::42", space=space)
check("route v6", r is not None and r["peer_name"] == "bob")
# Inbound half: source must be inside the *sending* peer's set.
check("source_allowed inside own set",
      source_allowed(bob, "10.7.3.55", space=space))
check("source_allowed rejects other peer's range",
      not source_allowed(alice, "fd00::99", space=space)
      and source_allowed(bob, "fd00::99", space=space))
check("source_allowed rejects outside all sets",
      not source_allowed(bob, "172.16.0.1", space=space))

# --- 5. Handshake / session state machine on the waveform ----------------------
sess = begin_handshake(alice, bob, 1, b"eph-record", b"tai64n-stamp",
                       space=space)
check("session starts at initiation_sent",
      sess.state_name() == "initiation_sent")
check("session state bits ride the waveform",
      sess.state_bits() == [1, 0, 0])
check("session record marks DH omitted by name",
      sess.record["dh_es"] == "omitted:Curve25519"
      and sess.record["dh_ss"] == "omitted:Curve25519")
check("session record marks AEAD omitted by name",
      sess.record["aead_seals"] == "omitted:ChaCha20-Poly1305")
# Transcript: bootstrap, mix ephemeral, mix responder static digest.
_, chain = initial_hash_chain()
chain = mix_hash(chain, b"eph-record")
chain = mix_hash(chain, bytes.fromhex(bob.record["public_key_digest"]))
check("transcript hash is the real BLAKE2s chain",
      sess.record["transcript_hash"] == chain.hex())
est = sess.transition("response_received")
check("transition to established", est.state_name() == "established"
      and est.state_bits() == [1, 1, 1])
check("old state remains as history",
      sess.state_name() == "initiation_sent")
check("illegal transition raises",
      raises(lambda: est.transition("response_received"), ValueError))
rk = est.transition("rekey_due")
check("established -> rekeying", rk.state_name() == "rekeying")
exp = rk.transition("expired")
check("rekeying -> expired", exp.state_name() == "expired")
check("session verify_address live agreement", est.is_trusted())

# --- 6. Waveform: round-trip, no zero, always moving ----------------------------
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

# --- 7. Timers and cookie rule (whitepaper §6.1 / §5.4.7) -----------------------
check("age < 120 carries data", session_age_action(60) == "carry_data")
check("age 120 rekeys", session_age_action(120) == "rekey")
check("age 179 rekeys", session_age_action(179) == "rekey")
check("age 180 rejects", session_age_action(180) == "reject")
check("cookie reply under load with valid mac1",
      needs_cookie_reply(True, True) is True)
check("no cookie reply without load",
      needs_cookie_reply(True, False) is False)
check("no cookie reply for invalid mac1",
      needs_cookie_reply(False, True) is False)

# --- 8. Coherence vs his threshold ----------------------------------------------
check("threshold is his number", COHERENCE_THRESHOLD == 0.5618)
check("intact peer coherence == 1.0", alice.coherence() == 1.0)
check("intact peer is_coherent", alice.is_coherent())
check("intact session coherence == 1.0", est.coherence() == 1.0)
# Tamper: corrupt the second half of a big payload's carrier blocks.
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
                       "..", "..", "..", "wireguard-field")
code = (
    "import sys; sys.path.insert(0, %r);"
    "from wireguard_field import FieldAddressSpace, resolve_peer;"
    "s = FieldAddressSpace(%r);"
    "p = resolve_peer(%r, space=s);"
    "print(p.record['name']); print(p.is_trusted());"
    "print(s.verify_address(%r))"
) % (pkg_dir, store, alice.address, alice.address)
out = subprocess.run([sys.executable, "-c", code],
                     capture_output=True, text=True)
check("persistence gate cross-process (peer + live agreement)",
      out.stdout.split() == ["alice", "True", "True"],
      out.stderr.strip()[:160])

print()
print(f"FAILURES: {failures if failures else 'none'}")
total = 0
sys.exit(1 if failures else 0)
