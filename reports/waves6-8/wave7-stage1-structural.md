# Wave 7 — Stage 1 Review: Structural Verification (coordinator rollup)

Coordinator re-measured every tree after delivery (children's before-numbers matched everywhere except hnswlib, +11 B at rollup — rollup numbers govern; `__pycache__` removed before after-measurement, afters then matched children exactly).

| Item | Before (bytes / files) | After (bytes / files) | Factor |
|---|---|---|---|
| tokenizers | 5,086,879 / 369 | 43,666 / 4 | 116.5× |
| FFmpeg | 95,671,277 / 11,588 | 58,194 / 4 | 1,644.0× |
| whisper.cpp | 46,145,541 / 2,340 | 47,728 / 5 | 966.8× |
| Piper | 38,456,437 / 233 | 38,133 / 5 | 1,008.5× |
| LiteRT Micro + CMSIS-NN | 64,333,566 / 6,128 (tflite-micro 28,391,735/1,822 + cmsis-nn 35,941,831/4,306) | 44,235 / 4 | 1,454.3× |
| hnswlib | 379,649 / 67 | 47,114 / 4 | 8.1× |
| **Wave 7 total** | **250,073,349 / 20,725** | **279,070 / 26** | **896.1×** |

- Shared field layer: md5 `29458ebe5af20dee81f8d09396ff1ad3` (v2) verified byte-identical in all 6 packages by coordinator sweep.
- Shape uniformity: 4–5 files per package (field_layer.py + field build + README; whisper/piper carry one extra data file each), matching the programme shape.
- Scoped labels carried: FFmpeg's ported public-header surface is 590,144 B = 0.62% of the clone — the before number is the whole tree and the factor is read with that label; Piper's clone is 71% one shipped test voice (27,293,084 B), omitted by name with its engine; hnswlib's modest 8.1× stated plainly (a small, already-lean library).

**Stage 1 verdict: verified.**
