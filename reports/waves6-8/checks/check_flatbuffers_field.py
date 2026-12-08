"""Wave 8 runnable checks — flatbuffers-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + flatbuffers_field only.

Expectations are HAND-COMPUTED from the published format rules
(docs/source/internals.md in the pristine clone) — not from the
builder's own output:

SAMPLE (hand schema: table Sample { hp:int id0; name:string id1;
scores:[int] id2 }, values hp=300, name="Phi", scores=[10,20,30]):
  Layout per the rules, in the internals document's worked-example
  order [root uoffset][vtable][pad][table][string][vector]:
   - root uoffset = 16 (vtable is 4+2*3 = 10 bytes at offset 4,
     ends at 14; the table is 4-aligned, so 2 padding bytes put it
     at 16)
   - vtable: uint16 10 (vtable size), uint16 16 (object size:
     soffset 4 + int32 4 + uoffset 4 + uoffset 4), entries
     hp=4, name=8, scores=12 (offsets from the table start)
   - table at 16: soffset = 16-4 = 12; hp=300 at 20; name uoffset
     at 24 -> string at 32, value 32-24 = 8; scores uoffset at 28
     -> vector at 40, value 40-28 = 12
   - string at 32: uint32 3, 'P','h','i', NUL -> 8 bytes, ends 40
   - vector at 40: uint32 3, then 10, 20, 30 -> ends at 56
  The full 56-byte literal below is written out by hand from those
  rules.

DOCS WORKED EXAMPLE (internals.md "Encoding example"): the Monster
subset { pos:{x:1,y:2,z:3}, name:"fred", hp:50 }, field ids
pos0 mana1 hp2 name3 inventory4 color5:
   - root uoffset = 20; vtable at 4: uint16 16 (size), uint16 22
     (object size), entries 4, 0, 20, 16, 0, 0 (pos, mana absent,
     hp, name, inventory absent, color absent) — the document's own
     numbers
   - table at 20: soffset 16; Vec3 floats 1,2,3 inline at 24..35;
     name uoffset at 36, value 8 -> string at 44; hp int16 50 at
     40; int16 0 padding at 42
   - string at 44: uint32 4, 'f','r','e','d', 0, then 3 padding
     zeros -> ends at 56
  The full 56-byte literal below is transcribed from the document's
  worked layout, value by value.

ZERO-COPY is checked operationally, not by assertion of intent: the
reader is opened over a bytearray, the underlying bytes are then
MUTATED, and later reads must return the mutated values — proof no
unpacked copy was taken. String/vector views must be memoryviews
whose .obj is the very bytearray handed in.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import os
import struct
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="flatbuffers-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "flatbuffers-field"))

from flatbuffers_field import (
    SAMPLE_SCHEMA,
    FieldFlatBuffer,
    ZeroCopyTable,
    build_docs_monster,
    build_sample,
    read_docs_monster,
    read_sample,
)
from flatbuffers_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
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


# --- hand-computed expected buffers -----------------------------------------
SAMPLE_EXPECTED = bytes([
    0x10, 0x00, 0x00, 0x00,                                     # root uoffset 16
    0x0A, 0x00, 0x10, 0x00, 0x04, 0x00, 0x08, 0x00, 0x0C, 0x00,  # vtable: 10, 16, 4, 8, 12
    0x00, 0x00,                                                 # alignment padding
    0x0C, 0x00, 0x00, 0x00,                                     # soffset 12
    0x2C, 0x01, 0x00, 0x00,                                     # hp = 300
    0x08, 0x00, 0x00, 0x00,                                     # name uoffset 8
    0x0C, 0x00, 0x00, 0x00,                                     # scores uoffset 12
    0x03, 0x00, 0x00, 0x00, 0x50, 0x68, 0x69, 0x00,             # len 3, "Phi", NUL
    0x03, 0x00, 0x00, 0x00,                                     # vector length 3
    0x0A, 0x00, 0x00, 0x00, 0x14, 0x00, 0x00, 0x00, 0x1E, 0x00, 0x00, 0x00,  # 10, 20, 30
])

DOCS_EXPECTED = bytes([
    0x14, 0x00, 0x00, 0x00,                                     # root uoffset 20
    0x10, 0x00, 0x16, 0x00,                                     # vtable size 16, object size 22
    0x04, 0x00, 0x00, 0x00, 0x14, 0x00, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00,  # entries 4,0,20,16,0,0
    0x10, 0x00, 0x00, 0x00,                                     # soffset 16
    0x00, 0x00, 0x80, 0x3F, 0x00, 0x00, 0x00, 0x40, 0x00, 0x00, 0x40, 0x40,  # Vec3 floats 1, 2, 3
    0x08, 0x00, 0x00, 0x00,                                     # name uoffset 8
    0x32, 0x00, 0x00, 0x00,                                     # hp = 50 (int16) + int16 padding
    0x04, 0x00, 0x00, 0x00, 0x66, 0x72, 0x65, 0x64, 0x00, 0x00, 0x00, 0x00,  # len 4, "fred", NUL + padding
])

# --- A. Sample layout, byte-exact against the hand computation ---------------
sample = build_sample(300, "Phi", [10, 20, 30])
check("sample buffer == hand-computed 56-byte literal", sample == SAMPLE_EXPECTED)
check("sample buffer length == 56", len(sample) == 56)
check("root uoffset == 16 (hand)", struct.unpack_from("<I", sample, 0)[0] == 16)
check("vtable header/entries == (10, 16, [4, 8, 12]) (hand)",
      struct.unpack_from("<HH", sample, 4) == (10, 16)
      and struct.unpack_from("<HHH", sample, 8) == (4, 8, 12))
_tab = ZeroCopyTable(sample)
check("soffset == 12 and vtable resolves to offset 4 (hand)",
      struct.unpack_from("<i", sample, 16)[0] == 12 and _tab.vtable_pos(16) == 4)
check("alignment padding: bytes 14-15 are zero, table starts 4-aligned at 16",
      sample[14:16] == b"\x00\x00" and 16 % 4 == 0)
check("string region: len 3, 'Phi', NUL terminator at 39",
      struct.unpack_from("<I", sample, 32)[0] == 3 and sample[36:39] == b"Phi" and sample[39] == 0)
check("vector region: len 3 at 40, elements 10/20/30 inline after it",
      struct.unpack_from("<I", sample, 40)[0] == 3
      and struct.unpack_from("<iii", sample, 44) == (10, 20, 30))

# --- B. The documentation's worked example, byte-exact ------------------------
docs = build_docs_monster()
check("docs worked example == hand-transcribed 56-byte literal", docs == DOCS_EXPECTED)
check("docs buffer length == 56", len(docs) == 56)
check("docs vtable == size 16, object 22, entries [4, 0, 20, 16, 0, 0] (document's numbers)",
      struct.unpack_from("<HH", docs, 4) == (16, 22)
      and struct.unpack_from("<HHHHHH", docs, 8) == (4, 0, 20, 16, 0, 0))
_docs_read = read_docs_monster(docs)
check("docs read-back: pos (1.0, 2.0, 3.0), hp 50, name 'fred'",
      _docs_read["pos"] == (1.0, 2.0, 3.0) and _docs_read["hp"] == 50 and _docs_read["name"] == "fred")
check("docs absent fields: mana -> default 150, inventory -> None, color -> default 2",
      _docs_read["mana"] == 150 and _docs_read["inventory"] is None and _docs_read["color"] == 2)

# --- C. Zero-copy reading, proven by mutation ---------------------------------
check("read_sample == {hp: 300, name: 'Phi', scores: [10, 20, 30]}",
      read_sample(sample) == {"hp": 300, "name": "Phi", "scores": [10, 20, 30]})
mutable = bytearray(build_sample(300, "Phi", [10, 20, 30]))
reader = ZeroCopyTable(mutable)
root = reader.root_table_pos()
sview = reader.string_view(root, 1)
check("string_view is a memoryview whose .obj is the caller's bytearray",
      isinstance(sview, memoryview) and sview.obj is mutable and bytes(sview) == b"Phi")
vview = reader.vector_int32_view(root, 2)
check("vector view is a memoryview onto the same buffer, 12 bytes for 3 int32",
      isinstance(vview, memoryview) and vview.obj is mutable and vview.nbytes == 12)
struct.pack_into("<i", mutable, 20, 777)          # rewrite hp in place
check("zero-copy scalar: mutating the bytes changes the next read (300 -> 777)",
      reader.get_int32(root, 0) == 777)
mutable[36] = ord("X")                            # rewrite 'P' in place
check("zero-copy string: the view itself now reads 'Xhi'",
      bytes(reader.string_view(root, 1)) == b"Xhi")
struct.pack_into("<i", mutable, 44, 99)           # rewrite scores[0] in place
check("zero-copy vector: element read in place now returns 99",
      reader.vector_int32_at(root, 2, 0) == 99 and reader.vector_int32_at(root, 2, 2) == 30)
check("vector_int32_at out of range raises IndexError",
      raises(lambda: reader.vector_int32_at(root, 2, 3), IndexError))

# --- D. Waveform / layer primitives --------------------------------------------
phases = waveform_phases([1, 1, 1])
check("waveform round-trip: presence bits [1,1,1] decode back",
      waveform_bits(phases) == [1, 1, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases) and phases[0] != phases[1])
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))

# --- E. The field side -----------------------------------------------------------
ffb = FieldFlatBuffer()
addrs = ffb.land("sample", sample, [1, 1, 1])
space = default_space()
check("buffer address is 256-bit hex", len(addrs["buffer"]) == 64
      and all(c in "0123456789abcdef" for c in addrs["buffer"]))
check("field read_sample_at resolves and reads {300, 'Phi', [10, 20, 30]}",
      ffb.read_sample_at(addrs["buffer"]) == {"hp": 300, "name": "Phi", "scores": [10, 20, 30]})
check("presence bits resolve from the waveform payload as [1, 1, 1]",
      ffb.presence_bits(addrs["presence"]) == [1, 1, 1])
check("schema payload resolves to the hand schema text",
      space.resolve(addrs["schema"]).decode("utf-8") == SAMPLE_SCHEMA)
addrs2 = ffb.land("sample-again", sample, [1, 1, 1])
check("dynamic: the identical buffer lands at a NEW address", addrs2["buffer"] != addrs["buffer"])
check("dynamic: both addresses resolve to the identical wire bytes",
      space.resolve(addrs2["buffer"]) == space.resolve(addrs["buffer"]) == SAMPLE_EXPECTED)
check("live agreement: verify_address on buffer and schema payloads",
      space.verify_address(addrs["buffer"]) and space.verify_address(addrs["schema"]))
check("dispatch inside the 356", 0 <= space.dispatch_unit(addrs["buffer"])["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence: threshold 0.5618; intact buffer payload measures 1.0 and is coherent",
      COHERENCE_THRESHOLD == 0.5618 and space.coherence(addrs["buffer"]) == 1.0
      and space.is_coherent(addrs["buffer"]))

# --- F. Cross-process persistence gate --------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["FB_FIELD_PKG"])
from flatbuffers_field import FieldFlatBuffer
from flatbuffers_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
ffb = FieldFlatBuffer(space)
out = {
    "sample": ffb.read_sample_at(os.environ["FB_BUFFER"]),
    "verified": space.verify_address(os.environ["FB_BUFFER"]),
    "presence": ffb.presence_bits(os.environ["FB_PRESENCE"]),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["FB_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "flatbuffers-field")
env["FB_BUFFER"] = addrs["buffer"]
env["FB_PRESENCE"] = addrs["presence"]
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: child resolves the buffer and reads the sample back",
      got.get("sample") == {"hp": 300, "name": "Phi", "scores": [10, 20, 30]},
      proc.stderr.strip()[:200])
check("cross-process: live agreement holds in the child", got.get("verified") is True)
check("cross-process: presence waveform bits resolve in the child as [1, 1, 1]",
      got.get("presence") == [1, 1, 1])

total = 35
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
