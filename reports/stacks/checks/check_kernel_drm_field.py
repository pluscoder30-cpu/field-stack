"""Wave 3 runnable checks — kernel-drm-field.

Runs the FIELD package only (never imports the pristine clone, and
never imports libdrm_field: the wave-1 pairing is checked by
restating the GEM address in a libdrm-style record and comparing by
equality). Expected values are hand-computed / declared.
Corrections record: the first run passed 51/51 with no failures —
no corrections were needed. (This docstring line was filled in
after that run; no check logic changed.)
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="kernel-drm-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "kernel-drm-field"))
from kernel_drm_field import (GemObject, create_gem_object, placement_record,
                              declare_kms, atomic_commit, AtomicCommit,
                              create_fence, create_syncobj, resolve_fence, signal_fence)
from kernel_drm_field.field_layer import FIELD_UNITS_TOTAL
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. GEM land/resolve by handle-address (kernel side)
g = create_gem_object("bo0", 8, b"GEMDATA!")
check("GEM handle is 256-bit hex", len(g.handle)==64 and all(c in "0123456789abcdef" for c in g.handle), g.handle[:16]+"…")
check("GEM size/name", g.size==8 and g.name=="bo0")
check("GEM read round-trip by address", g.read()==b"GEMDATA!")
check("GEM read slice", g.read(3,2)==b"DA")
g2 = g.write(b"xy", offset=0)
check("GEM write lands new handle", g2.handle!=g.handle and g2.read()==b"xyMDATA!")
check("original GEM unchanged after write", g.read()==b"GEMDATA!")
check("from_address resolves same GEM", GemObject.from_address(g.handle).read()==b"GEMDATA!")
check("GEM read out of bounds raises", raises(lambda: g.read(99), IndexError))
check("oversize GEM create raises", raises(lambda: create_gem_object("x", 2, b"toolong"), ValueError))
check("zero-filled GEM", create_gem_object("zero", 3).read()==b"\x00\x00\x00")

# 2. TTM placement as a record naming the address (no tiers)
p = placement_record(g)
check("placement record kind", p["kind"]=="ttm_placement_record")
check("placement record names the address", p["address"]==g.address and p["handle"]==g.handle)
check("placement has no tiers", p["placement"]=="field_space" and p["domains"]==[])

# 3. Pairing with wave 1 (libdrm side): a libdrm-style record restated
#    here carries the same address — address equality is the check.
libdrm_style_record = {"prime_token": g.address, "name": "bo0", "size": 8}
check("libdrm-style record address equals kernel GEM handle", libdrm_style_record["prime_token"]==g.handle)
check("address from libdrm-style record resolves kernel-side", GemObject.from_address(libdrm_style_record["prime_token"]).read()==b"GEMDATA!")

# 4. KMS record enumeration against declared values
k = declare_kms()
check("KMS handle is 256-bit hex", len(k.handle)==64)
check("connector count", len(k.connectors())==3, str(len(k.connectors())))
check("connector 1 declared", k.get_connector(1)["type"]=="HDMI-A" and k.get_connector(1)["status"]=="connected")
check("connector 1 modes", [m["name"] for m in k.get_connector(1)["modes"]]==["1920x1080","1280x720"])
check("connector 2 mode res", k.get_connector(2)["modes"][0]["hdisplay"]==2560)
check("encoder ids", [e["encoder_id"] for e in k.encoders()]==[10,11])
check("crtc count/values", len(k.crtcs())==2 and k.get_crtc(21)["width"]==2560)
check("plane types", [pl["type"] for pl in k.planes()]==["primary","overlay","primary"])
check("get_plane", k.get_plane(31)["type"]=="overlay" and k.get_plane(31)["crtc_id"]==20)
check("resources keys", sorted(k.resources().keys())==["connectors","crtcs","encoders","planes"])
check("unknown connector raises", raises(lambda: k.get_connector(99), KeyError))

# 5. Atomic commit: one landed record, contents and ordering
props = [{"object_id": 20, "property": "MODE_ID", "value": "1920x1080"},
         {"object_id": 30, "property": "FB_ID", "value": g.address},
         {"object_id": 1, "property": "CRTC_ID", "value": 20}]
c = atomic_commit(k, props)
rec = c.record()
check("commit handle is 256-bit hex", len(c.handle)==64)
check("commit record kind", rec["kind"]=="atomic_commit")
check("commit names the KMS address", rec["kms_address"]==k.address and c.kms_address()==k.address)
check("commit properties in order", [pr["property"] for pr in c.properties()]==["MODE_ID","FB_ID","CRTC_ID"])
check("commit property values in order", [pr["value"] for pr in c.properties()]==["1920x1080", g.address, 20])
check("commit resolves by address unchanged", AtomicCommit.from_address(c.address).properties()==props)

# 6. Fence / syncobj ordering records resolvable by address
f1 = create_fence(1, signalled=True)
f2 = create_fence(2, after=f1)
check("fence seqnos", f1.seqno()==1 and f2.seqno()==2)
check("fence ordering: f2 after f1's address", f2.after()==f1.address)
check("fence signalled states", f1.signalled() is True and f2.signalled() is False)
check("fence resolves by address", resolve_fence(f2.address).record()==f2.record())
check("fence wait = resolution", f2.wait()==f2.record())
f2s = signal_fence(f2)
check("signalling lands new record, signalled", f2s.address!=f2.address and f2s.signalled() is True and f2s.seqno()==2)
check("original fence unchanged after signal", f2.signalled() is False)
so = create_syncobj(7, after=f1.address)
check("syncobj record", so.seqno()==7 and so.after()==f1.address and so.record()["kind"]=="fence")

# 7. Dispatch sanity
for obj, label in [(g,"gem"),(k,"kms"),(c,"commit"),(f2,"fence")]:
    u = obj.dispatch_unit()
    check(f"dispatch {label} within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356 and u["kind"] in ("field_gpu","field_core","field_aux"), str(u))
    check(f"dispatch {label} hand-computed", u["unit"]==int(obj.address[:8],16)%356)

# 8. Cross-process persistence gate
addr, caddr, faddr = g.address, c.address, f2.address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'kernel-drm-field')!r})
from kernel_drm_field import GemObject, AtomicCommit, resolve_fence
print(GemObject.from_address({addr!r}).read())
print([p['property'] for p in AtomicCommit.from_address({caddr!r}).properties()])
print(resolve_fence({faddr!r}).seqno())
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves GEM unchanged", len(lines)>=1 and lines[0]=="b'GEMDATA!'", child.stdout.strip() or child.stderr.strip())
check("persistence gate: commit order survives", len(lines)>=2 and lines[1]=="['MODE_ID', 'FB_ID', 'CRTC_ID']")
check("persistence gate: fence record survives", len(lines)>=3 and lines[2]=="2")

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
