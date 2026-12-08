"""FFmpeg public-API surface, field-converted — plus the portable
libavutil math core, ported for real.

SCOPE, stated up front (see ../README.md): this is the HEADERS/API
SURFACE of libavformat / libavcodec / libavutil — the model the
public headers document (libavformat/avformat.h, libavcodec/avcodec.h,
libavcodec/packet.h, libavutil/frame.h) — re-expressed as field
payloads, plus the portable math of libavutil (AVRational arithmetic
from rational.c, av_rescale* from mathematics.c, CRC table generation
and update from crc.c). No codec is implemented here; no media is
decoded or encoded. Codec internals are the named scope boundary.

THE STOCK MODEL, and its zero. In stock FFmpeg the API surface is
built on pointer structs and zero:

- The registries are NULL-terminated arrays of pointers.
  libavformat/allformats.c iterates muxer_list/demuxer_list by
  `sizeof(list)/sizeof(list[0]) - 1` — the last slot is the NULL
  terminator — and av_demuxer_iterate()/av_muxer_iterate() return
  NULL at the end; libavcodec/allcodecs.c's av_codec_iterate()
  does the same over codec_list (its ossfuzz fallback list is
  literally {NULL, NULL, NULL}), and find-by-name returns NULL
  when nothing matches.
- AVFrame is born zeroed: libavutil/frame.c's frame alloc path
  runs `memset(frame, 0, sizeof(*frame))`, and av_frame_unref()
  "clears" a frame back toward that zeroed state (frame.h: fields
  are "set to NULL when the frame is cleared by av_frame_unref()").
  av_mallocz (libavutil/mem.c:362-366) is av_malloc + memset(ptr,0).
- AVPacket (libavcodec/packet.h:587) is a buf pointer + raw
  `uint8_t *data` + `int size`: the payload's extent lives in a
  separate field the caller must keep in step, and an "empty"
  packet is data == NULL / size == 0.
- "No timestamp" is a magic resting value: AV_NOPTS_VALUE is
  INT64_MIN (libavutil/avutil.h:247), a value that is also a legal
  int64, distinguished only by convention.
- A stream is found by its 0-based index (AVPacket.stream_index,
  AVStream.index): position counted from zero.

THE FIELD MODEL. None of that exists here:

- A format, codec, stream, packet, frame or container is ONE
  landed payload: a header record (JSON: format, kind, and the
  record's fields — lengths, time_base as a rational pair,
  plane lengths for frames) followed by the payload bytes (packet
  data, frame planes), at one dynamic 256-bit field address.
  Lengths live in the header record and in the registry entry,
  never in a terminator or a side field that can disagree.
- The registry model becomes ADDRESS RECORDS: registering a
  format or codec lands its record; finding one by name scans the
  address space for a record of that kind and name and returns
  its ADDRESS. A search that finds nothing returns host-language
  None — no null pointer, no NULL-terminated list; the space's
  address list is the registry, and it ends because it ends.
- A packet/frame is resolved by address, whole. There is no empty
  packet resting state: a packet payload always carries its data
  (at least 1 byte — zero-length payloads are refused, as in the
  other wave 6-8 builds) and its header.
- "No timestamp" is absence: pts/dts fields hold a Python int or
  None. AV_NOPTS_VALUE is exposed below only as a data constant
  for reading stock values; the field API never lands it as a
  state.
- Streams are addressed, not indexed from zero: a stream record
  carries its 1-based position inside its container (positions
  start at 1 — zero does not exist), and a packet names its
  stream by the stream record's ADDRESS, not by an index.
  (Stock's 0-based stream_index is recorded in the header as
  data, `stock_stream_index`, for anyone translating.)

All state lives in the field address space (field layer v2: phi
walk, dynamic 256-bit addressing, wave carrier, coherence vs
0.5618); this module operates on resolved payloads only.
"""
from __future__ import annotations

import json
import math

from .field_layer import default_space

_HEADER = "ffmpeg-field/1"

# Stock's "no timestamp" resting value (libavutil/avutil.h:247),
# exposed as DATA for translating stock values only. The field API
# represents a missing timestamp as None, never as this value.
AV_NOPTS_VALUE = -(1 << 63)
INT_MAX = (1 << 31) - 1
INT64_MIN = -(1 << 63)
INT64_MAX = (1 << 63) - 1


# ------------------------------------------------------------------ payloads
def _encode(record: dict, body: bytes = b"") -> bytes:
    rec = dict(record)
    rec["format"] = _HEADER
    rec["body_length"] = len(body)
    header = json.dumps(rec, sort_keys=True).encode("utf-8")
    return header + b"\n" + bytes(body)


def _decode(payload: bytes):
    head, sep, body = payload.partition(b"\n")
    if not sep:
        raise ValueError("payload has no header record")
    rec = json.loads(head.decode("utf-8"))
    if rec.get("format") != _HEADER:
        raise ValueError("not an ffmpeg-field payload")
    if rec["body_length"] != len(body):
        raise ValueError("header body_length disagrees with landed payload")
    return rec, body


def _land(name: str, record: dict, body: bytes = b"", space=None) -> str:
    space = space or default_space()
    return space.land(name, _encode(record, body))


def _resolve(address: str, space=None):
    space = space or default_space()
    return _decode(space.resolve(address))


def resolve_record(address: str, space=None) -> dict:
    """The header record of any ffmpeg-field payload."""
    rec, _ = _resolve(address, space=space)
    return rec


def _q(pair) -> list:
    """A rational as a [num, den] pair for a header record."""
    num, den = int(pair[0]), int(pair[1])
    if den == 0:
        raise ValueError("a time_base / rational record needs a nonzero denominator")
    return [num, den]


# ------------------------------------------------------------- registry model
# Stock: NULL-terminated arrays of AVInputFormat/AVOutputFormat/
# AVCodec pointers, iterated until NULL, searched by name, NULL on
# absence. Field: each registration is an address record; lookup
# returns an address or None.

def register_format(name: str, roles, long_name: str = "",
                    extensions=(), mime_type: str = "", space=None) -> str:
    """Land a format record (the AVInputFormat/AVOutputFormat model:
    name, long_name, extensions, mime type, demuxer/muxer roles)."""
    roles = sorted(set(roles))
    if not roles or not set(roles) <= {"demuxer", "muxer"}:
        raise ValueError("roles must be a non-empty subset of {demuxer, muxer}")
    return _land(f"format:{name}", {
        "kind": "format", "name": name, "long_name": long_name,
        "roles": roles, "extensions": sorted(extensions),
        "mime_type": mime_type,
    }, space=space)


def register_codec(name: str, codec_id: str, media_type: str,
                   direction: str, long_name: str = "", space=None) -> str:
    """Land a codec record (the AVCodec model: name, id, type,
    encoder/decoder direction). The record is the API surface's
    description of a codec — no codec implementation exists here."""
    if direction not in ("encoder", "decoder"):
        raise ValueError("direction must be 'encoder' or 'decoder'")
    if media_type not in ("video", "audio", "subtitle", "data", "attachment"):
        raise ValueError("unknown media_type")
    return _land(f"codec:{name}", {
        "kind": "codec", "name": name, "codec_id": codec_id,
        "media_type": media_type, "direction": direction,
        "long_name": long_name,
    }, space=space)


def _find(kind: str, name: str, space=None):
    space = space or default_space()
    for address in space.addresses():
        try:
            rec, _ = _decode(space.resolve(address))
        except Exception:
            continue  # not an ffmpeg-field payload (e.g. a waveform landing)
        if rec.get("kind") == kind and rec.get("name") == name:
            return address
    return None


def find_format(name: str, space=None):
    """Address of the format record named `name`, or None.
    Stock returns NULL; there is no null here."""
    return _find("format", name, space=space)


def find_codec(name: str, space=None):
    """Address of the codec record named `name`, or None."""
    return _find("codec", name, space=space)


def registry_records(kind: str = None, space=None) -> list:
    """All registry records (formats/codecs) as (address, record)."""
    space = space or default_space()
    out = []
    for address in space.addresses():
        try:
            rec, _ = _decode(space.resolve(address))
        except Exception:
            continue
        if rec.get("kind") in ("format", "codec") and (kind is None or rec["kind"] == kind):
            out.append((address, rec))
    return out


# ------------------------------------------------------------ streams/containers
def land_stream(name: str, codec_address: str, time_base,
                media_type: str, position: int, space=None) -> str:
    """Land a stream record (the AVStream model): codec by ADDRESS
    (stock points at an AVCodecParameters / codec context), a
    time_base rational, and a 1-based position in its container.
    Stock's 0-based index is kept as data (`stock_stream_index`)."""
    if int(position) < 1:
        raise ValueError("positions start at 1: zero does not exist")
    crec = resolve_record(codec_address, space=space)
    if crec.get("kind") != "codec":
        raise ValueError("codec_address does not resolve to a codec record")
    return _land(f"stream:{name}", {
        "kind": "stream", "name": name, "codec_address": codec_address,
        "media_type": media_type, "time_base": _q(time_base),
        "position": int(position), "stock_stream_index": int(position) - 1,
    }, space=space)


def land_container(name: str, format_address: str, stream_addresses,
                   duration_us=None, space=None) -> str:
    """Land a container record (the AVFormatContext model): format
    by address, streams by address list, duration in microseconds
    or None (stock: AV_NOPTS_VALUE-style sentinels / 0)."""
    frec = resolve_record(format_address, space=space)
    if frec.get("kind") != "format":
        raise ValueError("format_address does not resolve to a format record")
    streams = list(stream_addresses)
    if not streams:
        raise ValueError("a container record holds at least 1 stream")
    for s in streams:
        if resolve_record(s, space=space).get("kind") != "stream":
            raise ValueError("stream_addresses must all resolve to stream records")
    return _land(f"container:{name}", {
        "kind": "container", "name": name,
        "format_address": format_address, "stream_addresses": streams,
        "nb_streams": len(streams),
        "duration_us": None if duration_us is None else int(duration_us),
    }, space=space)


# ------------------------------------------------------------------ packets
def land_packet(name: str, data, stream_address: str, time_base,
                pts=None, dts=None, duration=None, flags=(),
                space=None) -> str:
    """Land a packet (the AVPacket model of libavcodec/packet.h):
    header record (stream by address, time_base, pts/dts/duration
    as ints or None, flag names) + the data bytes as the body.
    Stock keeps data/size as separate fields that can disagree and
    an empty packet as data==NULL; here the record's body_length
    IS the size, and a packet always carries at least 1 byte."""
    data = bytes(data)
    if len(data) < 1:
        raise ValueError("a packet payload carries at least 1 byte")
    srec = resolve_record(stream_address, space=space)
    if srec.get("kind") != "stream":
        raise ValueError("stream_address does not resolve to a stream record")
    return _land(f"packet:{name}", {
        "kind": "packet", "name": name, "stream_address": stream_address,
        "time_base": _q(time_base),
        "pts": None if pts is None else int(pts),
        "dts": None if dts is None else int(dts),
        "duration": None if duration is None else int(duration),
        "flags": sorted(flags),
    }, body=data, space=space)


def resolve_packet(address: str, space=None):
    """(record, data) for a packet address. `record['body_length']`
    is the packet size — from the record, never a side field."""
    rec, body = _resolve(address, space=space)
    if rec.get("kind") != "packet":
        raise ValueError("address does not resolve to a packet")
    return rec, body


def packet_pts_seconds(address: str, space=None):
    """pts in seconds via the ported rescale/rational math, or None
    when the packet carries no timestamp (absence, not a sentinel)."""
    rec, _ = resolve_packet(address, space=space)
    if rec["pts"] is None:
        return None
    num, den = rec["time_base"]
    return av_q2d(av_mul_q((rec["pts"], 1), (num, den)))


# ------------------------------------------------------------------- frames
def land_frame(name: str, planes, time_base, media_type: str = "video",
               width=None, height=None, format_name: str = "",
               nb_samples=None, pts=None, sample_aspect_ratio=(1, 1),
               space=None) -> str:
    """Land a frame (the AVFrame model of libavutil/frame.h):
    header record (geometry/format/pts/time_base, PLANE LENGTHS)
    + the concatenated plane bytes as the body. Stock AVFrame is a
    zeroed struct of pointers into separately allocated buffers
    (data[]/extended_data/linesize[]); here the frame is one whole:
    planes are recovered by slicing the body at the recorded
    lengths. A frame is born as its payload — there is no zeroed
    resting frame and no av_frame_unref clearing it back to one."""
    planes = [bytes(p) for p in planes]
    if not planes or any(len(p) < 1 for p in planes):
        raise ValueError("a frame carries at least 1 plane of at least 1 byte")
    if media_type == "video" and (not width or not height):
        raise ValueError("a video frame record needs width and height (>= 1)")
    if media_type == "audio" and not nb_samples:
        raise ValueError("an audio frame record needs nb_samples (>= 1)")
    body = b"".join(planes)
    return _land(f"frame:{name}", {
        "kind": "frame", "name": name, "media_type": media_type,
        "width": None if width is None else int(width),
        "height": None if height is None else int(height),
        "nb_samples": None if nb_samples is None else int(nb_samples),
        "format_name": format_name, "time_base": _q(time_base),
        "pts": None if pts is None else int(pts),
        "sample_aspect_ratio": _q(sample_aspect_ratio),
        "plane_lengths": [len(p) for p in planes],
    }, body=body, space=space)


def resolve_frame(address: str, space=None):
    """(record, [plane bytes, ...]) for a frame address."""
    rec, body = _resolve(address, space=space)
    if rec.get("kind") != "frame":
        raise ValueError("address does not resolve to a frame")
    planes, off = [], 0
    for n in rec["plane_lengths"]:
        planes.append(body[off:off + n])
        off += n
    if off != len(body):
        raise ValueError("plane lengths disagree with the landed body")
    return rec, planes


# ============================================================ AVRational math
# Ported for real from libavutil/rational.c (and the inline
# av_cmp_q / av_make_q / av_inv_q / av_q2d of rational.h). A rational
# is a (num, den) pair of Python ints; Python's unbounded ints stand
# in for C's int64 intermediates, so the continued-fraction
# av_reduce below is the stock algorithm without its overflow
# guards. Rationals are ratio math — Chris's foundation — and are
# treated with care: every operation reduces through av_reduce with
# stock's INT_MAX bound, exactly as rational.c does.
#
# Zero, honestly: a rational DATA value may be 0/1 (the number zero
# as data, like musl-field's FP_ZERO classification). What does not
# exist here is zero as a STATE: no null registry, no zeroed frame,
# no sentinel timestamp. av_d2q's stock {0,0} for NaN is ported as
# data and flagged where it is returned.

def av_gcd(a: int, b: int) -> int:
    """libavutil/mathematics.c av_gcd (Euclid form): gcd of |a|,|b|,
    with av_gcd(0, b) == |b| and av_gcd(a, 0) == |a|."""
    a, b = abs(int(a)), abs(int(b))
    while b:
        a, b = b, a % b
    return a


def av_reduce(num: int, den: int, max_: int):
    """rational.c av_reduce, line for line (continued fractions).

    Returns (dst_num, dst_den, exact) with |dst_num|,|dst_den| <= max;
    exact is 1 when the reduction is exact (stock returns den == 0
    at the end of the walk)."""
    a0_num, a0_den = 0, 1
    a1_num, a1_den = 1, 0
    sign = (num < 0) ^ (den < 0)
    gcd = av_gcd(num, den)
    if gcd:
        num = abs(num) // gcd
        den = abs(den) // gcd
    if num <= max_ and den <= max_:
        a1_num, a1_den = num, den
        den = 0
    while den:
        x = num // den
        next_den = num - den * x
        a2_num = x * a1_num + a0_num
        a2_den = x * a1_den + a0_den
        if a2_num > max_ or a2_den > max_:
            if a1_num:
                x = (max_ - a0_num) // a1_num
            if a1_den:
                x = min(x, (max_ - a0_den) // a1_den)
            if den * (2 * x * a1_den + a0_den) > num * a1_den:
                a1_num = x * a1_num + a0_num
                a1_den = x * a1_den + a0_den
            break
        a0_num, a0_den = a1_num, a1_den
        a1_num, a1_den = a2_num, a2_den
        num, den = den, next_den
    return (-a1_num if sign else a1_num), a1_den, (1 if den == 0 else 0)


def av_make_q(num: int, den: int):
    """rational.h av_make_q: the pair, unreduced."""
    return (int(num), int(den))


def av_mul_q(b, c):
    n, d, _ = av_reduce(b[0] * c[0], b[1] * c[1], INT_MAX)
    return (n, d)


def av_div_q(b, c):
    return av_mul_q(b, (c[1], c[0]))


def av_add_q(b, c):
    n, d, _ = av_reduce(b[0] * c[1] + c[0] * b[1], b[1] * c[1], INT_MAX)
    return (n, d)


def av_sub_q(b, c):
    n, d, _ = av_reduce(b[0] * c[1] - c[0] * b[1], b[1] * c[1], INT_MAX)
    return (n, d)


def av_inv_q(q):
    return (q[1], q[0])


def av_cmp_q(a, b) -> int:
    """rational.h av_cmp_q: -1 / 0 / 1; INT_MIN when a value is the
    0/0 form (stock's undefined-rational sentinel, as data)."""
    tmp = a[0] * b[1] - b[0] * a[1]
    if tmp:
        # stock: ((tmp ^ a.den ^ b.den) >> 63) | 1 — in Python's
        # sign-extended ints the XOR's sign is the parity of the
        # three signs, which is exactly what stock's shift reads.
        return -1 if (tmp ^ a[1] ^ b[1]) < 0 else 1
    if b[1] and a[1]:
        return 0
    if a[0] and b[0]:
        return (a[0] >> 31) - (b[0] >> 31)
    return -(1 << 31)  # INT_MIN, stock's return for a 0/0 operand


def av_q2d(a) -> float:
    return a[0] / float(a[1])


def av_d2q(d: float, max_: int):
    """rational.c av_d2q. NaN returns stock's (0, 0) pair — a stock
    DATA sentinel, ported as-is and named here; |d| beyond
    INT_MAX + 3 returns (±1, 0) as stock does."""
    if math.isnan(d):
        return (0, 0)
    if abs(d) > INT_MAX + 3:
        return (-1 if d < 0 else 1, 0)
    _, exponent = math.frexp(d)
    exponent = max(exponent - 1, 0)
    den = 1 << (62 - exponent)
    n, dd, _ = av_reduce(math.floor(d * den + 0.5), den, max_)
    return (n, dd)


def av_nearer_q(q, q1, q2) -> int:
    """rational.c av_nearer_q: 1 if q1 is nearer q, -1 if q2, 0 tie."""
    a = q1[0] * q2[1] + q2[0] * q1[1]
    b = 2 * q1[1] * q2[1]
    x_up = av_rescale_rnd(a, q[1], b, AV_ROUND_UP)
    x_down = av_rescale_rnd(a, q[1], b, AV_ROUND_DOWN)
    return ((1 if x_up > q[0] else 0) - (1 if x_down < q[0] else 0)) * av_cmp_q(q2, q1)


def av_find_nearest_q_idx(q, q_list) -> int:
    """rational.c av_find_nearest_q_idx. Stock's list is terminated
    by a {0, 0} pair — the zero pair as an end marker; the field
    form takes an explicit list and uses its length."""
    nearest = 0
    for i in range(1, len(q_list)):
        if av_nearer_q(q, q_list[i], q_list[nearest]) > 0:
            nearest = i
    return nearest


def av_gcd_q(a, b, max_den: int, default):
    """rational.c av_gcd_q."""
    gcd = av_gcd(a[1], b[1])
    lcm = (a[1] // gcd) * b[1]
    if lcm < max_den:
        return av_make_q(av_gcd(a[0], b[0]), lcm)
    return default


# ============================================================ rescaling math
# Ported from libavutil/mathematics.c: av_rescale_rnd / av_rescale /
# av_rescale_q_rnd / av_rescale_q / av_compare_ts. Stock computes
# (a * b + r) / c in 64-bit pieces with a long-division fallback;
# Python's unbounded ints compute the same value directly, so the
# port keeps stock's rounding-mode semantics exactly (including the
# negative-a flip: rnd ^ ((rnd >> 1) & 1) swaps up/down) and drops
# only the overflow machinery. c <= 0 or b < 0 returns INT64_MIN,
# stock's error value, as data.

AV_ROUND_ZERO = 0        # toward zero
AV_ROUND_INF = 1         # away from zero
AV_ROUND_DOWN = 2        # toward -infinity
AV_ROUND_UP = 3          # toward +infinity
AV_ROUND_NEAR_INF = 5    # nearest, halfway away from zero
AV_ROUND_PASS_MINMAX = 8192


def av_rescale_rnd(a: int, b: int, c: int, rnd: int) -> int:
    a, b, c = int(a), int(b), int(c)
    mode = rnd & ~AV_ROUND_PASS_MINMAX
    if c <= 0 or b < 0 or mode > 5 or mode == 4:
        return INT64_MIN
    if rnd & AV_ROUND_PASS_MINMAX:
        if a == INT64_MIN or a == INT64_MAX:
            return a
        rnd -= AV_ROUND_PASS_MINMAX
        mode = rnd
    if a < 0:
        return -av_rescale_rnd(-max(a, -INT64_MAX), b, c, rnd ^ ((rnd >> 1) & 1))
    if mode == AV_ROUND_NEAR_INF:
        r = c // 2
    elif mode & 1:
        r = c - 1
    else:
        r = 0
    return (a * b + r) // c


def av_rescale(a: int, b: int, c: int) -> int:
    return av_rescale_rnd(a, b, c, AV_ROUND_NEAR_INF)


def av_rescale_q_rnd(a: int, bq, cq, rnd: int) -> int:
    b = bq[0] * cq[1]
    c = cq[0] * bq[1]
    return av_rescale_rnd(a, b, c, rnd)


def av_rescale_q(a: int, bq, cq) -> int:
    """av_rescale_q-style timestamp conversion: a in units of bq,
    returned in units of cq, rounded to nearest (NEAR_INF)."""
    return av_rescale_q_rnd(a, bq, cq, AV_ROUND_NEAR_INF)


def av_compare_ts(ts_a: int, tb_a, ts_b: int, tb_b) -> int:
    """mathematics.c av_compare_ts: -1 / 0 / 1 comparing two
    timestamps in different time bases, without floating point."""
    a = tb_a[0] * tb_b[1]
    b = tb_b[0] * tb_a[1]
    if abs(ts_a) <= INT_MAX and a <= INT_MAX and abs(ts_b) <= INT_MAX and b <= INT_MAX:
        return (1 if ts_a * a > ts_b * b else 0) - (1 if ts_a * a < ts_b * b else 0)
    if av_rescale_rnd(ts_a, a, b, AV_ROUND_DOWN) < ts_b:
        return -1
    if av_rescale_rnd(ts_b, b, a, AV_ROUND_DOWN) < ts_a:
        return 1
    return 0


# ==================================================================== CRC
# Ported from libavutil/crc.c: av_crc_init's table generation and
# av_crc's byte-at-a-time update, for the standard tables crc.c
# declares (DECLARE_CRC_INIT_TABLE_ONCE). Two forms, as in stock:
#   le=1 — reflected: table[i] walks i right through the reflected
#          polynomial (crc.c's le branch, line for line);
#   le=0 — big-endian: the standard MSB-first walk of poly.
# (Stock's be branch stores the table byte-swapped for its internal
# little-endian update loop; the table VALUES are the same CRC —
# the port stores them in the natural MSB form and updates MSB-first.
# av_crc itself applies no final xor, as in stock: callers pass the
# initial crc and complement themselves where the standard requires.)

_CRC_DEFS = {
    # name: (le, bits, poly) — exactly crc.c's DECLARE lines
    "AV_CRC_8_ATM": (0, 8, 0x07),
    "AV_CRC_8_EBU": (0, 8, 0x1D),
    "AV_CRC_16_ANSI": (0, 16, 0x8005),
    "AV_CRC_16_CCITT": (0, 16, 0x1021),
    "AV_CRC_24_IEEE": (0, 24, 0x864CFB),
    "AV_CRC_32_IEEE": (0, 32, 0x04C11DB7),
    "AV_CRC_32_IEEE_LE": (1, 32, 0xEDB88320),
    "AV_CRC_16_ANSI_LE": (1, 16, 0xA001),
}
_CRC_TABLES: dict = {}


def crc_table(crc_id: str) -> list:
    """av_crc_get_table: the 256-entry table for a standard CRC,
    generated by av_crc_init's algorithm (cached per process)."""
    if crc_id in _CRC_TABLES:
        return _CRC_TABLES[crc_id]
    le, bits, poly = _CRC_DEFS[crc_id]
    mask = (1 << bits) - 1
    table = []
    for i in range(256):
        if le:
            c = i
            for _ in range(8):
                c = (c >> 1) ^ (poly & (-(c & 1) & 0xFFFFFFFF))
                c &= 0xFFFFFFFF
            table.append(c & mask)
        else:
            c = i << (bits - 8)
            for _ in range(8):
                c = ((c << 1) ^ poly) & mask if c & (1 << (bits - 1)) else (c << 1) & mask
            table.append(c)
    _CRC_TABLES[crc_id] = table
    return table


def av_crc(crc_id: str, crc: int, data) -> int:
    """av_crc: update `crc` over `data` with a standard table.
    No final xor (stock semantics)."""
    le, bits, _ = _CRC_DEFS[crc_id]
    table = crc_table(crc_id)
    mask = (1 << bits) - 1
    crc &= mask
    if le:
        for byte in bytes(data):
            crc = table[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    else:
        shift = bits - 8
        for byte in bytes(data):
            crc = table[((crc >> shift) ^ byte) & 0xFF] ^ ((crc << 8) & mask)
    return crc & mask


def crc32_ieee_le(data) -> int:
    """The standard CRC-32 (ISO-HDLC) over data, built from
    AV_CRC_32_IEEE_LE: start 0xFFFFFFFF, final xor 0xFFFFFFFF.
    Published check value: crc32(b"123456789") == 0xCBF43926."""
    return av_crc("AV_CRC_32_IEEE_LE", 0xFFFFFFFF, data) ^ 0xFFFFFFFF


def payload_crc32(address: str, space=None) -> int:
    """CRC-32 of a resolved packet/frame body — the surface's own
    integrity value over landed payloads (distinct from the field
    layer's carrier-shape coherence, which is also checked)."""
    rec, body = _resolve(address, space=space)
    if rec.get("kind") not in ("packet", "frame"):
        raise ValueError("crc32 is defined here over packet/frame payloads")
    return crc32_ieee_le(body)
