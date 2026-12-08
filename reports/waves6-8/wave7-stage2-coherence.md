# Wave 7 — Stage 2 Review: Internal Coherence (coordinator)

Scope read against each item's teardown map and README; arithmetic re-derived from the children's worked values, which the coordinator spot-checked against the summaries.

- **tokenizers** — BPE/WordPiece/Unigram genuinely ported and exercised on hand-worked corpora (byte-level pretokenization, merge ranks, WordPiece longest-match with `##` continuation, Unigram Viterbi), not stubbed. Vocab ids filed as P19's family (see catalogue note); the zero-slot — id 0 as a working special token — named as the sharpest form of the sequential-id habit.
- **FFmpeg** — AVRational arithmetic, av_rescale_q rounding modes and all eight CRC tables ported for real from the public headers; the packet header at this HEAD is `libavcodec/packet.h` (correction recorded against the wave brief's expectation). Codec internals named as the scope boundary, not silently skipped. Stream sequential-index identity filed under P19.
- **whisper.cpp** — log-mel math ported and checked ( Hann window, DFT bin powers, mel filterbank, log range clamp); ggml named as the silicon substrate (28,704,654 B) and omitted by name. Time-as-token numbered P25.
- **Piper** — phoneme→id→duration→mel chain ported; the .onnx test voice (27.3 MB, 71% of the clone) omitted by name. Model-blob-as-program numbered P26.
- **LiteRT Micro + CMSIS-NN** — requantization worked digit-by-digit and cross-checked between the TFLM and CMSIS signatures; the tensor arena argued as a distinct pattern and numbered P27 (placement as one init-time plan vs P6's runtime residency management), with the child's "P6, purest form" fallback filing recorded.
- **hnswlib** — HNSW search cross-checked against an independent brute-force oracle (exact match, not self-consistency); modest factor stated without inflation; ids filed under P19, label tables under P15.

Catalogue dispositions this wave: P25 (time-as-token), P26 (model-blob-as-program), P27 (the planned static arena) numbered; tokenizers/ffmpeg/hnswlib sequential-id cases filed as further instances of P19 (hnswlib label tables as P15 in lookup form). The catalogue now stands at P1–P27.

**Stage 2 verdict: internally coherent.** No item claims a surface its README does not name; every omission is by name.
