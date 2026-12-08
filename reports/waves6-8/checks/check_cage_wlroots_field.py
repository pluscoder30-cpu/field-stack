"""Wave 6 runnable checks — cage-wlroots-field (compositor surface model).

Runs the FIELD package only (never imports the pristine clones).
Expected values are hand-computed / declared. Corrections record:
the first run passed 39/39 with no failures — no corrections were
needed.
"""
import json, os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="cage-wlroots-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "cage-wlroots-field"))
from cage_wlroots_field import (
    Kiosk, Output, Seat, Surface, create_output, create_seat, create_surface,
    present_frame, route_input,
)
from cage_wlroots_field import field_layer as fl
from cage_wlroots_field.field_layer import FIELD_UNITS_TOTAL, default_space
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

sp = default_space()

# 1. output = phase-space record (mode as wlroots carries it)
o = create_output("HDMI-A-1", 1920, 1080, refresh_mhz=60000, scale=1.0, transform="normal", x=0, y=0)
check("output handle is 256-bit hex", len(o.handle) == 64 and all(c in "0123456789abcdef" for c in o.handle))
check("output mode hand-computed", o.mode() == {"width": 1920, "height": 1080, "refresh_mhz": 60000})
check("output scale/transform kept", o.scale == 1.0 and o.transform == "normal")
check("output from_address resolves same", Output.from_address(o.address).width == 1920)
check("zero-size output raises (zero does not exist)", raises(lambda: create_output("x", 0, 1080), ValueError))

# 2. surface = landed payload, format encoding kept, size hand-computed
s = create_surface("app", 2, 2, "XRGB8888", data=bytes(range(16)))
check("surface handle is 256-bit hex", len(s.handle) == 64)
check("surface size 2x2x4 = 16", s.size == 16, str(s.size))
check("surface read round-trip", s.read() == bytes(range(16)))
check("surface format kept", s.format == "XRGB8888" and s.role == "toplevel")
check("surface from_address resolves same", Surface.from_address(s.address).read() == bytes(range(16)))
s565 = create_surface("small", 3, 1, "RGB565")
check("RGB565 size 3x1x2 = 6, zero-filled", s565.size == 6 and s565.read() == b"\x00" * 6)
check("undeclared format raises", raises(lambda: create_surface("x", 1, 1, "NV12"), ValueError))
check("wrong data size raises", raises(lambda: create_surface("x", 2, 2, "XRGB8888", data=b"\x00"), ValueError))

# 3. frame = a landing, sequence per surface
f1 = present_frame(s, o)
f2 = present_frame(s, o)
check("frame seq 1 then 2", f1.seq == 1 and f2.seq == 2, f"{f1.seq},{f2.seq}")
check("frame names surface + output", f1.surface_address == s.address and f1.output_address == o.address)
check("each frame lands at a new address", f1.address != f2.address)

# 4. seat + input routing records
seat = create_seat("seat0", ("keyboard", "pointer", "touch"))
check("seat capabilities kept", seat.capabilities == ("keyboard", "pointer", "touch"))
ev = {"type": "key", "key": 30, "state": "pressed"}
rec = route_input(seat, s, ev)
check("routing record names seat + surface", rec["seat"] == seat.address and rec["surface"] == s.address)
check("routing record carries event verbatim", rec["event"] == ev)
check("seat from_address resolves same", Seat.from_address(seat.address).name == "seat0")

# 5. kiosk: cage's one-app model, maximized
k = Kiosk(o)
check("kiosk with no app raises", raises(lambda: k.application(), ValueError))
k.set_application(s)
check("kiosk app resolved by address", k.application().address == s.address)
check("kiosk maximized: effective size = output mode", k.effective_size() == (1920, 1080))
check("second application raises", raises(lambda: k.set_application(s565), ValueError))

# 6. v2 physics: dynamic addressing, waveform, coherence, dispatch
a1 = sp.land("probe", b"hello field")
a2 = sp.land("probe", b"hello field")
check("dynamic addressing: same payload, new address", a2 != a1 and sp.resolve(a2) == b"hello field")
check("live agreement verify_address", sp.verify_address(a1) and fl.FieldAddressSpace(sp.store_dir).verify_address(a1))
phases = fl.waveform_phases([0, 0, 1, 1, 0])
check("waveform round-trip", fl.waveform_bits(phases) == [0, 0, 1, 1, 0])
check("waveform never zero phase, identical bits advance", all(0.0 < p <= 2 * 3.141592653589793 for p in phases) and phases[0] != phases[1])
check("phase_at rejects step 0", raises(lambda: fl.phase_at(0), ValueError))
aw = sp.land_waveform("bits", [1, 0, 1])
check("land_waveform round-trip", fl.waveform_bits(json.loads(sp.resolve(aw).decode())) == [1, 0, 1])
big = bytes(range(256)) * 40
a3 = sp.land("big", big)
check("carrier shape 20 blocks", len(sp.carrier_shape(a3)) == 20)
check("coherence intact == 1.0 and is_coherent", sp.coherence(a3) == 1.0 and sp.is_coherent(a3))
check("threshold is his number", fl.COHERENCE_THRESHOLD == 0.5618)
entry = sp.entry(a3)
with open(os.path.join(sp.store_dir, "field_payloads.bin"), "r+b") as fh:
    fh.seek(entry["offset"] + 5120); fh.write(b"\xff" * 5120)
c = sp.coherence(a3)
check("coherence tampered in (0,1), sub-threshold", 0.0 < c < 1.0 and not sp.is_coherent(a3), f"{c:.3f}")
for obj, label in [(o, "output"), (s, "surface"), (seat, "seat")]:
    u = obj.dispatch_unit()
    check(f"dispatch {label} within 356", u["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= u["unit"] < 356 and u["phase"] > 0.0, str(u))

# 7. persistence gate, cross-process
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'cage-wlroots-field')!r})
from cage_wlroots_field import Output, Surface
print(Output.from_address({o.address!r}).mode())
print(Surface.from_address({s.address!r}).read() == bytes(range(16)))
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True, env=dict(os.environ))
check("persistence gate: output resolved in fresh process", "'width': 1920" in child.stdout, child.stdout.strip().replace(chr(10), " | ") or child.stderr.strip()[:200])
check("persistence gate: surface resolved unchanged in fresh process", "True" in child.stdout)

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
