"""Checks for the hdf5 field build (wave 8).

Expectations are hand-computed from the upstream's own documented
values, never from the field build's output:

* `HDF5Examples/C/H5D/h5ex_d_chunk.c` — a 6x8 dataset, 4x4 chunks;
  write hyperslab SET start(0,0) stride(3,3) count(2,3) block(2,2),
  then NOTB block(1,1); its documented expected output
  (`tfiles/16/h5ex_d_chunk.tst`) prints the resulting 6x8 matrix,
  reproduced literally below and compared cell by cell.
* The same example's read hyperslab: start(0,1) stride(4,4)
  count(2,2) block(2,3) — expected values derived by hand from the
  documented written matrix (and consistent with the .tst read grid).
* `docs/doxygen/dox/chunking_in_hdf5.dox` Example 1 — 12x12 dataset,
  4x4 chunks: a 3x3 grid of 9 chunks, 16 elements each.
* `HDF5Examples/C/TUTR/h5_select.c` — file space 8x12, hyperslab
  start(0,1) stride(4,3) count(2,4) block(3,2): 48 elements.
* `src/H5Tpublic.h` — datatype class ids (INTEGER 0 ... ARRAY 10)
  and the documented sizes of the predefined types.
* `src/H5Spublic.h` — H5S_MAX_RANK 32.

Plus the v2 layer gates: dynamic addressing, live agreement,
waveform round-trip, coherence vs 0.5618, 356-unit dispatch, and
the cross-process persistence gate.

Run: python3 check_hdf5_field.py
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FIELD_DIR = os.path.join(HERE, "..", "..", "..", "hdf5-field")
sys.path.insert(0, os.path.abspath(FIELD_DIR))

from hdf5_field import (  # noqa: E402
    FieldFile, TYPE_CLASSES, make_dataspace, make_datatype, num_elements,
    hyperslab_coords, select_hyperslab, chunk_grid, chunks_touched,
    STD_I32LE, STD_U8LE, IEEE_F64LE, IEEE_F32LE,
)
from hdf5_field.field_layer import (  # noqa: E402
    FieldAddressSpace, waveform_bits, phase_at, COHERENCE_THRESHOLD,
)

PASS = 0
FAIL = 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}")


def raises(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


# The documented written matrix from h5ex_d_chunk.tst ("Data as written
# to disk by hyberslabs"), after SET then NOTB on an all-ones buffer
# with fill 0 elsewhere.
WRITTEN = [
    [0, 1, 0, 0, 1, 0, 0, 1],
    [1, 1, 0, 1, 1, 0, 1, 1],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 1, 0, 0, 1, 0, 0, 1],
    [1, 1, 0, 1, 1, 0, 1, 1],
    [0, 0, 0, 0, 0, 0, 0, 0],
]
FLAT = [v for row in WRITTEN for v in row]

# --- dataspaces -------------------------------------------------------------
space68 = make_dataspace([6, 8])
check("dataspace 6x8 rank 2", space68["rank"] == 2)
check("dataspace 6x8 holds 48 elements", num_elements(space68) == 48)
check("scalar dataspace holds exactly 1 element",
      num_elements(make_dataspace([])) == 1)
check("rank 33 refused (H5S_MAX_RANK = 32)",
      raises(lambda: make_dataspace([1] * 33)))
check("zero extent refused", raises(lambda: make_dataspace([6, 0])))
check("maxdims below dims refused",
      raises(lambda: make_dataspace([6, 8], maxdims=[6, 4])))
check("unlimited maxdim recorded as None",
      make_dataspace([6, 8], maxdims=[None, 8])["maxdims"][0] is None)

# --- datatypes ---------------------------------------------------------------
check("class ids match H5Tpublic.h",
      TYPE_CLASSES == {"integer": 0, "float": 1, "time": 2, "string": 3,
                       "bitfield": 4, "opaque": 5, "compound": 6,
                       "reference": 7, "enum": 8, "vlen": 9, "array": 10})
check("H5T_STD_I32LE: integer, 4 bytes, signed",
      STD_I32LE()["size"] == 4 and STD_I32LE()["signed"] is True)
check("H5T_STD_U8LE: 1 byte, unsigned",
      STD_U8LE()["size"] == 1 and STD_U8LE()["signed"] is False)
check("H5T_IEEE_F64LE: 8 bytes", IEEE_F64LE()["size"] == 8)
check("H5T_IEEE_F32LE: 4 bytes", IEEE_F32LE()["size"] == 4)
check("string type size is its declared length",
      make_datatype("string", length=16)["size"] == 16)
compound = make_datatype("compound", members=[
    ("x", STD_I32LE()), ("y", IEEE_F64LE()), ("tag", make_datatype("string", length=4))])
check("compound packed offsets 0/4/12, size 16",
      [m["offset"] for m in compound["members"]] == [0, 4, 12]
      and compound["size"] == 16)
enum = make_datatype("enum", base=STD_U8LE(), names=["red", "green", "blue"])
check("enum over U8: size 1, values 0/1/2 in declaration order",
      enum["size"] == 1 and enum["values"] == {"red": 0, "green": 1, "blue": 2})

# --- hyperslabs: the documented h5ex_d_chunk write selection ------------------
sel = select_hyperslab(space68, "SET", [0, 0], [3, 3], [2, 3], [2, 2])
check("SET hyperslab selects 24 elements (2x3 blocks of 2x2)", len(sel) == 24)
check("SET hyperslab rows {0,1,3,4}, cols {0,1,3,4,6,7}",
      sorted({c[0] for c in sel}) == [0, 1, 3, 4]
      and sorted({c[1] for c in sel}) == [0, 1, 3, 4, 6, 7])
sel = select_hyperslab(space68, "NOTB", [0, 0], [3, 3], [2, 3], [1, 1], current=sel)
check("NOTB removes the 6 block corners, 18 remain", len(sel) == 18)
built = [[1 if (r, c) in set(sel) else 0 for c in range(8)] for r in range(6)]
check("SET-then-NOTB reproduces the documented written matrix exactly",
      built == WRITTEN)

# --- hyperslabs: h5_select.c fixture ------------------------------------------
space812 = make_dataspace([8, 12])
sel2 = hyperslab_coords(space812, [0, 1], [4, 3], [2, 4], [3, 2])
check("h5_select hyperslab: 48 elements (2x4 blocks of 3x2)", len(sel2) == 48)
check("h5_select hyperslab spans (0,1)..(6,11)",
      sel2[0] == (0, 1) and sel2[-1] == (6, 11))
check("hyperslab past the extent refused",
      raises(lambda: hyperslab_coords(space68, [0, 0], [1, 1], [1, 1], [9, 1])))

# --- chunked layout -------------------------------------------------------------
grid = chunk_grid(make_dataspace([12, 12]), [4, 4])
check("doc Example 1: 12x12 by 4x4 -> 3x3 grid, 9 chunks",
      grid["grid_dims"] == [3, 3] and grid["total_chunks"] == 9)
check("doc Example 1: every chunk holds 16 elements, 144 total",
      all(c["elements"] == 16 for c in grid["chunks"])
      and sum(c["elements"] for c in grid["chunks"]) == 144)
grid68 = chunk_grid(space68, [4, 4])
check("6x8 by 4x4 -> 2x2 grid; edge chunks clipped to 16/16/8/8",
      grid68["grid_dims"] == [2, 2]
      and [c["elements"] for c in grid68["chunks"]] == [16, 16, 8, 8]
      and sum(c["elements"] for c in grid68["chunks"]) == 48)
check("write selection touches all 4 chunks",
      chunks_touched(space68, [4, 4], sel) == [(0, 0), (0, 1), (1, 0), (1, 1)])
corner = hyperslab_coords(space68, [0, 0], [1, 1], [1, 1], [2, 2])
check("a 2x2 corner selection touches only chunk (0,0)",
      chunks_touched(space68, [4, 4], corner) == [(0, 0)])
read_sel = hyperslab_coords(space68, [0, 1], [4, 4], [2, 2], [2, 3])
check("read hyperslab selects 24 elements", len(read_sel) == 24)
check("read hyperslab also touches all 4 chunks",
      chunks_touched(space68, [4, 4], read_sel) == [(0, 0), (0, 1), (1, 0), (1, 1)])

# --- the object model, landed ---------------------------------------------------
store = tempfile.mkdtemp(prefix="hdf5_field_check_")
space = FieldAddressSpace(store)
f = FieldFile(space)
f.create_root()
f.create_group("/g")
f.create_dataset("/g/DS1", STD_I32LE(), space68, data=FLAT, chunk_dims=[4, 4])
f.set_attribute("/g/DS1", "TITLE", make_datatype("string", length=5), ["chunk"])
f.set_attribute("/", "ORIGIN", make_datatype("string", length=6), ["wave-8"])

check("tree paths are /, /g, /g/DS1", f.paths() == ["/", "/g", "/g/DS1"])
node = f.node("/g/DS1")
check("dataset node carries its datatype and dataspace records",
      node["datatype"]["class"] == "integer" and node["dataspace"]["dims"] == [6, 8])
check("dataset node carries the chunked layout with the 2x2 grid",
      node["layout"]["layout"] == "chunked"
      and node["layout"]["grid"]["total_chunks"] == 4)
check("read_all returns the documented matrix, flat",
      f.read_all("/g/DS1") == FLAT)
# Hand-derived from WRITTEN at the read selection's coordinates
# (rows 0,1,4,5; cols 1,2,3,5,6,7 per row, row-major order).
expected_read = [1, 0, 0, 0, 0, 1,
                 1, 0, 1, 0, 1, 1,
                 1, 0, 1, 0, 1, 1,
                 0, 0, 0, 0, 0, 0]
check("read_hyperslab returns the hand-derived 24 values",
      f.read_hyperslab("/g/DS1", [0, 1], [4, 4], [2, 2], [2, 3]) == expected_read)
attr = f.attribute("/g/DS1", "TITLE")
check("attribute resolves with its datatype and values",
      attr["datatype"]["class"] == "string" and attr["values"] == ["chunk"])
check("duplicate path refused", raises(lambda: f.create_group("/g")))
check("dataset with wrong data length refused",
      raises(lambda: f.create_dataset("/bad", STD_I32LE(), space68, data=[1, 2])))

# --- v2 layer gates ---------------------------------------------------------------
state_addr = f.state_address
check("state address is a 256-bit hash (64 hex chars)",
      len(state_addr) == 64 and all(c in "0123456789abcdef" for c in state_addr))
check("live agreement: verify_address(state)", space.verify_address(state_addr))
dup = FieldFile(space)
dup.create_root()
check("identical root record lands at a NEW address (dynamic addressing)",
      dup.node_address("/") != f.node_address("/"))
check("both roots resolve", space.resolve(dup.node_address("/")) is not None
      and space.resolve(f.node_address("/")) is not None)
disp = space.dispatch_unit(state_addr)
check("dispatch lands inside the 356 units",
      0 <= disp["unit"] < 356 and disp["of_total"] == 356)
check("coherence of an intact state is 1.0, above the 0.5618 threshold",
      space.coherence(state_addr) == 1.0 and space.is_coherent(state_addr)
      and COHERENCE_THRESHOLD == 0.5618)

log_addr = f.land_build_log()
phases = json.loads(space.resolve(log_addr).decode("utf-8"))
check("build log waveform round-trips to [group, group, dataset] bits",
      waveform_bits(phases) == [0, 0, 1] == f.build_bits())
check("no waveform phase is zero", all(p != 0.0 for p in phases))
check("phase_at(0) raises: zero does not exist", raises(lambda: phase_at(0)))

# --- cross-process persistence gate -------------------------------------------------
child_code = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
from hdf5_field import FieldFile
from hdf5_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(sys.argv[2])
f = FieldFile.adopt(space, sys.argv[3])
out = {
    "paths": f.paths(),
    "read": f.read_hyperslab("/g/DS1", [0, 1], [4, 4], [2, 2], [2, 3]),
    "attr": f.attribute("/", "ORIGIN")["values"],
    "verify": space.verify_address(sys.argv[3]),
}
print(json.dumps(out))
"""
proc = subprocess.run(
    [sys.executable, "-c", child_code, os.path.abspath(FIELD_DIR), store, state_addr],
    capture_output=True, text=True)
try:
    out = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    out = {}
check("persistence gate: child process adopts the file from its state address",
      proc.returncode == 0 and out.get("paths") == ["/", "/g", "/g/DS1"])
check("persistence gate: child reproduces the hyperslab read",
      out.get("read") == expected_read)
check("persistence gate: child reproduces the root attribute and live agreement",
      out.get("attr") == ["wave-8"] and out.get("verify") is True)

print(f"\n{PASS}/{PASS + FAIL} checks passed")
sys.exit(1 if FAIL else 0)
