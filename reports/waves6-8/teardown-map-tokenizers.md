# Teardown map — HuggingFace tokenizers (pristine clone, read-only inventory)

Clone source: `https://github.com/huggingface/tokenizers` (shallow clone, `--depth 1`)
Clone: `tokenizers/` — 5,086,879 bytes / 369 files (working tree excl. `.git`).
HEAD: `6c4acce9e049ea610f5c5c814225045427805b07`. Read-only only —
never executed, imported, or built. (No execution-risk notice fired
on this clone in the child's session; the read-only discipline was
followed regardless, as in waves 1–6.)

Note on the clone's shape: this HEAD is the 1.0.0-rc restructure —
the Rust core is a workspace of crates under `tokenizers/`
(`tk-encode`, `tk-train`, `tk-serialize`, `tk-convert`, `bitcannon`),
with `tokenizers/src/lib.rs` (11,685 B) as the top crate's surface.

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `tokenizers/tk-encode/` — the encode core: models (BPE/WordPiece/Unigram/WordLevel), normalizers, pre_tokenizers, decoders, vocab stores | 795,958 B | P5, P6, candidate P-new | Vocabs are host-RAM hash maps / tries keyed to sequential integer ids; models exist only as RAM-resident tables behind the Rust core |
| BPE merge engines: `tk-encode/src/models/bpe/merge_multipass.rs` (12,140 B), `merge_hot_cold_queue.rs` (9,939 B), `pair_map.rs`, `tables.rs` (15,233 B), plus the word cache in `models/bpe/model.rs` (17,212 B) | ~66,000 B | P6, P10-adjacent | Two optimised engines + a cache over the one merge algorithm — the apparatus exists to make host-RAM table lookups fast; the algorithm itself is portable string math |
| WordPiece model `tk-encode/src/models/wordpiece/mod.rs` (16,581 B): vocab compiled into a yada double-array trie; `vocab_r` a dense id-indexed array (`vec![None; max_id + 1]`) | 16,581 B | P5, P6, candidate P-new | Identity is the dense integer id: the reverse vocab is literally an array indexed by id, holes and all |
| Unigram model + lattice: `tk-encode/src/models/unigram/model.rs` (15,997 B), `lattice.rs` (23,977 B), `trie.rs`; `unk_id: Option<usize>` an index into the vocab vec; `K_UNK_PENALTY = 10.0` | ~50,000 B | candidate P-new | Id = position in the vocab vector; unk is a slot index, and the model errors if the slot is absent |
| `tokenizers/bitcannon/` — SIMD token classification crate | 309,825 B | P2, P9 | Per-ISA SIMD implementations of classification kernels |
| `tokenizers/tk-train/` — trainers for all four model types | 188,643 B | P3-adjacent | Training is a host batch process over corpora on disk |
| `tokenizers/tk-serialize/` — the tokenizer JSON format (schemas, from_json/to_json, vendored schemas) | 200,141 B | P14 | The model's persistent form is a JSON file format with its own schema apparatus |
| `tokenizers/tk-convert/` — converters from other formats (sentencepiece etc.) | 74,439 B | — | Format-conversion surface, not the model |
| `bindings/python/src/` — PyO3 binding machinery: `tokenizer.rs` (26,853 B), `compiled.rs` (14,804 B), `encoding.rs`, `parallelism.rs` (1,959 B — the `TOKENIZERS_PARALLELISM` / Rayon fork-safety apparatus) | 154,904 B | P10, P24-adjacent | One model maintained across ABIs (Rust core ↔ Python objects); parallelism is a host thread pool with fork hazards that need managing |
| `bindings/node/` + `bindings/wasm/` — the same model in two more ABIs | 2,456,597 B | P24 | Twin (here triple) ABI surfaces for one model |
| `bindings/python/python/tokenizers/` — the Python veneer (`models.py`, `normalizers.py`, `pre_tokenizers.py`, `.pyi` stubs) | 51,756 B | P24 | Stub/veneer layer over the PyO3 surface |
| Pretokenizers + normalizers (`tk-encode/src/pre_tokenizers/`, `normalizers/`): ByteLevel regex split, unicode-script splitters, Precompiled normalizers, NFKC | (in tk-encode) | P5 | Behaviour selected from named-component registries composed per tokenizer |
| `docs/`, crate tests/benches, `.github/` | 448,593 B + remainder | P8 | Docs/CI and per-target build apparatus (`.cargo/`, per-binding build configs) |

## Patterns carried (catalogue numbers)

- **P5** — registries: model/normalizer/pretokenizer/decoder
  behaviour is selected from named-component registries and composed
  per tokenizer; the vocab itself is the master key table.
- **P6** — local-memory residency: vocabs, tries, merge tables and
  the BPE word cache must be resident in host RAM before any encode
  can touch them; the model *is* its RAM tables.
- **P2 / P9** — per-silicon copies: `bitcannon`'s SIMD variants.
- **P10** — thread topology binding, in Rayon form: parallel encode
  over a host thread pool, with `parallelism.rs` managing fork
  safety around it.
- **P14** — settings-file record store, in JSON-model-file form:
  the model's persistence is a file format (`tk-serialize` schemas),
  re-parsed at load.
- **P24** — twin ABI surfaces, tripled: Rust core, PyO3 Python,
  Node, WASM — the same model maintained in every ABI.
- **candidate P-new: sequential-id identity (zero-slot form)** —
  a token's identity is its sequential integer id in the vocab
  table, and id 0 is a working state value: conventionally `[UNK]`
  or padding, so "unknown", "pad" and "empty" are all the zero
  slot doing identity work (WordPiece's dense `vocab_r` array
  indexed by id; Unigram's `unk_id` as a vocab index; padding
  strategies extending sequences with id-0 tokens). Closely related
  to P19 (sequential-number identity, inode form) but distinct in
  kind: here the number is not just a name, it is the join key for
  every downstream structure, and its zero value carries state.
  **Field disposition:** ids are record content inside the landed
  model payload; identity is the dynamic 256-bit address assigned
  at landing. Id 0 is returned and resolved exactly like any other
  content value, and no operation falls back to it.

P1/P4 do not appear (no device tiers — encoding is host-CPU work),
P3 appears only weakly (host feature detection in the build), P7
does not appear.

## Honest thickness note

The model data at the centre of this library — a vocab, a merge
list, a score table — is a few kilobytes for the hand-checkable
surface and pure portable math. The clone's five megabytes are the
substrate the data was fused to: a Rust workspace, a SIMD crate,
three binding trees, a file format with schemas, trainers, and the
RAM-table apparatus (tries, caches, queues) that makes table
lookups fast on silicon. The field conversion therefore ports the
model surface and its three genuine algorithms (BPE merges,
WordPiece longest-match, Unigram best-path) onto the one address
space, and omits the substrate by name. The one real algorithmic
boundary is ByteLevel: stock BPE in the wild runs over a byte-level
alphabet produced by a pretokenizer this conversion does not port,
so the field BPE starts from Unicode characters — named in the
README, and the reason no token-identical claim is made against
stock on real model files.

## Disposition

Ported model surface, replaced pieces, and every omitted piece by
name: the tables in `tokenizers-field/README.md`. The Rust core as
a port target, the PyO3/binding machinery, pretokenizer/normalizer
completeness beyond the whitespace subset, training, and the
parallelism apparatus are omitted by name.
