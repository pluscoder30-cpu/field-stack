# Teardown map — whisper.cpp (wave 7, field layer v2)

Pristine source: `whisper-cpp/` — shallow clone of
`https://github.com/ggml-org/whisper.cpp`, HEAD
`140136efff9100c7888b276182073c138c4e4fde`.
46,145,541 bytes / 2,340 files excluding `.git`. Read-only: never
executed, imported, or built (`git status` clean at the end).
Patterns from `reports/stacks/silicon-pattern-catalogue.md`
(P1–P24 incl. the waves 6–8 addendum).

## Patterns carried

- **P1 — device dispatch and placement.** `include/whisper.h`:
  `whisper_context_params { use_gpu, flash_attn, gpu_device }`
  (line 117ff) and the per-state backend params (line 716ff);
  `src/whisper.cpp` encode dispatch branches to CoreML
  (`whisper_coreml_encode`), OpenVINO, ANEForge and Vitis-AI
  contexts beside the ggml path (lines ~2460–2480).
  **Disposition:** no devices; payloads land once, dispatch is by
  address across the 356 units.
- **P2 — the same op compiled once per silicon target.** The
  vendored ggml tree is the extreme form in this programme:
  `ggml/src/ggml-cpu/` per-arch trees (`arch/`, AMX, llamafile),
  `ggml-cuda/`, `ggml-metal/`, `ggml-vulkan/`, `ggml-sycl/`,
  `ggml-hip/`, `ggml-cann/`, `ggml-opencl/`, `ggml-et/`,
  `ggml-hexagon/`, `ggml-zdnn/`/`ggml-zendnn/`, … — the same GEMM
  and attention ops per vendor and ISA; plus the manual 4-wide
  unrolled inner loop in `log_mel_spectrogram_worker_thread`
  (`src/whisper.cpp` lines 3210–3216, `k += 4`).
  **Disposition:** one implementation per ported function.
- **P3 — runtime host probing / backend detection.** ggml's
  backend registry (`ggml/src/ggml-backend-reg.cpp`,
  `ggml-backend-dl.cpp`) discovers and loads backend libraries at
  runtime; `src/CMakeLists.txt` + `src/{coreml,openvino,aneforge,
  vitisai}/` select accelerator paths by what the host offers.
  **Disposition:** nothing to probe; constitution declared.
- **P4 — host↔device transfer engines.** `ggml_backend_tensor_set`
  copies the mel input into the graph tensor before encode
  (`src/whisper.cpp` line 2449, after a host-side `memset` +
  copy into `wstate.inp_mel`); ggml backend buffer machinery
  throughout `ggml/src/`. **Disposition:** one space, no tiers;
  landing is the placement.
- **P5 — dtype and kernel registries.** ggml's type system
  (`ggml-common.h` type traits, `ggml-quants.c/.h` per-type
  quantize/dequantize/row kernels, tensor `vtype` selection at
  model load) and whisper's sampling-strategy / alignment-heads
  preset registries (`g_aheads` map in `src/whisper.cpp`).
  **Disposition:** dtype lives in payload header records; the
  portable tables (languages, special tokens) are ported as data;
  compiled registry entries are omitted with ggml.
- **P6 — local-memory allocators and residency.** ggml contexts
  and allocators (`ggml-alloc.c`, `ggml_new_tensor_*` throughout
  model load, `src/whisper.cpp` lines ~1769ff): every weight,
  filter and activation must be resident in a ggml context before
  use; `whisper_state` holds `inp_mel` host buffers sized to the
  graph. **Disposition:** landing/resolution replaces residency;
  the weights themselves are omitted by name, not landed.
- **P7 — unified-type promotion (weak form).** Audio must arrive
  as float32 PCM at exactly 16 kHz — `whisper_full` takes
  `const float * samples`; other rates/formats are converted by
  the *examples'* I/O stack (miniaudio/ffmpeg resampling) before
  the library will touch them. **Disposition:** the pipeline model
  keeps the one documented rate as a header fact and says so; it
  does not silently resample anything, because it runs nothing.
- **P8 — build-time silicon interrogation / per-arch packaging.**
  Top-level + ggml CMake option matrices per backend,
  `build-xcframework.sh`, `bindings/javascript` Emscripten build,
  Android/ObjC/SwiftUI ports under `examples/`.
  **Disposition:** no build step; source-only pure Python.
- **P9 — vendor HAL swapping.** ggml *is* a HAL: `ggml-backend*.cpp`
  + `ggml-backend-impl.h` swap every tensor op per backend behind
  one interface. **Disposition:** one implementation per op; with
  the silicon gone there is nothing to hide — the HAL is omitted
  whole, with ggml.
- **P10 — thread/process topology binding.** 11 `std::thread`
  sites in `src/whisper.cpp`: the mel worker fan-out in
  `log_mel_spectrogram` (workers `iw+1`, join loop), and
  `whisper_full_parallel` splitting samples across processors with
  per-processor offset arithmetic (lines ~8010ff).
  **Disposition:** dispatch by address; framing is arithmetic.
- **P23 — in-place state mutation.** Decoding mutates the result
  record in place: `state.result_all.back().t1 = token.t0;`
  (line 6265) and the rolling prompt vectors `prompt_past0/1`
  rotated/rewritten per window. **Disposition:** a segment is a
  landed record; a correction is a new landing.
- **Candidate P-new: time-as-token.** Continuous time is encoded
  *inside the token vocabulary*: timestamp tokens are ordinary
  token ids from `token_beg` (50363) upward, one id per 2
  centiseconds — model load names them `[_TT_<i-token_beg>]`
  (line 1662), and segment times are recovered by token
  arithmetic, `t0 = seek + 2*(tokens_cur.front().tid -
  whisper_token_beg(ctx))` (line 7807). Time's resolution,
  range and identity are therefore properties of the token
  registry, not of a clock. Not covered by P1–P24 (nearest is P5,
  a registry of kernels/dtypes; this is a *data model* for time,
  like P21 is a data model for strings). **Field disposition:**
  segment/token records carry t0/t1 as plain centisecond values
  in the record; the conversion helpers
  (`samples_to_centiseconds` etc.) are arithmetic, and no time
  value is ever a token id here. The special-token table itself
  (incl. `token_beg`) is ported as data, named as stock's scheme.
- **P11–P20, P22, P24 — not carried in any material form.**
  No chained buffers (audio is one contiguous float array — the
  opposite shape), no triple-buffered commit state, no bus
  daemon, no settings-file store, no stored-static trust table,
  no path/inode/physical-address identity, no null-deletion, no
  boot hardware tokens, no twin ABI. Recorded as absent, not
  forced. **P21 (null-terminated data model) — present only at
  the C API surface** (`whisper_full_get_segment_text` returns
  `const char *`), not in the pipeline's own data model (segments
  carry explicit t0/t1 and token vectors); noted, not numbered
  as a headline for this stack.

## Ported surface (evidence → field)

| whisper.cpp source | Field |
|---|---|
| `include/whisper.h` lines 33–36: `WHISPER_SAMPLE_RATE` 16000, `WHISPER_N_FFT` 400, `WHISPER_HOP_LENGTH` 160, `WHISPER_CHUNK_SIZE` 30 | `core.py` constants, verbatim |
| `src/whisper.cpp` `log_mel_spectrogram` (pads 480000/200, `n_len` / `n_len_org` formulas) | `mel_frame_count`, `padded_frame_count`, `chunk_count`, `frame_start_sample` |
| `src/whisper.cpp` `fill_hann_window` (periodic form) | `hann_window` |
| The mel scale behind the model file's precomputed `filters.data` (loaded at `src/whisper.cpp` lines 1587–1596 — data, not code) | `hz_to_mel` / `mel_to_hz` (HTK closed forms), `mel_filterbank_points`, `mel_centre_frequencies`, `mel_filter_weight`, `fft_bin_frequency` — the math, implemented and hand-checked |
| `whisper_segment` (`src/whisper.cpp` line 442ff: t0, t1, text, tokens) + `whisper_token_data` (`include/whisper.h` line 131ff) | `land_segment` / `land_token_record` / `resolve_record` payload records |
| `g_lang` map (`src/whisper.cpp` lines 262–361, 100 entries) | `lang_data.py` verbatim + `lang_id` / `lang_str` / `lang_str_full` / `lang_max_id` |
| `struct whisper_vocab` special ids (`src/whisper.cpp` lines ~420–431) + `[_LANG_xx]` rule (line 1682) | `SPECIAL_TOKENS`, `TOKEN_*`, `language_token_id` |
| PCM float sample arrays at the `whisper_full` boundary | `land_audio` / `resolve_audio` / `describe_audio` payloads |

## Omitted by name (headline)

The ggml tensor machinery (the silicon substrate under the whole
repo, 28,704,654 B); the model weights and their loading; the
transformer inference itself (encoder/decoder, sampling, VAD);
SIMD/BLAS kernels and the FFT/DFT; the examples' audio I/O
(miniaudio, SDL, stb_vorbis, ffmpeg transcode); grammar/DTW
apparatus beyond naming; bindings and platform ports; tests/CI.
Full list in `whisper-cpp-field/README.md`.
