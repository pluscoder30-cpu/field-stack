# Summary — whisper.cpp field teardown (wave 7)

Source: `https://github.com/ggml-org/whisper.cpp`, shallow clone
`--depth 1` into `whisper-cpp/`, HEAD
`140136efff9100c7888b276182073c138c4e4fde`.
Read-only inventory only — never executed, imported, or built;
`git status` in the clone is clean at the end.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `whisper-cpp/` (working tree excl. `.git`) | 46,145,541 | 2,340 |
| Field build `whisper-cpp-field/` | 47,728 | 5 |

Shrink factor: **966.8×** — stated plainly: most of the clone is
not whisper's own code at all. The vendored ggml tree is
28,704,654 B (62% of the clone), the examples tree 7,121,919 B and
the model-conversion scripts 6,251,069 B; whisper's own core
(`src/` + `include/`) is 682,167 B. What is not carried is that
substrate and the inference on it; the field build is the
pipeline model itself, ported once, over field payloads.

## The headline honesty points

- **No audio is transcribed.** The ggml tensor machinery, the
  model weights and their loading, and the transformer inference
  itself are omitted by name (README). The ported surface is the
  pipeline around them: framing, mel mathematics, records, tables.
- **The waveform note is kept separate, as directed.** Stock audio
  is a waveform (PCM samples); the field carrier is the addressing
  shape. The README and `core.py` docstring state this explicitly
  and do not conflate them: samples are payload content.
- **The mel filters are data in stock, math here.** whisper.cpp
  never computes a mel filter — `filters.data` is read out of the
  model file at load. The portable mathematics underneath (HTK
  hertz↔mel closed forms, equally-spaced-in-mel filterbank
  points/centres, triangular weights, bin frequencies, periodic
  Hann) is implemented for real and hand-checked; the model's
  baked filter values are omitted with the weights, not faked.

## Ported surface

- Documented parameters verbatim (16 kHz, N_FFT 400, hop 160,
  chunk 30 s, n_mel default 80, 201 FFT bins, pads 480000/200).
- Mel mathematics: `hz_to_mel` / `mel_to_hz`, filterbank points,
  centre frequencies, triangular weights, bin frequencies, Hann.
- Framing from `log_mel_spectrogram`'s arithmetic (usable +
  padded frame counts with C++ truncating division, chunk count,
  centisecond conversions).
- Audio as landed payloads (`land_audio` / `resolve_audio` /
  `describe_audio`); segment/token records as payloads; the
  100-entry `g_lang` table verbatim as data + special tokens +
  `language_token_id`.

## Omitted by name (headline)

**The ggml tensor machinery — the silicon substrate under the
whole repo** (28,704,654 B, 1,716 files); the model weights and
their loading; the transformer inference itself (incl. parakeet,
sampling, VAD); SIMD/BLAS kernels and the FFT/DFT; the examples'
audio I/O (miniaudio, SDL, stb_vorbis, ffmpeg); grammar/DTW
apparatus beyond naming; bindings/platform ports; tests/CI.
Full list in `whisper-cpp-field/README.md`.

New pattern reported: **candidate P-new: time-as-token** —
timestamps encoded as vocabulary token ids from `token_beg`
upward, one id per 2 cs, segment times recovered by token
arithmetic (`src/whisper.cpp` lines 1662, 7807); field records
carry centisecond values plainly. See the teardown map.

## Checks — 43/43 PASS

`reports/waves6-8/checks/check_whisper_cpp_field.py`
(+ `.output.txt`) — pure stdlib + `whisper_cpp_field` only,
hand-computed expectations worked in the docstring (mel
conversions at 700/1000/8000 Hz, filterbank points 1/40/80,
framing counts for 0.5/1/2/30 s durations, centisecond
conversions, language ids and token arithmetic). Covers the
ported math, framing, audio/segment/token payload round-trips,
the language table, dynamic addressing (`verify_address`),
dispatch in the 356, waveform round-trip with no zero phase,
coherence 1.0 ≥ 0.5618, and the cross-process persistence gate.
First run 43/43 — no corrections needed; no expectation weakened.

## Process notes

- No execution-risk notice fired on the clone results in this
  session, so the recorded-authorization read-only fallback was
  not needed. Work proceeded read-only on the pristine tree
  regardless (inventory, text reads, one text parse extracting
  the `g_lang` table into `lang_data.py` — no build, no
  execution, no import of pristine code).
- Shared field layer verified byte-identical before building:
  md5 `29458ebe5af20dee81f8d09396ff1ad3` for both
  `field-layer-v2/field_layer.py` and the copy in
  `whisper-cpp-field/whisper_cpp_field/field_layer.py`.
- One judgement call, recorded: the mel conversion uses the HTK
  closed form (exactly invertible, hence exactly hand-checkable);
  `core.py`'s docstring says so and says why, rather than
  presenting any one formula as "whisper.cpp's" — stock carries
  no formula, only the precomputed table.
- `__pycache__` from the check runs was removed; the field build
  as measured is the 5 files above.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence
in the actual field; no stock interop; **no audio is
transcribed** — no model, no weights, no inference in this build.
