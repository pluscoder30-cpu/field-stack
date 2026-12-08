"""Stage 3 runnable checks — safetensors-field.

Runs the FIELD package only (never imports the pristine clone).
Checks: import, round-trip, an independent spec parser written directly
from the documented format, reading a hand-built stock-format file,
and the persistence gate across two processes.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "safetensors-field"))

import numpy as np

from safetensors_field import load, load_file, safe_open, save, save_file
from safetensors_field.field_layer import FieldAddressSpace

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


# --- 1. round-trip through the field package -------------------------------
rng = np.random.default_rng(7)
tensors = {
    "embedding": rng.standard_normal((4, 8)).astype(np.float32),
    "ids": np.arange(12, dtype=np.int64).reshape(3, 4),
    "half": rng.standard_normal((2, 3)).astype(np.float16),
    "flag": np.array([True, False, True]),
}
blob = save(tensors, metadata={"format": "field-check"})
back = load(blob)
check("round-trip keys", set(back) == set(tensors), str(sorted(back)))
for k, v in tensors.items():
    check(f"round-trip values {k}", np.array_equal(back[k], v),
          f"dtype {back[k].dtype} vs {v.dtype}")

# --- 2. independent spec parser (written from the format doc, not core.py) --
(n,) = struct.unpack("<Q", blob[:8])
header = json.loads(blob[8 : 8 + n])
check("spec parser: metadata", header.get("__metadata__") == {"format": "field-check"})
ok = True
for name, info in header.items():
    if name == "__metadata__":
        continue
    b, e = info["data_offsets"]
    raw = blob[8 + n + b : 8 + n + e]
    arr = np.frombuffer(raw, dtype=np.dtype(
        {"F32": "f4", "I64": "i8", "F16": "f2", "BOOL": "bool"}[info["dtype"]])
    ).reshape(info["shape"])
    ok &= np.array_equal(arr, tensors[name])
check("spec parser: payload bytes match originals", ok)

# --- 3. hand-built stock-format file, read by the field package -------------
hand_header = {"w": {"dtype": "F32", "shape": [2], "data_offsets": [0, 8]}}
hj = json.dumps(hand_header).encode()
hand_blob = struct.pack("<Q", len(hj)) + hj + struct.pack("<2f", 3.25, -1.5)
got = load(hand_blob)
check("hand-built stock file reads", np.allclose(got["w"], [3.25, -1.5]), str(got["w"]))

# --- 4. save_file / load_file / safe_open ------------------------------------
with tempfile.TemporaryDirectory() as td:
    path = os.path.join(td, "model.safetensors")
    save_file(tensors, path, metadata={"origin": "field"})
    via_file = load_file(path)
    check("save_file/load_file", all(np.array_equal(via_file[k], v) for k, v in tensors.items()))
    with safe_open(path) as f:
        check("safe_open keys", set(f.keys()) == set(tensors))
        check("safe_open metadata", f.metadata() == {"origin": "field"})
        sl = f.get_slice("embedding")
        check("safe_open slice shape", sl.get_shape() == [4, 8])
        check("safe_open slice values", np.array_equal(sl[:, :4], tensors["embedding"][:, :4]))
        addr = f.field_address("embedding")
        check("field address is 256-bit hex", len(addr) == 64 and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")

# --- 5. persistence gate: write in this process, read in a fresh one --------
with tempfile.TemporaryDirectory() as td:
    store = os.path.join(td, "store")
    space = FieldAddressSpace(store)
    addr = space.land("weights", b"field-persistence-check")
    unit = space.dispatch_unit(addr)
    child = subprocess.run(
        [sys.executable, "-c", f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'safetensors-field')!r})
from safetensors_field.field_layer import FieldAddressSpace
s = FieldAddressSpace({store!r})
print(s.resolve({addr!r}).decode())
print(s.entry({addr!r})['name'])
"""],
        capture_output=True, text=True,
    )
    lines = child.stdout.strip().splitlines()
    check("persistence gate: second process resolves same address",
          lines == ["field-persistence-check", "weights"], child.stdout.strip() or child.stderr.strip())
    check("dispatch resolves to a field unit",
          unit["of_total"] == 356 and unit["kind"] in ("field_gpu", "field_core", "field_aux"),
          str(unit))

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
