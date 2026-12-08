"""Batch-2 runnable checks — bitsandbytes-field.

Runs the FIELD package only (never imports the pristine clone).
Expected values are hand-computed independently of the ported code,
from the stock codebook tables and the documented blockwise scheme:

* 8-bit dynamic map: built by the stock algorithm (decades 10^-6..10^0,
  fraction means of linspace(0.1, 1) boundaries). Hand-derived entries:
  the top decade's means are 0.10703125 + k*0.0140625, so the entry
  nearest 0.5 is 0.50078125; counting entries below it (127 negatives,
  the zero, then 63 positives from the finer decades, then 28 into the
  top decade) puts it at index 219. The entry nearest -0.25 is
  -0.24765625 at index 53 (top-decade negative means, ascending:
  -m_63..-m_0, so -m_10 sits at position 63-10 = 53). Zero is index
  127, 1.0 is index 255, the lowest entry is -0.99296875.
* 8-bit error bound: the widest spacing in the dynamic map is the top
  decade's 0.9/64 = 0.0140625, so nearest-entry error in normalized
  units is at most half that, 0.00703125; the edge value -1.0 is
  exactly 0.00703125 from the lowest entry, inside the same bound.
  Per block: max abs error <= absmax * 0.00703125 (a 1% slack factor
  covers the float32 construction of the stock map).
* NF4: 0.5's nearest NF4 entry is 0.44070982933044434 (index 12;
  |0.5-0.4407|=0.0593 < |0.5-0.5626|=0.0626); 0.0 is index 7; -1.0 is
  index 0; 0.24611230194568634 is itself index 10.
* FP4 (stock table / 12): 1.0 is index 3, 0.5 is index 5, -0.25 is
  index 15, 0.0 is index 0 — all exact codebook values, so the
  round-trip of [1.0, 0.5, -0.25, 0.0] must be exact.
* Packing: first of a pair in the high nibble, so NF4 codes [7, 12]
  pack to 0x7C and [0, 10] to 0x0A; FP4 codes [3, 5] pack to 0x35 and
  [15, 0] to 0xF0.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "bitsandbytes-field"))

import numpy as np

from bitsandbytes_field import (
    DYNAMIC_MAP_8BIT,
    FP4_CODEBOOK,
    NF4_CODEBOOK,
    QuantizedTensor,
    dequantize_from_field,
    pack_4bit,
    quantize_4bit,
    quantize_and_land,
    quantize_blockwise_8bit,
    unpack_4bit,
)
from bitsandbytes_field.field_layer import FieldAddressSpace

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


# --- 1. dynamic map: hand-derived entries ------------------------------------
m = DYNAMIC_MAP_8BIT
check("dynamic map has 256 sorted entries",
      m.size == 256 and bool(np.all(np.diff(m) > 0)))
check("dynamic map[127] is exact zero", m[127] == 0.0)
check("dynamic map[255] is exact 1.0", m[255] == 1.0)
check("dynamic map[0] is -0.99296875", abs(m[0] - (-0.99296875)) < 1e-6, str(m[0]))
check("dynamic map[219] is 0.50078125", abs(m[219] - 0.50078125) < 1e-6, str(m[219]))
check("dynamic map[53] is -0.24765625", abs(m[53] - (-0.24765625)) < 1e-6, str(m[53]))
check("dynamic map widest spacing is 0.0140625",
      abs(np.diff(m).max() - 0.0140625) < 1e-6, str(np.diff(m).max()))

# --- 2. 8-bit: known vector, hand-computed codes -------------------------------
x = np.array([0.0, 0.5, -0.25, 1.0], dtype=np.float32)
q = quantize_blockwise_8bit(x, blocksize=4)
check("8-bit absmax of known vector", q.absmax.tolist() == [1.0], str(q.absmax.tolist()))
check("8-bit codes of known vector", q.codes.tolist() == [127, 219, 53, 255],
      str(q.codes.tolist()))
dq = q.dequantize()
check("8-bit dequant of known vector",
      np.allclose(dq, [0.0, 0.50078125, -0.24765625, 1.0], atol=1e-6), str(dq.tolist()))

# --- 3. 8-bit round-trip error within the stated bound --------------------------
rng = np.random.default_rng(11)
big = rng.standard_normal(640).astype(np.float32)
qb = quantize_blockwise_8bit(big, blocksize=64)
back = qb.dequantize().astype(np.float64)
err = np.abs(back - big.astype(np.float64)).reshape(10, 64)
bound = qb.absmax.astype(np.float64) * 0.00703125 * 1.01
check("8-bit round-trip error <= absmax*0.00703125 per block",
      bool(np.all(err.max(axis=1) <= bound)),
      f"max err {err.max():.6f}, worst bound {bound.min():.6f}")

# --- 4. NF4: hand-picked values --------------------------------------------------
y = np.array([0.0, 0.5, -1.0, 0.24611230194568634], dtype=np.float32)
q4 = quantize_4bit(y, blocksize=4, quant_type="nf4")
check("NF4 codes of hand-picked vector",
      unpack_4bit(q4.codes, 4).tolist() == [7, 12, 0, 10],
      str(unpack_4bit(q4.codes, 4).tolist()))
check("NF4 packed bytes are 0x7C 0x0A", q4.codes.tolist() == [0x7C, 0x0A],
      str([hex(c) for c in q4.codes.tolist()]))
check("NF4 absmax of hand-picked vector", q4.absmax.tolist() == [1.0])
check("NF4 dequant of hand-picked vector",
      np.allclose(q4.dequantize(),
                  [0.0, 0.44070982933044434, -1.0, 0.24611230194568634], atol=1e-7),
      str(q4.dequantize().tolist()))
check("NF4 codebook zero at index 7, endpoints exact",
      NF4_CODEBOOK[7] == 0.0 and NF4_CODEBOOK[0] == -1.0 and NF4_CODEBOOK[15] == 1.0)

# --- 5. FP4: exact codebook values round-trip exactly -----------------------------
z = np.array([1.0, 0.5, -0.25, 0.0], dtype=np.float32)
qf = quantize_4bit(z, blocksize=4, quant_type="fp4")
check("FP4 codes of exact-value vector",
      unpack_4bit(qf.codes, 4).tolist() == [3, 5, 15, 0],
      str(unpack_4bit(qf.codes, 4).tolist()))
check("FP4 packed bytes are 0x35 0xF0", qf.codes.tolist() == [0x35, 0xF0],
      str([hex(c) for c in qf.codes.tolist()]))
check("FP4 round-trip of exact values is exact",
      np.array_equal(qf.dequantize(), z), str(qf.dequantize().tolist()))
check("FP4 codebook is the stock table / 12",
      abs(FP4_CODEBOOK[3] - 1.0) < 1e-12 and abs(FP4_CODEBOOK[1] - 0.0625 / 12) < 1e-12
      and abs(FP4_CODEBOOK[11] - (-1.0)) < 1e-12)

# --- 6. packed byte layout for known pairs -----------------------------------------
check("pack [1,2] -> 0x12, [10,11] -> 0xAB",
      pack_4bit(np.array([1, 2, 10, 11], dtype=np.uint8)).tolist() == [0x12, 0xAB])
check("unpack inverts pack on odd count",
      unpack_4bit(pack_4bit(np.array([5, 6, 7], dtype=np.uint8)), 3).tolist() == [5, 6, 7])

# --- 7. shapes, padding, zero block ---------------------------------------------------
odd = np.arange(7, dtype=np.float32) / 7.0
qo = quantize_4bit(odd, blocksize=64, quant_type="nf4")
check("odd-length 4-bit payload packs to 4 bytes and keeps shape",
      qo.codes.size == 4 and qo.dequantize().shape == (7,))
ten = rng.standard_normal(10).astype(np.float32)
qt = quantize_blockwise_8bit(ten, blocksize=4)
check("10 values / blocksize 4 -> 3 blocks, shape kept",
      qt.absmax.size == 3 and qt.dequantize().shape == (10,))
withzero = np.array([0.0, 0.0, 0.0, 0.0, 2.0, -2.0, 1.0, -1.0], dtype=np.float32)
qz = quantize_blockwise_8bit(withzero, blocksize=4)
check("all-zero block dequantizes to zeros, no NaN",
      np.array_equal(qz.dequantize()[:4], np.zeros(4, dtype=np.float32))
      and not bool(np.isnan(qz.dequantize()).any()))

# --- 8. field landing / resolution ------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    store = os.path.join(td, "store")
    space = FieldAddressSpace(store)
    addr = quantize_and_land(y, scheme="nf4", blocksize=4, space=space, name="nf4-check")
    check("field address is 256-bit hex",
          len(addr) == 64 and all(c in "0123456789abcdef" for c in addr), addr[:16] + "…")
    unit = space.dispatch_unit(addr)
    check("dispatch resolves within the 356 field units",
          unit["of_total"] == 356 and 0 <= unit["unit"] < 356
          and unit["kind"] in ("field_gpu", "field_core", "field_aux"), str(unit))
    check("registry entry carries the landing name",
          space.entry(addr)["name"] == "nf4-check")
    via_field = dequantize_from_field(addr, space)
    check("payload resolved from field dequantizes to the same values",
          np.array_equal(via_field, q4.dequantize()), str(via_field.tolist()))
    qt_field = QuantizedTensor.resolve_from_field(addr, space)
    check("quantization state survives the field round-trip",
          qt_field.scheme == "nf4" and qt_field.blocksize == 4
          and qt_field.shape == (4,) and qt_field.absmax.tolist() == [1.0])

    # --- 9. persistence gate: land here, resolve + dequantize in a fresh process ----
    child = subprocess.run(
        [sys.executable, "-c", f"""
import sys
sys.path.insert(0, {os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'bitsandbytes-field')!r})
from bitsandbytes_field import dequantize_from_field
from bitsandbytes_field.field_layer import FieldAddressSpace
s = FieldAddressSpace({store!r})
vals = dequantize_from_field({addr!r}, s)
print([round(float(v), 6) for v in vals])
print(s.entry({addr!r})['name'])
"""],
        capture_output=True, text=True,
    )
    lines = child.stdout.strip().splitlines()
    expected = str([round(float(v), 6) for v in q4.dequantize()])
    check("persistence gate: second process resolves and dequantizes",
          lines == [expected, "nf4-check"],
          child.stdout.strip() or child.stderr.strip())

print("\nRESULT:", "ALL PASS" if not failures else f"FAILURES: {failures}")
sys.exit(1 if failures else 0)
