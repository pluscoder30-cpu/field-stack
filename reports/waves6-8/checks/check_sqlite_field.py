"""Wave 8 runnable checks — sqlite-field.

Runs the FIELD package only (never imports or executes the pristine
clone). Expectations come from three independent routes, never from
the field code agreeing with itself:

1. Hand-computed bytes from SQLite's documented file format (the
   varint rule, the serial-type table, and the B-tree leaf page
   layout), worked out in the comments below.
2. An independent in-check varint encoder built on bit-string
   chunking — a different algorithm from the port's group loop.
3. A real database file built by Python's stdlib `sqlite3` module
   (an independent implementation, NOT the pristine clone): the
   field build's hand-built leaf page must equal the oracle's
   page 2 byte-for-byte, and the field parser must read the
   oracle's page 1 (the sqlite_schema table, behind the 100-byte
   database header).

Hand computations:
  varints: 0->00, 1->01, 127->7f, 128->81 00 (1*128+0),
    300->82 2c (2*128+44), 16383->ff 7f, 16384->81 80 00,
    2^64-1 -> nine ff bytes (8 bytes x 7 bits + a full 8-bit 9th).
  records: [7,'one']  -> 03 01 13 | 07 'one'      (hdr len 3; int8; text len 3 -> 13+2*3=19=0x13)
           [2,'two']  -> 03 01 13 | 02 'two'
           [300,'three'] -> 03 02 17 | 01 2c 'three'  (int16; text len 5 -> 23=0x17)
           [0]->02 08, [1]->02 09, [None]->02 00 (zero-length serial types)
           [-1]->02 01 ff, [-129]->02 02 ff 7f, [128]->02 02 00 80
           [1.5]->02 07 3f f8 00 00 00 00 00 00 (IEEE 754 BE)
           [b'\\xde\\xad']->02 10 de ad (blob len 2 -> 12+2*2=16=0x10)
           [2**40]->02 05 01 00 00 00 00 00 (int48, serial 5)
  leaf page (512 B, rows above with rowids 1,2,3): cells are
    9, 9, 12 bytes (payload-len varint + rowid varint + record),
    laid from the end in rowid order at offsets 503, 494, 482;
    content start 482 = 0x01e2; header 0d 0000 0003 01e2 00;
    pointer array 01f7 01ee 01e2.

Corrections record: none yet — see the summary if a run forces one.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="sqlite-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sqlite-field"))

from sqlite_field import (
    FieldPageStore,
    build_table_leaf_page,
    decode_record,
    decode_varint,
    encode_record,
    encode_varint,
    parse_db_header,
    parse_table_leaf_page,
)
from sqlite_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)

_count = 0
failures = []


def check(name, ok, detail=""):
    global _count
    _count += 1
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


# --- varints: hand values -----------------------------------------------------
HAND_VARINTS = [
    (0, bytes.fromhex("00")),
    (1, bytes.fromhex("01")),
    (127, bytes.fromhex("7f")),
    (128, bytes.fromhex("8100")),
    (300, bytes.fromhex("822c")),
    (16383, bytes.fromhex("ff7f")),
    (16384, bytes.fromhex("818000")),
    (2**64 - 1, bytes.fromhex("ff" * 9)),
]
check("varint hand encodings (8 values, incl. the 9-byte form)",
      all(encode_varint(v) == b for v, b in HAND_VARINTS))
check("varint hand decodings round back with exact byte counts",
      all(decode_varint(b) == (v, len(b)) for v, b in HAND_VARINTS))


def independent_varint(v):
    """Independent route: chunk the bit string, 7 bits at a time."""
    if v > 0x00FFFFFFFFFFFFFF:
        bits = format(v, "064b")
        groups = [bits[i:i + 7] for i in range(0, 56, 7)]
        return bytes([int(g, 2) | 0x80 for g in groups] + [int(bits[56:], 2)])
    bits = format(v, "b")
    bits = "0" * ((-len(bits)) % 7) + bits if v else "0" * 7
    groups = [bits[i:i + 7] for i in range(0, len(bits), 7)]
    return bytes([int(g, 2) | 0x80 for g in groups[:-1]] + [int(groups[-1], 2)])


PROBE = [0, 1, 63, 127, 128, 300, 16383, 16384, 2**21 + 5, 2**32 - 1, 2**48 + 7, 2**56, 2**63, 2**64 - 1]
check("varint matches the independent bit-chunking encoder on 14 probes",
      all(encode_varint(v) == independent_varint(v) for v in PROBE))
check("varint decode inverts the independent encoder on all probes",
      all(decode_varint(independent_varint(v)) == (v, len(independent_varint(v))) for v in PROBE))
check("varint decode at an offset inside a buffer",
      decode_varint(b"\xaa\xbb" + encode_varint(300), 2) == (300, 2))
check("varint refuses -1 and 2**64 (unsigned 64-bit only)",
      raises(lambda: encode_varint(-1), ValueError) and raises(lambda: encode_varint(2**64), ValueError))
check("truncated varint raises", raises(lambda: decode_varint(b"\x81"), ValueError))

# --- records: hand bytes --------------------------------------------------------
HAND_RECORDS = [
    ([7, "one"], bytes.fromhex("03011307") + b"one"),
    ([2, "two"], bytes.fromhex("03011302") + b"two"),
    ([300, "three"], bytes.fromhex("030217012c") + b"three"),
    ([0], bytes.fromhex("0208")),
    ([1], bytes.fromhex("0209")),
    ([None], bytes.fromhex("0200")),
    ([-1], bytes.fromhex("0201ff")),
    ([-129], bytes.fromhex("0202ff7f")),
    ([128], bytes.fromhex("02020080")),
    ([1.5], bytes.fromhex("02073ff8000000000000")),
    ([b"\xde\xad"], bytes.fromhex("0210dead")),
    ([2**40], bytes.fromhex("0205010000000000")),
    ([""], bytes.fromhex("020d")),
]
check("record hand encodings (13 rows, every storage class)",
      all(encode_record(v) == b for v, b in HAND_RECORDS),
      "; ".join(f"{v}->{encode_record(v).hex()}" for v, _ in HAND_RECORDS[:3]))
check("record hand decodings invert all 13",
      all(decode_record(b) == (v, len(b)) for v, b in HAND_RECORDS))
MIXED = [None, 0, 1, -30000, 2**60, 3.25, b"\x00\x01\x02", "héllo", ""]
check("record round-trip on a mixed row (null/ints/float/blob/utf-8 text)",
      decode_record(encode_record(MIXED)) == (MIXED, len(encode_record(MIXED))))

# --- the hand-built leaf page -----------------------------------------------------
ROWS = [(1, [7, "one"]), (2, [2, "two"]), (3, [300, "three"])]
CELLS = [
    bytes.fromhex("070103011307") + b"one",
    bytes.fromhex("070203011302") + b"two",
    bytes.fromhex("0a03030217012c") + b"three",
]
expected_page = bytearray(512)
expected_page[0:8] = bytes.fromhex("0d0000000301e200")
for i, ptr in enumerate([503, 494, 482]):
    expected_page[8 + 2 * i:10 + 2 * i] = ptr.to_bytes(2, "big")
for ptr, cell in zip([503, 494, 482], CELLS):
    expected_page[ptr:ptr + len(cell)] = cell

page = build_table_leaf_page(ROWS, page_size=512)
check("leaf page equals the hand-assembled 512 bytes exactly", page == bytes(expected_page))
check("leaf page header: type 0x0d, 3 cells, content start 482",
      page[0] == 0x0D and int.from_bytes(page[3:5], "big") == 3
      and int.from_bytes(page[5:7], "big") == 482)
check("leaf page parses back to the three rows", parse_table_leaf_page(page) == ROWS)
check("page 0 rowid refusal: a row with rowid 0 raises",
      raises(lambda: build_table_leaf_page([(0, [1])], 512), ValueError))
check("oversized row raises (overflow pages omitted by name)",
      raises(lambda: build_table_leaf_page([(1, ["x" * 600])], 512), ValueError))

# --- independent oracle: a real database from stdlib sqlite3 ---------------------
oracle_path = os.path.join(_TD, "oracle.db")
con = sqlite3.connect(oracle_path)
con.execute("PRAGMA page_size=512")
con.execute("CREATE TABLE t(a INTEGER, b TEXT)")
con.executemany("INSERT INTO t(rowid, a, b) VALUES (?, ?, ?)",
                [(1, 7, "one"), (2, 2, "two"), (3, 300, "three")])
con.commit()
con.close()
oracle = open(oracle_path, "rb").read()
oracle_page1, oracle_page2 = oracle[:512], oracle[512:1024]
check("field-built leaf page is byte-identical to the oracle's page 2",
      page == oracle_page2)
check("field parser reads the oracle's page 2 to the same rows",
      parse_table_leaf_page(oracle_page2) == ROWS)
hdr = parse_db_header(oracle_page1)
check("oracle page 1 header: page_size 512, UTF-8 (encoding 1), schema format 4",
      hdr["page_size"] == 512 and hdr["text_encoding"] == 1 and hdr["schema_format"] == 4,
      str(hdr))
schema_rows = parse_table_leaf_page(oracle_page1, header_offset=100)
check("oracle page 1 (offset-100 header) holds one sqlite_schema row for table t",
      len(schema_rows) == 1 and schema_rows[0][1][0] == "table"
      and schema_rows[0][1][1] == "t" and schema_rows[0][1][3] == 2
      and schema_rows[0][1][4] == "CREATE TABLE t(a INTEGER, b TEXT)",
      str(schema_rows))

# --- the page-addressed store ------------------------------------------------------
store = FieldPageStore()
space = default_space()
check("page 0 refused on put (SQLite has no page 0; steps start at 1)",
      raises(lambda: store.put_page(0, b"x"), ValueError))
check("page 0 refused on get", raises(lambda: store.get_page(0), ValueError))
a1 = store.put_page(1, oracle_page1)
a2 = store.put_page(2, page)
a3 = store.put_page(3, build_table_leaf_page([(1, [42, "x"])], 512))
check("pages land at distinct 256-bit addresses",
      all(len(a) == 64 for a in (a1, a2, a3)) and len({a1, a2, a3}) == 3)
check("pages resolve back byte-exact", store.get_page(1) == oracle_page1
      and store.get_page(2) == page and parse_table_leaf_page(store.get_page(2)) == ROWS)
check("page numbers are [1, 2, 3] — no page 0 exists in the store",
      store.page_numbers() == [1, 2, 3] and len(store) == 3)
replacement = build_table_leaf_page([(1, [9, "new"])], 512)
a2b = store.put_page(2, replacement)
check("superseding page 2 lands a NEW address (no in-place patch)",
      a2b != a2 and store.page_address(2) == a2b and store.get_page(2) == replacement)
check("the superseded page payload still resolves at its old address",
      space.resolve(a2) == page)
check("write history bits: three first landings then one supersession",
      store.history_bits() == [1, 1, 1, 0])
check("history rides the waveform and round-trips",
      store.history_roundtrip() == [1, 1, 1, 0]
      and waveform_bits(waveform_phases([1, 0])) == [1, 0])
check("waveform: no zero phase; phase_at(0) raises",
      all(0.0 < p <= 2.0 * 3.141592653589793 + 1e-9 for p in store.history_phases())
      and raises(lambda: phase_at(0), ValueError))
check("live agreement: verify_address on a page and on the state record",
      space.verify_address(a2b) and space.verify_address(store.state_address()))
check("coherence: intact page measures 1.0, threshold is 0.5618",
      space.coherence(a2b) == 1.0 and space.is_coherent(a2b)
      and COHERENCE_THRESHOLD == 0.5618)
check("dispatch inside the 356 units",
      0 <= space.dispatch_unit(a2b)["unit"] < FIELD_UNITS_TOTAL == 356)
a4 = store.put_page(4, page)
check("dynamic addressing: the same page bytes land again at a new address",
      a4 != a2 and store.get_page(4) == page)

# --- cross-process persistence gate --------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["SQLITE_FIELD_PKG"])
from sqlite_field import FieldPageStore, parse_table_leaf_page
from sqlite_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
store = FieldPageStore.adopt(space, os.environ["SQLITE_STATE"])
out = {
    "pages": store.page_numbers(),
    "rows2": parse_table_leaf_page(store.get_page(2)),
    "bits": store.history_bits(),
    "verified": space.verify_address(os.environ["SQLITE_STATE"]),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["SQLITE_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "sqlite-field")
env["SQLITE_STATE"] = store.state_address()
proc = subprocess.run([sys.executable, "-c", child], env=env, capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: adopted store sees pages [1, 2, 3, 4]",
      got.get("pages") == [1, 2, 3, 4], proc.stderr.strip()[:200])
check("cross-process: page 2 parses to the superseding row in the child",
      got.get("rows2") == [[1, [9, "new"]]])
check("cross-process: history bits and live agreement hold in the child",
      got.get("bits") == [1, 1, 1, 0, 1] and got.get("verified") is True)

print(f"\n{_count - len(failures)}/{_count} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
