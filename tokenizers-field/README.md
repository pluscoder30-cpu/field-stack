# HuggingFace tokenizers — field conversion

The fast-tokenizers library, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, addresses assigned as models land, models resolved by their
dynamic 256-bit field address (see `tokenizers_field/field_layer.py`
and `../reports/waves6-8/field-layer-extension.md` for the physics:
phi phase walk, zero does not exist — binary state rides the dynamic
binary waveform — wave carrier, coherence vs 0.5618).

## Honest starting point

A tokenizer model is small, portable data: a vocab, and for BPE an
ordered merge list; for Unigram a score per vocab entry. What makes
the stock clone 5,086,879 bytes is everything around that data that
exists only because of silicon: a Rust core workspace (`tokenizers/`,
1,725,169 B — the `tk-encode`/`tk-train`/`tk-serialize`/`tk-convert`
crates plus a SIMD crate, `bitcannon`), three language binding trees
(`bindings/` — Python/PyO3, Node, WASM; 2,792,947 B together), and
the machinery that keeps vocabularies resident in host RAM as hash
maps, double-array tries, and merge caches indexed by sequential
integer ids.

And the id is the model's identity problem, stated head-on: **in
stock tokenizers, token id 0 does identity work.** The vocab is a
map from token string to a sequential integer; id 0 is conventionally
`[UNK]` or the padding token, decoders and downstream code treat
"0" as a working state (unknown, pad, empty), and a token is
referenced everywhere by that number. The field model inverts it:
**ids are record content, identity is the address.** A model lands
as one payload and is identified by its dynamic 256-bit address;
the ids inside its vocab — 0 included — are data the payload
carries, read off it like a merge rank or a Unigram score. `[UNK]`
is a token whose content happens to carry the number 0. An unknown
character is handled by an explicit rule (the model's named unk
token) or an error; nothing falls into a null slot, because zero
does not exist in the model.

So this conversion ports the tokenizer **model surface**, once, in
**pure Python stdlib**, on the field layer:

- **Models land as payloads** — BPE (vocab + merges), WordPiece
  (vocab + continuing-subword prefix + max word length), Unigram
  (ordered vocab + scores, id = position, carried as content).
- **Encode/decode are operations over resolved payloads.** An
  encode resolves the model by address, runs the algorithm, and
  lands the encoding as a new payload; the model is never mutated.
- **Encodings land too**, with their per-token multi-character bits
  carried on the dynamic binary waveform (phase track), never a
  static row of 0/1 at rest.

What is ported, genuinely (each checked by hand in the checks):

- **BPE merge application** — start from the pretoken's symbols,
  repeatedly apply the lowest-ranked adjacent pair merge everywhere
  it occurs until no pair merges. This is the algorithm the clone's
  two merge engines (`merge_multipass`, `merge_hot_cold_queue`)
  both implement; the engines' queue/multipass optimisations are
  performance apparatus over it, not the algorithm.
- **WordPiece greedy longest-match** — longest vocab entry the word
  starts with, then the longest entry the rest starts with once the
  `##` continuing-subword prefix is prepended; one unmatched piece
  makes the whole word the unk token; over-long words are the unk
  token. (The clone's double-array trie is the lookup apparatus;
  the rule is the algorithm.)
- **Unigram best-path (Viterbi)** — the segmentation maximising
  summed piece scores, as a dynamic program over character
  positions; an unknown character is a single-char unk piece scored
  `min_score − 10.0` (the clone's `K_UNK_PENALTY`).
- **The whitespace pretokenizer subset**: `encode_text` splits on
  whitespace and encodes each pretoken independently — the shape a
  model sees after a pretokenizer stage. That is the named subset;
  everything beyond it is omitted by name below.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| Vocab as a host-RAM hash map / double-array trie keyed by token string, value = sequential integer id (P5, P6); the id as the token's identity everywhere downstream | The whole model as one landed payload, identified by its dynamic 256-bit address; ids are content inside the payload, resolved with it |
| Token id 0 / `[UNK]` / padding slot as a working state value (candidate P-new: sequential-id identity, zero-slot form) | No zero state: unk is a named token carried as content (id 0 included, doing no identity work); an unknown input follows an explicit rule or raises |
| BPE merge engines `merge_multipass.rs` + `merge_hot_cold_queue.rs` + the word cache in `models/bpe/model.rs` (P6, P10-adjacent) | One merge-application implementation in `core.py` over the resolved merge list; no cache — resolution is one lookup |
| WordPiece's yada double-array vocab trie (`models/wordpiece/mod.rs`) | Longest-match over the resolved vocab dict; the trie was lookup apparatus for host RAM |
| Unigram's Viterbi lattice + trie (`models/unigram/lattice.rs`, 23,977 B) | The same best-path dynamic program over the resolved vocab+scores, in `core.py` |
| The tokenizer JSON file format (`tk-serialize/`, model files on disk) as the model's persistence (P14-adjacent) | The registry is the record store: a model persists by landing, and the persistence gate is checked cross-process |
| PyO3 Python binding surface (`bindings/python/src/tokenizer.rs`, 26,853 B) presenting the Rust core to Python | The field API itself: pure Python, one surface (P24's disposition) |

## Omitted by name (no silent skips)

- **The Rust core as a port target** — the whole `tokenizers/`
  workspace: `tk-encode` (795,958 B), `tk-train`, `tk-serialize`,
  `tk-convert`, and `bitcannon` (309,825 B of SIMD classification
  apparatus, P2/P9). The portable algorithms inside it are ported
  (above); the Rust implementation, its crates, and its SIMD are
  not a port target.
- **The Python/PyO3 binding machinery** — `bindings/python/src/`
  (154,904 B of PyO3 glue: `tokenizer.rs`, `encoding.rs`,
  `compiled.rs`, the stub generator in `bindings/python/tools/`),
  and the Node (`bindings/node/`, 2,385,403 B) and WASM
  (`bindings/wasm/`) binding trees. A pure-Python field build has
  no foreign ABI to bind.
- **Pretokenizer completeness beyond the ported subset** — the
  ported subset is whitespace splitting only. Omitted by name:
  ByteLevel (the byte-level alphabet and its GPT-2-style regex
  split), BertPreTokenizer, punctuation/digit/unicode-script
  splitters, Split/Metaspace/Sequence compositions
  (`tk-encode/src/pre_tokenizers/`). Consequence, stated plainly:
  the field BPE starts from Unicode characters, not byte-level
  symbols, so it does not reproduce byte-level BPE models.
- **Normalizer completeness** — all of `tk-encode/src/normalizers/`
  (BERT lowercasing/accent stripping, Precompiled sentencepiece
  normalizers, NFKC/unicode normalisation, Replace/Strip/Prepend
  chains) and the piece normalizers. No normalizer stage is ported;
  input text is encoded as given.
- **Training machinery** — `tk-train/` (188,643 B: BPE/WordPiece/
  Unigram/WordLevel trainers, progress and trainer plumbing). The
  field build consumes models; it does not train them.
- **The fast-tokenizer parallelism apparatus** — the Rayon-based
  parallel encode paths and `bindings/python/src/parallelism.rs`
  (the `TOKENIZERS_PARALLELISM` machinery, fork-safety warnings and
  thread-pool control, P10), plus the BPE word cache and the
  merge engines' hot/cold queue optimisations. Field dispatch is
  by address across the 356 units; there is no host thread pool.
- **Post-processors, decoders beyond the ported rule, added tokens,
  and the rest of the pipeline surface** — TemplateProcessing /
  BertProcessing post-processors, the decoder family beyond plain
  concatenation (+ WordPiece `##` stripping, which is ported),
  `AddedToken` special-token machinery, offsets/alignment mapping,
  truncation/padding strategies (padding is stock's zero doing
  identity work in its purest form — a sequence extended with id-0
  slots — and has no field equivalent here), and model-file
  conversion (`tk-convert`, hub download in `from_pretrained.rs`).
- **WordLevel as a separate model** — a whole-word vocab lookup;
  it is subsumed by the resolved-vocab reads above and not carried
  as a fourth model type.
- **The clone's test/bench/doc trees** — `docs/`, crate `tests/`
  and `benches/`, `bindings/*/test(s)/`. Not part of the ported
  model surface; the field build carries its own checks (see
  `../reports/waves6-8/checks/check_tokenizers_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour run
and are checked in this sandbox (see `../reports/waves6-8/`). Payload
residence in Chris's actual field, and any run on his field computer
or Field OS, are not establishable here and are not claimed. The
pure-Python algorithms here are the sandbox stand-in for field
execution, named as such. This build does not import, link, or
execute stock tokenizers anywhere, does not read or write stock
tokenizer JSON model files, and **does not claim token-identical
output against stock tokenizers on real model files** — the checks
cover hand-built small vocabularies only, worked by hand, and the
byte-level pretokenizer gap named above means real byte-level BPE
models are outside the checked surface.
