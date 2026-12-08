# whisper.cpp — field conversion

The speech-to-text engine, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, dynamic 256-bit hash addressing on a phi phase walk,
wave-carrier payloads, coherence measured against 0.5618 (see
`whisper_cpp_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point

whisper.cpp's portable surface is the pipeline AROUND the model:
documented framing parameters, the mel-scale mathematics behind
its (precomputed, model-file-carried) filters, the segment/token
record shapes, and the language/token tables. Everything that
makes the clone 46,145,541 bytes is the substrate under that
surface: the vendored **ggml tensor machinery** (28,704,654 B,
1,716 files — the silicon substrate under the whole repo, named as
such), the transformer that runs on it, per-silicon backends
(CUDA / Metal / Vulkan / SYCL / HIP / BLAS / CPU-SIMD), and the
examples tree with its own audio I/O stack.

So this conversion ports the pipeline model, once, in **pure
Python stdlib**, over field payloads — and omits the inference
itself by name, below. **No audio is transcribed by this build.**

**The waveform note, not conflated.** In the stock world the audio
signal is already a waveform — a sequence of PCM samples. That is
not the field layer's wave carrier, and this README does not treat
them as the same thing. The field carrier is the *addressing
shape*: the phase track the field layer records for every landed
payload, against which coherence is measured; the dynamic binary
waveform is how the layer carries binary state. Audio samples in
this build are payload *content*, landed and resolved like any
other bytes. The signal is data; the carrier is the shape of its
addressing.

## What is ported (pure Python stdlib, over field payloads)

- **Documented parameters, verbatim** (`include/whisper.h`):
  `SAMPLE_RATE` 16000, `N_FFT` 400, `HOP_LENGTH` 160,
  `CHUNK_SIZE_S` 30, `N_MEL_DEFAULT` 80 (the `hparams.n_mels`
  default in `src/whisper.cpp`), `N_FFT_BINS` 201, and the two
  pads from `log_mel_spectrogram` (`STAGE_1_PAD` 480000,
  `STAGE_2_PAD` 200).
- **The mel-scale mathematics, ported for real** — because in stock
  this math is *not in the code at all*: the mel filters are
  precomputed data read out of the model file at load
  (`filters.n_mel` / `filters.n_fft` / `filters.data`). What the
  filters are built on is portable math, implemented and
  hand-checked here: the HTK hertz↔mel conversions
  (`hz_to_mel` / `mel_to_hz`, exact closed-form inverses), the
  filterbank points equally spaced in mel (`mel_filterbank_points`,
  n_mel+2 points over 0..8000 Hz), the band centre frequencies
  (`mel_centre_frequencies`), the triangular band weight
  (`mel_filter_weight`), FFT bin centre frequencies
  (`fft_bin_frequency`, k·40 Hz), and the periodic Hann window in
  stock's own form (`hann_window`, from `fill_hann_window`).
- **Framing, from `log_mel_spectrogram`'s own arithmetic**:
  `mel_frame_count` (usable frames, `n_len_org`) and
  `padded_frame_count` (`n_len`), with C++ truncating division
  reproduced (`_c_div`), `frame_start_sample`, `chunk_count`
  (30 s seek windows), and the centisecond conversions the segment
  timestamps use (`samples_to_centiseconds` /
  `centiseconds_to_samples`, stock's +0.5 rounding forms).
- **Audio as landed payloads**: `land_audio` / `resolve_audio` —
  a header record (format, the one documented sample rate,
  n_samples) plus little-endian float32 sample bytes, at one
  field address; `describe_audio` computes the framing record
  (duration, mel-frame counts, chunk count) for a landed payload.
  Empty audio is refused: there is no zero-length landing.
- **Segment/token records as payloads**: `land_segment` /
  `land_token_record` / `resolve_record`, carrying stock's record
  shapes (`whisper_segment`'s t0/t1-in-centiseconds + text +
  token ids; `whisper_token_data`'s id/tid/p/plog/pt/ptsum/t0/t1).
  Records land whole; nothing is mutated in place.
- **The language/token tables as data records**:
  `whisper_cpp_field/lang_data.py` — the 100-entry `g_lang` table
  (code, id, full name) ported verbatim from `src/whisper.cpp`,
  behind `lang_id` / `lang_str` / `lang_str_full` /
  `lang_max_id` with stock's own lookup contracts; the special
  tokens from `struct whisper_vocab` (`TOKEN_EOT` 50256,
  `TOKEN_SOT` 50257, translate/transcribe/solm/prev/nosp/not/beg)
  and `language_token_id` (SOT + 1 + lang id, the `[_LANG_xx]`
  rule from model load).

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| ggml graph execution + backend dispatch: `ggml/src/ggml-backend*.cpp`, `ggml-backend-reg.cpp`, per-backend trees (`ggml-cuda/`, `ggml-metal/`, `ggml-vulkan/`, `ggml-sycl/`, `ggml-hip/`, `ggml-blas/`, …) and `whisper_context_params.use_gpu` / `gpu_device` (P1, P9) | No device to name and nothing to execute: records and payloads land in the one space; `dispatch_unit(address)` resolves across the 356 field units |
| Per-silicon kernel copies: `ggml/src/ggml-cpu/` per-arch trees (`arch/`, AMX, llamafile/sgemm, `ggml-quants.c`), the manual 4-wide unroll in `log_mel_spectrogram_worker_thread` (P2) | One implementation per ported function in `core.py`, over resolved payloads |
| Runtime host/backend probing: ggml backend registry loading, CoreML/OpenVINO/ANE/Vitis dispatch in `src/` (`coreml/`, `openvino/`, `aneforge/`, `vitisai/`) (P3) | Nothing to probe: the constitution is declared (356 units); the field build is pure Python and loads identically everywhere |
| Model-file residency: weights, vocab and filters must be read into host tensors before anything can run (`whisper_model` load in `src/whisper.cpp`, `ggml_new_tensor_*` allocations) (P6) | Landing/resolution: an address resolves or it does not, with the persistence gate — what is written in one process is read back, unchanged, in the next. (The weights themselves are omitted, not landed — see below.) |
| Thread-pool execution: `std::thread` workers in `log_mel_spectrogram` (11 `std::thread` sites in `src/whisper.cpp`), `whisper_full_parallel` processor splitting (P10) | Field dispatch by address; framing counts are arithmetic over a header record, not a parallel job |
| In-place result accumulation: `state.result_all` segments mutated as decoding proceeds (`result_all.back().t1 = …`) (P23-adjacent, in-place state mutation) | A segment is a landed record; a corrected segment is a new landing |

## Omitted by name (no silent skips)

- **The ggml tensor machinery — all of it, named as the silicon
  substrate under the whole repo.** `ggml/` (28,704,654 B, 1,716
  files): the tensor/graph core (`ggml.c`, `ggml.cpp`, `gguf.cpp`,
  `ggml-alloc.c`, `ggml-opt.cpp`), every backend (`ggml-cpu/`,
  `ggml-cuda/`, `ggml-metal/`, `ggml-vulkan/`, `ggml-sycl/`,
  `ggml-hip/`, `ggml-cann/`, `ggml-opencl/`, `ggml-rpc/`, …), the
  quantization tables (`ggml-quants.c/.h`), and the CMake/backend
  registry apparatus. Nothing here replaces it with a smaller
  tensor engine; the ported surface never needed one.
- **The model weights and their loading.** The ggml model files
  (fetched by `models/download-ggml-model.*`, converted by
  `models/convert-*.py`), the loader in `src/whisper.cpp`
  (`read_safe` over hparams/vocab/filters/tensors,
  `create_tensor` / `ggml_new_tensor_*` for every encoder/decoder
  weight), and with them the precomputed `filters.data` table
  itself — the mel *mathematics* is ported above; the model's
  baked filter *values* belong to a specific model's weights and
  are not smuggled in as if they were the math.
- **The transformer inference itself.** The encoder/decoder graph
  builders and the decoding loop in `src/whisper.cpp` (and
  `src/parakeet.cpp` / `include/parakeet.h`, the sibling model):
  cross-attention, KV caches, greedy/beam sampling, temperature
  fallback, no-speech detection, VAD (`whisper_vad_*`, the Silero
  model in `models/convert-silero-vad-to-ggml.py`). This build
  models the pipeline; it does not run a model.
- **SIMD/BLAS kernels.** ggml's per-ISA CPU kernels and quantized
  GEMM paths (under ggml, above), the BLAS backend
  (`ggml/src/ggml-blas/`), and the hand-unrolled inner loops in
  the mel worker. The FFT/DFT in `src/whisper.cpp` (`fft`, `dft`,
  the sin/cos table) goes with them: it is inference machinery,
  and the framing *counts* ported above are its portable shape.
- **The examples' audio I/O.** `examples/miniaudio.h` (the
  vendored miniaudio capture/playback library), `examples/
  common-sdl.cpp` (SDL capture), `examples/stb_vorbis.c`,
  `examples/ffmpeg-transcode.cpp`, and the example programs
  themselves (`cli/`, `stream/`, `server/`, `bench/`, `talk-llama/`,
  `wchess/`, …; `examples/` is 7,121,919 B). Audio arrives here
  already as samples in a payload; no device is opened.
- **Grammar / DTW apparatus, beyond naming.** The GBNF grammar
  machinery (`grammars/*.gbnf`, `examples/grammar-parser.*`,
  `struct whisper_grammar` and grammar-constrained sampling in
  `src/whisper.cpp`) and the DTW token-timestamp apparatus
  (`dtw_token_timestamps`, the `g_aheads_*` alignment-head tables
  and presets in `src/whisper.cpp` / `include/whisper.h`).
  Segment/token *records* are ported; the apparatus that would
  constrain or re-time decoding is not.
- **Bindings and platform ports.** `bindings/` (Go, Java,
  JavaScript/Emscripten, Ruby), `examples/whisper.android*`,
  `whisper.objc`, `whisper.swiftui`, `whisper.wasm`: per-platform
  packaging of the same silicon build (P8).
- **The clone's tests / CI / media / samples** — `tests/`, `ci/`,
  `media/`, `samples/`. The field build carries its own checks
  (see `../reports/waves6-8/checks/check_whisper_cpp_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, waveform, coherence and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/checks/check_whisper_cpp_field.py`). Payload
residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. **No audio is transcribed**: this build contains no
model, no weights and no inference, is not interoperable with
stock whisper.cpp (no `libwhisper`, no C API, no ggml model
loading), and the pure-Python computation here is the sandbox
stand-in for field execution, named as such.
