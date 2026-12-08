"""Wave 6 runnable checks — lwip-field.

Runs the FIELD package only (never imports/executes the pristine
clone). Pure stdlib + lwip_field only. Hand-computed expectations:

* Internet checksum, RFC 1071 worked example: bytes
  00 01 f2 03 f4 f5 f6 f7 -> words 0x0001+0xf203+0xf4f5+0xf6f7;
  sum folds to 0xddf2; complement = 0x220d.
* IPv4 header checksum, the standard textbook header
  45 00 00 73 00 00 40 00 40 11 00 00 c0a80001 c0a800c7 (checksum
  field zeroed) -> 0xb861; a header carrying 0xb861 checksums to 0.
* UDP length for a 4-byte body = 8+4 = 12. TCP data offset 5 words
  = 20 bytes. DNS query for "a.b" = labels 01 'a' 01 'b' 00.

Corrections record: none yet — filled in if a run fails.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="lwip-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lwip-field"))

from lwip_field import (
    COHERENCE_THRESHOLD, DhcpClient, DnsClient, TcpConnection,
    build_dns_query, build_ipv4, build_ipv6, build_tcp, build_udp,
    icmp_echo_request, internet_checksum, parse_dns_query, parse_icmp,
    parse_ip, parse_tcp, parse_udp,
)
from lwip_field.field_layer import default_space, waveform_bits, waveform_phases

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

# --- checksum (hand-computed above) ---------------------------------------------
check("checksum RFC1071 example == 0x220d",
      internet_checksum(bytes.fromhex("0001f203f4f5f6f7")) == 0x220D)
check("checksum empty-ish single byte", internet_checksum(b"\xff") == 0x00FF)
# b"\xff" pads to word 0xff00; complement = 0x00ff

# --- IPv4 ------------------------------------------------------------------------
pkt = build_ipv4("192.168.0.1", "192.168.0.199", 17, b"\x00" * 95, ttl=64, ident=0)
# header for checksum test: total = 20+95 = 115 = 0x73, proto set below separately
hdr_pkt = build_ipv4("192.168.0.1", "192.168.0.199", 17, b"\x00" * 95, ttl=64, ident=0)
parsed = parse_ip(hdr_pkt)
check("ipv4 round-trip fields", parsed["src"] == "192.168.0.1" and parsed["dst"] == "192.168.0.199"
      and parsed["proto"] == 17 and parsed["total_length"] == 115)
check("ipv4 header checksum valid", parsed["checksum_valid"])
# textbook header: 45 00 00 73 0000 4000 4011 0000 c0a80001 c0a800c7 -> 0xb861
textbook = bytes.fromhex("450000730000400040110000c0a80001c0a800c7")
check("ipv4 textbook checksum == 0xb861", internet_checksum(textbook) == 0xB861)
check("ipv4 landed payload is one payload (no pbuf chain)",
      isinstance(hdr_pkt.body, bytes) and len(space.addresses()) >= 1)
check("packet address is 256-bit hex", len(hdr_pkt.address) == 64
      and all(c in "0123456789abcdef" for c in hdr_pkt.address))
check("dispatch within 356", 0 <= hdr_pkt.dispatch_unit()["unit"] < 356)

# --- IPv6 ------------------------------------------------------------------------
p6 = build_ipv6("2001:db8::1", "2001:db8::2", 17, b"hello")
parsed6 = parse_ip(p6)
check("ipv6 round-trip", parsed6["version"] == 6 and parsed6["src"] == "2001:db8::1"
      and parsed6["payload"] == b"hello" and parsed6["payload_length"] == 5)

# --- UDP ---------------------------------------------------------------------------
udp = build_udp("10.0.0.1", "10.0.0.2", 1234, 53, b"abcd")
up = parse_udp(udp.body)
check("udp fields", up["src_port"] == 1234 and up["dst_port"] == 53
      and up["length"] == 12 and up["payload"] == b"abcd")
check("udp checksum nonzero (zero does not exist)", up["checksum"] != 0)

# --- TCP segment + state machine ------------------------------------------------------
seg = build_tcp("10.0.0.1", "10.0.0.2", 49152, 80, seq=1000, ack=0, flags=["SYN"], body=b"")
tp = parse_tcp(seg.body)
check("tcp segment fields", tp["src_port"] == 49152 and tp["dst_port"] == 80
      and tp["seq"] == 1000 and tp["flags"] == ["SYN"] and tp["payload"] == b"")
conn = TcpConnection("CLOSED")
check("tcp starts CLOSED, not open", conn.state == "CLOSED" and not conn.is_open())
conn = conn.advance("passive_open")
check("tcp LISTEN after passive_open", conn.state == "LISTEN" and conn.is_open())
conn = conn.advance("syn")
check("tcp SYN_RECEIVED", conn.state == "SYN_RECEIVED")
conn = conn.advance("ack")
check("tcp ESTABLISHED", conn.state == "ESTABLISHED")
conn2 = conn.advance("fin")
check("tcp CLOSE_WAIT on fin", conn2.state == "CLOSE_WAIT")
conn3 = conn2.advance("close").advance("ack")
check("tcp back to CLOSED via LAST_ACK", conn3.state == "CLOSED")
check("tcp state advance lands a new address", conn3.address != conn.address)
check("tcp bad transition raises",
      raises(lambda: TcpConnection("CLOSED").advance("ack"), ValueError))
restored = TcpConnection.from_address(conn.address)
check("tcp state resolvable from address", restored.state == "ESTABLISHED")

# --- ICMP ------------------------------------------------------------------------------
echo = icmp_echo_request(0x1234, 1, b"ping")
ip = parse_icmp(echo.body)
check("icmp echo fields", ip["type"] == 8 and ip["code"] == 0 and ip["checksum_valid"]
      and ip["payload"] == b"ping")

# --- DHCP / DNS state models --------------------------------------------------------------
dhcp = DhcpClient("INIT")
dhcp = dhcp.advance("discover").advance("offer").advance("ack", leased_ip="10.0.0.5")
check("dhcp BOUND with lease", dhcp.state == "BOUND" and dhcp.fields["leased_ip"] == "10.0.0.5")
dhcp2 = dhcp.advance("t1_expire")
check("dhcp RENEWING at T1", dhcp2.state == "RENEWING")
check("dhcp restored from address", DhcpClient.from_address(dhcp.address).state == "BOUND")

dns = DnsClient("IDLE")
dns = dns.advance("query", name="example.com").advance("response", answer="93.184.216.34")
check("dns RESOLVED with answer", dns.state == "RESOLVED" and dns.fields["answer"] == "93.184.216.34")
q = build_dns_query("a.b", qtype=1, transaction_id=7)
qp = parse_dns_query(q.body)
check("dns wire query round-trip", qp["name"] == "a.b" and qp["qtype"] == 1
      and qp["transaction_id"] == 7 and qp["qdcount"] == 1)

# --- field layer v2 gates ------------------------------------------------------------------
a1 = space.land("probe", b"same payload")
a2 = space.land("probe", b"same payload")
check("dynamic addressing: same payload, new address", a1 != a2)
check("verify_address live agreement", space.verify_address(a1) and space.verify_address(a2))
phases = waveform_phases([0, 1, 0])
check("waveform round-trip", waveform_bits(phases) == [0, 1, 0])
check("waveform no zero phase", all(0.0 < p <= 6.283185307179587 for p in phases))
check("coherence intact == 1.0", space.coherence(a1) == 1.0 and space.is_coherent(a1))
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)

# --- cross-process persistence gate ---------------------------------------------------------
addr = hdr_pkt.address
parent_digest = hashlib.sha256(space.resolve(addr)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'lwip-field')!r})
from lwip_field import parse_ip
from lwip_field.core import FieldPacket
from lwip_field.field_layer import default_space
sp = default_space()
print(hashlib.sha256(sp.resolve({addr!r})).hexdigest())
print(sp.verify_address({addr!r}))
print(parse_ip(FieldPacket({addr!r}))["src"])
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True,
                       env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate cross-process",
      lines == [parent_digest, "True", "192.168.0.1"],
      child.stdout.strip() or child.stderr.strip()[:200])

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
