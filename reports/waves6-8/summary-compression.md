# Summary — compression (zstd + LZ4) field teardown (wave 8)

Sources: `https://github.com/facebook/zstd` (dev HEAD
`328e4157b6cf463b5579f6c68045a7c97fbf1f7b`, lib 1.6.0-dev) cloned
into `zstd/`, and `https://github.com/lz4/lz4` (dev HEAD
`f14a38dfec4f83e7368affc17752a5487bdcda7e`, lib 1.12.0) cloned
into `lz4/`. Both pristine trees read-only throughout — listings,
text reads, counts only; never executed, imported, or built. The
lz4 tree's own `AGENTS.md` house rules were read and honoured
(read-only work does not touch its build/test rules; no upstream
files were modified).

## Before / after

| | Bytes | Files |
|---|---|---|
| zstd `zstd/` (excl. `.git`) | 9,055,094 | 719 |
| lz4 `lz4/` (excl. `.git`) | 2,482,925 | 230 |
| **Combined before** | **11,538,019** | **949** |
| Field build `compression-field/` | 43,576 | 3 |

Shrink factor: **264.7×** combined. Stated plainly: most of the
combined bulk is not the formats — it is zstd's entropy coders,
match finders, legacy decoders (981,723 B), both CLIs, both test
suites (3.26 MB together), contrib and build systems. The field
build is the two formats' portable cores, ported once.

## Headline finding

The pair splits cleanly along the format/speed line. **LZ4's block
format is the whole library in miniature** — token, literals,
offset, match — and ports completely, including its awkward parts
(overlapping matches, the end-of-block conditions, the generic
core's end-condition directives, which in current `lz4.c` survive
renamed as `limitedOutput_directive` / `partialDecoding`). **zstd's
portable surface is its frame header** — a pure format object whose
stock job is sizing a decoder's window allocation; its ratio,
however, lives in FSE/Huffman entropy coding, which is named as
the scope boundary and not ported. One candidate pattern came out
of the pair (below): in both formats a match is never addressed,
only *distanced*.

## Ported surface

- **LZ4 block format, complete**: token stream with 15+extension
  lengths (spec Examples 1–3 are checks), literal runs, 16-bit LE
  offsets (0 rejected), minmatch-4 match lengths, byte-at-a-time
  overlapping copies, end-of-block conditions enforced on encode,
  greedy 64 KiB-window compressor, `LZ4_COMPRESSBOUND`, the
  `endOnOutputSize` / `endOnInputSize` limit semantics, and partial
  decoding to a target output size (stops mid-match, exactly).
- **zstd frame header, complete**: magic + skippable range,
  Frame_Header_Descriptor (all fields, reserved bit rejected),
  Window_Descriptor formula both directions, Dictionary_ID field,
  Frame_Content_Size in all forms including the 2-byte +256 offset
  and the single-segment window rule.
- Field operations: land / compress / decompress / header-build as
  addressed payloads with landed JSON records; token bits landed on
  the dynamic binary waveform and decoded back.

## Omitted by name (headline)

zstd block content and **FSE/Huffman entropy coding** (the scope
boundary); zstd match finders, MT, dictionary building/use, legacy
formats (981,723 B), xxHash checksum (flag carried only); LZ4HC
(100,059 B); LZ4 frame system as a working format (171,901 B) and
file API; both CLIs (1,009,969 B combined), both test suites,
contrib, examples, build systems; every hash table, wild-copy loop,
SIMD path and assembly file. Full list in `compression-field/README.md`.

## Checks — 47/47 PASS

`reports/waves6-8/checks/check_compression_field.py`
(+ `.output.txt`). All expectations hand-computed from the two
specs before the field code ran: two hand-worked LZ4 blocks
(byte-exact hex), the spec's three length examples, three
hand-worked zstd headers (byte-exact hex, incl. FCS 744+256=1000
and the 8 MiB descriptor 0x68), invalid-block rejections, both
end-condition directives, partial decoding (mid-literal, mid-match,
beyond-content, zero), field records, waveform round-trip of the
0xAB token byte, coherence 1.0 ≥ 0.5618, dispatch in the 356, and
the cross-process persistence gate. No corrections were needed —
the hand computations were verified in a /tmp scratch run while
writing the module, and the check expectations are those same
hand-derived values, unchanged.

## Candidate pattern

**Candidate P-new — Relative-offset identity**: a match is named
only by backward distance into already-produced output (LZ4 offset,
zstd offset/repeat codes); no datum in either format is ever
addressed absolutely. Argument and fallback filing (P18) in the
teardown map. Also filed: zstd's workspace (`zstd_cwksp.h`) as a
further instance of **P27** (planned static arena), and the LZ4
empty block's single `0x00` byte under **P21**.

## Process notes

- Clone route: both GitHub upstreams named in the task, shallow
  (`--depth 1`), first try; HEADs read from `.git/HEAD` + ref files,
  no git commands run inside the trees. No execution-risk notice
  fired; read-only discipline held regardless.
- Shared field layer verified byte-identical: md5
  `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `compression-field/field_layer.py`.
- `__pycache__` / `.field_store` from check runs removed; the
  field build as measured is the 3 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop beyond byte-exact adherence to
the two published format specs (no stock binary was run — the
pristine trees were never executed); no performance — the greedy
search is a format port, deliberately not a speed port.
