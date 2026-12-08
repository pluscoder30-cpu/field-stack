"""Wave 3 runnable checks — mesa-field (the Gallium core, converted once).

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed / declared. Corrections record:
the first run passed 50/50 with no failures — no corrections were
needed.
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="mesa-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "mesa-field"))
from mesa_field import (
    Resource, create_buffer, create_context, create_screen, create_texture,
    transfer_map, transfer_unmap,
)
from mesa_field.field_layer import FIELD_UNITS_TOTAL
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. screen caps against the declared constitution (never probed)
s = create_screen()
check("screen handle is 256-bit hex", len(s.handle) == 64 and all(c in "0123456789abcdef" for c in s.handle), s.handle[:16] + "…")
check("cap field_units_total", s.get_param("field_units_total") == 356)
check("cap field_gpu_units", s.get_param("field_gpu_units") == 4)
check("cap field_core_units", s.get_param("field_core_units") == 96)
check("cap field_aux_units", s.get_param("field_aux_units") == 256)
check("cap constitution sums", s.get_param("field_gpu_units") + s.get_param("field_core_units") + s.get_param("field_aux_units") == s.get_param("field_units_total") == FIELD_UNITS_TOTAL)
check("cap address_bits", s.get_param("address_bits") == 256)
check("cap address_spacing 24KB/TB", s.get_param("address_spacing_bytes_per_tb") == 24 * 1024)
check("unknown cap raises", raises(lambda: s.get_param("max_texture_2d_size"), KeyError))
check("caps dict matches", s.caps()["field_units_total"] == 356 and len(s.caps()) == 6)

# 2. format support = recordable encoding, kept not translated
check("format R8G8B8A8_UNORM supported", s.is_format_supported("R8G8B8A8_UNORM"))
check("format R32_FLOAT supported", s.is_format_supported("R32_FLOAT"))
check("undeclared format unsupported", not s.is_format_supported("R64_FLOAT"))
check("declared formats list", "R8_UNORM" in s.supported_formats() and len(s.supported_formats()) == 7)

# 3. resource land/resolve round-trip, format encoding kept
b = create_buffer("buf0", 6, "R8_UNORM", b"abcdef")
check("buffer handle is 256-bit hex", len(b.handle) == 64 and all(c in "0123456789abcdef" for c in b.handle))
check("buffer kind/size/format", b.kind == "buffer" and b.size == 6 and b.format == "R8_UNORM")
check("buffer read round-trip", b.read() == b"abcdef")
check("from_address resolves same", Resource.from_address(b.address).read() == b"abcdef")
z = create_buffer("zero", 4)
check("zero-filled buffer", z.read() == b"\x00\x00\x00\x00")
t = create_texture("tex0", 2, 2, "R8G8B8A8_UNORM")
check("texture size from format bpp", t.size == 2 * 2 * 1 * 4 == 16, str(t.size))
check("texture dims/format kept", t.width == 2 and t.height == 2 and t.format == "R8G8B8A8_UNORM" and t.kind == "texture")
t2 = create_texture("tex1", 1, 2, "R32_FLOAT", data=b"\x01\x02\x03\x04\x05\x06\x07\x08")
check("texture data round-trip", t2.read() == b"\x01\x02\x03\x04\x05\x06\x07\x08" and t2.size == 8)
check("bad format buffer raises", raises(lambda: create_buffer("x", 4, "R64_FLOAT"), ValueError))
check("oversize buffer data raises", raises(lambda: create_buffer("x", 2, "R8_UNORM", b"toolong"), ValueError))
check("texture data size mismatch raises", raises(lambda: create_texture("x", 2, 2, "R8_UNORM", data=b"\x01"), ValueError))

# 4. transfer semantics: map = resolve, unmap = land
tr = transfer_map(b)
check("transfer data is resolved payload", bytes(tr.data) == b"abcdef")
tr.data[0] = ord("z")
b2 = transfer_unmap(tr)
check("modified unmap lands new address", b2.address != b.address and b2.read() == b"zbcdef", b2.read().decode())
check("original unchanged after unmap", b.read() == b"abcdef")
check("format kept through transfer", b2.format == "R8_UNORM")
tr2 = transfer_map(b)
check("unmodified unmap returns same resource", transfer_unmap(tr2).address == b.address)

# 5. draw = dispatch record + registered op's hand-computed effect
ctx = create_context(s)
check("context handle is 256-bit hex", len(ctx.handle) == 64)
ctx.register_op("plus_one", lambda data: bytes((x + 1) % 256 for x in data))
src = create_buffer("src", 4, "R8_UNORM", b"\x00\x01\x02\xff")
rec = ctx.draw(src, "plus_one")
out = rec.output()
check("draw op name recorded", rec.op == "plus_one")
check("draw input address recorded", rec.input_address == src.address)
check("draw output address recorded", rec.output_address == out.address and out.address != src.address)
check("draw effect hand-computed", out.read() == b"\x01\x02\x03\x00", repr(out.read()))
check("draw format not promoted", rec.input_format == "R8_UNORM" and out.format == "R8_UNORM")
check("draw dispatch within 356", rec.dispatch["of_total"] == 356 and 0 <= rec.dispatch["unit"] < 356 and rec.dispatch["kind"] in ("field_gpu", "field_core", "field_aux"), str(rec.dispatch))
check("draw on texture keeps dims", ctx.draw(t2, "plus_one").output().width == 1)
check("unregistered op raises", raises(lambda: ctx.draw(src, "nope"), KeyError))
ctx.register_op("grow", lambda data: data + b"\x00")
check("size-changing op raises", raises(lambda: ctx.draw(src, "grow"), ValueError))

# 6. fences = ordering records
f1 = ctx.create_fence()
ctx.draw(src, "plus_one")
f2 = ctx.flush()
check("fence seq monotonic", f1.seq == 1 and f2.seq == 2, f"{f1.seq},{f2.seq}")
check("fence ordering read from records", f2.is_after(f1) and not f1.is_after(f2))
check("fence signaled (record landed)", f1.signaled() and f2.signaled())
check("fence handle is 256-bit hex", len(f1.handle) == 64)

# 7. dispatch sanity
for obj, label in [(s, "screen"), (ctx, "context"), (b, "buffer"), (t, "texture")]:
    u = obj.dispatch_unit()
    check(f"dispatch {label} within 356", u["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= u["unit"] < 356 and u["kind"] in ("field_gpu", "field_core", "field_aux"), str(u))

# 8. persistence gate: fresh process resolves the same addresses unchanged
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'mesa-field')!r})
from mesa_field import Resource
print(Resource.from_address({b.address!r}).read())
print(Resource.from_address({rec.output_address!r}).read())
"""
child = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True, env=dict(os.environ))
check("persistence gate: buffer resolved unchanged in fresh process", "b'abcdef'" in child.stdout, child.stdout.strip().replace(chr(10), " | ") or child.stderr.strip())
check("persistence gate: draw output resolved unchanged in fresh process", "b'\\x01\\x02\\x03\\x00'" in child.stdout)

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
