"""Wave 6 runnable checks — ethernet-field.

Imports ONLY ethernet_field (pure stdlib). FIELD_STORE_DIR temp;
sys.path "..","..",".." to ethernet-field. Hand-computed expectations:
CRC-32 check value for b"123456789" is 0xCBF43926 (the standard CRC-32
check value); FIFO order by construction; PHY bits by construction.
Corrections record: none yet — recorded here if a run requires a fix
to FIELD code (expectations are never weakened).
"""
import json, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="ethernet-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ethernet-field"))
from ethernet_field import (Queue, fcs, land_frame, land_phy, register_device,
                            resolve_frame, resolve_phy, transmit, waveform_bits, waveform_phases)
from ethernet_field.field_layer import COHERENCE_THRESHOLD, default_space
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc=ValueError):
    try: fn(); return False
    except exc: return True
    except Exception: return False

sp = default_space()
# devices
d1 = register_device("eth0", "02:00:00:00:00:01", mtu=1500, num_queues=2)
d2 = register_device("eth1", "02:00:00:00:00:02", mtu=9000, num_queues=1)
check("device record resolves", d1.record()["mac"] == "02:00:00:00:00:01" and d1.record()["num_queues"] == 2)
check("device address 256-bit hex", len(d1.address) == 64 and all(c in "0123456789abcdef" for c in d1.address))
check("dispatch within 356", 0 <= d1.dispatch_unit()["unit"] < 356 and d1.dispatch_unit()["of_total"] == 356)
check("bad MAC raises", raises(lambda: register_device("x", "zz:00:00:00:00:01")))
check("queue index out of range raises", raises(lambda: Queue(d2, index=1)))
# frames + FCS hand-computed
check("fcs standard check value", fcs(b"123456789") == 0xCBF43926, hex(fcs(b"123456789")))
fa = land_frame("02:00:00:00:00:02", "02:00:00:00:00:01", 0x0800, b"hello")
fb = land_frame("02:00:00:00:00:02", "02:00:00:00:00:01", 0x86DD, b"world!")
hdr, payload = resolve_frame(fa)
check("frame round-trip", payload == b"hello" and hdr["ethertype"] == 0x0800 and hdr["dst"] == "02:00:00:00:00:02")
# dynamic addressing: same frame lands at a new address
fa2 = land_frame("02:00:00:00:00:02", "02:00:00:00:00:01", 0x0800, b"hello")
check("dynamic addressing: same frame, new address", fa2 != fa and resolve_frame(fa2)[1] == b"hello")
check("verify_address live agreement", sp.verify_address(fa) and sp.verify_address(d1.address))
# queues FIFO + transmit
tx, rx = Queue(d1, 0), Queue(d2, 0)
tx.enqueue(fa); tx.enqueue(fb)
check("queue length", len(tx) == 2 and tx.peek() == fa)
check("transmit moves head", transmit(tx, rx) == fa and len(tx) == 1 and len(rx) == 1)
check("FIFO dequeue order", tx.dequeue() == fb and tx.dequeue() is None and rx.dequeue() == fa)
# PHY + waveform
pa = land_phy("eth0", 1000, duplex_full=True, link_up=True)
pr = resolve_phy(pa)
check("phy round-trip", pr == {"device": "eth0", "speed_mbps": 1000, "autoneg": True, "link_up": True, "duplex_full": True}, str(pr))
pb = land_phy("eth1", 100, duplex_full=False, link_up=False, autoneg=False)
pr2 = resolve_phy(pb)
check("phy down/half round-trip", pr2["link_up"] is False and pr2["duplex_full"] is False and pr2["speed_mbps"] == 100)
ph = waveform_phases([0, 0, 1])
check("waveform round-trip", waveform_bits(ph) == [0, 0, 1])
check("waveform no zero phase, identical bits advance", all(0.0 < p <= 6.283185307179587 for p in ph) and ph[0] != ph[1])
# coherence
check("coherence intact == 1.0", sp.coherence(fa) == 1.0 and sp.is_coherent(fa))
check("threshold is his number", COHERENCE_THRESHOLD == 0.5618)
# cross-process persistence gate
code = ("import sys; sys.path.insert(0, %r); from ethernet_field import resolve_frame, resolve_phy;"
        "print(resolve_frame(%r)[1] == b'hello'); print(resolve_phy(%r)['link_up'])") % (
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ethernet-field"), fa, pa)
env = dict(os.environ)
out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
check("persistence gate cross-process", out.stdout.split() == ["True", "True"], out.stderr.strip()[:160])
print(); print("FAILURES:", failures if failures else "none")
_total = 19
print(f"{_total-len(failures)}/{_total} checks passed")
sys.exit(1 if failures else 0)
