# Wave 7 — Stage 3 Review: Runnable Checks (coordinator re-run)

All six check suites re-run by the coordinator from `reports/waves6-8/checks/`:

| Suite | Result | Exit |
|---|---|---|
| check_tokenizers_field.py | 33/33 | 0 |
| check_ffmpeg_field.py | 43/43 | 0 |
| check_whisper_cpp_field.py | 43/43 | 0 |
| check_piper_field.py | 28/28 (ALL PASS) | 0 |
| check_litert_cmsis_field.py | 30/30 | 0 |
| check_hnswlib_field.py | 40/40 | 0 |
| **Wave 7 total** | **217/217** | all 0 |

Oracle quality: expectations hand-computed from the upstreams' own worked examples and constants (BPE merges on toy corpora, CRC table entries, mel-bin values, requantization stages 100 → 75 → 38 vs real 37.5 → 38), or cross-checked against an independent implementation (hnswlib vs brute force; TFLM vs CMSIS requantization signatures). One correction on record: litert-cmsis's first run crashed in the check script itself (a sequencing token fed to `verify_address`); fixed in the script, no expectation or field code changed.

**NOT ESTABLISHABLE (unchanged, programme-wide):** any run on Chris's field computer / Field OS; payload residence in the actual field (the local store is a named stand-in); fidelity to his loader code (not in the corpus — written pattern followed); stock interop (pristine clones never executed, by design); closed internals; performance. FFmpeg codec behaviour and whisper/Piper model-weight behaviour sit behind their named scope boundaries and are not claimed.
