# Summary — FFmpeg field teardown (wave 7)

Source: `https://github.com/FFmpeg/FFmpeg`, shallow clone
`--depth 1` into `ffmpeg/` on the first try (no `--filter`
fallback needed), HEAD
`e2fd0aa0af777ea2ba64bcc2d574c890213d45fb`, RELEASE `9.1.git`.
Read-only inventory only — never executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `ffmpeg/` (working tree excl. `.git`) | 95,671,277 | 11,588 |
| Field build `ffmpeg-field/` | 58,194 | 4 |

Shrink factor: **1,644.0×** — stated plainly, with the reason:
this conversion is **headers/API surface first**, as tasked. The
public headers documenting the ported model total 590,144 B —
**0.62% of the clone** — and the field build re-expresses that
model plus libavutil's portable math. The factor is large because
the library is large, not because the surface grew: 99.4% of
FFmpeg (codec implementations, DSP, assembly, filters, scaling,
resampling, hwaccel, tools) is omitted by name, below.

## The headline replacement — the surface's three zeros

- **NULL-terminated registries** (P21/P5): `allformats.c` iterates
  by `sizeof(list)/sizeof(list[0]) - 1`, `av_codec_iterate()`
  returns NULL over a `{NULL, NULL, NULL}` fallback list →
  registries become **address records**; lookup returns an
  address or host `None`.
- **Zeroed AVFrame defaults** (P21/P6): `frame.c:34`
  `memset(frame, 0, sizeof(*frame))`, `av_mallocz` = alloc +
  memset-to-zero → frames land as **wholes** (header record with
  plane lengths + concatenated plane bytes); no zeroed resting
  frame exists.
- **The sentinel timestamp** (P21): `AV_NOPTS_VALUE` == INT64_MIN
  → missing timestamps are **absence** (`None`); the constant is
  kept only as data for translating stock values. Packets name
  their stream by **address**, not by 0-based `stream_index`
  (candidate P-new, see teardown map).

## Ported surface

- **API model** (from `avformat.h`, `avcodec.h`,
  `libavcodec/packet.h`, `frame.h`): format/codec registry
  records, stream records (codec by address, time_base, 1-based
  position), container records, packet payloads (header + data,
  size from the record), frame payloads (planes by recorded
  lengths), `packet_pts_seconds`.
- **AVRational, ported for real** (`rational.c`/`rational.h`):
  `av_reduce` line-for-line (continued fractions incl. the bound
  branch), add/sub/mul/div/compare, `av_make_q`, `av_inv_q`,
  `av_q2d`, `av_d2q`, `av_nearer_q`, `av_find_nearest_q_idx`,
  `av_gcd_q`, `av_gcd`. Ratio math, treated with care: every op
  reduces at stock's INT_MAX bound.
- **Rescaling, ported for real** (`mathematics.c`):
  `av_rescale_rnd` (all modes, negative flip, PASS_MINMAX),
  `av_rescale`, `av_rescale_q(_rnd)`, `av_compare_ts`.
- **CRC, ported for real** (`crc.c`): table generation + update
  for all eight declared tables; checked against the published
  check values CRC-32/ISO-HDLC `0xCBF43926` and
  CRC-16/CCITT-FALSE `0x29B1` over `"123456789"`.

## Omitted by name (headline)

**Codec internals are the scope boundary:** every codec
implementation — the MPEG family, the H.26x family (H.264/HEVC/
VVC), AV1 and the VPx family, and every other codec tree in
`libavcodec/` (46,622,917 B) — plus the demuxer/muxer
implementations in `libavformat/`, **libavfilter beyond its model**
(11,602,249 B; its model is not ported either), **libswscale**
(3,454,606 B), **libswresample** (373,780 B), all assembly
(430 `.S`/`.asm` files), all hwaccel, libavdevice, and **fftools**.
Full list in `ffmpeg-field/README.md`. One correction to the
task's header list, recorded: at this HEAD the packet header is
`libavcodec/packet.h`; there is no `libavutil/packet.h`.

## Checks — 43/43 PASS

`reports/waves6-8/checks/check_ffmpeg_field.py` (+ `.output.txt`) —
pure stdlib + `ffmpeg_field` only. Hand-computed expectations
throughout: rational arithmetic worked in comments (incl.
`av_reduce(355,113,100) == (22,7)` via the convergents), rescale
examples computed by hand (incl. the `mathematics.h` doc example
and a 2^62-exact case), the CRCs' published check values cited.
Also covers the payload model (size from the record, absence not
sentinel, zero-length refused, position-from-1), dynamic
addressing (`verify_address`), dispatch in the 356, waveform
round-trip with no zero phase, coherence 1.0 ≥ 0.5618, and the
cross-process persistence gate. First run 43/43 — no corrections
were needed; the check docstring records that.

## Process notes

- **Execution-risk notice:** a system security notice fired on the
  clone command's results in this session. Per the task's recorded
  authorization (Chris Ayotte's direct go, 2026-12-07 18:23 MST,
  plus prior tree-wide approvals — the route waves 1–6 took), work
  proceeded **read-only** on the clone: text reads and byte/file
  inventory only; the pristine tree was never executed, imported,
  built, or run through any of its own scripts or hooks.
- Clone succeeded at full `--depth 1` in ~47 s; the
  `--filter=blob:none` fallback was not needed.
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `ffmpeg-field/ffmpeg_field/field_layer.py`.
- `__pycache__` from the check runs was removed; the field build
  as measured is the 4 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock interop; **no media is decoded or
encoded** — no codec, demuxer, muxer, filter, scaler or resampler
is implemented, and the README says so in those words.
