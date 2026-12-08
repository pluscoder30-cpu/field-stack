# FFmpeg — field conversion (headers / API surface first)

The multimedia framework's public API surface, with its silicon
apparatus removed and replaced by Chris Ayotte's field layer: one
holographic address space, dynamic 256-bit hash addressing on a phi
phase walk, wave-carrier payloads, coherence measured against
0.5618 (see `ffmpeg_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point — this is the surface, not the library

FFmpeg is the wave's heavyweight: the pristine clone is
**95,671,277 bytes / 11,588 files**. Almost none of that is the API
surface. The public headers that document the model this conversion
re-expresses — `libavformat/avformat.h` (129,903 B),
`libavcodec/avcodec.h` (111,096 B), `libavcodec/packet.h`
(33,401 B), `libavutil/frame.h` (44,503 B) and their companion
public headers (`avio.h`, `codec.h`, `codec_id.h`, `codec_par.h`,
`defs.h`, `rational.h`, `mathematics.h`, `crc.h`, `mem.h`,
`avutil.h`, `dict.h`, `buffer.h`, `samplefmt.h`, `pixfmt.h`,
`channel_layout.h`, `imgutils.h`, `error.h`) — total **590,144
bytes, 0.62% of the clone**. The other 99.4% is codec
implementations, DSP, assembly, filters, scaling, resampling,
device access and tools, and it is **omitted by name below, not
ported and not pretended**. What is converted here is that 0.62%
model, plus the portable math core of libavutil, ported for real.
(Note: at this HEAD the packet header lives at
`libavcodec/packet.h`; there is no `libavutil/packet.h`.)

And the surface itself is built on zero, three ways:

- **NULL-terminated registries.** `libavformat/allformats.c`
  iterates the generated muxer/demuxer lists by
  `sizeof(list)/sizeof(list[0]) - 1` — the last slot is a NULL
  terminator — and `av_demuxer_iterate()` / `av_muxer_iterate()`
  return `NULL` at the end (allformats.c:606–644);
  `libavcodec/allcodecs.c`'s `av_codec_iterate()` returns `NULL`
  the same way, its fallback list is `{NULL, NULL, NULL}`
  (allcodecs.c:943–947), and find-by-name returns `NULL` on
  absence (allcodecs.c:1009–1010).
- **Zeroed defaults.** An AVFrame is born zeroed:
  `libavutil/frame.c:34` runs `memset(frame, 0, sizeof(*frame))`
  in the alloc path, `av_frame_unref()` clears a frame back toward
  that state (`frame.h`: fields are "set to NULL when the frame is
  cleared by av_frame_unref()"), and `av_mallocz`
  (`libavutil/mem.c:362–366`) is allocation plus `memset(ptr, 0, size)`.
- **A sentinel resting value for "nothing".** `AV_NOPTS_VALUE` is
  `INT64_MIN` (`libavutil/avutil.h:247`) — "no timestamp" is a
  magic number that is also a legal timestamp, told apart only by
  convention. An "empty" AVPacket is `data == NULL, size == 0`
  (`libavcodec/packet.h:587` — a pointer plus a size field the
  caller must keep in step with it).

In the field build none of the three exists. A format, codec,
stream, packet, frame or container is **one landed payload**: a
header record (JSON: kind, fields, lengths — plane lengths for
frames, `body_length` for packet/frame data) followed by the
payload bytes, at one dynamic 256-bit field address. The registry
is **address records**: registering lands a record, finding by
name returns its address, and absence is host-language `None`.
A missing timestamp is absence (`None`), never a sentinel. A
packet always carries at least 1 byte — there is no empty resting
packet — and its size is the record's `body_length`, never a side
field. Streams carry a 1-based **position** (stock's 0-based
`stream_index` is kept in the record as data), and packets name
their stream by the stream record's **address**, not by an index.

## What is ported (pure Python stdlib, over field payloads)

- **The API model** (`ffmpeg_field/core.py`), as documented by the
  public headers: `register_format` / `find_format` (the
  AVInputFormat/AVOutputFormat model: name, long name, extensions,
  mime type, demuxer/muxer roles), `register_codec` / `find_codec`
  (the AVCodec model: name, codec-id name, media type,
  encoder/decoder direction — a *record describing* a codec; no
  codec is implemented), `land_stream` (AVStream model: codec by
  address, time_base rational, 1-based position),
  `land_container` (AVFormatContext model: format and streams by
  address, duration or absence), `land_packet` / `resolve_packet`
  (AVPacket model: stream by address, time_base, pts/dts/duration
  as ints or absence, flag names, data as the body),
  `land_frame` / `resolve_frame` (AVFrame model: geometry, format
  name, pts, sample aspect ratio, planes recovered by slicing the
  body at the recorded plane lengths), and `packet_pts_seconds`.
- **AVRational arithmetic — ported for real** from
  `libavutil/rational.c` and the `rational.h` inlines:
  `av_reduce` (the continued-fraction algorithm, line for line,
  including its bound branch), `av_add_q`, `av_sub_q`, `av_mul_q`,
  `av_div_q`, `av_cmp_q`, `av_make_q`, `av_inv_q`, `av_q2d`,
  `av_d2q`, `av_nearer_q`, `av_find_nearest_q_idx`, `av_gcd_q`,
  with `av_gcd` from `mathematics.c`. This is ratio math — the
  foundation — and it is treated with care: every operation
  reduces through `av_reduce` at stock's `INT_MAX` bound, exactly
  as `rational.c` does. Two named differences, both forced by the
  model: Python's unbounded ints replace C's int64 intermediates
  (the algorithm is stock's; its overflow guards have nothing to
  guard), and `av_find_nearest_q_idx` takes an explicit list
  instead of stock's `{0, 0}`-terminated array — the zero pair as
  an end marker is stock's zero at work. Stock's `{0, 0}` return
  from `av_d2q(NaN)` is ported as data and flagged in the code.
- **Rescaling — ported for real** from `libavutil/mathematics.c`:
  `av_rescale_rnd` with all rounding modes (including the
  negative-operand up/down flip and `AV_ROUND_PASS_MINMAX`
  passthrough), `av_rescale`, `av_rescale_q` /
  `av_rescale_q_rnd` (the 64-bit timestamp conversion every
  demuxer/muxer lives on), and `av_compare_ts`. Stock's 64-bit
  long-division fallback is dropped, not the semantics: Python
  ints compute `(a*b + r) / c` directly.
- **One standard CRC family — ported for real** from
  `libavutil/crc.c`: `av_crc_init`'s table generation and
  `av_crc`'s update for all eight tables `crc.c` declares
  (8-ATM, 8-EBU, 16-ANSI, 16-CCITT, 24-IEEE, 32-IEEE, 32-IEEE-LE,
  16-ANSI-LE), plus `crc32_ieee_le` and `payload_crc32`. Checked
  against published check values: CRC-32/ISO-HDLC over
  `"123456789"` is `0xCBF43926`, CRC-16/CCITT-FALSE is `0x29B1`
  (RevEng CRC catalogue). Stock's big-endian tables are stored
  byte-swapped for its internal update loop; the port stores the
  same CRC values in natural MSB form — the values, not the
  storage trick, are what is ported.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| NULL-terminated format/codec registries + iterate-until-NULL + find-returns-NULL (`libavformat/allformats.c`, `libavcodec/allcodecs.c`; generated `muxer_list.c`/`demuxer_list.c`/`codec_list.c`) — P5, P21 | Address records: registration lands a record in the one space; lookup by name returns an address or host `None`; the space's address list is the registry |
| AVFrame as a zeroed pointer struct: `data[]`/`extended_data` plane pointers into separately allocated buffers, `linesize[]`, born of `memset(frame, 0, …)` (`libavutil/frame.h`, `frame.c:34`) — P6, P21 | One landed whole: header record with plane lengths + concatenated plane bytes; planes recovered by slicing at the recorded lengths; no zeroed resting frame, no clearing back to one |
| AVPacket's `uint8_t *data` + separate `int size`, empty packet as `data == NULL` (`libavcodec/packet.h:587`) — P6, P21 | Header record + body; the record's `body_length` IS the size; zero-length packets refused |
| `AV_NOPTS_VALUE` (INT64_MIN) as the "no timestamp" resting value (`libavutil/avutil.h:247`) — P21 | Absence: pts/dts/duration hold an int or `None`; the constant is exposed only as data for translating stock values |
| 0-based `stream_index` / `AVStream.index` addressing | Streams resolved by address; the record carries a 1-based position, with stock's index kept as data |
| `av_mallocz` / the `libavutil/mem.c` allocator-and-zero machinery (P6) | Field landing/resolution; an address resolves or it does not, with the persistence gate |
| Per-arch CRC/DSP dispatch inside the ported files themselves (`crc.c`'s `#if ARCH_X86` / `ARCH_AARCH64` accelerated paths) — P2, P3, P9 | One portable implementation per function; nothing to probe |

## Omitted by name (no silent skips) — the scope boundary

**Codec internals are the boundary. Every codec implementation is
omitted, by family:**

- **The MPEG family** — `libavcodec/mpeg12*`, `mpeg4*`, `mpegvideo*`,
  `mpeg_er`, `mpegutils`, the MPEG audio layers (`mpegaudio*`,
  `mpegaudiodsp*`), MPEG-4 part 2, MPEG-H (`mh*` / LCEVC base).
- **The H.26x family** — `h261*`, `h263*`, `h264*` (incl. `h2645*`,
  `h264chroma*`, `h264dsp*`, `h264pred*`, `h264qpel*`), `hevc*`
  (incl. its DSP/sei/refs trees), `vvc*` — H.264/AVC, H.265/HEVC,
  H.266/VVC decoders and encoders, all of them.
- **AV1 and the VPx family** — `av1*` (incl. `av1dec*`, `av1_parse*`),
  `vp3*`/`vp5*`/`vp6*`/`vp8*`/`vp9*` (incl. their DSP trees),
  `libaom*` / `libsvtav1*` / `libdav1d*` wrappers.
- **Every other codec tree in `libavcodec/`** (46,622,917 B,
  2,792 files — the largest tree in the clone): the audio codecs
  (AAC `aac*`, AC-3/E-AC-3 `ac3*`, Opus `opus*`, FLAC `flac*`,
  Vorbis `vorbis*`, MP3, DTS `dca*`, TrueHD, ATRAC, WMA, …), the
  image codecs (PNG, JPEG `mjpeg*`/`jpeg*`, JPEG 2000
  `jpeg2000*`, JPEG XL, ProRes `prores*`, DNxHD, EXR, TIFF, …),
  the subtitle/text codecs, the lossless and screen codecs, the
  game-format codecs — plus the shared codec machinery that only
  exists to serve them: `cabac*`, `golomb*`, the DCT/FFT/MDCT DSP
  (`dct*`, `fft*`, `mdct*`), `*_dsp*` / `*_pred*` files throughout,
  bitstream readers/writers, parsers (`*_parser.c`), bitstream
  filters (`libavcodec/bsf/`), and `libavcodec/{x86,aarch64,arm,
  ppc,riscv,loongarch,mips,wasm}/` assembly trees (430 `.S`/`.asm`
  files in the clone overall).
- **The demuxer/muxer implementations** in `libavformat/`
  (10,001,778 B, 759 files): every `*dec.c`/`*enc.c` format
  implementation (mov, matroska, mpegts, flv, ogg, …), the
  `avio*` / protocol layer (`libavformat/` protocols and
  `libavdevice/`'s device access, 799,736 B), network I/O, and
  the seeking/index machinery. The format *records* above are the
  model; no byte of media is read or written.
- **libavfilter — beyond its model, which is not ported either**
  (11,602,249 B, 836 files): the filter graph, every `vf_*` /
  `af_*` / `vsink`/`vsrc` filter, its DSP and format negotiation.
  Named here in full so its absence is a decision, not a gap.
- **libswscale** (3,454,606 B, 169 files) — pixel format
  conversion and scaling, incl. its per-arch paths.
- **libswresample** (373,780 B, 51 files) — audio resampling,
  rematrixing and sample-format conversion.
- **All hardware acceleration** — the `*_hwaccel*` registrations
  and every vendor surface behind them (CUDA/NVDEC, VAAPI, VDPAU,
  DXVA2/D3D11/D3D12, Vulkan video, QSV, VideoToolbox, MediaCodec):
  silicon by definition, omitted, not replaced by a picker.
- **fftools** (1,501,699 B, 57 files) — the `ffmpeg` / `ffprobe` /
  `ffplay` command-line programs. A field build has no CLI to
  port; the surface above is a library model, not a tool.
- **The rest of libavutil beyond the ported math** — the
  dictionary/options machinery as a *system* (`dict.c`, `opt.c` —
  the AVClass/AVOption registry apparatus), `log.c`, the
  evaluator, the fifo/frame queues, image allocation machinery
  (`imgutils.c` beyond its header's model), HDR/dynamic metadata,
  encryption side-data handling, and `av_q2intfloat` (the one
  rational.c function not ported: a float-bit-packing helper,
  named here rather than faked).
- **The clone's build/test apparatus** — `configure` (312,201 B
  of host interrogation, P3/P8), `tests/` (12,744,531 B, incl.
  the FATE suite), `doc/`, `tools/`. The field build has no build
  step and carries its own checks (see
  `../reports/waves6-8/checks/check_ffmpeg_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, waveform, coherence and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/checks/check_ffmpeg_field.py`). Payload
residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. **No media is decoded or encoded** — no codec, demuxer,
muxer, filter, scaler or resampler is implemented, and no media
file can be read or written by this build. This build does not
import or link stock FFmpeg anywhere, is not ABI-compatible with
it (no `libavformat`/`libavcodec`/`libavutil` shared objects, no C
symbols), and does not interoperate with stock FFmpeg: a field
packet/frame record is not an AVPacket/AVFrame and cannot be fed
to one. The pure-Python computation here is the sandbox stand-in
for field execution, named as such.
