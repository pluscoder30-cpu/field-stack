"""Wave 6 runnable checks — dropbear-field.

Runs the FIELD package only (dropbear_field only; never imports or
executes the pristine Dropbear clone). Expected values are
hand-computed:

* Framing: payload of 4 bytes -> (4 + 5) % 8 = 1, pad = 8 - 1 = 7
  (>= 4), packet_length = 1 + 4 + 7 = 12, frame = 16 bytes.
  Payload of 1 byte -> (1 + 5) % 8 = 6, pad = 2 < 4, so pad = 10,
  packet_length = 1 + 1 + 10 = 12, frame = 16 bytes.
* HMAC carrier genuineness: RFC 4231 Test Case 1 — key 0x0b x 20,
  data "Hi There" -> HMAC-SHA-256
  b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7
  (published vector, hand-verifiable against the RFC).
* Channel windows: start 24576 (stock DEFAULT_RECV_WINDOW scale);
  send 100 -> 24476; adjust +1000 -> 25476; receive 76 -> 24500.
* Auth attempts count from 1; the cap is stock MAX_AUTH_TRIES = 10.

Corrections record: first run 41/41 PASS, no corrections needed.
"""
import hashlib
import hmac as hmac_mod
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="dropbear-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "dropbear-field"))

import dropbear_field as db
from dropbear_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    waveform_bits,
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

# 1. Message numbers verbatim from src/ssh.h
check("message numbers match src/ssh.h",
      (db.MSG_DISCONNECT, db.MSG_KEXINIT, db.MSG_NEWKEYS, db.MSG_USERAUTH_REQUEST,
       db.MSG_USERAUTH_SUCCESS, db.MSG_CHANNEL_OPEN, db.MSG_CHANNEL_DATA,
       db.MSG_CHANNEL_CLOSE) == (1, 20, 21, 50, 52, 90, 94, 97))

# 2. Packet framing model, hand-computed shapes
payload4 = bytes([db.MSG_KEXINIT]) + b"abc"
frame4 = db.frame_packet(payload4)
check("frame of 4-byte payload is 16 bytes, packet_length 12",
      len(frame4) == 16 and int.from_bytes(frame4[:4], "big") == 12 and frame4[4] == 7,
      str((len(frame4), int.from_bytes(frame4[:4], "big"), frame4[4])))
check("frame round-trip returns the payload", db.parse_packet(frame4) == payload4)
frame1 = db.frame_packet(b"\x01")
check("frame of 1-byte payload pads to 10, packet_length 12",
      len(frame1) == 16 and frame1[4] == 10 and db.parse_packet(frame1) == b"\x01")
check("empty payload refused (no zero-length payload)", raises(lambda: db.frame_packet(b""), ValueError))
check("oversize payload refused at the trans ceiling",
      raises(lambda: db.frame_packet(b"x" * (db.ssh.TRANS_MAX_PAYLOAD_LEN + 1)), ValueError)
      if hasattr(db, "ssh") else raises(lambda: db.frame_packet(b"x" * 16385), ValueError))
bad = bytearray(frame4); bad[0] = 99
check("parse rejects a lying packet_length", raises(lambda: db.parse_packet(bytes(bad)), ValueError))

# 3. HMAC-SHA256 genuinely carried (RFC 4231 Test Case 1, published vector)
rfc = hmac_mod.new(b"\x0b" * 20, b"Hi There", hashlib.sha256).hexdigest()
check("stdlib HMAC-SHA256 matches RFC 4231 test case 1",
      rfc == "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7", rfc[:16])
key = b"field-mac-key"
mac = db.packet_mac(key, 1, frame4)
manual = hmac_mod.new(key, (1).to_bytes(4, "big") + frame4, hashlib.sha256).digest()
check("packet_mac is HMAC-SHA256 over (step || frame)", mac == manual and len(mac) == 32)
check("verify_packet_mac accepts its own mac and rejects a flipped one",
      db.verify_packet_mac(key, 1, frame4, mac)
      and not db.verify_packet_mac(key, 1, frame4, bytes([mac[0] ^ 1]) + mac[1:]))
check("sequence step zero refused (zero does not exist)",
      raises(lambda: db.packet_mac(key, 0, frame4), ValueError))
check("mac differs by sequence step (dynamic, not static)",
      db.packet_mac(key, 2, frame4) != mac)

# 4. Host-key record + trust by live agreement (no stored table)
blob = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20" + bytes(range(1, 33))
hk_addr = db.land_host_key(space, "ssh-ed25519", blob)
hk = json.loads(space.resolve(hk_addr).decode())
expect_fp = "SHA256:" + __import__("base64").b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
check("host-key record carries type, blob and SHA256 fingerprint",
      hk["key_type"] == "ssh-ed25519" and hk["public_blob_hex"] == blob.hex()
      and hk["fingerprint"] == expect_fp, hk["fingerprint"])
check("host-key address is a 256-bit dynamic address", len(hk_addr) == 64)
check("accept_peer: live agreement holds for the landed host key", db.accept_peer(space, hk_addr) is True)
check("verify_address re-derives the host-key address", space.verify_address(hk_addr) is True)
check("host-key payload is coherent vs 0.5618",
      space.coherence(hk_addr) == 1.0 and space.is_coherent(hk_addr)
      and COHERENCE_THRESHOLD == 0.5618)
notkey = space.land("not-a-key", b"hello")
check("accept_peer refuses a payload that is not a host-key record",
      db.accept_peer(space, notkey) is False)
check("accept_peer refuses an unknown address", db.accept_peer(space, "f" * 64) is False)
hk2 = db.land_host_key(space, "ssh-ed25519", blob)
check("dynamic addressing: same key landed again gets a new address",
      hk2 != hk_addr and space.verify_address(hk2))

# 5. Connection state machine
ses = db.Session("peer-a")
check("session starts at banner, sequence step 1",
      ses.state == "banner" and ses.record()["sequence_step"] == 1)
check("illegal transition banner -> auth refused",
      raises(lambda: ses.transition("auth"), ValueError))
for st in ("kexinit", "kex", "newkeys", "service", "auth", "open"):
    ses.transition(st)
check("full stock order reaches open",
      ses.state == "open" and ses.record()["history"] == list(db.SESSION_STATES[:7]),
      str(ses.record()["history"]))
step = ses.next_sequence_step()
check("sequence step advances and never sits at zero", step >= 2, str(step))
ses.transition("kexinit")  # rekey
check("rekey: open -> kexinit is the one backward edge", ses.state == "kexinit")
ses2_addr = ses.record_address

# 6. Auth records
log = db.AuthLog("peer-a")
a1 = log.record_attempt("chris", "publickey", False)
a2 = log.record_attempt("chris", "publickey", True)
check("attempts count from 1, outcomes recorded",
      (a1["attempt_number"], a2["attempt_number"], a2["success"]) == (1, 2, True))
check("authenticated_user reads back the successful record",
      log.authenticated_user() == "chris")
log2 = db.AuthLog("peer-b")
for i in range(10):
    log2.record_attempt("x", "password", False)
check("MAX_AUTH_TRIES = 10 caps the log",
      raises(lambda: log2.record_attempt("x", "password", False), ValueError)
      and log2.authenticated_user() is None)

# 7. Channel model, hand-computed window arithmetic
chans = db.ChannelSet("peer-a")
c1 = chans.open("session", 0, 24576, 32768)
check("first channel index is 1 (no zero channel)", c1["index"] == 1 and c1["state"] == "open")
c1 = chans.send_data(1, b"x" * 100)
check("send 100: transwindow 24576 -> 24476, bytes_out 100",
      c1["transwindow"] == 24476 and c1["bytes_out"] == 100)
c1 = chans.window_adjust(1, 1000)
check("window adjust +1000: transwindow 25476", c1["transwindow"] == 25476)
c1 = chans.receive_data(1, b"y" * 76)
check("receive 76: recvwindow 24576 -> 24500, bytes_in 76",
      c1["recvwindow"] == 24500 and c1["bytes_in"] == 76)
check("data beyond the window refused",
      raises(lambda: chans.send_data(1, b"z" * 25477), ValueError))
c2 = chans.open("direct-tcpip", 7, 1024, 1024)
check("second channel index is 2, remotechan carried", c2["index"] == 2 and c2["remotechan"] == 7)
chans.eof(1)
check("eof lands as state on the record", chans.get(1)["eof_in"] is True)
closed = chans.close(1)
check("close lands a closed record (nothing deleted)",
      closed["state"] == "closed" and len(chans) == 2)
check("a closed channel refuses further updates",
      raises(lambda: chans.send_data(1, b"q"), ValueError))
chan_index_addr = chans.index_address

# 8. Waveform round-trip (dynamic binary waveform, no resting zero)
bits = [1, 0, 1, 1, 0, 0, 1]
waddr = space.land_waveform("session-flags", bits)
check("waveform round-trip decodes the same bits",
      waveform_bits(json.loads(space.resolve(waddr).decode())) == bits)
phases = json.loads(space.resolve(waddr).decode())
check("waveform never rests: consecutive equal bits still advance phase",
      phases[4] != phases[5] and all(p > 0 for p in phases))

# 9. Dispatch sanity
d = space.dispatch_unit(hk_addr)
check("dispatch_unit sane within the 356 constitution",
      d["of_total"] == 356 == FIELD_UNITS_TOTAL and 0 <= d["unit"] < 356, str(d))

# 10. Persistence gate: fresh process resolves session, channels, host key
child_code = f"""
import sys, json
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'dropbear-field')!r})
import dropbear_field as db
from dropbear_field.field_layer import FieldAddressSpace
import os
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
ses = db.Session.from_record_address({ses2_addr!r}, space=space)
print(ses.state)
chans = db.ChannelSet.from_index_address({chan_index_addr!r}, space=space)
print(chans.get(2)["type"], chans.get(1)["state"])
print(db.accept_peer(space, {hk_addr!r}))
print(space.verify_address({hk_addr!r}))
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True,
                       env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves the same records unchanged",
      lines == ["kexinit", "direct-tcpip closed", "True", "True"],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
