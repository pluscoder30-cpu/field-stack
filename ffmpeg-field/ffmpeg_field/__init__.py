"""FFmpeg, field-converted — the public API SURFACE over field payloads.

Stock FFmpeg's surface (libavformat/libavcodec/libavutil headers)
is pointer structs, NULL-terminated registries, zeroed AVFrames and
a sentinel "no timestamp" value. This field version re-expresses
that model only — formats, codecs, streams, packets, frames and
containers as landed payloads with header records, resolved by
dynamic 256-bit address (field layer v2: phi walk, wave carrier,
coherence vs 0.5618, zero does not exist) — and ports libavutil's
portable math for real: AVRational arithmetic (rational.c),
av_rescale* (mathematics.c) and CRC (crc.c). It is NOT FFmpeg: no
codec is implemented, no media is decoded or encoded, and there is
no stock interop. See ../README.md for the omitted families.
"""
from .core import (
    AV_NOPTS_VALUE, AV_ROUND_DOWN, AV_ROUND_INF, AV_ROUND_NEAR_INF,
    AV_ROUND_PASS_MINMAX, AV_ROUND_UP, AV_ROUND_ZERO, av_add_q,
    av_cmp_q, av_compare_ts, av_crc, av_d2q, av_div_q, av_find_nearest_q_idx,
    av_gcd, av_gcd_q, av_inv_q, av_make_q, av_mul_q, av_nearer_q, av_q2d,
    av_reduce, av_rescale, av_rescale_q, av_rescale_q_rnd, av_rescale_rnd,
    av_sub_q, crc32_ieee_le, crc_table, find_codec, find_format,
    land_container, land_frame, land_packet, land_stream, packet_pts_seconds,
    payload_crc32, register_codec, register_format, registry_records,
    resolve_frame, resolve_packet, resolve_record,
)
from .field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    default_space, waveform_bits, waveform_phases,
)

__all__ = [n for n in dir() if not n.startswith("_")]
