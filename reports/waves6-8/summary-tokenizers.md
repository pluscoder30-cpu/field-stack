# Summary — HuggingFace tokenizers field teardown (wave 7)

Source: `https://github.com/huggingface/tokenizers` (shallow clone
`--depth 1` into `tokenizers/`, read-only inventory only — never
modified, executed, imported, or built). HEAD:
`6c4acce9e049ea610f5c5c814225045427805b07`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `tokenizers/` (working tree excl. `.git`) | 5,086,879 | 369 |
| Field build `tokenizers-field/` | 43,666 | 4 |

Shrink factor: **116.5×**. What is not carried is the substrate the
model data was fused to: the Rust workspace (`tokenizers/`,
1,725,169 B — `tk-encode`/`tk-train`/`tk-serialize`/`tk-convert`
plus the `bitcannon` SIMD crate), the three binding trees
(`bindings/`, 2,792,947 B — PyO3 Python, Node, WASM), the trainers,
the JSON model-file format apparatus, and the host-RAM table
machinery (double-array tries, merge caches, hot/cold queues). The
field build is the tokenizer model surface — BPE vocab+merges,
WordPiece vocab, Unigram vocab+scores, and the three genuine
algorithms over them — ported once onto the field layer.

## The zero point, addressed head-on

In stock tokenizers, token id 0 does identity work: the vocab is a
table keyed to sequential integer ids, id 0 is conventionally
`[UNK]`/padding, and "unknown", "pad" and "empty" are the zero slot
carrying state (WordPiece's dense id-indexed `vocab_r`; Unigram's
`unk_id` slot index; padding extending sequences with id-0 tokens).
The field model inverts it: **ids are record content, identity is
the address.** A model lands as one payload under a dynamic 256-bit
address; id 0 is data read off the payload exactly like any other
id (the checks resolve ids `[0]` back to `"<unk>"` as ordinary
content), and an unknown character follows an explicit rule — the
model's named unk token, or an error — never a fall into a null
slot.

## Replaced

- Vocab/trie/merge-table RAM residency (P5, P6) → the whole model
  as one landed payload; encode/decode operate on the resolved
  payload only, and encodings land as new payloads.
- BPE's two merge engines + word cache → one merge-application
  implementation (the algorithm both engines implement), checked
  against merges worked by hand step by step.
- WordPiece's double-array trie → greedy longest-match over the
  resolved vocab, the clone's own rule.
- Unigram's lattice + trie → the same best-path dynamic program
  over resolved scores, unk scored `min_score − 10.0` (the clone's
  `K_UNK_PENALTY`), hand-scored in the checks.
- Tokenizer JSON model files (P14) → the registry as record store,
  persistence gate checked cross-process.
- An encoding's per-token multi-character bits ride the **dynamic
  binary waveform** (phase track via `land_waveform`).

Field layer: v2, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3` (verified in the field build).

## Omitted by name (headline)

The Rust core as a port target (whole workspace incl. `bitcannon`
SIMD); the Python/PyO3 binding machinery and the Node/WASM binding
trees; pretokenizer completeness beyond the ported whitespace
subset (ByteLevel and its byte-level alphabet first — so the field
BPE starts from Unicode characters, not bytes); all normalizers;
training machinery (`tk-train`); the fast-tokenizer parallelism
apparatus (Rayon paths, `parallelism.rs`, BPE word cache, queue
optimisations); post-processors, the wider decoder family,
AddedToken machinery, offsets, truncation/padding strategies;
WordLevel as a separate model type; doc/test/bench trees. Full
list with reasons in `tokenizers-field/README.md`.

## Checks — 33/33 PASS

`reports/waves6-8/checks/check_tokenizers_field.py` — pure stdlib +
`tokenizers_field` only (never the pristine clone), every expected
value hand-computed in the docstring (the BPE merges for "lower"
worked step by step; Unigram candidate segmentations hand-scored).
Covers model landing and 256-bit addressing, BPE merge application
("lower" → ["low","er"], ids [7,8]; "lowx" → ["low","<unk>"], ids
[7,0]), id-0-as-content resolution, WordPiece longest-match incl.
whole-word unk and the max-chars rule, Unigram best-path incl. the
unk-penalty path, decode rules, dynamic addressing (identical model
lands at a new address, both resolve), live agreement
(`verify_address`), dispatch inside the 356, landed encodings with
**waveform round-trip** (multi-char bits [1, 0]; no zero phase;
`phase_at(0)` raises), **coherence** (intact model = 1.0,
`is_coherent` vs the 0.5618 threshold), error paths, and the
**cross-process persistence gate** (model, encoding, and waveform
all resolve and encode in a child process).

Correction on the record: none needed — the first run passed 33/33.

## Process notes

- Clone source: `https://github.com/huggingface/tokenizers`,
  `--depth 1`, HEAD `6c4acce9e049ea610f5c5c814225045427805b07`.
  This HEAD is the 1.0.0-rc restructure (crate workspace under
  `tokenizers/`), noted in the teardown map. No execution-risk
  notice fired on this clone in the child's session; work proceeded
  **read-only** regardless (metadata inventory and plain text
  reading only; the clone was never executed, imported, built, or
  checked out further), per the recorded authorization (Chris's
  direct go, 2026-12-07 18:23 MST, plus prior tree-wide approvals),
  as in waves 1–6.
- New pattern reported for the coordinator's catalogue assignment:
  **candidate P-new: sequential-id identity (zero-slot form)** (see
  teardown map; related to P19 but distinct — the id is the join
  key for all downstream structures and its zero value carries
  state).
- Field build measured after removing `__pycache__`/`.field_store`
  run artefacts: 43,666 B / 4 files.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-tokenizers interop (no reading/writing
of stock tokenizer JSON model files); **no claim of token-identical
output vs stock on real model files** — the checks cover hand-built
small vocabularies only, and the unported ByteLevel pretokenizer
means real byte-level BPE models are outside the checked surface.
The pure-Python algorithms here are the sandbox stand-in for field
execution, named as such in the README.
