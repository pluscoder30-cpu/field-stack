"""Wave 7 runnable checks — ffmpeg-field.

Runs the FIELD package only (never imports, executes or builds the
pristine FFmpeg clone; pure Python stdlib + ffmpeg_field only).
Every expected value is hand-computed in the comments, or is a
published check value cited where used.

Corrections record: none — first run was 43/43 PASS, no field-code
fixes and no expectation changes were needed.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="ffmpeg-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ffmpeg-field"))

import ffmpeg_field as f
from ffmpeg_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, waveform_bits,
)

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


sp = default_space()
IMAX = (1 << 31) - 1

# --- AVRational: hand-worked -------------------------------------------------
# av_reduce(6, 8): gcd 2 -> 3/4, fits, exact.
check("av_reduce 6/8 == (3,4,exact)", f.av_reduce(6, 8, IMAX) == (3, 4, 1))
# av_reduce(355, 113, max=100): convergents of 355/113 are 3/1, 22/7,
# 355/113; 355/113 breaks the bound (den 113 > 100) and the bound
# branch keeps 22/7 (den*(2*x*a1.den + a0.den) = 57 is NOT > 16*7=112),
# so the result is (22, 7) and not exact.
check("av_reduce 355/113 max=100 == (22,7,inexact)",
      f.av_reduce(355, 113, 100) == (22, 7, 0))
# add: 1/2 + 1/3 = (1*3 + 1*2) / (2*3) = 5/6. sub: (3 - 2)/6 = 1/6.
check("av_add_q 1/2+1/3 == 5/6", f.av_add_q((1, 2), (1, 3)) == (5, 6))
check("av_sub_q 1/2-1/3 == 1/6", f.av_sub_q((1, 2), (1, 3)) == (1, 6))
# mul: 2/3 * 3/4 = 6/12 -> 1/2. div: 1/2 / 3/4 = 1/2 * 4/3 = 4/6 -> 2/3.
check("av_mul_q 2/3*3/4 == 1/2", f.av_mul_q((2, 3), (3, 4)) == (1, 2))
check("av_div_q (1/2)/(3/4) == 2/3", f.av_div_q((1, 2), (3, 4)) == (2, 3))
# cmp: 1/2 vs 2/3: cross 1*3 - 2*2 = -1 -> -1.
# 22/7 vs 355/113: 22*113 - 355*7 = 2486 - 2485 = +1 -> 1 (22/7 is larger).
check("av_cmp_q signs", f.av_cmp_q((1, 2), (2, 3)) == -1
      and f.av_cmp_q((22, 7), (355, 113)) == 1
      and f.av_cmp_q((2, 4), (1, 2)) == 0)
check("av_inv_q / av_q2d", f.av_inv_q((3, 4)) == (4, 3) and f.av_q2d((1, 4)) == 0.25)
# d2q(0.5): frexp gives exponent 0 after the -1/max walk, den = 2^62,
# floor(0.5 * 2^62 + 0.5) = 2^61, reduce -> 1/2. d2q(1.5) -> 3/2 the same way.
check("av_d2q 0.5 == 1/2, 1.5 == 3/2",
      f.av_d2q(0.5, IMAX) == (1, 2) and f.av_d2q(1.5, IMAX) == (3, 2))
# gcd_q: dens 6 and 10 -> gcd 2, lcm = 6/2*10 = 30 < 1000 -> (gcd(1,1), 30).
check("av_gcd_q (1/6,1/10) == 1/30",
      f.av_gcd_q((1, 6), (1, 10), 1000, (0, 1)) == (1, 30))
# nearer: |1/3 - 1/2| = 1/6, |1/3 - 1/4| = 1/12 -> q2 (1/4) nearer -> -1.
check("av_nearer_q picks 1/4 over 1/2 for 1/3",
      f.av_nearer_q((1, 3), (1, 2), (1, 4)) == -1)
# nearest idx: distances from 1/3 are 1/6, 1/12, 1/30 -> index 2 (3/10).
check("av_find_nearest_q_idx == 2",
      f.av_find_nearest_q_idx((1, 3), [(1, 2), (1, 4), (3, 10)]) == 2)

# --- rescale: hand-worked ------------------------------------------------------
# The mathematics.h doc example: rescale_rnd(3, 1, 2, UP) = (3 + 1) / 2 = 2.
check("av_rescale_rnd doc example UP == 2", f.av_rescale_rnd(3, 1, 2, f.AV_ROUND_UP) == 2)
# 3/2 under the other modes: DOWN/ZERO floor to 1, NEAR_INF/INF round to 2.
check("av_rescale_rnd modes on 3/2",
      f.av_rescale_rnd(3, 1, 2, f.AV_ROUND_DOWN) == 1
      and f.av_rescale_rnd(3, 1, 2, f.AV_ROUND_ZERO) == 1
      and f.av_rescale_rnd(3, 1, 2, f.AV_ROUND_NEAR_INF) == 2
      and f.av_rescale_rnd(3, 1, 2, f.AV_ROUND_INF) == 2)
# Negatives flip up/down: -3/2 -> DOWN -2, UP -1, NEAR_INF -2 (away from 0).
check("av_rescale_rnd negatives",
      f.av_rescale_rnd(-3, 1, 2, f.AV_ROUND_DOWN) == -2
      and f.av_rescale_rnd(-3, 1, 2, f.AV_ROUND_UP) == -1
      and f.av_rescale_rnd(-3, 1, 2, f.AV_ROUND_NEAR_INF) == -2)
# PASS_MINMAX passes AV_NOPTS_VALUE (INT64_MIN) through, per mathematics.h.
check("av_rescale_rnd PASS_MINMAX passthrough",
      f.av_rescale_rnd(f.AV_NOPTS_VALUE, 1, 2, f.AV_ROUND_UP | f.AV_ROUND_PASS_MINMAX)
      == f.AV_NOPTS_VALUE)
# Big operands, exact by hand: (2^62 * 3 + 1) // 2 = 3 * 2^61 = 6917529027641081856.
check("av_rescale big exact", f.av_rescale(1 << 62, 3, 2) == 6917529027641081856)
# Timestamp conversion: 90000 ticks at 1/90000 s == 1000 at 1/1000 s (1 second);
# 45000 ticks == 500 (half a second): (45000*1000 + 45000) // 90000 = 500.
check("av_rescale_q 90kHz -> 1kHz",
      f.av_rescale_q(90000, (1, 90000), (1, 1000)) == 1000
      and f.av_rescale_q(45000, (1, 90000), (1, 1000)) == 500)
check("av_compare_ts equal / less",
      f.av_compare_ts(90000, (1, 90000), 1000, (1, 1000)) == 0
      and f.av_compare_ts(45000, (1, 90000), 1000, (1, 1000)) == -1)

# --- CRC: published check values ------------------------------------------------
# CRC-32/ISO-HDLC (FFmpeg's AV_CRC_32_IEEE_LE, reflected poly 0xEDB88320):
# published check value for the ASCII string "123456789" is 0xCBF43926
# (RevEng CRC catalogue, CRC-32/ISO-HDLC entry).
check("crc32_ieee_le check value 0xCBF43926",
      f.crc32_ieee_le(b"123456789") == 0xCBF43926)
# Raw av_crc applies no final xor: 0xCBF43926 ^ 0xFFFFFFFF = 0x340BC6D9.
check("av_crc raw LE, no final xor",
      f.av_crc("AV_CRC_32_IEEE_LE", 0xFFFFFFFF, b"123456789") == 0x340BC6D9)
# The reflected CRC-32 table's entry 1 is the well-known 0x77073096.
check("crc table entry [1] == 0x77073096",
      f.crc_table("AV_CRC_32_IEEE_LE")[1] == 0x77073096)
# CRC-16/CCITT-FALSE (FFmpeg's AV_CRC_16_CCITT, poly 0x1021, init 0xFFFF):
# published check value for "123456789" is 0x29B1 (RevEng catalogue).
check("av_crc CCITT-FALSE check value 0x29B1",
      f.av_crc("AV_CRC_16_CCITT", 0xFFFF, b"123456789") == 0x29B1)

# --- API surface as field payloads ----------------------------------------------
fmt = f.register_format("matroska", ["demuxer", "muxer"],
                        long_name="Matroska", extensions=["mkv", "mka"])
check("format record lands and is found by name", f.find_format("matroska") == fmt)
check("absent format is None (no null registry)",
      f.find_format("no-such-format") is None)
codec = f.register_codec("h264", "AV_CODEC_ID_H264", "video", "decoder",
                         long_name="H.264 / AVC")
check("codec record found by name", f.find_codec("h264") == codec)
stream = f.land_stream("stream:video", codec, (1, 90000), "video", 1)
srec = f.resolve_record(stream)
# Position starts at 1; stock's 0-based index is kept as data (0).
check("stream record: position 1, stock index 0 as data",
      srec["position"] == 1 and srec["stock_stream_index"] == 0
      and srec["codec_address"] == codec and srec["time_base"] == [1, 90000])
check("stream position 0 refused (zero does not exist)",
      raises(lambda: f.land_stream("stream:bad", codec, (1, 90000), "video", 0),
             ValueError))
pkt = f.land_packet("pkt:1", b"123456789", stream, (1, 90000),
                    pts=90000, dts=90000, duration=3000, flags=["key"])
prec, pdata = f.resolve_packet(pkt)
check("packet round-trips whole, size from the record",
      pdata == b"123456789" and prec["body_length"] == 9
      and prec["stream_address"] == stream and prec["flags"] == ["key"])
# pts 90000 at time_base 1/90000 is exactly 1 second.
check("packet pts in seconds == 1.0", f.packet_pts_seconds(pkt) == 1.0)
# CRC of the landed packet body is the published check value again.
check("payload_crc32 over packet body", f.payload_crc32(pkt) == 0xCBF43926)
pkt2 = f.land_packet("pkt:nopts", b"\x01\x02", stream, (1, 90000))
check("missing timestamp is absence (None), not AV_NOPTS_VALUE",
      f.resolve_packet(pkt2)[0]["pts"] is None
      and f.packet_pts_seconds(pkt2) is None)
check("zero-length packet refused",
      raises(lambda: f.land_packet("pkt:empty", b"", stream, (1, 90000)), ValueError))
frame = f.land_frame("frame:1", [b"\x01\x02", b"\x03"], (1, 90000),
                     media_type="video", width=2, height=1,
                     format_name="gray", pts=45000)
frec, planes = f.resolve_frame(frame)
# 45000 ticks at 1/90000 = half a second of video, planes sliced by
# the recorded lengths [2, 1].
check("frame planes recovered by recorded lengths",
      planes == [b"\x01\x02", b"\x03"] and frec["plane_lengths"] == [2, 1]
      and frec["pts"] == 45000 and frec["width"] == 2)
cont = f.land_container("container:1", fmt, [stream], duration_us=1000000)
crec = f.resolve_record(cont)
check("container record: format + streams by address",
      crec["format_address"] == fmt and crec["stream_addresses"] == [stream]
      and crec["nb_streams"] == 1 and crec["duration_us"] == 1000000)
check("registry holds the format + codec records",
      {r["kind"] for _, r in f.registry_records()} == {"format", "codec"}
      and len(f.registry_records()) == 2)

# --- field layer gates ------------------------------------------------------------
check("address is 256-bit hex", len(pkt) == 64
      and all(c in "0123456789abcdef" for c in pkt))
check("dynamic addressing: verify_address recomputes live", sp.verify_address(pkt))
check("dispatch inside the 356", 0 <= sp.dispatch_unit(pkt)["unit"] < FIELD_UNITS_TOTAL == 356)
w = sp.land_waveform("pkt:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(w).decode())
check("waveform round-trip", waveform_bits(phases) == [1, 0, 1, 1, 0])
check("waveform never rests at zero phase", all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(pkt) == 1.0 and sp.is_coherent(pkt)
      and COHERENCE_THRESHOLD == 0.5618)

# Cross-process persistence gate: the packet landed here resolves,
# byte-identical with its record, in a fresh process.
child = subprocess.run(
    [sys.executable, "-c",
     "import os,sys; sys.path.insert(0, %r); import ffmpeg_field as f;"
     "rec, data = f.resolve_packet(%r); print(data.decode()); print(rec['body_length']);"
     "print(f.packet_pts_seconds(%r))" % (
         os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "ffmpeg-field"),
         pkt, pkt)],
    capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0 and child.stdout.splitlines() == ["123456789", "9", "1.0"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
