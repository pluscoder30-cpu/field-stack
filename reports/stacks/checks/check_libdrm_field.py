"""Wave 1 runnable checks — libdrm-field.

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed. Corrections record: the first
run passed 29/29 with no failures — no corrections were needed.
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="libdrm-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "libdrm-field"))
from libdrm_field import BufferObject, create_buffer, import_prime, declare_display
from libdrm_field.field_layer import FIELD_UNITS_TOTAL
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. buffer create/write/read round-trip by handle-address
b = create_buffer("fb0", 8, b"ABCDEFGH")
check("buffer handle is 256-bit hex", len(b.handle)==64 and all(c in "0123456789abcdef" for c in b.handle), b.handle[:16]+"…")
check("buffer size/name", b.size==8 and b.name=="fb0")
check("buffer read round-trip", b.read()==b"ABCDEFGH")
check("buffer read slice", b.read(2,3)==b"CDE")
check("buffer map=resolve", b.map()==b"ABCDEFGH")
b2 = b.write(b"xy", offset=1)
check("buffer write lands new handle", b2.handle!=b.handle and b2.read()==b"AxyDEFGH", b2.read().decode())
check("original unchanged after write", b.read()==b"ABCDEFGH")
check("from_address resolves same", BufferObject.from_address(b.handle).read()==b"ABCDEFGH")
check("read out of bounds raises", raises(lambda: b.read(99), IndexError))
check("oversize create raises", raises(lambda: create_buffer("x", 2, b"toolong"), ValueError))
z = create_buffer("zero", 4)
check("zero-filled buffer", z.read()==b"\x00\x00\x00\x00")

# 2. prime share between two records
token = b.export_prime()
shared = import_prime(token)
check("prime token is the address", token["prime_token"]==b.address)
check("prime import shares address", shared.handle==b.handle)
check("prime import reads same bytes", shared.read()==b"ABCDEFGH")
check("prime import by raw address", import_prime(b.address).read()==b"ABCDEFGH")

# 3. display-plane record enumeration against declared values
d = declare_display()
res = d.resources()
check("display handle is 256-bit hex", len(d.handle)==64)
check("connector count", len(d.connectors())==3, str(len(d.connectors())))
check("connector 1 declared", d.get_connector(1)["type"]=="HDMI-A" and d.get_connector(1)["status"]=="connected")
check("connector 1 modes", [m["name"] for m in d.get_connector(1)["modes"]]==["1920x1080","1280x720"])
check("connector 2 mode res", d.get_connector(2)["modes"][0]["hdisplay"]==2560 and d.get_connector(2)["modes"][0]["vdisplay"]==1440)
check("encoder count/ids", [e["encoder_id"] for e in d.encoders()]==[10,11])
check("crtc count/values", len(d.crtcs())==2 and d.get_crtc(21)["width"]==2560)
check("plane count/types", [p["type"] for p in d.planes()]==["primary","overlay","primary"])
check("resources keys", sorted(res.keys())==["connectors","crtcs","encoders","planes"])
check("unknown connector raises", raises(lambda: d.get_connector(99), KeyError))
custom = declare_display({"connectors":[{"connector_id":7,"type":"Virtual","type_id":1,"status":"connected","encoder_id":0,"modes":[]}],"encoders":[],"crtcs":[],"planes":[]})
check("custom declared display", custom.get_connector(7)["type"]=="Virtual" and len(custom.connectors())==1)

# 4. dispatch sanity
for obj, label in [(b,"buffer"),(d,"display")]:
    u = obj.dispatch_unit()
    check(f"dispatch {label} within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356 and u["kind"] in ("field_gpu","field_core","field_aux"), str(u))

# 5. persistence gate
addr = b.address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'libdrm-field')!r})
from libdrm_field import BufferObject
print(BufferObject.from_address({addr!r}).read())
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
check("persistence gate: fresh process resolves same address unchanged", child.stdout.strip()=="b'ABCDEFGH'", child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
