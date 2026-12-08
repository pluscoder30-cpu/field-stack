# compression-field — LZ4 block format + zstd frame header, on the field layer v2

Wave 8 item **zstd + LZ4** (combined — the modern compression pair:
LZ4 for speed, zstd for ratio). Two pristine clones, one field build.

| | Bytes | Files |
|---|---|---|
| zstd clone `../zstd/` (excl. `.git`) | 9,055,094 | 719 |
| lz4 clone `../lz4/` (excl. `.git`) | 2,482,925 | 230 |
| **Combined before** | **11,538,019** | **949** |
| Field build `compression-field/` | 43,576 | 3 |

Shrink factor: **264.7×** (combined before / field build).

Upstreams: facebook/zstd dev HEAD `328e4157b6cf463b5579f6c68045a7c97fbf1f7b`
(lib version 1.6.0-dev per `lib/zstd.h`) and lz4/lz4 dev HEAD
`f14a38dfec4f83e7368affc17752a5487bdcda7e` (lib version 1.12.0 per
`lib/lz4.h`). Both clones were read-only throughout: listings, text
reads, counts — never executed, imported, or built.

Shared layer: `field_layer.py` copied verbatim from
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified for both copies).

## What was ported, for real

### LZ4 — the complete block format (`compression_field.py`)

Per `lz4/doc/lz4_Block_format.md`, byte-exact:

- **Token stream**: one token byte per sequence, high nibble =
  literal length, low nibble = match-length field; the 15+extension
  encoding for both fields (extension bytes sum onto 15; a 255
  continues; the spec's worked Examples 1–3 — 48 → `[33]`,
  280 → `[255, 10]`, 15 → `[0]` — are checks).
- **Literals** copied verbatim after token + extensions.
- **Match copy**: 2-byte little-endian offset (1–65535; 0 invalid
  and rejected), match length = field + 4 (`MINMATCH`), copied
  byte-at-a-time so overlapping matches (length > offset, offset 1
  runs) repeat freshly produced bytes, as the spec requires.
- **End-of-block conditions**, enforced by the compressor: last
  sequence literals only; last 5 bytes always literals; last match
  starts at least 12 bytes before the end; blocks under 13 bytes
  carry no match; empty input is the single byte `0x00`.
- **Compressor**: greedy longest-match search over the previous
  64 KiB. The format document states the format "makes no assumption
  nor limits to the way a compressor searches" — the hash tables,
  acceleration and wild-copy machinery of `lz4.c` (138,842 B) are
  speed devices, not format; a simple search emits conformant blocks.
- **End-condition directives** from `lz4.c`'s generic cores, as
  semantics: compression limited by output size (`endOnOutputSize` —
  too-small buffer fails, returns None where stock returns 0) vs
  guaranteed by input size (`endOnInputSize` — buffer must be at
  least `LZ4_COMPRESSBOUND(n) = n + n//255 + 16`, from `lz4.h`;
  smaller is a contract violation). These are the historical names in
  `lz4.c`'s design; this tree names the compression directive
  `limitedOutput_directive` and the decode-side early end
  `partialDecoding` (`earlyEnd_directive`). Partial decoding
  (`LZ4_decompress_safe_partial`) is ported: decode stops at exactly
  `targetOutputSize`, even mid-match or mid-literal-run, and returns
  less only when the block holds less.

Hand-worked blocks (derived from the spec before the code ran, in
the check script's docstring): `"0123456789"×3` →
`AB 30…39 0A 00 50 35…39` (19 bytes); `"x"+"a"×24+"bcdef"` →
`2F 78 61 01 00 04 50 62…66` (overlap, offset 1, extended match
length).

### zstd — the frame header (RFC 8878 slice)

Per `zstd/doc/zstd_compression_format.md`:

- **Magic** `0xFD2FB528` (bytes `28 B5 2F FD`), plus skippable-frame
  magic range `0x184D2A50`–`0x184D2A5F` with its `Frame_Size` field.
- **Frame_Header_Descriptor**: all six fields — FCS flag (bits 7-6),
  Single_Segment flag (bit 5), unused bit, reserved bit (must be
  zero; a set reserved bit is rejected), content-checksum flag,
  Dictionary_ID flag (bits 1-0) — with the FCS/DID field-size tables.
- **Window_Descriptor**: exponent/mantissa byte and the formula
  `Window_Size = (1 << (10+Exponent)) · (1 + Mantissa/8)`, 1 KB
  minimum, and the inverse (smallest descriptor covering a size).
- **Dictionary_ID** field (0/1/2/4 bytes, little-endian).
- **Frame_Content_Size**: 0/1/2/4/8-byte forms, including the 2-byte
  form's **+256 offset** (1000 is stored as 744) and the flag-0 rule
  (1 byte only when Single_Segment is set; window = content size).

Hand-worked headers: single-segment FCS 200 → `28 B5 2F FD 20 C8`;
FCS 1000 / window 8 MiB / checksum / DID `0x1234` →
`28 B5 2F FD 46 68 34 12 E8 02`; minimal → `28 B5 2F FD 00 00`.

### Field model

Originals, compressed blocks, frame headers, and JSON records of
their sequence tables / parsed header fields land as payloads at
256-bit dynamic addresses; operations resolve, compute, and land
results (a decompression lands a new payload, never edits in
place). A compressed block's bits are also landed on the dynamic
binary waveform (`land_token_waveform`) and decoded back in checks.
Coherence, dispatch across the 356 units, `verify_address` live
agreement, and the cross-process persistence gate are all checked.

## Scope boundary — entropy coding, named

zstd's ratio comes from entropy coding the block content: **FSE**
(finite-state entropy, `lib/common/fse.h` 30,033 B,
`lib/common/fse_decompress.c`, `lib/compress/fse_compress.c`) and
**Huffman** (`lib/common/huf.h`, `lib/compress/huf_compress.c`
58,877 B, `lib/decompress/huf_decompress.c` 79,200 B plus its amd64
assembly twin). These were examined for the teardown map and are
**not ported**: the ported zstd slice is the frame header — the part
that is pure format — and the block content layer (sequences,
literals, FSE/Huffman streams) is beyond it, by name.

## Omissions by name

**zstd**: all block content (sequence/literal execution,
`lib/decompress/zstd_decompress_block.c` 109,465 B and the block
compressors); FSE and Huffman entropy coding (above); the match
finders (`zstd_fast`, `zstd_lazy`, `zstd_opt`, `zstd_double_fast`,
long-distance matching `zstd_ldm`); multithreading
(`zstdmt_compress.c`, `lib/common/pool.c`); dictionaries as a
working system — header carries the ID field only, dictionary
*use* and building (`lib/dictBuilder/` 182,912 B, `zdict`) omitted;
legacy format versions (`lib/legacy/` 981,723 B); the CLI and file
I/O (`programs/` 635,372 B); xxHash content checksum (the header
carries the flag only; `lib/common/xxhash.c` not ported); tests
(2,433,491 B), contrib (641,398 B), build systems, examples, docs.

**LZ4**: LZ4HC high-compression (`lib/lz4hc.c` 100,059 B); the
frame format as a working system (`lib/lz4frame.c` 171,901 B —
framing, block independence/linkage, frame checksums; the block
format ported here is the frame's payload); the file API
(`lib/lz4file.c`); xxHash (`lib/xxhash.c` 34,473 B, used by the
frame layer, not the block format); streaming / ring-buffer /
dictionary APIs of `lz4.h` (the header's ID-less prefix mode is the
64 KiB window the search uses; external dictionaries omitted by
name); the CLI (`programs/` 374,597 B); tests (829,731 B),
examples, oss-fuzz targets, build systems.

**Both**: all C, all SIMD/assembly, all per-architecture machinery —
the field build is one pure-Python implementation over resolved
payloads.

## Checks

`../reports/waves6-8/checks/check_compression_field.py` —
**47/47 PASS** (output in the sibling `.output.txt`): the
hand-worked blocks and headers above, the spec's own length
examples, invalid-block rejections, both end-condition directives,
partial decoding, field landing/records/waveform, coherence 1.0 ≥
0.5618, and the cross-process persistence gate.

## Not claimed

No run on Chris's field computer / Field OS; no payload residence
in the actual field (the local store is a named stand-in); no stock
interop claim beyond the byte-exact formats above (the LZ4 blocks
and zstd headers here follow the published specs, but no stock
binary was run to cross-check — the pristine trees were never
executed); no performance claim — the greedy search is a format
port, not a speed port.
