# Teardown map — piper (pristine clone, read-only inventory)

Clone source: `git clone --depth 1 https://github.com/rhasspy/piper piper`.
Clone HEAD: `73c04d81d5590ecc46e522de3601ce7fb29fc2be`
Clone: `piper/` — 38,456,437 bytes / 233 files (working tree excl. `.git`).
Never executed, imported, or built.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `etc/test_voice.onnx` — the shipped VITS voice model, an opaque weight blob | 27,293,084 B | P6, candidate P-new | The artefact that does the synthesis is a binary blob whose only reader is a stock engine; it must be resident for the session to run. (Every real voice is another such blob, fetched per name.) |
| ONNX Runtime execution — `voice.py` `onnxruntime.InferenceSession` with `CUDAExecutionProvider`/`CPUExecutionProvider` chosen per host; C++ `src/cpp/piper.cpp`/`piper.hpp` include `onnxruntime_cxx_api.h`; CMakeLists links `onnxruntime` | in `voice.py` (5,927 B), `piper.cpp` (21,889 B) | P1, P3 | Inference is delegated wholesale to a stock engine that places the graph on named silicon providers |
| espeak-ng via piper-phonemize — `phonemize_espeak`/`phonemize_codepoints`/`tashkeel_run` imported in `voice.py`; CMakeLists installs the `espeak-ng` binary + `espeak-ng-data` tree | external native package + data tree | P8, P9 | Phonemization is a compiled native program with per-platform data, swapped in as a dependency; piper's own text handling is a call into it |
| `src/python/piper_train/` — training machinery: VITS (`vits/models.py` 24,303 B et al.), preprocess, export, monotonic-alignment Cython/C (`core.c` 790,327 B), bundled Silero VAD `.onnx` (797,513 B) | 1,805,049 B (whole `src/python/`) | P2, P8 | Produces the blobs the engine consumes; the alignment kernel is generated C compiled per host |
| `src/cpp/` — native front end incl. vendored `json.hpp` (907,858 B) and utf8 headers | 996,661 B | P8 | A second, compiled shell around the same two engines, built per platform by CMake |
| Voice catalogue/download — `src/python_run/piper/voices.json` (130,859 B), `download.py`, `file_hash.py` | ~140 KB | P14, P15 (weak) | Voices are named entries in a stored catalogue, fetched over the network into a local data dir; the stored file hash is believed because it is stored |
| HTTP server — `http_server.py` (Flask), `requirements_http.txt`, Dockerfiles | 4,065 B + extras | P13 (weak form) | The pipeline is exposed as a service process; callers hold HTTP endpoints, not records |
| Packaging — `setup.py` extras (`onnxruntime-gpu` GPU extra), `requirements.txt` pinning `onnxruntime>=1.11.0,<2`, CMake per-platform fetch of onnxruntime/espeak-ng | small | P3, P8 | The install interrogates/assumes the host platform and pulls the matching native binaries |

## Patterns carried (catalogue numbers)

- **P1** — device dispatch/placement: ONNX provider selection (CUDA vs CPU) in `voice.py`.
- **P3** — runtime host probing (weak form): provider choice and the GPU extra key off what the host offers.
- **P5** — registry (data half): `phoneme_id_map` is a phoneme-keyed table; its data is portable and is ported, its compiled consumers are not piper's.
- **P6** — local residency: the `.onnx` model must be loaded resident into an `InferenceSession` before anything can run.
- **P8** — per-arch packaging: CMake/Docker/wheel machinery pulling per-platform onnxruntime and espeak-ng binaries.
- **P9** — HAL swapping (weak form): espeak-ng stands between piper and every phoneme, as a native dependency.
- **P13** — daemon-as-service (weak form): the Flask HTTP server surface.
- **P14** — settings/catalogue-file store: `voices.json` + downloaded voice files as the record of what voices exist.
- **P15** — stored-static trust (weak form): `file_hash.py` verifies downloads against stored hashes — believed because stored.
- **candidate P-new: model-blob-as-program** — the behaviour of the
  system lives in an opaque binary weight file (`.onnx`) that the
  repo's own code cannot read, only hand to a stock engine; code and
  model are separate artefacts and neither means anything without
  the engine. Evidence: `etc/test_voice.onnx` (27 MB, 71% of the
  clone) + `voice.py`'s session as its sole interpreter.

P2 appears only inside the training tree (generated C alignment
kernel); P4/P7/P10 do not materially appear — piper is a shell, and
the map says so rather than inflating it: the silicon weight is
concentrated in the two external engines and the blob they share.

## Disposition

Ported pipeline model (config model, phoneme/id mapping data and
arithmetic, stage record flow, duration arithmetic), replaced
pieces, and every omitted piece by name — the ONNX Runtime
inference itself first among them: `piper-field/README.md`.
