"""Wave 8 runnable checks — zeromq-field.

Runs the FIELD package only (never imports/executes the pristine
clone). Pure stdlib + zeromq_field only. Hand-computed expectations,
worked from the ZMTP spec layout as the pristine tree itself checks
it (file/line evidence in the field module docstring):

* Frame flags (src/v2_protocol.hpp): MORE=1, LONG=2, COMMAND=4.
  b"HELLO" short frame = 00 05 HELLO. A 255-byte body stays short
  (v3_1_encoder.cpp: long form only when size > UCHAR_MAX); a
  256-byte body is long: 02 + 0000000000000100; 300 -> ...012c
  (put_uint64, big-endian, src/wire.hpp).
* Greeting (zmtp_engine.hpp: v3_greeting_size=64, signature_size=10;
  zmtp_engine.cpp: revision_pos=10, minor_pos=11, mechanism compared
  at offset 12 over 20 bytes): NULL/3.1/client greeting =
  ff + 00*8 + 7f + 03 01 + "NULL" + 00*16 + 00 (as-server) + 00*31.
* READY body (null_mechanism.cpp "\\5READY"; mechanism.cpp property
  encoding 1-byte name len + name + 4-byte BE value len + value):
  for REQ with identity b"ID1" the body is, byte for byte,
  05 READY | 0b "Socket-Type" 00000003 "REQ" |
             08 "Identity"  00000003 "ID1"   (41 bytes = 0x29),
  so the command frame is 04 29 + that body.
* Multipart [b"", b"hello", b"world"] on the wire =
  01 00 | 01 05 hello | 00 05 world.
* Auto routing id (router.cpp identify_peer): counter 1 ->
  00 00000001; counter 256 -> 00 00000100 (put_uint32, BE).
* PUB/SUB and REQ/REP expectations are hand-traced from req.cpp,
  rep.cpp and trie.cpp semantics in the check comments below.

Corrections record: none yet — filled in if a run fails.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="zeromq-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "zeromq-field"))

from zeromq_field import (
    COHERENCE_THRESHOLD, FieldMessage, PubRouter, RepServer, ReqClient,
    SubscriptionTrie, auto_routing_id, build_greeting, build_ready_body,
    build_ready_frame, decode_frames, decode_message, encode_frame,
    encode_message, parse_greeting, parse_ready_body, router_unwrap,
    router_wrap, send_message,
)
from zeromq_field.field_layer import default_space, waveform_bits, waveform_phases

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

# --- ZMTP frames (hand-computed above) -------------------------------------------
check("frame short b'HELLO'", encode_frame(b"HELLO") == bytes.fromhex("0005") + b"HELLO")
check("frame MORE b'AB'", encode_frame(b"AB", more=True) == bytes.fromhex("0102") + b"AB")
check("frame COMMAND empty", encode_frame(b"", command=True) == bytes.fromhex("0400"))
body255 = b"x" * 255
check("frame 255 stays short", encode_frame(body255) == bytes([0, 255]) + body255)
body256 = b"y" * 256
check("frame 256 goes long",
      encode_frame(body256) == bytes.fromhex("02") + bytes.fromhex("0000000000000100") + body256)
body300 = b"z" * 300
check("frame 300 long length 0x12c",
      encode_frame(body300)[:9] == bytes.fromhex("02") + bytes.fromhex("000000000000012c"))
frames = decode_frames(encode_frame(b"AB", more=True) + encode_frame(b"CD", command=True))
check("decode two frames", [f["body"] for f in frames] == [b"AB", b"CD"]
      and frames[0]["more"] and not frames[0]["command"]
      and frames[1]["command"] and not frames[1]["long"])
long_frames = decode_frames(encode_frame(body300))
check("decode long frame", long_frames[0]["long"] and long_frames[0]["body"] == body300)
check("reserved flag bits raise", raises(lambda: decode_frames(b"\x08\x00"), ValueError))
check("truncated body raises", raises(lambda: decode_frames(b"\x00\x05abc"), ValueError))

# --- greeting (hand-computed above) ------------------------------------------------
expected_greeting = (
    bytes.fromhex("ff") + b"\x00" * 8 + bytes.fromhex("7f")
    + bytes([3, 1]) + b"NULL" + b"\x00" * 16 + b"\x00" + b"\x00" * 31
)
greeting = build_greeting("NULL", 3, 1, as_server=False)
check("greeting NULL/3.1/client byte-exact", greeting == expected_greeting and len(greeting) == 64)
parsed_g = parse_greeting(greeting)
check("greeting parse", parsed_g == {"major": 3, "minor": 1, "mechanism": "NULL", "as_server": False})
curve = build_greeting("CURVE", 3, 0, as_server=True)
check("greeting CURVE server fields", curve[12:32] == b"CURVE" + b"\x00" * 15 and curve[32] == 1
      and parse_greeting(curve)["mechanism"] == "CURVE" and parse_greeting(curve)["as_server"])
check("greeting wrong size raises", raises(lambda: parse_greeting(b"\xff" * 63), ValueError))
check("greeting bad signature raises",
      raises(lambda: parse_greeting(b"\x00" + greeting[1:]), ValueError))
check("mechanism name too long raises", raises(lambda: build_greeting("X" * 21), ValueError))

# --- READY command (hand-computed above) --------------------------------------------
ready_body_hex = (
    "055245414459"                # \x05READY
    "0b" "536f636b65742d54797065"  # 11 "Socket-Type"
    "00000003" "524551"            # len 3 "REQ"
    "08" "4964656e74697479"        # 8 "Identity"
    "00000003" "494431"            # len 3 "ID1"
)
ready_body = build_ready_body("REQ", identity=b"ID1")
check("READY body byte-exact", ready_body == bytes.fromhex(ready_body_hex) and len(ready_body) == 41)
check("READY frame byte-exact", build_ready_frame("REQ", identity=b"ID1")
      == bytes.fromhex("0429") + bytes.fromhex(ready_body_hex))
check("READY parse", parse_ready_body(ready_body) == {"Socket-Type": b"REQ", "Identity": b"ID1"})
check("READY without identity (REP)", parse_ready_body(build_ready_body("REP")) == {"Socket-Type": b"REP"})
check("READY identity for PUB raises",
      raises(lambda: build_ready_body("PUB", identity=b"x"), ValueError))
check("READY bad prefix raises", raises(lambda: parse_ready_body(b"\x05WRONG"), ValueError))

# --- multipart assembly ---------------------------------------------------------------
wire = encode_message([b"", b"hello", b"world"])
check("multipart wire byte-exact", wire == bytes.fromhex(
    "0100" "0105" "68656c6c6f" "0005" "776f726c64"))
check("multipart decode round-trip", decode_message(wire) == [b"", b"hello", b"world"])
check("multipart unterminated raises", raises(lambda: decode_message(bytes.fromhex("0100")), ValueError))
check("multipart non-final without MORE raises",
      raises(lambda: decode_message(b"\x00\x01a\x00\x01b"), ValueError))

msg = send_message([b"", b"hello", b"world"])
check("landed message frames round-trip", msg.frames == [b"", b"hello", b"world"])
check("landed message wire bytes", msg.wire_bytes() == wire)
check("message address is 256-bit hex", len(msg.address) == 64
      and all(c in "0123456789abcdef" for c in msg.address))
check("dispatch within 356", 0 <= msg.dispatch_unit()["unit"] < 356)

# --- ROUTER identity frames -------------------------------------------------------------
check("auto routing id 1", auto_routing_id(1) == bytes.fromhex("0000000001"))
check("auto routing id 256", auto_routing_id(256) == bytes.fromhex("0000000100"))
wrapped = router_wrap(b"PEER1", [b"", b"data"])
check("router wrap prepends id", wrapped == [b"PEER1", b"", b"data"])
rid, rest = router_unwrap(wrapped)
check("router unwrap strips id", rid == b"PEER1" and rest == [b"", b"data"])

# --- REQ / REP envelope (hand-traced from req.cpp / rep.cpp) ------------------------------
# REQ sends [delim, body...]; the peer's routing id is prepended by
# ROUTER on delivery, so REP sees [rid, delim, body...] and saves
# [rid, delim] as the envelope. The reply rides the envelope back;
# ROUTER strips rid; REQ strips delim and delivers the body.
peer_id = auto_routing_id(7)
req = ReqClient()
check("req starts idle", not req.awaiting_reply)
request = req.build_request([b"query"])
check("req request frames = [delim, body]", request.frames == [b"", b"query"])
check("req awaiting after send", req.awaiting_reply)
check("req strict: second request raises",
      raises(lambda: req.build_request([b"again"]), ValueError))
check("req state restored from address",
      ReqClient.from_address(req.address).awaiting_reply)

rep = RepServer()
check("rep reply before request raises", raises(lambda: rep.build_reply([b"x"]), ValueError))
delivered = rep.accept_request(send_message(router_wrap(peer_id, request.frames)))
check("rep delivers body only", delivered == [b"query"])
reply = rep.build_reply([b"answer"])
check("rep reply = saved envelope + body", reply.frames == [peer_id, b"", b"answer"])
rid2, req_side_frames = router_unwrap(reply.frames)
check("router strips rid on the way back", rid2 == peer_id and req_side_frames == [b"", b"answer"])
answer = req.accept_reply(send_message(req_side_frames))
check("req delivers reply body", answer == [b"answer"] and not req.awaiting_reply)
check("rep request without delimiter raises",
      raises(lambda: RepServer().accept_request(send_message([b"nope"])), ValueError))
check("req reply without delimiter raises",
      raises(lambda: (lambda r: (r.build_request([b"q"]), r.accept_reply(send_message([b"bad"])))[1])(ReqClient()),
             ValueError))

# --- PUB / SUB topic-prefix matching (hand-traced from trie.cpp) ---------------------------
t = SubscriptionTrie()
check("trie add new", t.add(b"ab") is True)
check("trie add duplicate is not new", t.add(b"ab") is False)
t.add(b"a"); t.add(b""); t.add(b"b")
check("trie check abc (ab/a/empty all prefix)", t.check(b"abc"))
check("trie check banana (b prefix)", t.check(b"banana"))
check("trie check anything (empty subscription)", t.check(b"xyz"))

t2 = SubscriptionTrie()
t2.add(b"ab"); t2.add(b"b")
check("trie no match", not t2.check(b"xyz"))
check("trie subscription longer than data: no match", not t2.check(b"a"))
check("trie exact topic matches", t2.check(b"ab"))
check("trie empty data, no empty sub: no match", not t2.check(b""))
check("trie remove last ref", t2.remove(b"ab") is True and not t2.check(b"abc"))
check("trie remove again: nothing removed", t2.remove(b"ab") is False)

t3 = SubscriptionTrie()
t3.add(b"x"); t3.add(b"x")
check("trie refcount: one remove keeps subscription",
      t3.remove(b"x") is False and t3.check(b"xyz"))
check("trie refcount: second remove drops it",
      t3.remove(b"x") is True and not t3.check(b"xyz"))

pub = PubRouter()
pub.subscribe("alice", b"weather")
pub.subscribe("bob", b"weather.rain")
pub.subscribe("carol", b"")
pub.subscribe("dave", b"sports")
check("pub rain goes to alice+bob+carol",
      pub.publish(send_message([b"weather.rain.today", b"wet"])) == ["alice", "bob", "carol"])
check("pub sports goes to carol+dave",
      pub.publish(send_message([b"sports.ball"])) == ["carol", "dave"])
check("pub news goes to carol only", pub.publish(send_message([b"news"])) == ["carol"])
pub.unsubscribe("carol", b"")
check("pub after carol unsubscribes: nobody", pub.publish(send_message([b"news"])) == [])

# --- field layer v2 gates ---------------------------------------------------------------------
a1 = space.land("probe", b"same payload")
a2 = space.land("probe", b"same payload")
check("dynamic addressing: same payload, new address", a1 != a2)
check("verify_address live agreement", space.verify_address(a1) and space.verify_address(a2))
phases = waveform_phases([0, 1, 0])
check("waveform round-trip", waveform_bits(phases) == [0, 1, 0])
check("waveform no zero phase", all(0.0 < p <= 6.283185307179587 for p in phases))
check("coherence intact == 1.0", space.coherence(a1) == 1.0 and space.is_coherent(a1))
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)

# --- cross-process persistence gate -------------------------------------------------------------
addr = msg.address
parent_digest = hashlib.sha256(space.resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'zeromq-field')!r})
from zeromq_field import FieldMessage
from zeromq_field.field_layer import default_space
sp = default_space()
print(hashlib.sha256(sp.resolve({addr!r})).hexdigest())
print(sp.verify_address({addr!r}))
print(FieldMessage({addr!r}).frames)
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True,
                       env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate cross-process",
      lines == [parent_digest, "True", "[b'', b'hello', b'world']"],
      child.stdout.strip() or child.stderr.strip()[:200])

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
