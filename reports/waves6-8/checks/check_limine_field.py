"""Wave 6 runnable checks — limine-field.

Runs the FIELD package only (pure Python stdlib + limine_field;
never imports, executes, or builds the pristine Limine clone).
Every expected value is hand-computed in the comments.

Hand computations:
* kernel payload = b"FIELDKERNEL" * 100 = 11 * 100 = 1100 bytes.
* module A = b"mod-a" (5 bytes), module B = b"mod-bb" (6 bytes).
* memmap: usable 4096 + bootloader_reclaimable 2048 +
  executable_and_modules 1100 = 7244 total length.
* boot flags [1, 0, 1, 1, 0] ride the dynamic binary waveform and
  must decode back to exactly [1, 0, 1, 1, 0].

Corrections record: none yet — filled in if a run fails and the
FIELD code (never an expectation) is fixed.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="limine-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "limine-field"))

from limine_field import (
    add_memmap_entry,
    build_boot_record,
    declare_base_revision,
    describe_uki_route,
    land_boot_flags,
    land_file,
    land_response,
    read_boot_flags,
    read_file,
    resolve_boot_record,
    submit_request,
)
from limine_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
)

failures = []
count = 0


def check(name, ok, detail=""):
    global count
    count += 1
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


sp = default_space()

# --- base revision -------------------------------------------------------------
rev_addr = declare_base_revision(6)
check("base revision address is 256-bit hex", len(rev_addr) == 64)
check("dynamic addressing: verify_address", sp.verify_address(rev_addr))
check("zero revision rejected (zero does not exist)",
      raises(lambda: declare_base_revision(0), ValueError))

# --- requests / responses --------------------------------------------------------
req = submit_request("memmap")
check("unknown request kind rejected",
      raises(lambda: submit_request("not_a_kind"), ValueError))
resp = land_response(req, {"entry_count": 3})
from limine_field import read_response
check("response linked to request by address",
      read_response(resp)["request_address"] == req
      and read_response(resp)["kind"] == "memmap")

# --- files: executable + modules ---------------------------------------------------
kernel = b"FIELDKERNEL" * 100  # 1100 bytes
kdesc = land_file("/boot/kernel", kernel, role="executable", cmdline="quiet phi")
desc, data = read_file(kdesc)
check("executable round-trips byte-identical", data == kernel and desc["size"] == 1100)
check("executable digest matches hand sha256",
      desc["sha256"] == hashlib.sha256(kernel).hexdigest())
check("empty file rejected", raises(lambda: land_file("/x", b""), ValueError))
m1 = land_file("/boot/mod-a", b"mod-a")
m2 = land_file("/boot/mod-bb", b"mod-bb")
check("module sizes hand-computed",
      read_file(m1)[0]["size"] == 5 and read_file(m2)[0]["size"] == 6)

# --- memmap ------------------------------------------------------------------------
e1 = add_memmap_entry("usable", 4096)
e2 = add_memmap_entry("bootloader_reclaimable", 2048)
e3 = add_memmap_entry("executable_and_modules", 1100)
check("zero-length memmap entry rejected",
      raises(lambda: add_memmap_entry("usable", 0), ValueError))
check("unknown memmap type rejected",
      raises(lambda: add_memmap_entry("vram", 8), ValueError))

# --- waveform boot flags -------------------------------------------------------------
flags = land_boot_flags([1, 0, 1, 1, 0])
check("waveform round-trip of boot flags", read_boot_flags(flags) == [1, 0, 1, 1, 0])
check("phase_at(0) raises (zero does not exist)", raises(lambda: phase_at(0), ValueError))

# --- boot record -----------------------------------------------------------------------
record = build_boot_record(
    rev_addr, kdesc,
    module_addresses=[m1, m2],
    request_addresses=[req],
    response_addresses=[resp],
    memmap_addresses=[e1, e2, e3],
    flags_address=flags,
)
boot = resolve_boot_record(record)
check("boot record base revision", boot["base_revision"] == 6)
check("boot record executable bytes", boot["executable"][1] == kernel)
check("boot record module count/order",
      [d["path"] for d, _ in boot["modules"]] == ["/boot/mod-a", "/boot/mod-bb"])
check("boot record memmap total = 4096+2048+1100 = 7244",
      boot["memmap_total_length"] == 7244)
check("boot record flags decoded", boot["flags"] == [1, 0, 1, 1, 0])
check("boot record request/response kinds",
      boot["requests"][0]["kind"] == "memmap" and boot["responses"][0]["kind"] == "memmap")

# --- field layer: dispatch + coherence --------------------------------------------------
unit = sp.dispatch_unit(record)
check("dispatch inside the 356-unit constitution",
      0 <= unit["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence of intact record = 1.0", sp.coherence(record) == 1.0)
check("is_coherent vs threshold 0.5618",
      sp.is_coherent(record) and COHERENCE_THRESHOLD == 0.5618)
check("carrier shape recorded (nonempty)", len(sp.carrier_shape(record)) >= 1)

# --- UKI: documented, not built ---------------------------------------------------------
uki = describe_uki_route()
check("UKI route documented-not-built",
      uki["status"] == "documented-not-built" and ".linux" in uki["sections_as_payloads"])

# --- cross-process persistence gate -------------------------------------------------------
child_code = (
    "import json,sys;"
    "sys.path.insert(0, sys.argv[1]);"
    "from limine_field import resolve_boot_record;"
    "b = resolve_boot_record(sys.argv[2]);"
    "print(json.dumps({'rev': b['base_revision'], 'total': b['memmap_total_length'],"
    " 'ksha': __import__('hashlib').sha256(b['executable'][1]).hexdigest(),"
    " 'flags': b['flags']}))"
)
out = subprocess.run(
    [sys.executable, "-c", child_code,
     os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "limine-field"),
     record],
    capture_output=True, text=True, env=dict(os.environ),
)
got = json.loads(out.stdout) if out.returncode == 0 else {}
check("cross-process: child resolves boot record",
      got.get("rev") == 6 and got.get("total") == 7244)
check("cross-process: kernel digest identical in child",
      got.get("ksha") == hashlib.sha256(kernel).hexdigest())
check("cross-process: flags identical in child", got.get("flags") == [1, 0, 1, 1, 0])

print(f"\n{count - len(failures)}/{count} PASS")
sys.exit(1 if failures else 0)
