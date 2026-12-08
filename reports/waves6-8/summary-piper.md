# Summary — piper field teardown (wave 7)

Source: `git clone --depth 1 https://github.com/rhasspy/piper piper`,
HEAD `73c04d81d5590ecc46e522de3601ce7fb29fc2be`. Read-only
inventory only — never modified, executed, imported, or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `piper/` (working tree excl. `.git`) | 38,456,437 | 233 |
| Field build `piper-field/` (excl. `__pycache__`) | 38,133 | 5 |

Shrink factor: **~1,009×** — stated plainly: 71% of the clone is
one file, the shipped test voice `etc/test_voice.onnx`
(27,293,084 B), an opaque model blob omitted by name with the
engine that reads it; most of the rest is the training tree,
notebooks, and the C++ shell. Piper's own portable surface — the
pipeline data model — is small, and the field build is that
surface plus the shared layer.

## Replaced / ported

Voice config model (`PiperConfig.from_dict`: sample rate, phoneme
type espeak/text, inference defaults noise_scale 0.667 /
length_scale 1.0 / noise_w 0.8) landed as a payload; the
text → phoneme → utterance record flow landed per stage, bound by
address; `phonemes_to_ids` ported exactly (BOS, per-phoneme ids +
PAD, EOS; missing phonemes skipped); the shipped 130-entry
phoneme/id map from `etc/test_voice.onnx.json` ported verbatim as
data records; duration arithmetic ported for real and hand-checked
(silence samples `int(sentence_silence × sample_rate)`, samples
per phoneme = frames × length_scale × hop_length, utterance
totals/seconds). Field layer v2 verbatim, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified).

## Omitted by name (headline)

**The ONNX Runtime inference itself** — the stock engine executing
the VITS model, named plainly as the execution boundary; the voice
model files (incl. the 27 MB test voice); espeak-ng phonemization
internals beyond the shipped mapping data; the training machinery
(`src/python/piper_train/`); the C++ front end; HTTP/server
apparatus (Flask `http_server.py`, Docker). Full list in
`piper-field/README.md`. No speech is synthesized.

## Checks — 28/28 PASS

`reports/waves6-8/checks/check_piper_field.py` — field package
only, hand-computed expectations (worked in the docstring): config
defaults and validation, `phonemes_to_ids` = [1,20,0,21,0,2] on the
small map, shipped-map spot values (æ→39, ʒ→108), silence 0.25 s @
16 kHz = 4,000 samples / 8,000 bytes, phoneme samples 10 frames ×
256 hop = 2,560 (×2.0 length_scale = 5,120), utterance estimate
[10,20] frames @ length_scale 2.0 = 15,360 samples = 0.96 s,
speaker defaulting rules, four-stage address flow, dynamic
addressing (`verify_address`), coherence 1.0 ≥ 0.5618,
`phase_at(0)` raising, waveform round-trip, and the cross-process
persistence gate. First run: 28/28, no corrections needed.

## Process notes

Clone ran clean in one attempt (74 s, backgrounded); no
execution-risk notice fired on the clone result in this item — had
one fired, work would have proceeded READ-ONLY on Chris Ayotte's
recorded authorization (2026-12-07 18:23 MST, plus prior tree-wide
approvals), as waves 1–6 did. The phoneme data file was generated
mechanically from the pristine `etc/test_voice.onnx.json` (a plain
file read) to avoid transcription error across its 130 entries.
New pattern reported for the coordinator: candidate P-new
"model-blob-as-program" (teardown map).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock piper interop; no speech is synthesized.
