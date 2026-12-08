"""Wave 6 runnable checks — booster-field.

Runs the FIELD package only (never imports or executes the pristine
Go clone: pure Python stdlib + booster_field only). Every expected
value is hand-computed in the comments. Corrections record: first
run 25/26 — the one failure was an arithmetic slip in this script's
own hand-computed expectation, not in the field code: 0o100755 is
33261 = 0x81ED, but the expected header literal said 0x81AD (which
is 0o100655). The decode round-trip in the same run independently
confirmed the encoder writes 33261. The literal was corrected to
000081ed and the run repeated to 26/26 on the unchanged field code.
"""
import hashlib
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="booster-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "booster-field"))

from booster_field import (
    TYPE_CHAR,
    TYPE_DIR,
    TYPE_REG,
    TYPE_SYMLINK,
    ImageManifest,
    newc_decode,
    newc_encode,
)
from booster_field.field_layer import (
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
)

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

# --- 0. newc format math, hand-computed -------------------------------------
# One entry: name "init", mode 0100755 (reg | rwxr-xr-x), data b"X".
# Header: magic + 13 hex8 fields. ino=1, mode=0o100755=33261=0x81ed, uid=gid=0,
# nlink=1, mtime=0, filesize=1, dev/rdev=0, namesize=5 ("init\0"), check=0.
blob = newc_encode([{"name": "init", "mode": TYPE_REG | 0o755, "data": b"X"}])
expected_header = (
    b"070701" + b"00000001" + b"000081ed" + b"00000000" + b"00000000"
    + b"00000001" + b"00000000" + b"00000001" + b"00000000" + b"00000000"
    + b"00000000" + b"00000000" + b"00000005" + b"00000000"
)
check("newc header is byte-exact (110 bytes)", blob[:110] == expected_header
      and len(expected_header) == 110)
# name at 110..114, one pad byte (115 -> 116), data at 116, 3 pad bytes -> 120
check("newc name/data placement", blob[110:115] == b"init\x00"
      and blob[115] == 0 and blob[116:117] == b"X")
# trailer header at 120, archive padded to one 512 block
check("newc trailer + 512 padding", blob[120:126] == b"070701"
      and blob[230:241] == b"TRAILER!!!\x00" and len(blob) == 512,
      f"len={len(blob)}")
dec = newc_decode(blob)
check("newc decode round-trip", dec == [{"name": "init", "mode": TYPE_REG | 0o755,
                                          "data": b"X"}], str(dec))
check("newc bad magic raises",
      raises(lambda: newc_decode(b"070702" + blob[6:]), ValueError))

# --- 1. manifest: the file set as landed entries ------------------------------
m = ImageManifest()
m.add_dir("/etc")
m.add_file("/init", b"#!/field/init\n", 0o755)
m.add_file("/etc/mdadm.conf", b"ARRAY /dev/md0\n", 0o644)
m.add_symlink("/bin/sh", "/init")
check("manifest paths sorted", m.paths() == ["/bin/sh", "/etc", "/etc/mdadm.conf", "/init"],
      str(m.paths()))
check("entry records carry kind+mode",
      m.entry("/init")["kind"] == "file" and m.entry("/init")["mode"] == TYPE_REG | 0o755
      and m.entry("/etc")["mode"] == TYPE_DIR | 0o755
      and m.entry("/bin/sh")["mode"] == TYPE_SYMLINK | 0o777
      and m.entry("/bin/sh")["target"] == "/init")
check("file payload resolves byte-identical", m.file_bytes("/etc/mdadm.conf") == b"ARRAY /dev/md0\n")
addr = m.entry_address("/init")
check("entry address is 256-bit hex", len(addr) == 64
      and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
unit = space.dispatch_unit(addr)
check("dispatch resolves within the 356",
      unit["of_total"] == FIELD_UNITS_TOTAL == 356 and 0 <= unit["unit"] < 356
      and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
check("manifest length counts file-set entries", len(m) == 4)

# --- 2. module list + dependency closure ---------------------------------------
# d:[] b:[d] c:[d] a:[b,c]  -> closure(a) depth-first = [d, b, c, a]
m.add_module("d")
m.add_module("b", ["d"])
m.add_module("c", ["d"])
m.add_module("a", ["b", "c"], force_load=True)
check("module closure deps-first", m.module_closure(["a"]) == ["d", "b", "c", "a"],
      str(m.module_closure(["a"])))
check("module closure of leaf is itself", m.module_closure(["d"]) == ["d"])
check("force-load list", m.force_load_list() == ["a"])
check("module record resolved", m.module("b") == {"kind": "module", "name": "b",
                                                  "deps": ["d"], "force_load": False})
m.add_module("x", ["y"])
m.add_module("y", ["x"])
check("module cycle raises", raises(lambda: m.module_closure(["x"]), ValueError))

# --- 3. boot config --------------------------------------------------------------
cfg_addr = m.set_config({"modules_force_load": "a", "compression": "zstd",
                         "mount_timeout": "30s", "enable_lvm": True})
check("config round-trips by address", m.config()["compression"] == "zstd"
      and m.config()["enable_lvm"] is True and len(cfg_addr) == 64)

# --- 4. cpio serialisation of the landed image ------------------------------------
cpio_blob = m.to_cpio()
by_name = {e["name"]: e for e in newc_decode(cpio_blob)}
check("to_cpio emits the file set + config",
      sorted(by_name) == ["bin/sh", "etc", "etc/booster.init.json",
                          "etc/mdadm.conf", "init"], str(sorted(by_name)))
check("to_cpio file bytes + symlink target as data",
      by_name["etc/mdadm.conf"]["data"] == b"ARRAY /dev/md0\n"
      and by_name["bin/sh"]["data"] == b"/init"
      and by_name["init"]["mode"] == TYPE_REG | 0o755)
m2 = ImageManifest.from_cpio(cpio_blob)
check("from_cpio re-lands the same file set",
      m2.paths() == ["/bin/sh", "/etc", "/etc/booster.init.json",
                     "/etc/mdadm.conf", "/init"]
      and m2.file_bytes("/init") == b"#!/field/init\n")
dev_blob = newc_encode([{"name": "dev/console", "mode": TYPE_CHAR | 0o600, "data": b""}])
check("from_cpio refuses device nodes by name",
      raises(lambda: ImageManifest.from_cpio(dev_blob), ValueError))

# --- 5. layer v2 physics gates -------------------------------------------------------
check("dynamic addressing: verify_address recomputes live",
      space.verify_address(addr) is True)
check("phase_at(0) raises — zero does not exist",
      raises(lambda: phase_at(0), ValueError))
waddr = space.land_waveform("booster:wave-check", [1, 0, 1, 1, 0])
import json as _json
phases = _json.loads(space.resolve(waddr).decode())
check("waveform round-trip over landed phases",
      waveform_bits(phases) == [1, 0, 1, 1, 0] and len(set(phases)) == 5,
      "phases never rest: 5 distinct phases for 5 bits")
check("coherence of intact payload is 1.0 and passes 0.5618",
      space.coherence(addr) == 1.0 and space.is_coherent(addr) is True)

# --- 6. persistence gate: land here, resolve unchanged in a child process -------------
index_addr = m.index_address
parent_digest = hashlib.sha256(space.resolve(m.entry_address("/etc/mdadm.conf"))).hexdigest()
child_code = f"""
import hashlib, sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'booster-field')!r})
from booster_field import ImageManifest
from booster_field.field_layer import default_space
mm = ImageManifest.from_index_address({index_addr!r})
print(mm.paths())
print(mm.file_bytes('/etc/mdadm.conf'))
print(mm.module_closure(['a']))
print(hashlib.sha256(default_space().resolve(mm.entry_address('/etc/mdadm.conf'))).hexdigest())
"""
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
lines = child.stdout.strip().splitlines()
check("persistence gate: fresh process resolves same manifest unchanged",
      lines == ["['/bin/sh', '/etc', '/etc/mdadm.conf', '/init']",
                "b'ARRAY /dev/md0\\n'",
                "['d', 'b', 'c', 'a']",
                parent_digest],
      child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
