# Teardown map — FFmpeg (wave 7, field layer v2)

Pristine source: `ffmpeg/` — shallow clone `--depth 1` of
`https://github.com/FFmpeg/FFmpeg`, HEAD
`e2fd0aa0af777ea2ba64bcc2d574c890213d45fb`, RELEASE `9.1.git`.
95,671,277 bytes / 11,588 files excluding `.git`. Read-only: never
executed, imported, or built (see the summary's process notes for
the execution-risk notice and the recorded authorization it was
proceeded under). Patterns from
`reports/stacks/silicon-pattern-catalogue.md` (P1–P24 incl. the
waves 6–8 addendum).

Scope as tasked: **headers/API surface first** — the public API
model of libavformat/libavcodec/libavutil (the named public
headers total 590,144 B, 0.62% of the clone), plus libavutil's
portable math core ported for real. Codec internals are the named
scope boundary (README "Omitted by name").

## Patterns carried

- **P21 — the null-terminated data model, in its registry form.**
  The registries are NULL-terminated pointer arrays and NULL is
  the iteration end, the lookup miss, and the empty value:
  - `libavformat/allformats.c:608` — muxer iteration size is
    `sizeof(muxer_list)/sizeof(muxer_list[0]) - 1` (the last slot
    is the terminator); `:626–643` the demuxer twin; both return
    `NULL` at the end (`:623`, `:643`).
  - `libavcodec/allcodecs.c:943–947` — the fallback `codec_list`
    is `{NULL, NULL, NULL}`; `:952–961` `av_codec_iterate()`
    returns `&c->p` or `NULL`; `:1009–1010` find-by-name returns
    `NULL` when `!name` and `NULL` on a miss.
  - `libavutil/frame.c:34` — `memset(frame, 0, sizeof(*frame))`:
    the AVFrame is born zeroed; `libavutil/frame.h` documents
    fields "set to NULL when the frame is cleared by
    av_frame_unref()".
  - `libavutil/mem.c:362–366` — `av_mallocz` = `av_malloc` +
    `memset(ptr, 0, size)`: zero as memory's resting state.
  - `libavutil/avutil.h:247` — `#define AV_NOPTS_VALUE
    ((int64_t)UINT64_C(0x8000000000000000))`: "no timestamp" as a
    magic resting value inside the value's own range.
  - `libavcodec/packet.h:587–611` — AVPacket is `AVBufferRef *buf`,
    `int64_t pts/dts`, `uint8_t *data`, `int size`: emptiness is
    `data == NULL / size == 0`, and size is a side field that can
    disagree with the buffer.
  **Field disposition:** replaced head-on (README): registries
  become address records (lookup returns an address or host
  `None`); packets/frames land as wholes whose length is in the
  header record; missing timestamps are absence (`None`);
  zero-length payloads are refused; AV_NOPTS_VALUE survives only
  as a data constant for translating stock values.
- **P5 — dtype/kernel registries (the surface's own form).** The
  format/codec registries above are name/id-keyed registries
  (P5's shape), and `libavcodec/codec_id.h`'s `AVCodecID` enum +
  `libavformat/avformat.h`'s codec-tag tables
  (`av_codec_get_id` / `av_codec_get_tag`, avformat.h:3081–3102)
  key behaviour by numeric id. **Disposition:** the registry
  *model* is ported as address records — a codec record carries
  its codec-id *name* as record content; the compiled entries
  behind stock's registry (the codecs themselves) are omitted by
  name as the scope boundary. No numeric-id dispatch exists here.
- **P2 / P9 — the same op compiled once per silicon target, and
  vendor HAL swapping.** 430 `.S`/`.asm` files in the clone;
  per-arch trees inside every library (`libavcodec/{x86,aarch64,
  arm,ppc,riscv,loongarch,mips,wasm}/`, `libavutil/<arch>/`,
  `libswscale/<arch>/`); DSP function-pointer structs per codec
  (`*_dsp*` files throughout libavcodec) are the HAL form: each
  codec carries a struct of pointers swapped per architecture.
  Even inside a ported file: `libavutil/crc.c` opens with
  `#if ARCH_AARCH64 / #elif ARCH_X86` accelerated CRC paths and
  `av_crc_init` tries `ff_crc_init_x86` / `ff_crc_init_aarch64`
  before the portable loop. **Disposition:** one portable
  implementation per ported function; the assembly and DSP trees
  are omitted with the codec internals they serve.
- **P3 / P8 — runtime host probing and build-time silicon
  interrogation.** `configure` (312,201 B, one file) probes
  compiler/arch/libc and *generates* the registry lists
  (`muxer_list.c`, `demuxer_list.c`, `codec_list.c` — absent from
  the clone precisely because they are build products);
  `libavutil/cpu.c` and the `ARCH_*` conditionals fan the code out
  per target. **Disposition:** no build step, nothing to probe;
  pure Python, identical everywhere; constitution declared.
- **P6 — local-memory allocators and residency.** `libavutil/mem.c`
  (`av_malloc`/`av_mallocz`/`av_realloc*` family), the
  `AVBufferRef` reference-counted buffer machinery behind
  AVPacket/AVFrame (`libavutil/buffer.c`, `frame.c`'s buf /
  extended_buf arrays): a packet or frame is only usable while
  its buffers are resident and refcounted. **Disposition:**
  landing/resolution replaces residency; a payload is resolved
  whole by address, with the persistence gate.
- **P1 — device dispatch and placement (the hwaccel form).** The
  `*_hwaccel*` registrations and `libavcodec/hwaccels.h` route
  decoding to named silicon (CUDA, VAAPI, DXVA2, Vulkan, QSV,
  VideoToolbox…); `libavdevice/` places I/O on named devices.
  **Disposition:** omitted by name (silicon by definition);
  field dispatch is by address across the 356 units.
- **P10 — thread topology binding.** `libavutil/thread.h` /
  `libavcodec`'s frame- and slice-threading (`thread.c` in both
  libraries) bind codec work to host thread counts.
  **Disposition:** omitted with the codec internals; no topology.
- **P4 — host↔device transfer (weak form).** `libavutil/hwcontext*`
  maps frames between host and device memory per vendor.
  **Disposition:** omitted with hwaccel; there is one space and
  no tiers.
- **P7 — unified-type promotion: not carried in the surface
  ported.** The surface keeps each payload's own encoding (a
  frame record names its format; nothing is converted). The
  promotion pressure lives in libswscale/libavfilter format
  negotiation — omitted by name with those libraries, recorded
  here as the place P7 would have entered.
- **Candidate P-new: sequential-index identity for streams.**
  A stream's identity inside a container — and a packet's link
  to its stream — is a small sequential integer counted from
  zero: `AVStream.index`, `AVPacket.stream_index`
  (`libavcodec/packet.h`, the `stream_index` field beside
  `data`/`size`). It is P19's shape (sequential-number identity)
  applied as a *cross-reference key* between two record types,
  not just as one record's name. Reported as a candidate rather
  than folded into P19 because the coordinator may judge the
  cross-reference use a distinct pattern. **Field disposition:**
  a packet names its stream by the stream record's 256-bit
  address; the stream record carries a 1-based position, with
  stock's 0-based index kept as data (`stock_stream_index`).

## Ported surface (evidence → field)

| FFmpeg source | Field |
|---|---|
| `libavformat/avformat.h` — AVInputFormat/AVOutputFormat (avformat.h:528/567), AVStream (:770, time_base :809), AVFormatContext (:1403, nb_streams :1459) | `core.py`: `register_format`, `land_stream`, `land_container` — records by address |
| `libavcodec/avcodec.h` — AVCodec model, AVCodecContext time_base (:547), send/receive model (:2407/2434) as documented surface only; `libavcodec/codec.h`, `codec_id.h` | `core.py`: `register_codec` (a record describing a codec; the send/receive machinery is codec internals and is omitted) |
| `libavcodec/packet.h` — AVPacket (:587; pts :603, dts :609, data :610, size :611). (Task named `libavutil/packet.h`; at this HEAD the header is `libavcodec/packet.h`.) | `core.py`: `land_packet` / `resolve_packet` / `packet_pts_seconds` |
| `libavutil/frame.h` — AVFrame (data[] :500, linesize[] :524, width/height :551, nb_samples :559, pts :581) | `core.py`: `land_frame` / `resolve_frame` (plane lengths in the record) |
| `libavutil/rational.c` + `rational.h` inlines (av_reduce, av_add/sub/mul/div_q, av_cmp_q, av_d2q, av_nearer_q, av_find_nearest_q_idx, av_gcd_q) | `core.py` AVRational section, ported line-for-line where the algorithm is the substance |
| `libavutil/mathematics.c` — av_rescale_rnd / av_rescale / av_rescale_q(_rnd) / av_compare_ts; `mathematics.h` rounding enum + doc examples | `core.py` rescaling section |
| `libavutil/crc.c` + `crc.h` — the eight DECLARE_CRC_INIT_TABLE_ONCE tables, av_crc_init generation, av_crc update | `core.py` CRC section (`crc_table`, `av_crc`, `crc32_ieee_le`, `payload_crc32`) |

## Omitted by name (headline)

Every codec implementation (MPEG, H.26x, AV1/VPx, and all other
codec trees in libavcodec), the filter graph's DSP and libavfilter
beyond its model, libswscale, libswresample, all assembly, all
hwaccel, the demuxer/muxer implementations, libavdevice, and
fftools — full list with sizes in `ffmpeg-field/README.md`.
