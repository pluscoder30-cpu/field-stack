"""compression-field — the LZ4 block format and the zstd frame header,
ported for real on the field layer v2.

Scope (stated plainly, see README for omissions by name):

* LZ4: the complete block format of `lz4/doc/lz4_Block_format.md` —
  token stream, literal runs with the 15+extension length encoding,
  16-bit little-endian match offsets, match lengths with minmatch 4
  and the same extension encoding, overlapping matches, and the
  end-of-block conditions (last sequence literals only, last 5 bytes
  literals, last match starts at least 12 bytes before the end).
  Compressor is a greedy longest-match search over the past 64 KiB —
  the format makes no assumption about how matches are found, so a
  simple search produces conformant blocks; the hash-table machinery
  of `lz4.c` is a speed device, not part of the format.
  The end-condition directives of `lz4.c`'s generic cores are ported
  as semantics: `endOnOutputSize` / `endOnInputSize` (the historical
  names of the compression end condition; this tree's `lz4.c` calls
  the compression one `limitedOutput_directive` and the decompression
  early-end one `partialDecoding` / `earlyEnd_directive`) and partial
  decoding to a target output size (`LZ4_decompress_safe_partial`).

* zstd: the frame header of RFC 8878 / `doc/zstd_compression_format.md`
  — magic number, Frame_Header_Descriptor bit fields, Window_Descriptor
  (exponent/mantissa window-size formula), Dictionary_ID field, and
  Frame_Content_Size (including the 2-byte form's +256 offset), plus
  skippable-frame magic recognition. Entropy coding (FSE / Huffman)
  and block content are the named scope boundary: examined in the
  teardown map, not ported.

Field model: payloads (original data, compressed blocks, frame
headers, sequence records) land in the one address space at 256-bit
dynamic addresses; operations resolve, compute, and land results.
Records are JSON payloads landed beside the data they describe.
"""

from __future__ import annotations

import json

from field_layer import default_space

# --------------------------------------------------------------------------
# LZ4 block format (lz4/doc/lz4_Block_format.md)
# --------------------------------------------------------------------------

MINMATCH = 4            # lz4.c: #define MINMATCH 4
MAX_OFFSET = 65535      # offset is a 2-byte little-endian field
MFLIMIT = 12            # last match must start at least 12 bytes before end
LAST_LITERALS = 5       # last 5 bytes of input are always literals


def lz4_compress_bound(n: int) -> int:
    """LZ4_COMPRESSBOUND(isize) from lz4.h: isize + isize/255 + 16."""
    return n + n // 255 + 16


def _emit_length(out: bytearray, length_field_value: int) -> int:
    """Emit the extension bytes for a length field whose nibble is 15.

    `length_field_value` is the full value the nibble stands for
    (literal length, or matchlength - MINMATCH). Returns the nibble.
    Spec examples: 48 -> ext [33]; 280 -> ext [255, 10]; 15 -> ext [0].
    """
    assert length_field_value >= 15
    rem = length_field_value - 15
    while rem >= 255:
        out.append(255)
        rem -= 255
    out.append(rem)
    return 15


def _read_length(data: bytes, ip: int, nibble: int) -> tuple[int, int]:
    total = nibble
    if nibble == 15:
        while True:
            if ip >= len(data):
                raise ValueError("truncated length extension")
            b = data[ip]
            ip += 1
            total += b
            if b != 255:
                break
    return total, ip


def _find_match(data: bytes, pos: int, max_len: int) -> tuple[int, int]:
    """Longest match for data[pos:pos+max_len] in the previous 64 KiB.

    Returns (offset, length); length 0 means no match of >= MINMATCH.
    Overlap is inherent: the source window is the original data, which
    is exactly what a decoder will have produced at that point.
    """
    best_off, best_len = 0, 0
    start = max(0, pos - MAX_OFFSET)
    for cand in range(start, pos):
        # length of match of data[cand:] against data[pos:], capped
        length = 0
        while length < max_len and data[cand + length] == data[pos + length]:
            length += 1
        if length > best_len:
            best_off, best_len = pos - cand, length
            if best_len >= max_len:
                break
    if best_len < MINMATCH:
        return 0, 0
    return best_off, best_len


def lz4_tokenize(data: bytes) -> list[dict]:
    """The sequence list a compressor emits for `data` (inspection form)."""
    seqs = []
    n = len(data)
    anchor = 0
    pos = 0
    while n >= MFLIMIT + 1 and pos <= n - MFLIMIT:
        max_len = n - LAST_LITERALS - pos
        off, mlen = _find_match(data, pos, max_len)
        if mlen >= MINMATCH:
            seqs.append({
                "literals": data[anchor:pos],
                "offset": off,
                "matchlength": mlen,
            })
            pos += mlen
            anchor = pos
        else:
            pos += 1
    seqs.append({"literals": data[anchor:], "offset": 0, "matchlength": 0})
    return seqs


def lz4_compress_bytes(data: bytes, max_output: int | None = None,
                       limit_mode: str = "endOnOutputSize") -> bytes | None:
    """Compress one block, byte-exact per the block format spec.

    End-condition directives (lz4.c's generic core, semantics ported):
    * `endOnOutputSize` (default): the output buffer size is the limit;
      if the block would not fit in `max_output`, compression fails and
      None is returned (stock returns 0).
    * `endOnInputSize`: the caller guarantees room by the input size —
      `max_output` must be at least LZ4_COMPRESSBOUND(len(data)), the
      documented guarantee of success (lz4.h, LZ4_compress_default
      notes); a smaller buffer is a contract violation, not a failure.
    """
    if limit_mode not in ("endOnOutputSize", "endOnInputSize"):
        raise ValueError(f"unknown limit_mode {limit_mode!r}")
    if limit_mode == "endOnInputSize":
        if max_output is None or max_output < lz4_compress_bound(len(data)):
            raise ValueError(
                "endOnInputSize contract: max_output must be >= "
                "LZ4_COMPRESSBOUND(len(data))")
    if len(data) == 0:
        out = bytearray(b"\x00")  # spec: empty input = one zero token byte
    else:
        out = bytearray()
        for seq in lz4_tokenize(data):
            lits = seq["literals"]
            head = bytearray()
            lit_nib = len(lits) if len(lits) < 15 else 15
            ml_field = seq["matchlength"] - MINMATCH if seq["offset"] else 0
            ml_nib = ml_field if ml_field < 15 else 15
            head.append((lit_nib << 4) | ml_nib)
            if len(lits) >= 15:
                ext = bytearray()
                _emit_length(ext, len(lits))
                head += ext
            out += head
            out += lits
            if seq["offset"]:
                out += seq["offset"].to_bytes(2, "little")
                if ml_field >= 15:
                    ext = bytearray()
                    _emit_length(ext, ml_field)
                    out += ext
    if limit_mode == "endOnOutputSize" and max_output is not None \
            and len(out) > max_output:
        return None
    return bytes(out)


def _decode(data: bytes, target: int | None) -> bytes:
    """Block decoder. `target` None = full decode (endOnInputSize: the
    input size is the end condition); otherwise partial decoding
    (endOnOutputSize: stop exactly at `target` output bytes, even
    mid-match or mid-literal-run — LZ4_decompress_safe_partial)."""
    out = bytearray()
    ip = 0
    n = len(data)
    while ip < n:
        token = data[ip]
        ip += 1
        litlen, ip = _read_length(data, ip, token >> 4)
        if ip + litlen > n:
            raise ValueError("literal run overruns input")
        take = litlen if target is None else min(litlen, target - len(out))
        out += data[ip:ip + take]
        ip += litlen
        if target is not None and len(out) >= target:
            return bytes(out)
        if ip >= n:
            break  # last sequence: literals only
        if ip + 2 > n:
            raise ValueError("truncated offset")
        offset = data[ip] | (data[ip + 1] << 8)
        ip += 2
        if offset == 0:
            raise ValueError("offset 0 is invalid (corrupted block)")
        if offset > len(out):
            raise ValueError("offset reaches before start of output")
        mlen, ip = _read_length(data, ip, token & 0x0F)
        mlen += MINMATCH
        # byte-at-a-time copy: overlap (mlen > offset) repeats freshly
        # copied bytes, per the spec's implementation notes
        start = len(out) - offset
        for k in range(mlen):
            if target is not None and len(out) >= target:
                return bytes(out)
            out.append(out[start + k])
    if target is not None and len(out) < target:
        pass  # source contained less than target: return what there is
    return bytes(out)


def lz4_decompress_bytes(data: bytes) -> bytes:
    return _decode(data, None)


def lz4_decompress_partial_bytes(data: bytes, target_output_size: int) -> bytes:
    """LZ4_decompress_safe_partial semantics: up to target_output_size
    bytes decoded; the return can be < target if the block holds less."""
    if target_output_size < 0:
        raise ValueError("target_output_size < 0")
    return _decode(data, target_output_size)


# --------------------------------------------------------------------------
# zstd frame header (RFC 8878 / doc/zstd_compression_format.md)
# --------------------------------------------------------------------------

ZSTD_MAGIC = 0xFD2FB528            # little-endian bytes 28 B5 2F FD
ZSTD_MAGIC_SKIPPABLE_START = 0x184D2A50
ZSTD_MAGIC_SKIPPABLE_END = 0x184D2A5F

_FCS_FIELD_SIZE = {0: 0, 1: 2, 2: 4, 3: 8}   # flag 0 handled specially
_DID_FIELD_SIZE = {0: 0, 1: 1, 2: 2, 3: 4}


def window_size_from_descriptor(byte: int) -> int:
    """Window_Descriptor: windowLog = 10 + Exponent;
    windowBase = 1 << windowLog; Window_Size = windowBase +
    (windowBase / 8) * Mantissa. Minimum 1 KB (Exponent 0, Mantissa 0)."""
    exponent = byte >> 3
    mantissa = byte & 0x07
    base = 1 << (10 + exponent)
    return base + (base // 8) * mantissa


def window_descriptor_for(window_size: int) -> int:
    """Smallest descriptor whose Window_Size >= window_size (>= 1 KB)."""
    if window_size <= 1024:
        return 0
    for exponent in range(32):
        base = 1 << (10 + exponent)
        for mantissa in range(8):
            if base + (base // 8) * mantissa >= window_size:
                return (exponent << 3) | mantissa
    raise ValueError("window_size beyond descriptor range (max 3.75 TB)")


def zstd_build_frame_header(frame_content_size: int | None = None,
                            window_size: int | None = None,
                            single_segment: bool = False,
                            content_checksum: bool = False,
                            dictionary_id: int = 0,
                            fcs_flag: int | None = None) -> bytes:
    """Construct a frame (magic + Frame_Header) byte-exactly per spec.

    Defaults mirror the spec's economy: with single_segment, FCS uses
    the 1-byte form (flag 0) when it fits; otherwise the smallest FCS
    field that holds the size. Window_Size defaults to the content
    size for single-segment frames (no descriptor byte is emitted),
    and is required otherwise.
    """
    if single_segment:
        if frame_content_size is None:
            raise ValueError("single_segment requires Frame_Content_Size")
        window_size = frame_content_size
    if dictionary_id:
        did_flag = 1 if dictionary_id <= 0xFF else 2 if dictionary_id <= 0xFFFF else 3
    else:
        did_flag = 0
    if frame_content_size is None:
        if fcs_flag not in (None, 0):
            raise ValueError("no content size: FCS flag must be 0")
        fcs_flag = 0
        fcs_bytes = b""
    else:
        if fcs_flag is None:
            if single_segment and frame_content_size <= 0xFF:
                fcs_flag = 0
            elif frame_content_size < 256:
                fcs_flag = 0 if single_segment else 1
                if fcs_flag == 1 and frame_content_size < 256:
                    fcs_flag = 2  # 2-byte form stores size-256; too small
            elif frame_content_size <= 65791:
                fcs_flag = 1
            elif frame_content_size <= 0xFFFFFFFF:
                fcs_flag = 2
            else:
                fcs_flag = 3
        if fcs_flag == 0:
            field_size = 1 if single_segment else 0
            if field_size == 0:
                raise ValueError("FCS flag 0 without single_segment carries no size")
            fcs_bytes = frame_content_size.to_bytes(1, "little")
        elif fcs_flag == 1:
            if not (256 <= frame_content_size <= 65791):
                raise ValueError("2-byte FCS form holds 256..65791")
            fcs_bytes = (frame_content_size - 256).to_bytes(2, "little")
        elif fcs_flag == 2:
            fcs_bytes = frame_content_size.to_bytes(4, "little")
        elif fcs_flag == 3:
            fcs_bytes = frame_content_size.to_bytes(8, "little")
        else:
            raise ValueError("fcs_flag must be 0..3")
    fhd = (fcs_flag << 6) | (int(single_segment) << 5) \
        | (int(content_checksum) << 2) | did_flag
    out = bytearray(ZSTD_MAGIC.to_bytes(4, "little"))
    out.append(fhd)
    if not single_segment:
        if window_size is None:
            raise ValueError("window_size required when not single_segment")
        out.append(window_descriptor_for(window_size))
    if did_flag:
        out += dictionary_id.to_bytes(_DID_FIELD_SIZE[did_flag], "little")
    out += fcs_bytes
    return bytes(out)


def zstd_parse_frame_header(data: bytes) -> dict:
    """Parse magic + Frame_Header. Raises on bad magic / reserved bit /
    truncation. Returns every field the descriptor declares."""
    if len(data) < 5:
        raise ValueError("frame too short for magic + descriptor")
    magic = int.from_bytes(data[0:4], "little")
    if ZSTD_MAGIC_SKIPPABLE_START <= magic <= ZSTD_MAGIC_SKIPPABLE_END:
        if len(data) < 8:
            raise ValueError("skippable frame too short for Frame_Size")
        return {"kind": "skippable", "magic": magic,
                "frame_size": int.from_bytes(data[4:8], "little")}
    if magic != ZSTD_MAGIC:
        raise ValueError(f"bad magic 0x{magic:08X} (expected 0xFD2FB528)")
    fhd = data[4]
    if fhd & 0x08:
        raise ValueError("Reserved_bit must be zero")
    fcs_flag = fhd >> 6
    single_segment = bool(fhd & 0x20)
    checksum = bool(fhd & 0x04)
    did_flag = fhd & 0x03
    ip = 5
    window_size = None
    if not single_segment:
        if ip >= len(data):
            raise ValueError("truncated Window_Descriptor")
        window_descriptor = data[ip]
        ip += 1
        window_size = window_size_from_descriptor(window_descriptor)
    else:
        window_descriptor = None
    did_size = _DID_FIELD_SIZE[did_flag]
    if ip + did_size > len(data):
        raise ValueError("truncated Dictionary_ID")
    dictionary_id = int.from_bytes(data[ip:ip + did_size], "little") if did_size else 0
    ip += did_size
    if fcs_flag == 0:
        fcs_size = 1 if single_segment else 0
    else:
        fcs_size = _FCS_FIELD_SIZE[fcs_flag]
    if ip + fcs_size > len(data):
        raise ValueError("truncated Frame_Content_Size")
    if fcs_size == 0:
        fcs = None
    elif fcs_size == 2:
        fcs = int.from_bytes(data[ip:ip + 2], "little") + 256
    else:
        fcs = int.from_bytes(data[ip:ip + fcs_size], "little")
    ip += fcs_size
    if single_segment:
        window_size = fcs
    return {
        "kind": "zstd",
        "magic": magic,
        "frame_header_descriptor": fhd,
        "frame_content_size_flag": fcs_flag,
        "single_segment": single_segment,
        "content_checksum": checksum,
        "dictionary_id_flag": did_flag,
        "dictionary_id": dictionary_id,
        "window_descriptor": window_descriptor,
        "window_size": window_size,
        "frame_content_size": fcs,
        "header_size": ip,   # includes the 4 magic bytes
    }


# --------------------------------------------------------------------------
# Field-space operations: land, operate on resolved payloads, land results
# --------------------------------------------------------------------------

def land(name: str, payload: bytes) -> str:
    return default_space().land(name, payload)


def resolve(address: str) -> bytes:
    return default_space().resolve(address)


def _land_record(name: str, record: dict) -> str:
    return land(name, json.dumps(record, sort_keys=True).encode("utf-8"))


def lz4_compress(address: str) -> tuple[str, str]:
    """Compress the payload at `address`; lands (block, record)."""
    data = resolve(address)
    block = lz4_compress_bytes(data)
    block_addr = land(f"lz4-block:{address[:12]}", block)
    record = {
        "format": "lz4-block",
        "source_address": address,
        "block_address": block_addr,
        "original_size": len(data),
        "compressed_size": len(block),
        "sequences": [
            {"literal_length": len(s["literals"]), "offset": s["offset"],
             "matchlength": s["matchlength"]}
            for s in lz4_tokenize(data)
        ],
    }
    return block_addr, _land_record(f"lz4-record:{address[:12]}", record)


def lz4_decompress(address: str) -> str:
    data = lz4_decompress_bytes(resolve(address))
    return land(f"lz4-restored:{address[:12]}", data)


def zstd_land_frame_header(name: str, **kwargs) -> tuple[str, str]:
    """Build a frame header, land it, and land its parsed record."""
    header = zstd_build_frame_header(**kwargs)
    addr = land(f"zstd-header:{name}", header)
    record = zstd_parse_frame_header(header)
    record["address"] = addr
    return addr, _land_record(f"zstd-header-record:{name}", record)


def land_token_waveform(name: str, block: bytes) -> str:
    """Land a compressed block's bits on the dynamic binary waveform."""
    bits = []
    for byte in block:
        bits.extend((byte >> k) & 1 for k in range(7, -1, -1))
    return default_space().land_waveform(f"lz4-waveform:{name}", bits)
