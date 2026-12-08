# Teardown map — zstd + LZ4 (combined item "compression", wave 8)

Two upstreams, one item: the modern compression pair. LZ4 sells
speed (byte-oriented LZ77, no entropy stage); zstd sells ratio
(LZ77 sequences + FSE/Huffman entropy coding). Both are built around
the same silicon-era core assumption: **a byte stream produced into
a resident buffer, whose recent past — the window — is the
dictionary**, referenced by backward distance.

## What the upstreams are made of

### LZ4 (2,482,925 B / 230 files, lib 1.12.0-dev)

- `lib/lz4.c` (138,842 B) — the block format: hash-table match
  search (byU32/byU16/byPtr table types), wild-copy loops, the
  generic compressor/decompressor cores instantiated per directive
  set (dict mode × output-limit mode × input-end mode).
- `lib/lz4hc.c` (100,059 B) — high-compression pattern matcher.
- `lib/lz4frame.c` (171,901 B) + `lz4file.c` — the frame format and
  file API: framing, block linkage, xxHash checksums, streaming.
- `lib/xxhash.c` (34,473 B) — bundled hash, used by frames, not blocks.
- `programs/` (374,597 B) the CLI; `tests/` (829,731 B);
  `examples/`, `ossfuzz/`, `build/` (cmake/meson/VS).
- Format specs in `doc/`: block format (the ported surface) and
  frame format.

### zstd (9,055,094 B / 719 files, lib 1.6.0-dev)

- `lib/compress/` (1,060,036 B) — match finders (fast / double-fast
  / lazy / optimal / LDM), sequence + literal encoders, FSE/Huffman
  compression, multithreading (`zstdmt_compress.c`), workspace
  (`zstd_cwksp.h` — one planned arena for all state).
- `lib/decompress/` (343,923 B) — frame/block decode, Huffman decode
  (79,200 B of C plus `huf_decompress_amd64.S`), dictionary decode.
- `lib/common/` (464,393 B) — FSE/Huffman shared code, xxHash,
  thread pool (`pool.c`, `threading.c`), CPU feature probing
  (`cpu.h`), error tables.
- `lib/dictBuilder/` (182,912 B) — COVER/FASTCOVER dictionary training.
- `lib/legacy/` (981,723 B) — decoders for frame versions v0.1–v0.8.
- `programs/` (635,372 B), `tests/` (2,433,491 B), `contrib/`
  (641,398 B), `zlibWrapper/`, `build/`, `doc/` (the format spec —
  RFC 8878's text — and the educational decoder).

## Where the silicon assumptions live — patterns

- **P6 — Local-memory residency (the window).** Both formats are
  defined over a resident history buffer: an LZ4 offset is only
  meaningful against the last 64 KiB sitting in the output buffer;
  zstd's `Window_Descriptor` exists precisely to size the decoder's
  allocation (spec: "a decoder will need to allocate a buffer of at
  least Window_Size bytes"). The window is a residency contract.
  *Field disposition:* the payload lands whole in the one space;
  the "window" is a read over the resolved payload's own past —
  no allocation is sized, no buffer is resident anywhere special.
- **Candidate P-new — Relative-offset identity.** A match has no
  identity of its own: it is named purely by backward distance
  (LZ4 offset 1–65535; zstd offset codes + repeat codes) into bytes
  already produced. Nothing in either format ever addresses data
  absolutely. Argument: this is not P18 (physical-address identity —
  the offset is not a location in memory, it moves with the write
  position) and not P16/P19 (no name or number is assigned). It is
  identity-by-distance-from-here. *Fallback filing:* P18, reading
  "address" broadly as position-in-stream. In the field build,
  matches still encode as offsets **inside the block payload**
  (the format demands it), but the block itself, its source, and
  its record are addressed absolutely by 256-bit hash; the offset
  is payload content, not identity.
- **P2 — The same op compiled once per silicon target.** zstd
  Huffman decode ships a C path and `huf_decompress_amd64.S`, with
  BMI2 variants selected by target attribute; LZ4's wild-copy and
  read/write primitives fan out per word size and endianness
  (`mem.h`-style headers in both trees).
- **P3 — Runtime host probing.** zstd `lib/common/cpu.h` runs CPUID
  at runtime (DYNAMIC_BMI2 in `huf_decompress.c`: "fast decoders are
  only called when bmi2 is supported at runtime"); both libraries
  branch on endianness/word-size probes at build and run time.
- **P5 — Dtype/parameter registries, compression flavour.** zstd's
  surface is a parameter registry: `ZSTD_cParameter` enum,
  `ZSTD_strategy` enum, and `clevels.h`'s level table mapping a
  level integer to a full parameter set (windowLog, chainLog,
  hashLog, searchLog, minMatch, targetLength, strategy). LZ4 has
  its acceleration parameter and table-type selection. *Disposition:*
  the level table is portable data but selects among the omitted
  match finders; it is named in omissions, not ported.
- **P10 — Thread/process topology binding.** zstd MT compression
  splits input into jobs across a thread pool sized to the host
  (`zstdmt_compress.c`, `pool.c`); LZ4 frame MT likewise.
  *Disposition:* dispatch by address across the 356 units; no pool.
- **P27-adjacent — the planned arena.** zstd's workspace
  (`zstd_cwksp.h`) pre-plans every internal buffer inside one
  allocation — allocation abolished in favour of a layout computed
  up front, the same move as LiteRT Micro's tensor arena (P27).
  Filed as a further instance of P27, not a new candidate: the
  disposition is identical (the plan dissolves; payloads land at
  their own addresses).
- **P21 — the null-terminated data model, one sharp instance.**
  LZ4's empty block is a single `0x00` byte — a zero byte doing
  structural work ("last token without literals"). The field build
  emits and accepts it because the *format* demands the byte, and
  records it as payload content; inside the field model it is data,
  not a state — lengths live in the registry record, exactly as in
  the musl conversion.

Not carried in any meaningful form: P1 (no device dispatch — both
libraries are CPU-only; their "dispatch" is ISA dispatch, filed
under P2/P3).

## What the field build does instead

`compression-field/compression_field.py` (one module + the verbatim
v2 layer + README; 43,576 B / 3 files against a combined
11,538,019 B / 949 files):

- The **whole LZ4 block format** as the data model: sequences are
  records; literals, offsets and match lengths are payload content;
  originals, blocks and sequence-table records land at dynamic
  256-bit addresses and are resolved whole. The end-of-block rules
  are kept — they are format, not silicon.
- The **zstd frame header** as a pure format object: built and
  parsed byte-exactly, landed with its parsed field record. The
  header's job in stock zstd is to size a decoder's allocation
  (P6); here the record simply *states* the window — nothing is
  allocated from it.
- The `lz4.c` generic cores' directive combinatorics (dict × limit
  × end-condition instantiations of one function, a P2-style
  fan-out inside a single file) collapse to two named semantics:
  `endOnOutputSize` / `endOnInputSize`, and partial decoding.

## Scope boundary, stated plainly

Ported: LZ4 block format complete (compress + decompress + partial
decode + end conditions + limit directives); zstd frame header
complete (all descriptor fields, window descriptor, DID, FCS forms)
plus skippable-frame recognition. **Not ported, by name:** zstd
block content and its entropy coding (FSE, Huffman — examined
above, they are where zstd's ratio lives and they are a separate
conversion in size and kind), zstd dictionaries in use, both
libraries' frame/file/CLI/test bulk, LZ4HC, and every speed device
(hash tables, wild copy, SIMD, assembly). The field build is a
format port, not a speed port, and claims no performance.
