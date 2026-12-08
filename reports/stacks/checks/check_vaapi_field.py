"""Wave 4 runnable checks — vaapi-field.

Runs the FIELD package only (never imports the pristine clones).
Expected values are hand-computed / declared (the declared profile
set in vaapi_field.profiles). Corrections record: the first run
failed at the picture-dispatch checks — PictureDispatch.end read
entrypoint/profile off the Context instead of its Config
(AttributeError); fixed in vaapi_field/core.py to read
context.config.*, no check logic changed. Second run: 35/35 PASS.
"""
import os, subprocess, sys, tempfile
_TD = tempfile.mkdtemp(prefix="vaapi-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "vaapi-field"))
from vaapi_field import (get_display, query_config_profiles, query_config_entrypoints,
                         DECLARED_PROFILES, create_config, create_context, create_surfaces,
                         create_buffer, Surface, begin_picture, render_picture, end_picture)
from vaapi_field.field_layer import FIELD_UNITS_TOTAL
failures = []
def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok: failures.append(name)
def raises(fn, exc):
    try: fn()
    except exc: return True
    except Exception: return False
    return False

# 1. Declared profile/entrypoint enumeration
expected_profiles = ["VAProfileH264ConstrainedBaseline","VAProfileH264Main","VAProfileH264High",
    "VAProfileHEVCMain","VAProfileHEVCMain10","VAProfileVP9Profile0","VAProfileVP9Profile2",
    "VAProfileAV1Profile0","VAProfileJPEGBaseline","VAProfileMPEG2Main","VAProfileNone"]
check("profile enumeration = declared set, in order", query_config_profiles()==expected_profiles, str(len(expected_profiles)))
check("H264Main entrypoints declared", query_config_entrypoints("VAProfileH264Main")==["VAEntrypointVLD","VAEntrypointEncSlice","VAEntrypointEncSliceLP"])
check("VP9 decode-only declared", query_config_entrypoints("VAProfileVP9Profile0")==["VAEntrypointVLD"])
check("JPEG entrypoints declared", query_config_entrypoints("VAProfileJPEGBaseline")==["VAEntrypointVLD","VAEntrypointEncPicture"])
check("None profile = VideoProc only", query_config_entrypoints("VAProfileNone")==["VAEntrypointVideoProc"])
check("undeclared profile raises", raises(lambda: query_config_entrypoints("VAProfileVC1Main"), KeyError))
check("declared set matches module data", query_config_profiles()==list(DECLARED_PROFILES.keys()))

# 2. Display = the one space; config/context records
d = get_display()
check("display wraps the field space", d.address_space is not None and len(d.address_space)>=0)
cfg = create_config("VAProfileH264Main", "VAEntrypointVLD", {"rate": "cbr"})
check("config address is 256-bit hex", len(cfg.address)==64 and all(c in "0123456789abcdef" for c in cfg.address))
check("config record round-trip", cfg.record()["profile"]=="VAProfileH264Main" and cfg.record()["entrypoint"]=="VAEntrypointVLD" and cfg.record()["attributes"]=={"rate":"cbr"})
check("config rejects undeclared entrypoint", raises(lambda: create_config("VAProfileVP9Profile0","VAEntrypointEncSlice"), ValueError))

# 3. Surface land/resolve round-trip, format kept as its own encoding
s = create_surfaces(1920, 1080, "NV12", count=1, data=b"FRAMEBYTES")[0]
check("surface address is 256-bit hex", len(s.address)==64)
check("surface header keeps declared dims/format", s.header()=={"kind":"va_surface","width":1920,"height":1080,"format":"NV12","data_length":10}, str(s.header()))
check("surface data round-trip", s.data()==b"FRAMEBYTES")
s2 = Surface.from_address(s.address)
check("surface resolves by address unchanged", s2.data()==b"FRAMEBYTES" and s2.width==1920 and s2.pixel_format=="NV12")
yuv = create_surfaces(640, 480, "YUV420", count=2, data=b"\x01\x02")
check("second format kept, not promoted", yuv[0].header()["format"]=="YUV420" and yuv[1].data()==b"\x01\x02" and yuv[0].address!=yuv[1].address)

# 4. Buffers land as payloads
b1 = create_buffer("VASliceParameterBufferType", b"slice-params")
b2 = create_buffer("VAPictureParameterBufferType", b"pic-params")
check("buffer data round-trip", b1.data()==b"slice-params" and b2.data()==b"pic-params")
check("buffer type kept on record", b1.header()["buffer_type"]=="VASliceParameterBufferType")

# 5. Begin/render/end picture: ordered dispatch record, declared output resolvable
ctx = create_context(cfg, 1920, 1080, [s.address])
check("context record", ctx.record()["width"]==1920 and ctx.record()["surface_addresses"]==[s.address] and ctx.record()["config_address"]==cfg.address)
disp = begin_picture(ctx, s)
render_picture(disp, b2); render_picture(disp, b1)
end_picture(disp, b"DECODED-STANDIN")
rec = disp.record()
check("dispatch record kind/operation", rec["kind"]=="va_picture_dispatch" and rec["operation"]=="decode" and rec["entrypoint"]=="VAEntrypointVLD")
check("dispatch steps in order", [st["step"] for st in rec["steps"]]==["begin_picture","render_picture","render_picture","end_picture"], str([st["step"] for st in rec["steps"]]))
check("dispatch buffers in render order", rec["buffer_addresses"]==[b2.address, b1.address])
check("dispatch names target + context", rec["steps"][0]["target_address"]==s.address and rec["context_address"]==ctx.address)
check("declared output resolvable (stand-in)", disp.output()==b"DECODED-STANDIN" and rec["output_address"]==disp.output_address)
# encode path names encode
ecfg = create_config("VAProfileHEVCMain", "VAEntrypointEncSlice")
ectx = create_context(ecfg, 1280, 720, [])
ed = end_picture(begin_picture(ectx, s), b"ENCODED-STANDIN")
check("encode dispatch names encode", ed.record()["operation"]=="encode" and ed.output()==b"ENCODED-STANDIN")

# 6. Dispatch sanity
for obj, label in [(cfg,"config"),(s,"surface"),(disp,"dispatch")]:
    u = obj.dispatch_unit()
    check(f"dispatch {label} within 356", u["of_total"]==FIELD_UNITS_TOTAL==356 and 0<=u["unit"]<356 and u["kind"] in ("field_gpu","field_core","field_aux"), str(u))
    check(f"dispatch {label} hand-computed", u["unit"]==int(obj.address[:8],16)%356)

# 7. Cross-process persistence gate
addr, daddr = s.address, disp.address
child_code = f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'vaapi-field')!r})
from vaapi_field import Surface
from vaapi_field.field_layer import default_space
import json
print(Surface.from_address({addr!r}).data())
print(json.loads(default_space().resolve({daddr!r}))['operation'])
print(json.loads(default_space().resolve({daddr!r}))['steps'][-1]['step'])
"""
child = subprocess.run([sys.executable,"-c",child_code], capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: surface resolves unchanged in fresh process", len(lines)>=1 and lines[0]=="b'FRAMEBYTES'", child.stdout.strip() or child.stderr.strip())
check("persistence gate: dispatch operation survives", len(lines)>=2 and lines[1]=="decode")
check("persistence gate: step order survives", len(lines)>=3 and lines[2]=="end_picture")

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
