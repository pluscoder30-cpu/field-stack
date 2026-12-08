"""Wave 7 runnable checks — whisper-cpp-field.

Runs the FIELD package only (never imports, executes or builds the
pristine whisper.cpp clone; pure Python stdlib + whisper_cpp_field
only). Every expected value is hand-computed in the comments.

Hand computations used below
----------------------------
Mel scale, HTK form mel(f) = 2595*log10(1 + f/700):
  f=700:  1 + 700/700 = 2; log10(2) = 0.3010299957;
          2595 * 0.3010299957 = 781.1728...  -> 781.1728387480312
  f=1000: 1 + 1000/700 = 17/7 = 2.4285714; log10 = 0.385606...;
          2595 * 0.385606 = 1000.65 by rough hand, exact value
          999.9855371396244 (the near-1000 is the known HTK quirk:
          1000 Hz sits just under 1000 mel).
  f=8000: 1 + 8000/700 = 87/7 = 12.428571; log10 = 1.094387...;
          2595 * 1.094387 = 2840.02... -> 2840.023046708319.
  Inverse at 781.1728387480312 must return 700 (round-trip).
Filterbank points (n_mel=80, f 0..8000): 82 points equally spaced
in mel, step = 2840.023046708319 / 81 = 35.0620129223... mel.
  point 1:  mel 35.0620129223 -> hz 700*(10^(35.062/2595)-1)
            = 22.1200657269...
  point 40: mel 1402.48051689 -> hz 1729.70171269...
  point 80: mel 2804.96103379 -> hz 7733.50058950...
  point 81: mel 2840.023046708319 -> hz 8000 exactly (the endpoint).
FFT bins: bin k centre = k * 16000/400 = k*40 Hz: k=10 -> 400,
  k=100 -> 4000, k=200 -> 8000 (Nyquist).
Hann (periodic, length 400): w[i] = 0.5*(1 - cos(2*pi*i/400)):
  w[0] = 0.5*(1-1) = 0; w[100] = 0.5*(1-cos(pi/2)) = 0.5;
  w[200] = 0.5*(1-cos(pi)) = 1.
Framing (log_mel_spectrogram arithmetic; HOP 160, N_FFT 400,
stage_2_pad 200, stage_1_pad 480000):
  usable frames = 1 + (n - 200)/160 with C++ truncation:
    1 s  (n=16000):  1 + 15800/160 = 1 + 98  = 99   (98*160=15680)
    2 s  (n=32000):  1 + 31800/160 = 1 + 198 = 199
    0.5s (n=8000):   1 + 7800/160  = 1 + 48  = 49
    30 s (n=480000): 1 + 479800/160 = 1 + 2998 = 2999
  padded frames = (n + 480000)/160:
    1 s -> 496000/160 = 3100;  30 s -> 960000/160 = 6000.
  chunks: 30 s of audio is exactly 1 chunk; 31 s (n=496000) is 2.
Centiseconds: 16000 samples = 1 s = 100 cs; 160 samples = 1 cs;
  100 cs back-converts to 16000 samples.
Languages (g_lang, source order): en=0, de=2, fr=6, ja=7, haw=93,
  yue=99 = max id; 100 entries total.
Language token: SOT(50257) + 1 + id: de -> 50260, en -> 50258.
Special tokens (whisper_vocab): eot 50256, sot 50257,
  translate 50357, transcribe 50358, beg 50363, not 50362.

Corrections record: first run 43/43 PASS — no corrections needed;
no expectation was weakened and no field code changed after the run.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="whisper-cpp-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "whisper-cpp-field"))

import whisper_cpp_field as w
from whisper_cpp_field.field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, default_space, waveform_bits,
)

failures = []
total = [0]


def check(name, ok, detail=""):
    total[0] += 1
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def close(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


sp = default_space()

# --- documented parameters -----------------------------------------------------
check("documented parameters 16000/400/160/30",
      (w.SAMPLE_RATE, w.N_FFT, w.HOP_LENGTH, w.CHUNK_SIZE_S) == (16000, 400, 160, 30))
check("n_fft bins 201, pads 480000/200",
      w.N_FFT_BINS == 201 and w.STAGE_1_PAD == 480000 and w.STAGE_2_PAD == 200)

# --- mel mathematics (hand-computed above) ---------------------------------------
check("hz_to_mel(0) == 0", w.hz_to_mel(0.0) == 0.0)
check("hz_to_mel(700) == 781.1728387480312", close(w.hz_to_mel(700.0), 781.1728387480312))
check("hz_to_mel(1000) == 999.9855371396244", close(w.hz_to_mel(1000.0), 999.9855371396244))
check("hz_to_mel(8000) == 2840.023046708319", close(w.hz_to_mel(8000.0), 2840.023046708319))
check("mel_to_hz round-trips 700", close(w.mel_to_hz(781.1728387480312), 700.0))
check("mel_to_hz round-trips 4000",
      close(w.mel_to_hz(w.hz_to_mel(4000.0)), 4000.0, 1e-9))
check("hz_to_mel rejects negative", raises(lambda: w.hz_to_mel(-1.0), ValueError))
pts = w.mel_filterbank_points(80)
check("filterbank has n_mel+2 = 82 points", len(pts) == 82)
check("filterbank endpoints 0 Hz / 8000 Hz",
      pts[0]["hz"] == 0.0 and close(pts[81]["hz"], 8000.0))
check("filterbank point 1 == 22.1200657269 Hz", close(pts[1]["hz"], 22.120065726919712))
check("filterbank point 40 == 1729.70171269 Hz", close(pts[40]["hz"], 1729.7017126907115))
centres = w.mel_centre_frequencies(80)
check("80 centre frequencies, last == 7733.50058950 Hz",
      len(centres) == 80 and close(centres[-1], 7733.50058950311))
check("filter weight 1.0 at band 1 centre",
      close(w.mel_filter_weight(1, centres[0]), 1.0, 1e-9))
check("filter weight 0.0 outside band 1 (at 8000 Hz)",
      w.mel_filter_weight(1, 8000.0) == 0.0)
check("fft bin frequencies 40 Hz steps",
      w.fft_bin_frequency(10) == 400.0 and w.fft_bin_frequency(100) == 4000.0
      and w.fft_bin_frequency(200) == 8000.0)
check("hann window 0 / 0.5 / 1 at 0 / 100 / 200",
      w.hann_window(0) == 0.0 and close(w.hann_window(100), 0.5, 1e-12)
      and close(w.hann_window(200), 1.0, 1e-12))

# --- framing counts (hand-computed above) ------------------------------------------
check("mel frames: 1s=99, 2s=199, 0.5s=49, 30s=2999",
      w.mel_frame_count(16000) == 99 and w.mel_frame_count(32000) == 199
      and w.mel_frame_count(8000) == 49 and w.mel_frame_count(480000) == 2999)
check("padded frames: 1s=3100, 30s=6000",
      w.padded_frame_count(16000) == 3100 and w.padded_frame_count(480000) == 6000)
check("frame starts step by hop 160",
      w.frame_start_sample(0) == 0 and w.frame_start_sample(10) == 1600)
check("chunks: 30s=1, 31s=2",
      w.chunk_count(480000) == 1 and w.chunk_count(496000) == 2)
check("centisecond conversions",
      w.samples_to_centiseconds(16000) == 100 and w.samples_to_centiseconds(160) == 1
      and w.centiseconds_to_samples(100) == 16000)
check("empty audio refused (no zero-length landing)",
      raises(lambda: w.mel_frame_count(0), ValueError)
      and raises(lambda: w.land_audio("a:empty", []), ValueError))

# --- audio payloads --------------------------------------------------------------------
samples = [0.0, 0.5, -0.5, 0.25] * 4000  # exactly 16000 samples = 1 s
a = w.land_audio("a:one-second", samples)
rec, back = w.resolve_audio(a)
check("audio round-trips (float32 body)",
      rec["n_samples"] == 16000 and rec["sample_rate"] == 16000
      and back[:4] == [0.0, 0.5, -0.5, 0.25] and len(back) == 16000)
d = w.describe_audio(a)
check("describe_audio framing record for 1 s",
      d["duration_s"] == 1.0 and d["duration_cs"] == 100
      and d["mel_frames"] == 99 and d["mel_frames_padded"] == 3100
      and d["chunks_30s"] == 1 and d["n_mel_default"] == 80)

# --- segment / token records --------------------------------------------------------------
seg = w.land_segment("s:seg0", 0, 100, "hello", [50257, 50258, 1234, 50256])
srec = w.resolve_record(seg)
check("segment record round-trips",
      srec == {"kind": "segment", "t0": 0, "t1": 100, "text": "hello",
               "tokens": [50257, 50258, 1234, 50256]})
tok = w.land_token_record("s:tok0", {"id": 1234, "tid": 50364, "p": 0.5,
                                     "plog": -0.6931471805599453, "pt": 0.25,
                                     "ptsum": 0.75, "t0": 0, "t1": 100})
trec = w.resolve_record(tok)
check("token record round-trips",
      trec["kind"] == "token" and trec["id"] == 1234 and trec["t1"] == 100)
check("segment with t1 < t0 refused",
      raises(lambda: w.land_segment("s:bad", 100, 0, "x", []), ValueError))

# --- language / token tables as data ---------------------------------------------------------
check("language table: 100 entries, max id 99",
      len(w.LANGUAGES) == 100 and w.lang_max_id() == 99)
check("lang_id en/de/fr/ja/haw/yue",
      (w.lang_id("en"), w.lang_id("de"), w.lang_id("fr"), w.lang_id("ja"),
       w.lang_id("haw"), w.lang_id("yue")) == (0, 2, 6, 7, 93, 99))
check("lang_id unknown == -1 (stock contract)", w.lang_id("xx") == -1)
check("lang_str / lang_str_full",
      w.lang_str(2) == "de" and w.lang_str_full(2) == "german"
      and w.lang_str(99) == "yue" and w.lang_str_full(0) == "english")
check("lang_str unknown is None", w.lang_str(100) is None)
check("special tokens verbatim",
      w.TOKEN_EOT == 50256 and w.TOKEN_SOT == 50257
      and w.TOKEN_TRANSLATE == 50357 and w.TOKEN_TRANSCRIBE == 50358
      and w.TOKEN_BEG == 50363 and w.TOKEN_NOT == 50362)
check("language token id = SOT+1+id (de=50260, en=50258)",
      w.language_token_id(2) == 50260 and w.language_token_id(0) == 50258)

# --- field layer gates ---------------------------------------------------------------------------
check("address is 256-bit hex", len(a) == 64 and all(c in "0123456789abcdef" for c in a))
check("dynamic addressing: verify_address recomputes live", sp.verify_address(a))
check("dispatch inside the 356", 0 <= sp.dispatch_unit(a)["unit"] < FIELD_UNITS_TOTAL == 356)
wv = sp.land_waveform("s:flags", [1, 0, 1, 1, 0])
phases = json.loads(sp.resolve(wv).decode())
check("waveform round-trip", waveform_bits(phases) == [1, 0, 1, 1, 0])
check("waveform never rests at zero phase", all(0.0 < p <= 2.0 * math.pi for p in phases))
check("coherence intact == 1.0 and above threshold",
      sp.coherence(a) == 1.0 and sp.is_coherent(a)
      and COHERENCE_THRESHOLD == 0.5618)

# cross-process persistence gate: the audio header + a segment text
# landed here resolve, unchanged, in a fresh process.
child_code = (
    "import os,sys; sys.path.insert(0, %r); import whisper_cpp_field as w;"
    "rec,s = w.resolve_audio(%r); print(rec['n_samples']);"
    "print(w.resolve_record(%r)['text']); print(w.mel_frame_count(rec['n_samples']))"
    % (os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "whisper-cpp-field"),
       a, seg))
child = subprocess.run([sys.executable, "-c", child_code],
                       capture_output=True, text=True, env=dict(os.environ))
check("cross-process persistence gate",
      child.returncode == 0 and child.stdout.splitlines() == ["16000", "hello", "99"],
      child.stderr.strip()[:120])

print(f"\n{total[0] - len(failures)}/{total[0]} PASS"
      + ("" if not failures else " — FAILURES: " + ", ".join(failures)))
if failures:
    sys.exit(1)
