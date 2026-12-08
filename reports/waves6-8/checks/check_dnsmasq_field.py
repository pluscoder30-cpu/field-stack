"""Wave 6 runnable checks — dnsmasq-field.

Runs the FIELD package only (never imports the pristine clone).
Hand-computed expectations: pool [192.0.2.10, 192.0.2.11] allocates
.10 then .11 in order; released .10 is the next free address.
Corrections record: none needed — first run passed 21/21.
"""
import hashlib, json, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="dnsmasq-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "dnsmasq-field"))
from dnsmasq_field import DnsCache, LeasePool, land_flags, read_flags
from dnsmasq_field.field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, phase_at, waveform_bits, waveform_phases
failures=[]
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

sp = default_space()
cache = DnsCache(space=sp)
a1 = cache.put("Example.COM", "A", "192.0.2.1", 300)
check("answer address is 256-bit hex", len(a1)==64 and all(c in "0123456789abcdef" for c in a1))
check("cache lookup case-insensitive", cache.lookup("example.com","a")["rdata"]=="192.0.2.1")
check("resolve_name returns rdata", cache.resolve_name("EXAMPLE.com")=="192.0.2.1")
check("cache miss is None", cache.lookup("nope.example","A") is None)
cache.put("example.com","AAAA","2001:db8::1",300)
check("per-qtype records distinct", cache.resolve_name("example.com","AAAA")=="2001:db8::1" and len(cache)==2)
check("ttl<1 raises (no zero)", raises(lambda: cache.put("x.example","A","192.0.2.2",0), ValueError))
u = sp.dispatch_unit(a1)
check("dispatch within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356)

pool = LeasePool(["192.0.2.10","192.0.2.11"], lease_time=3600, space=sp)
l1 = pool.allocate("aa:bb:cc:00:00:01","host-one")
check("first lease is first pool address", l1["ip"]=="192.0.2.10" and l1["state"]=="active")
l2 = pool.allocate("aa:bb:cc:00:00:02","host-two")
check("second lease is second pool address", l2["ip"]=="192.0.2.11")
check("re-allocation idempotent for active MAC", pool.allocate("aa:bb:cc:00:00:01","host-one")["ip"]=="192.0.2.10")
check("pool exhausted raises", raises(lambda: pool.allocate("aa:bb:cc:00:00:03","h3"), ValueError))
check("renew counted", pool.renew("aa:bb:cc:00:00:01")["renewals"]==2)
pool.release("aa:bb:cc:00:00:02")
check("release lands released state", pool.lookup_mac("aa:bb:cc:00:00:02")["state"]=="released" and pool.active_count()==1)
check("released address is next free", pool.allocate("aa:bb:cc:00:00:03","host-three")["ip"]=="192.0.2.11")
check("lookup by ip", pool.lookup_ip("192.0.2.10")["hostname"]=="host-one")

# dynamic addressing + coherence (layer v2 gates)
check("dynamic addressing: verify_address recomputes", sp.verify_address(a1) is True)
check("coherence intact = 1.0 and >= 0.5618", sp.coherence(a1)==1.0 and sp.is_coherent(a1) and COHERENCE_THRESHOLD==0.5618)
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
# waveform round-trip
bits=[1,0,1,1,0,0,1]
addr_w = land_flags(sp, "dnsmasq:flags", bits)
check("waveform round-trip via landed payload", read_flags(sp, addr_w)==bits)
check("waveform phases never zero / always advance", all(p>0 for p in waveform_phases(bits)) and waveform_bits(waveform_phases(bits))==bits)

# cross-process persistence gate
idx = cache.index_address; lease_idx = pool.index_address
parent_digest = hashlib.sha256(sp.resolve(a1)).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..','..','..','dnsmasq-field')!r})
from dnsmasq_field import DnsCache, LeasePool
from dnsmasq_field.field_layer import default_space
sp = default_space()
c = DnsCache.from_index_address({idx!r}, space=sp)
p = LeasePool.from_index_address({lease_idx!r}, space=sp)
print(c.resolve_name('example.com'))
print(p.lookup_mac('aa:bb:cc:00:00:01')['ip'])
print(sp.verify_address({a1!r}))
print(hashlib.sha256(sp.resolve({a1!r})).hexdigest())
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: child resolves cache+lease unchanged",
      lines==["192.0.2.1","192.0.2.10","True",parent_digest], child.stdout.strip() or child.stderr.strip())
print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
