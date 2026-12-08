"""Wave 6 runnable checks — squashfs-overlayfs-field.

Runs the FIELD package only (never imports the pristine clone; pure
Python stdlib + squashfs_overlayfs_field only). Every expected value
is hand-computed in the comments.
Corrections record: first run 36/38 — the two failures were the
check author's own listing expectations, which omitted "etc/motd2",
a file this script itself lands in section 2 before the image is
frozen. The expectations were corrected to include it (the field
code was right; no expectation was weakened and no field code
changed for these). Second run: see summary.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="squashfs-overlayfs-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "squashfs-overlayfs-field"))

from squashfs_overlayfs_field import (
    COHERENCE_THRESHOLD,
    Layer,
    OverlayView,
    SquashImage,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)
from squashfs_overlayfs_field.field_layer import FieldAddressSpace

failures = []
count = [0]


def check(name, ok, detail=""):
    count[0] += 1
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

# --- 1. landing files: content-addressed entries + metadata records -------------
lower = Layer(space, "lower")
# hand data: b"hello field\n" is 12 bytes; b"ABC" is 3 bytes
a_addr = lower.land_file("etc/motd", b"hello field\n", mode=0o644)
lower.land_file("bin/tool", b"ABC", mode=0o755)
lower.land_dir("etc")
lower.land_symlink("bin/sh", "tool")

rec = lower.resolve("etc/motd")
check("record is the metadata", rec["kind"] == "file" and rec["size"] == 12 and rec["mode"] == 0o644)
check("record address is 256-bit hex", len(a_addr) == 64 and all(c in "0123456789abcdef" for c in a_addr))
check("read back exact bytes", lower.read("etc/motd") == b"hello field\n")
check("second file exact bytes", lower.read("bin/tool") == b"ABC")
check("stat size/mode", lower.stat("bin/tool")["size"] == 3 and lower.stat("bin/tool")["mode"] == 0o755)
check("symlink record target", lower.resolve("bin/sh")["target"] == "tool")
check("names sorted, dirs+links included",
      lower.names() == ["bin/sh", "bin/tool", "etc", "etc/motd"], str(lower.names()))
check("missing name resolves to None", lower.resolve("nope") is None)
check("reading a dir raises", raises(lambda: lower.read("etc"), IsADirectoryError))
check("reading missing raises", raises(lambda: lower.read("nope"), FileNotFoundError))

# --- 2. dynamic addressing + live agreement --------------------------------------
check("verify_address (live agreement)", space.verify_address(a_addr))
check("address differs per landing (dynamic)",
      lower.land_file("etc/motd2", b"hello field\n") != a_addr)
fresh = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
check("fresh instance re-derives agreement", fresh.verify_address(a_addr))
check("dispatch unit in constitution", 0 <= space.dispatch_unit(a_addr)["unit"] < 356)

# --- 3. waveform round-trip + no zero ---------------------------------------------
bits = [1, 0, 1, 1, 0, 0, 1, 0]
phases = waveform_phases(bits)
check("waveform round-trip", waveform_bits(phases) == bits)
check("waveform phases never zero", all(0.0 < p <= 2 * 3.141592653589793 + 1e-9 and p != 0.0 for p in phases))
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))
waddr = space.land_waveform("bits", bits)
import json as _json
check("landed waveform decodes", waveform_bits(_json.loads(space.resolve(waddr).decode())) == bits)

# --- 4. coherence ------------------------------------------------------------------
check("coherence of intact file record = 1.0", space.coherence(a_addr) == 1.0)
check("is_coherent vs 0.5618", space.is_coherent(a_addr) and COHERENCE_THRESHOLD == 0.5618)
content_addr = rec["content_address"]
check("content payload coherent too", space.coherence(content_addr) == 1.0)

# --- 5. squashfs image view: freeze, read-only --------------------------------------
image = SquashImage(lower)
manifest = image.freeze()
check("manifest landed, 256-bit", len(manifest) == 64)
check("image listing = layer winners in name order",
      image.list_names() == ["bin/sh", "bin/tool", "etc", "etc/motd", "etc/motd2"], str(image.list_names()))
check("image read exact", image.read("etc/motd") == b"hello field\n")
check("image stat", image.stat("bin/tool")["size"] == 3)
check("image is read-only", raises(lambda: image.land_file("x", b"y"), PermissionError))

# --- 6. overlayfs layered resolution --------------------------------------------------
upper = Layer(space, "upper")
upper.land_file("etc/motd", b"UPPER\n")          # 6 bytes, supersedes lower
upper.land_file("new/file", b"new!")
view = OverlayView([upper, lower])
check("upper landing supersedes lower at same name", view.read("etc/motd") == b"UPPER\n")
check("supersession recorded as upper layer", view.resolve("etc/motd")["resolved_in"] == "upper")
check("fall-through to lower", view.read("bin/tool") == b"ABC")
check("upper-only file resolves", view.read("new/file") == b"new!")
check("merged listing",
      view.list_names() == ["bin/sh", "bin/tool", "etc", "etc/motd", "etc/motd2", "new/file"],
      str(view.list_names()))

# later phase wins WITHIN a layer too: re-land in upper, newest content must win
upper.land_file("etc/motd", b"UPPER2\n")
check("later landing in same layer wins", view.read("etc/motd") == b"UPPER2\n")

# whiteout mapping: a landed shadow record supersedes — no deletion-null
upper.land_shadow("bin/tool")
check("shadow supersedes lower file (whiteout mapping)", view.resolve("bin/tool") is None)
check("shadowed name absent from merged listing", "bin/tool" not in view.list_names())
check("shadow is a real landed record, not a null",
      upper.resolve("bin/tool")["kind"] == "shadow"
      and len(upper.resolve("bin/tool")["record_address"]) == 64)
check("reading shadowed name raises", raises(lambda: view.read("bin/tool"), FileNotFoundError))
check("other names unaffected by shadow", view.read("etc/motd") == b"UPPER2\n")

# --- 7. cross-process persistence gate ---------------------------------------------------
child_code = f"""
import os, sys
os.environ["FIELD_STORE_DIR"] = {os.environ["FIELD_STORE_DIR"]!r}
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'squashfs-overlayfs-field')!r})
from squashfs_overlayfs_field import Layer, OverlayView
from squashfs_overlayfs_field.field_layer import FieldAddressSpace
sp = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
lo, up = Layer(sp, "lower"), Layer(sp, "upper")
v = OverlayView([up, lo])
assert v.read("etc/motd") == b"UPPER2\\n", v.read("etc/motd")
assert v.resolve("bin/tool") is None
assert lo.read("bin/tool") == b"ABC"
assert sp.verify_address({a_addr!r})
print("child-ok")
"""
r = subprocess.run([sys.executable, "-c", child_code], capture_output=True, text=True)
check("cross-process persistence gate", r.returncode == 0 and "child-ok" in r.stdout,
      r.stderr.strip().splitlines()[-1] if r.returncode else "")

print(f"\n{count[0] - len(failures)}/{count[0]} PASS")
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
