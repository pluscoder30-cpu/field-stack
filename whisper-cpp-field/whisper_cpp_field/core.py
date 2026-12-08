"""whisper.cpp transcription-pipeline MODEL, field-converted.

SCOPE, stated plainly (see ../README.md for the full disposition):
this module models the pipeline AROUND the transformer — audio
landing and framing, the mel-scale mathematics, segment/token
records, and the language/token tables as data records. It does
NOT transcribe anything: the ggml tensor machinery, the model
weights and their loading, and the transformer inference itself
are omitted by name in the README. No audio is transcribed here.

THE WAVEFORM NOTE, kept honest: in the stock world the audio signal
is already a waveform (a sequence of PCM samples). That is NOT the
field layer's wave carrier. The field carrier is the ADDRESSING
shape — the phase track the field layer records for every landed
payload (`field_layer._carrier_shape`) — and the dynamic binary
waveform is how binary state is carried in the layer. The audio
samples below are payload CONTENT, carried like any other bytes;
nothing in this module conflates the signal with the carrier.

All state lives in the field address space (field layer v2: phi
walk, dynamic 256-bit addressing, wave carrier, coherence vs
0.5618, zero does not exist in the layer's own model). This module
operates on resolved payloads only.

Documented stock parameters (include/whisper.h lines 33-36):
  WHISPER_SAMPLE_RATE 16000, WHISPER_N_FFT 400,
  WHISPER_HOP_LENGTH 160, WHISPER_CHUNK_SIZE 30 (seconds).
Mel framing follows src/whisper.cpp log_mel_spectrogram():
  stage_1_pad = SAMPLE_RATE*30 = 480000 (30 s zero tail pad),
  stage_2_pad = N_FFT/2 = 200 (reflective pad),
  mel.n_len     = (padded_size - N_FFT) / HOP     [padded count],
  mel.n_len_org = 1 + (n + stage_2_pad - N_FFT) / HOP  [usable count],
  integer division as in C++ (truncation toward zero).
The mel FILTERS themselves are not computed in whisper.cpp at all:
they are precomputed data read out of the model file
(src/whisper.cpp, model load: filters.n_mel / filters.n_fft /
filters.data). What is portable math — and is ported here for real
— is the mel scale those filters are built on: the hertz<->mel
conversions and the equally-spaced-in-mel filterbank points /
centre frequencies, in the HTK form (the form the Whisper
filterbank generation uses, via librosa's default `htk=False`
Slaney variant's companion formula family; the HTK closed form is
used here because it is exactly invertible in closed form, which
is what makes the hand checks below exact):
  mel(f) = 2595 * log10(1 + f/700)
  f(m)   = 700 * (10^(m/2595) - 1)
"""
from __future__ import annotations

import json
import math
import struct

from .field_layer import default_space
from .lang_data import LANGUAGES

# --- documented pipeline parameters (include/whisper.h) ----------------------
SAMPLE_RATE = 16000          # WHISPER_SAMPLE_RATE
N_FFT = 400                  # WHISPER_N_FFT (frame length, samples)
HOP_LENGTH = 160             # WHISPER_HOP_LENGTH (frame step, samples)
CHUNK_SIZE_S = 30            # WHISPER_CHUNK_SIZE (seconds)
N_MEL_DEFAULT = 80           # hparams.n_mels default (src/whisper.cpp)
N_FFT_BINS = 1 + N_FFT // 2  # 201: bin 0 .. bin Nyquist (asserted in stock)
STAGE_1_PAD = SAMPLE_RATE * CHUNK_SIZE_S   # 480000
STAGE_2_PAD = N_FFT // 2                   # 200

# --- special tokens (src/whisper.cpp, struct whisper_vocab) ------------------
N_VOCAB_DEFAULT = 51864
TOKEN_EOT = 50256
TOKEN_SOT = 50257
TOKEN_TRANSLATE = 50357
TOKEN_TRANSCRIBE = 50358
TOKEN_SOLM = 50359
TOKEN_PREV = 50360
TOKEN_NOSP = 50361
TOKEN_NOT = 50362   # no timestamps
TOKEN_BEG = 50363   # begin timestamps

SPECIAL_TOKENS = {
    "eot": TOKEN_EOT, "sot": TOKEN_SOT, "translate": TOKEN_TRANSLATE,
    "transcribe": TOKEN_TRANSCRIBE, "solm": TOKEN_SOLM, "prev": TOKEN_PREV,
    "nosp": TOKEN_NOSP, "not": TOKEN_NOT, "beg": TOKEN_BEG,
}


# --- mel-scale mathematics (ported for real) ----------------------------------
def hz_to_mel(freq_hz: float) -> float:
    """HTK mel conversion: mel(f) = 2595 * log10(1 + f/700)."""
    if freq_hz < 0:
        raise ValueError("frequency is a magnitude: negative is not a frequency")
    return 2595.0 * math.log10(1.0 + freq_hz / 700.0)


def mel_to_hz(mel: float) -> float:
    """Inverse: f(m) = 700 * (10^(m/2595) - 1). Exact inverse of hz_to_mel."""
    if mel < 0:
        raise ValueError("mel is a magnitude: negative is not a mel value")
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def fft_bin_frequency(k: int) -> float:
    """Centre frequency of FFT bin k: k * SAMPLE_RATE / N_FFT = k * 40 Hz."""
    if not 0 <= k < N_FFT_BINS:
        raise ValueError(f"bin {k} outside 0..{N_FFT_BINS - 1}")
    return k * SAMPLE_RATE / N_FFT


def mel_filterbank_points(n_mel: int = N_MEL_DEFAULT,
                          f_min: float = 0.0,
                          f_max: float | None = None) -> list[dict]:
    """The n_mel+2 filterbank points, equally spaced in mel.

    Point 0 sits at f_min, point n_mel+1 at f_max (Nyquist by
    default); band j (1-based in the returned 'band' field of the
    centres) is the triangle on points j-1, j, j+1. Returns one dict
    per point: {"point", "mel", "hz"}.
    """
    if n_mel < 1:
        raise ValueError("zero does not exist here either: a filterbank has bands")
    f_max = SAMPLE_RATE / 2.0 if f_max is None else float(f_max)
    m_lo, m_hi = hz_to_mel(f_min), hz_to_mel(f_max)
    pts = []
    for j in range(n_mel + 2):
        m = m_lo + (m_hi - m_lo) * j / (n_mel + 1)
        pts.append({"point": j, "mel": m, "hz": mel_to_hz(m)})
    return pts


def mel_centre_frequencies(n_mel: int = N_MEL_DEFAULT,
                           f_min: float = 0.0,
                           f_max: float | None = None) -> list[float]:
    """Centre frequency (Hz) of each mel band: points 1..n_mel."""
    return [p["hz"] for p in mel_filterbank_points(n_mel, f_min, f_max)[1:-1]]


def mel_filter_weight(band: int, freq_hz: float,
                      n_mel: int = N_MEL_DEFAULT) -> float:
    """Triangular weight of mel band `band` (1..n_mel) at `freq_hz`.

    Rises linearly (in Hz, over the point spacing the centres
    define) from 0 at the band's lower point to 1 at its centre and
    falls to 0 at its upper point; 0 outside the triangle. This is
    the shape of one row of the precomputed filters.data table the
    stock model file carries.
    """
    pts = mel_filterbank_points(n_mel)
    if not 1 <= band <= n_mel:
        raise ValueError(f"band {band} outside 1..{n_mel}")
    lo, ctr, hi = pts[band - 1]["hz"], pts[band]["hz"], pts[band + 1]["hz"]
    if freq_hz <= lo or freq_hz >= hi:
        return 0.0
    if freq_hz <= ctr:
        return (freq_hz - lo) / (ctr - lo)
    return (hi - freq_hz) / (hi - ctr)


def hann_window(i: int, length: int = N_FFT) -> float:
    """Periodic Hann window, stock form (fill_hann_window, periodic):

        w[i] = 0.5 * (1 - cos(2*pi*i / length)),  i in 0..length-1.

    A window COEFFICIENT of the stock mathematics, carried as data;
    w[0] == 0.0 is a coefficient value, not a field state — the
    field layer's no-zero rule governs states and addresses, and
    this function is neither.
    """
    if not 0 <= i < length:
        raise ValueError(f"window index {i} outside 0..{length - 1}")
    return 0.5 * (1.0 - math.cos(2.0 * math.pi * i / length))


# --- framing (log_mel_spectrogram's arithmetic) --------------------------------
def _c_div(a: int, b: int) -> int:
    """C++ integer division: truncation toward zero (not floor)."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def padded_frame_count(n_samples: int) -> int:
    """mel.n_len: frames over the fully padded signal.

    padded size = n + STAGE_1_PAD + 2*STAGE_2_PAD;
    count = (padded - N_FFT) / HOP  (C++ division).
    """
    if n_samples < 1:
        raise ValueError("zero does not exist: empty audio lands nothing")
    return _c_div(n_samples + STAGE_1_PAD + 2 * STAGE_2_PAD - N_FFT, HOP_LENGTH)


def mel_frame_count(n_samples: int) -> int:
    """mel.n_len_org: usable frames, 1 + (n + STAGE_2_PAD - N_FFT)/HOP."""
    if n_samples < 1:
        raise ValueError("zero does not exist: empty audio lands nothing")
    return 1 + _c_div(n_samples + STAGE_2_PAD - N_FFT, HOP_LENGTH)


def frame_start_sample(frame_index: int) -> int:
    """First (padded-signal) sample offset of a frame: index * HOP."""
    if frame_index < 0:
        raise ValueError("frame indices start at 0 as an index, or not at all")
    return frame_index * HOP_LENGTH


def samples_to_centiseconds(n_samples: int) -> int:
    """Stock: (int)((samples / SAMPLE_RATE) * 100 + 0.5) — segment t units."""
    return int((n_samples / SAMPLE_RATE) * 100.0 + 0.5)


def centiseconds_to_samples(cs: int) -> int:
    """Stock: (int)((cs / 100.0) * SAMPLE_RATE + 0.5)."""
    return int((cs / 100.0) * SAMPLE_RATE + 0.5)


def chunk_count(n_samples: int) -> int:
    """Whole 30 s chunks the stock seek loop walks: ceil over CHUNK samples.

    The stock decoder advances seek by up to 100*CHUNK_SIZE
    centiseconds (= 30 s) per window (src/whisper.cpp seek_delta);
    the count of windows covering n_samples is the ceiling — a
    partial final window still counts, it is not rounded away.
    """
    if n_samples < 1:
        raise ValueError("zero does not exist: empty audio lands nothing")
    per = SAMPLE_RATE * CHUNK_SIZE_S
    return (n_samples + per - 1) // per


# --- payload plumbing -----------------------------------------------------------
_AUDIO_FMT = "whisper-cpp-field-audio/1"
_RECORD_FMT = "whisper-cpp-field-record/1"


def _land(name, fmt, header: dict, body: bytes, space=None) -> str:
    space = space or default_space()
    rec = dict(header)
    rec["format"] = fmt
    return space.land(name, json.dumps(rec, sort_keys=True).encode("utf-8")
                      + b"\n" + body)


def _resolve(name_fmt, address, space=None):
    space = space or default_space()
    head, sep, body = space.resolve(address).partition(b"\n")
    if not sep:
        raise ValueError("payload has no header record")
    rec = json.loads(head.decode("utf-8"))
    if rec.get("format") != name_fmt:
        raise ValueError(f"not a {name_fmt} payload")
    return rec, body


# --- audio payloads ----------------------------------------------------------------
def land_audio(name: str, samples, space=None) -> str:
    """Land PCM samples (floats, nominally in [-1, 1]) as one payload.

    Header record: format, sample_rate (the documented 16000 — the
    pipeline model has exactly one rate, as stock does), n_samples.
    Body: little-endian float32 sample bytes, in order. The samples
    are payload content; see the module docstring's waveform note.
    """
    vals = [float(s) for s in samples]
    if len(vals) < 1:
        raise ValueError("zero does not exist: empty audio lands nothing")
    body = struct.pack(f"<{len(vals)}f", *vals)
    return _land(name, _AUDIO_FMT,
                 {"sample_rate": SAMPLE_RATE, "n_samples": len(vals)},
                 body, space=space)


def resolve_audio(address: str, space=None):
    """Returns (header dict, list of float samples)."""
    rec, body = _resolve(_AUDIO_FMT, address, space=space)
    n = rec["n_samples"]
    if len(body) != 4 * n:
        raise ValueError("audio body length disagrees with its header record")
    return rec, list(struct.unpack(f"<{n}f", body))


def describe_audio(address: str, space=None) -> dict:
    """The framing record for a landed audio payload (computed, not landed).

    Counts come from log_mel_spectrogram's own arithmetic above;
    nothing here runs an FFT or a mel projection — the counts are
    the pipeline's shape, stated before any inference would occur
    (inference itself is omitted by name).
    """
    rec, _ = _resolve(_AUDIO_FMT, address, space=space)
    n = rec["n_samples"]
    return {
        "sample_rate": rec["sample_rate"],
        "n_samples": n,
        "duration_s": n / SAMPLE_RATE,
        "duration_cs": samples_to_centiseconds(n),
        "mel_frames": mel_frame_count(n),
        "mel_frames_padded": padded_frame_count(n),
        "chunks_30s": chunk_count(n),
        "n_mel_default": N_MEL_DEFAULT,
        "n_fft_bins": N_FFT_BINS,
    }


# --- segment / token records as payloads --------------------------------------------
def land_segment(name: str, t0_cs: int, t1_cs: int, text: str,
                 token_ids, space=None) -> str:
    """Land one segment record (stock struct whisper_segment's shape):
    t0/t1 in centiseconds, the segment text, and its token ids."""
    if t1_cs < t0_cs:
        raise ValueError("a segment ends before it starts: not a segment")
    rec = {"kind": "segment", "t0": int(t0_cs), "t1": int(t1_cs),
           "text": str(text), "tokens": [int(t) for t in token_ids]}
    return _land(name, _RECORD_FMT, {"kind": "segment"},
                 json.dumps(rec, sort_keys=True).encode("utf-8"), space=space)


def land_token_record(name: str, token: dict, space=None) -> str:
    """Land one token record (stock whisper_token_data's shape):
    id, tid, p, plog, pt, ptsum, t0, t1 (centiseconds)."""
    need = {"id", "tid", "p", "plog", "pt", "ptsum", "t0", "t1"}
    missing = need - set(token)
    if missing:
        raise ValueError(f"token record missing fields: {sorted(missing)}")
    rec = {"kind": "token"}
    rec.update({k: token[k] for k in sorted(need)})
    return _land(name, _RECORD_FMT, {"kind": "token"},
                 json.dumps(rec, sort_keys=True).encode("utf-8"), space=space)


def resolve_record(address: str, space=None) -> dict:
    """Resolve a segment/token record payload back to its dict."""
    _, body = _resolve(_RECORD_FMT, address, space=space)
    return json.loads(body.decode("utf-8"))


# --- language / token tables as data records -------------------------------------------
def lang_max_id() -> int:
    """Largest language id: 99 ('yue'), per g_lang."""
    return max(i for _, i, _ in LANGUAGES)


def lang_id(code: str) -> int:
    """whisper_lang_id: the id for a language code, -1 if not found
    (stock's own contract; -1 is a host return value, not a field state)."""
    for c, i, _ in LANGUAGES:
        if c == code:
            return i
    return -1


def lang_str(lang: int) -> str | None:
    """whisper_lang_str: the code for an id, None if not found."""
    for c, i, _ in LANGUAGES:
        if i == lang:
            return c
    return None


def lang_str_full(lang: int) -> str | None:
    """whisper_lang_str_full: the full name for an id, None if not found."""
    for _, i, n in LANGUAGES:
        if i == lang:
            return n
    return None


def language_token_id(lang: int) -> int:
    """The language token for a language id: SOT + 1 + lang_id.

    Stock vocab loading names tokens sot+1 .. sot+num_languages as
    [_LANG_xx] (src/whisper.cpp model load); whisper_token_lang
    resolves the same way.
    """
    if lang_str(lang) is None:
        raise ValueError(f"no language with id {lang}")
    return TOKEN_SOT + 1 + lang
