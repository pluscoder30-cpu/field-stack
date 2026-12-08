# Piper — field conversion

The stock text-to-speech pipeline, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer v2: one
holographic address space, phi walk, dynamic 256-bit hash
addressing, wave carrier, coherence vs 0.5618, and zero does not
exist — binary state is a dynamic binary waveform (see
`piper_field/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, verbatim from
`field-layer-v2/`). The wave carrier is the addressing shape of a
landed payload — it is not, and is never presented as, synthesized
audio.

## Honest starting point

Piper's own code is a thin shell. The work is done by two external
engines it loads: **espeak-ng** (bundled as the compiled
piper-phonemize native package, with its per-platform data tree)
turns text into phonemes, and **ONNX Runtime** — a stock inference
engine — executes a VITS voice model stored as an opaque `.onnx`
blob (27,293,084 B for the test voice shipped in the clone) to
turn phoneme ids into audio. What piper itself owns is a data
model: a voice config JSON, a phoneme/id mapping table, and a
record flow (text → phonemes → ids → synthesis request).

So this conversion ports exactly that model, once, in **pure
Python stdlib**: each stage of the flow lands as a payload in the
one address space and is resolved by address. The utterance record
is the last stage landed — the exact request the stock code builds
for its ONNX session. The inference itself is the execution
boundary and is omitted by name below; no speech is synthesized.

What is ported:

- **The voice config model** — `PiperConfig.from_dict`
  (`src/python_run/piper/config.py`) ported exactly: required
  `num_symbols`, `num_speakers`, `audio.sample_rate`,
  `espeak.voice`, `phoneme_id_map`; `inference` parameters with the
  source's defaults (noise_scale 0.667, length_scale 1.0,
  noise_w 0.8); `phoneme_type` — `espeak` (default) or `text` —
  validated the same way, unknown values raising.
- **The phoneme/id mapping data** — the full 130-entry
  `phoneme_id_map` shipped in `etc/test_voice.onnx.json`, ported
  verbatim as data records (`phoneme_data.py`), including the
  `_`/`^`/`$` PAD/BOS/EOS entries from `const.py`. (The ids are the
  model's data, carried as payload content; the PAD id 0 is a value
  in the source's table, not a state in the field layer's model.)
- **The mapping arithmetic** — `phonemes_to_ids` ported exactly:
  BOS ids, each phoneme's ids followed by PAD ids, EOS ids; a
  phoneme missing from the map is skipped, as the source skips it.
- **The record flow** — config, text, phoneme, and utterance
  records landing per stage, each bound by address to the stage
  before it; speaker selection exactly as the source (single-speaker
  voices carry no speaker; multi-speaker defaults to speaker 0);
  scales carried in the source's order [noise_scale, length_scale,
  noise_w].
- **Duration arithmetic, pure math over the config** — inter-sentence
  silence samples, `int(sentence_silence × sample_rate)` (the
  source's own arithmetic, ×2 bytes at 16-bit mono); samples per
  phoneme, frames × length_scale × hop_length, and utterance
  totals / seconds. hop_length is a declared parameter of the
  utterance record defaulting to 256, the `MelAudioConfig` default
  shipped in `piper_train/vits/config.py` — the voice config JSON
  does not carry one, and none is invented for it.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `PiperVoice` holding config + session as process-local objects (`src/python_run/piper/voice.py`) (P6) | Config, text, phoneme, and utterance records landed as payloads; every stage resolves the previous stage by address, with the persistence gate |
| ONNX Runtime provider selection — `CUDAExecutionProvider` vs `CPUExecutionProvider` chosen per host (`voice.py`), C++ build linked against `onnxruntime` (P1, P3) | Nothing to select: there is no engine here to place. Dispatch is by address across the 356 field units |
| `phoneme_id_map` consulted as an in-process dict registry (P5, data half) | The table ported as data records and carried inside the landed config payload; the arithmetic reads the resolved payload's own table |
| Voice catalogue + download machinery — `voices.json` (130,859 B), `download.py`, `file_hash.py`: voices fetched per name from a remote catalogue and hash-checked into a local data dir (P14) | A voice is a landed config payload, identified by its 256-bit address; agreement is the dynamic-key live check (`verify_address`), not a stored file hash |

## Omitted by name (no silent skips)

- **The ONNX Runtime inference itself** — `onnxruntime.InferenceSession`
  in `voice.py`, the linked `onnxruntime` in the C++ build
  (`src/cpp/piper.cpp`/`piper.hpp`, CMakeLists): a stock engine
  executing the VITS model. This is the execution boundary, named
  plainly: the field build lands the request the session would
  receive and does not run it.
- **The voice model files** — every `.onnx` voice, including the
  shipped `etc/test_voice.onnx` (27,293,084 B): opaque weight blobs
  whose only reader is the omitted engine.
- **espeak-ng phonemization internals** — text → phoneme conversion
  via the piper-phonemize native package (`phonemize_espeak`,
  `phonemize_codepoints`, `tashkeel_run`), its bundled espeak-ng
  binary and `espeak-ng-data` tree, and the C++ build's espeak-ng
  linkage. Phoneme lists enter this build as data records; only the
  mapping data piper itself ships is ported.
- **The training machinery** — the whole `src/python/piper_train/`
  tree: the VITS implementation (`vits/`), preprocessing, dataset
  caching, ONNX/TorchScript export, the monotonic-alignment Cython/C
  extension (`core.c`, 790,327 B), and the bundled Silero VAD model
  (`norm_audio/models/silero_vad.onnx`, 797,513 B).
- **The C++ front end** — `src/cpp/` (incl. the vendored
  `json.hpp`, 907,858 B, and the utf8 headers): a second, native
  shell around the same two engines.
- **HTTP/server apparatus** — `http_server.py` (Flask), the
  `requirements_http.txt` extra, and the Docker images
  (`Dockerfile`, `src/python/Dockerfile`, `src/python_run/.dockerignore`
  route): a serving layer around the engine, not part of the
  pipeline model.
- **The CLI and download front ends** — `__main__.py`,
  `download.py`, `voices.json` catalogue handling in the runtime
  path (see Replaced for the record-side disposition).
- **Benchmarks, notebooks, and test-sentence corpora** —
  `src/benchmark/`, `notebooks/` (7,645,177 B, incl. sample `.wav`
  files), `etc/test_sentences/`: not part of the ported pipeline
  surface; the field build carries its own checks (see
  `../reports/waves6-8/checks/check_piper_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his
field computer or Field OS, are not establishable here and are not
claimed. This build does not import piper, piper-phonemize,
onnxruntime, or numpy anywhere; it is not interoperable with stock
piper — it cannot load a stock voice, consume a stock `.onnx`
model, or be driven by the stock CLI. **No speech is synthesized:**
the pipeline model, the mapping, and the duration arithmetic are
what run here; the audio itself belongs to the omitted engine.
