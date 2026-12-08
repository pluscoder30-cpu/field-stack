"""Wave 8 runnable checks — compression-field (LZ4 block + zstd frame header).

Runs the FIELD package only (never imports, executes or builds the
pristine zstd / lz4 clones; pure Python stdlib + compression_field).

Every expected byte string below is hand-computed from the upstream
specifications before the field code was run:

* LZ4: `lz4/doc/lz4_Block_format.md` — token layout, the 15+extension
  length encoding (its worked Examples 1-3: 48 -> [15,33],
  280 -> [15,255,10], 15 -> [15,0]), minmatch 4, little-endian
  offsets, end-of-block conditions. `LZ4_COMPRESSBOUND` from lz4.h.
* zstd: `zstd/doc/zstd_compression_format.md` (RFC 8878) — magic
  0xFD2FB528, Frame_Header_Descriptor bit layout, Window_Descriptor
  formula, the 2-byte Frame_Content_Size +256 offset.

Hand-worked LZ4 Example A: "0123456789" x3 (30 bytes). Greedy:
10 literals, match offset 10 length 15 (capped so the last 5 bytes
stay literal), final 5 literals "56789".
  token 0xAB (10 literals, match field 15-4=11), literals, offset
  0A 00, token 0x50, "56789" -> 19 bytes total.
Hand-worked LZ4 Example C: "x" + "a"*24 + "bcdef". Greedy: literals
"xa", match offset 1 length 23 (overlap: the 'a' run), final 5
literals. Match field 23-4=19 >= 15 -> token low nibble F, extension
19-15=4. Bytes: 2F 78 61 01 00 04 50 62 63 64 65 66.
Hand-worked zstd Frame 1 (single-segment, FCS 200): FHD 0x20, FCS
1 byte 0xC8 -> 28 B5 2F FD 20 C8.
Hand-worked zstd Frame 2: FCS flag 1 (2-byte FCS, 1000 stored as
744 = 0x02E8), checksum flag, DID flag 2 with ID 0x1234, window
descriptor for 8 MiB = exponent 13, mantissa 0 -> 0x68.
  FHD = 0x40|0x04|0x02 = 0x46 -> 28 B5 2F FD 46 68 34 12 E8 02.

No corrections were needed: the first full run is the run recorded
in the sibling .output.txt (hand computations were verified against
a scratch run in /tmp before this script was written, and the
expectations here are the hand-derived ones, unchanged).
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="compression-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "compression-field"))

import compression_field as c
from field_layer import (COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL,
                         default_space, waveform_bits)

failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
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


# --- LZ4: hand-worked blocks ------------------------------------------------
A = b"0123456789" * 3
A_BLOCK = bytes.fromhex("ab303132333435363738390a00503536373839")
check("LZ4 example A compresses to the hand-worked 19 bytes",
      c.lz4_compress_bytes(A) == A_BLOCK)
check("LZ4 example A round-trips", c.lz4_decompress_bytes(A_BLOCK) == A)
seqs = c.lz4_tokenize(A)
check("LZ4 example A sequences (10 lit, off 10, ml 15; 5 lit)",
      [(len(s["literals"]), s["offset"], s["matchlength"]) for s in seqs]
      == [(10, 10, 15), (5, 0, 0)])

B = bytes(range(48))  # all distinct bytes: no match possible
bB = c.lz4_compress_bytes(B)
check("LZ4 spec Example 1: 48 literals -> token F0, ext byte 33",
      bB[0] == 0xF0 and bB[1] == 33 and len(bB) == 50)
check("LZ4 48-literal block round-trips", c.lz4_decompress_bytes(bB) == B)
ext = bytearray(); c._emit_length(ext, 280)
check("LZ4 spec Example 2: length 280 -> ext [255, 10]", list(ext) == [255, 10])
ext = bytearray(); c._emit_length(ext, 15)
check("LZ4 spec Example 3: length 15 -> ext [0] (the zero must be output)",
      list(ext) == [0])

C = b"x" + b"a" * 24 + b"bcdef"
C_BLOCK = bytes.fromhex("2f7861010004506263646566")
check("LZ4 example C (overlap, offset 1) hand-worked bytes",
      c.lz4_compress_bytes(C) == C_BLOCK)
check("LZ4 example C round-trips (match length 23 > offset 1)",
      c.lz4_decompress_bytes(C_BLOCK) == C)

check("LZ4 empty input is the single zero token byte",
      c.lz4_compress_bytes(b"") == b"\x00"
      and c.lz4_decompress_bytes(b"\x00") == b"")
small = b"hello world"  # 11 bytes < 13: cannot hold a match, all literals
check("LZ4 sub-13-byte block is one literal sequence (token B0)",
      c.lz4_compress_bytes(small) == b"\xb0" + small
      and c.lz4_decompress_bytes(b"\xb0" + small) == small)
check("LZ4 offset 0 rejected as invalid",
      raises(lambda: c.lz4_decompress_bytes(b"\x10a\x00\x00"), ValueError))
check("LZ4 offset beyond produced output rejected",
      raises(lambda: c.lz4_decompress_bytes(b"\x10a\x05\x00"), ValueError))
check("LZ4 truncated literal run rejected",
      raises(lambda: c.lz4_decompress_bytes(b"\x50ab"), ValueError))

# --- LZ4: end-condition directives (lz4.c generic core semantics) ------------
check("LZ4_COMPRESSBOUND(30) == 30 + 0 + 16 == 46 (lz4.h macro)",
      c.lz4_compress_bound(30) == 46)
check("LZ4_COMPRESSBOUND(255) == 255 + 1 + 16 == 272",
      c.lz4_compress_bound(255) == 272)
check("endOnOutputSize: too-small output buffer -> failure (None)",
      c.lz4_compress_bytes(A, max_output=10) is None)
check("endOnOutputSize: exact-size buffer succeeds",
      c.lz4_compress_bytes(A, max_output=19) == A_BLOCK)
check("endOnInputSize: bound-sized buffer succeeds",
      c.lz4_compress_bytes(A, max_output=46, limit_mode="endOnInputSize")
      == A_BLOCK)
check("endOnInputSize: below-bound buffer is a contract violation",
      raises(lambda: c.lz4_compress_bytes(
          A, max_output=45, limit_mode="endOnInputSize"), ValueError))
check("partial decode (endOnOutputSize) stops at target in literals",
      c.lz4_decompress_partial_bytes(A_BLOCK, 10) == b"0123456789")
check("partial decode stops mid-match at exactly the target",
      c.lz4_decompress_partial_bytes(C_BLOCK, 20) == b"x" + b"a" * 19)
check("partial decode target beyond content returns the whole content",
      c.lz4_decompress_partial_bytes(A_BLOCK, 999) == A)
check("partial decode target 0 returns empty",
      c.lz4_decompress_partial_bytes(A_BLOCK, 0) == b"")

import random
rng = random.Random(20261207)
data500 = bytes(rng.choice(b"abcd") for _ in range(500))
check("LZ4 500-byte repetitive payload round-trips and shrinks",
      c.lz4_decompress_bytes(c.lz4_compress_bytes(data500)) == data500
      and len(c.lz4_compress_bytes(data500)) < 500)
raw256 = bytes(range(256))
check("LZ4 incompressible 256 bytes expand within the bound (258 <= 273)",
      len(c.lz4_compress_bytes(raw256)) == 258
      and c.lz4_decompress_bytes(c.lz4_compress_bytes(raw256)) == raw256)

# --- zstd: hand-worked frame headers ------------------------------------------
H1 = bytes.fromhex("28b52ffd20c8")
check("zstd frame 1 (single-segment, FCS 200) byte-exact",
      c.zstd_build_frame_header(frame_content_size=200,
                                single_segment=True) == H1)
p1 = c.zstd_parse_frame_header(H1)
check("zstd frame 1 parses: single-segment, window == FCS == 200",
      p1["single_segment"] and p1["window_size"] == 200
      and p1["frame_content_size"] == 200 and p1["header_size"] == 6)

H2 = bytes.fromhex("28b52ffd46683412e802")
check("zstd frame 2 byte-exact (FHD 0x46, WD 0x68, DID 34 12, FCS E8 02)",
      c.zstd_build_frame_header(frame_content_size=1000,
                                window_size=8388608,
                                content_checksum=True,
                                dictionary_id=0x1234) == H2)
p2 = c.zstd_parse_frame_header(H2)
check("zstd frame 2 parses: FCS 744+256=1000, window 8388608, DID 4660",
      p2["frame_content_size"] == 1000 and p2["window_size"] == 8388608
      and p2["dictionary_id"] == 4660 and p2["content_checksum"]
      and p2["header_size"] == 10)

H3 = bytes.fromhex("28b52ffd0000")
check("zstd minimal frame (FHD 0, WD 0) byte-exact, window = 1 KB minimum",
      c.zstd_build_frame_header(window_size=1024) == H3
      and c.zstd_parse_frame_header(H3)["window_size"] == 1024
      and c.zstd_parse_frame_header(H3)["frame_content_size"] is None)
check("window descriptor formula: 0x07 -> 1024 + 128*7 = 1920",
      c.window_size_from_descriptor(0x07) == 1920)
check("window descriptor for 8 MiB is 0x68 (exponent 13, mantissa 0)",
      c.window_descriptor_for(8388608) == 0x68)
check("zstd reserved bit set is rejected",
      raises(lambda: c.zstd_parse_frame_header(
          bytes.fromhex("28b52ffd0800")), ValueError))
check("zstd bad magic is rejected",
      raises(lambda: c.zstd_parse_frame_header(
          bytes.fromhex("28b52ffe2000")), ValueError))
skip = c.zstd_parse_frame_header(bytes.fromhex("502a4d1803000000"))
check("skippable frame magic 0x184D2A50 recognised, Frame_Size 3",
      skip["kind"] == "skippable" and skip["frame_size"] == 3)
big = c.zstd_build_frame_header(frame_content_size=65791, window_size=1024)
check("zstd FCS 2-byte form boundary: 65791 stored as 65535, parses back",
      c.zstd_parse_frame_header(big)["frame_content_size"] == 65791)
check("single-segment without a content size is refused",
      raises(lambda: c.zstd_build_frame_header(single_segment=True),
             ValueError))

# --- field space: land, operate, resolve ---------------------------------------
sp = default_space()
src = c.land("payload:example-a", A)
blk, rec = c.lz4_compress(src)
check("field LZ4: landed block resolves to the hand-worked bytes",
      c.resolve(blk) == A_BLOCK)
record = json.loads(c.resolve(rec))
check("field LZ4: record carries the hand-worked sequence table",
      record["sequences"] == [
          {"literal_length": 10, "offset": 10, "matchlength": 15},
          {"literal_length": 5, "offset": 0, "matchlength": 0}]
      and record["original_size"] == 30 and record["compressed_size"] == 19)
restored = c.lz4_decompress(blk)
check("field LZ4: decompress lands a payload equal to the original",
      c.resolve(restored) == A and restored != src)
haddr, hrec = c.zstd_land_frame_header("frame2", frame_content_size=1000,
                                       window_size=8388608,
                                       content_checksum=True,
                                       dictionary_id=0x1234)
check("field zstd: landed header resolves to the hand-worked bytes",
      c.resolve(haddr) == H2
      and json.loads(c.resolve(hrec))["window_size"] == 8388608)
check("verify_address: live agreement holds for landed payloads",
      sp.verify_address(src) and sp.verify_address(blk))
d = sp.dispatch_unit(blk)
check("dispatch resolves inside the 356-unit constitution",
      0 <= d["unit"] < FIELD_UNITS_TOTAL == 356)
check("coherence of an intact landed block is 1.0, above the 0.5618 line",
      sp.coherence(blk) == 1.0 and sp.is_coherent(blk)
      and COHERENCE_THRESHOLD == 0.5618)
waddr = c.land_token_waveform("example-a", A_BLOCK)
phases = json.loads(c.resolve(waddr))
bits = waveform_bits(phases)
first_byte = int("".join(str(b) for b in bits[:8]), 2)
check("token byte 0xAB rides the dynamic binary waveform and decodes back",
      first_byte == 0xAB and len(phases) == len(A_BLOCK) * 8)

# --- cross-process persistence gate ---------------------------------------------
code = (
    "import sys, os;"
    "sys.path.insert(0, sys.argv[1]);"
    "from field_layer import FieldAddressSpace;"
    "sp = FieldAddressSpace(os.environ['FIELD_STORE_DIR']);"
    "sys.stdout.write(sp.resolve(sys.argv[2]).hex())"
)
out = subprocess.run(
    [sys.executable, "-c", code,
     os.path.join(os.path.dirname(os.path.abspath(__file__)),
                  "..", "..", "..", "compression-field"), blk],
    capture_output=True, text=True)
check("persistence gate: another process resolves the landed block",
      out.returncode == 0 and out.stdout == A_BLOCK.hex(),
      out.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS")
if failures:
    print("FAILURES:", failures)
    sys.exit(1)
