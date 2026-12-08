"""The tokenizer model surface, field-converted.

Stock HuggingFace tokenizers (pristine clone, read-only) keeps a
tokenizer model as silicon-resident tables: a vocab hash map from
token string to a sequential integer id, a merge-rank table for BPE,
a double-array trie for WordPiece, a Viterbi lattice for Unigram —
all of it indexed by the integer id, so the id IS the identity:
token id 0 (conventionally `[UNK]` / the padding token) is a working
state value, and "unknown" is whatever falls back to that slot.

The field model inverts exactly that, and says so head-on:

* **Ids are record content, identity is the address.** A model —
  vocab + merges (BPE), vocab + continuing-subword prefix
  (WordPiece), vocab + scores (Unigram) — lands as ONE payload in
  the one holographic address space and is identified by its dynamic
  256-bit field address. The integer ids inside the vocab, id 0
  included, are data the payload carries, no different from a merge
  rank or a Unigram score. Token id 0 does no identity work here:
  `[UNK]` is a token whose *content* happens to carry the number 0,
  resolved like every other token by resolving the model payload.
  There is no zero state in the model: an unknown character is
  handled by an explicit rule (the model's named unk token, as
  content) or an error — never by falling into a null slot.
* **Encode/decode are operations over resolved payloads only.** An
  encode resolves the model payload by address, runs the algorithm
  on the resolved vocab/merges/scores, and lands the encoding as a
  new payload. Nothing is mutated in place; a model never changes
  under an encoding that references it.

Ported for real (pure Python stdlib, checked by hand in the checks):

* **BPE merge application** — the algorithm of the stock merge
  engines (`merge_multipass` / `merge_hot_cold_queue` in the clone's
  `tk-encode` crate): start from the pretoken's symbols, repeatedly
  apply the lowest-ranked adjacent pair merge everywhere it occurs,
  until no adjacent pair has a merge. Portable string math, ported
  as-is. The stock engines' queue/multipass optimisations are
  performance apparatus over the same algorithm, not the algorithm.
* **WordPiece greedy longest-match** — the algorithm of
  `tokenize_word` in the clone's WordPiece model: longest vocab
  entry the word starts with, then the longest entry the rest
  starts with once the continuing-subword prefix is prepended; a
  piece with no entry makes the whole word the unk token; a word
  longer than `max_input_chars_per_word` is the unk token.
* **Unigram best-path (Viterbi)** — the dynamic program of the
  clone's Unigram model: over character positions, the segmentation
  maximising the summed piece scores, with an unknown character
  carried as a single-character unk piece scored
  `min_score - 10.0` (the clone's `K_UNK_PENALTY`).

The pretokenizer subset ported is whitespace splitting only (see
README "Omitted by name" for the boundary): `encode_text` splits on
whitespace and encodes each pretoken independently, which is the
shape stock tokenizers give a model after their pretokenizer stage.
"""

from __future__ import annotations

import json

from .field_layer import default_space, waveform_bits

UNK_PENALTY = 10.0  # the clone's K_UNK_PENALTY (unigram lattice)


def _land_json(space, name: str, obj) -> str:
    return space.land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address: str):
    return json.loads(space.resolve(address).decode("utf-8"))


class FieldTokenizer:
    """Tokenizer models as landed payloads; encode/decode over them.

    The object holds no model state — only the space. Every model
    and every encoding is a payload resolved by address.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()

    # -- model landing ---------------------------------------------------------
    def land_bpe_model(self, vocab: dict, merges, unk_token=None) -> str:
        """Land a BPE model: vocab {token: id} + ordered merge pairs.

        Merge rank is the pair's position in the list (rank 1 is the
        first merge — ranks start at 1; there is no rank zero). Each
        merge's parts and its concatenation must be vocab tokens:
        a merge the vocab cannot name is rejected, not defaulted.
        """
        merges = [list(pair) for pair in merges]
        for a, b in merges:
            if a not in vocab or b not in vocab:
                raise ValueError(f"merge parts must be vocab tokens: {a!r} {b!r}")
            if a + b not in vocab:
                raise ValueError(f"merge result {a + b!r} must be a vocab token")
        if unk_token is not None and unk_token not in vocab:
            raise ValueError("unk_token must be a vocab token")
        return _land_json(self.space, "model:bpe",
                          {"type": "bpe_model", "vocab": dict(vocab),
                           "merges": merges, "unk_token": unk_token})

    def land_wordpiece_model(self, vocab: dict, unk_token: str = "[UNK]",
                             continuing_subword_prefix: str = "##",
                             max_input_chars_per_word: int = 100) -> str:
        """Land a WordPiece model: vocab {token: id} + its config."""
        if unk_token not in vocab:
            raise ValueError("unk_token must be a vocab token")
        return _land_json(self.space, "model:wordpiece",
                          {"type": "wordpiece_model", "vocab": dict(vocab),
                           "unk_token": unk_token,
                           "continuing_subword_prefix": continuing_subword_prefix,
                           "max_input_chars_per_word": max_input_chars_per_word})

    def land_unigram_model(self, vocab_scores, unk_token: str = "<unk>") -> str:
        """Land a Unigram model: an ordered [(token, score)] vocab.

        As in the clone, a token's id is its position in this list —
        content of the record, carried in the payload. The unk token
        must be in the vocab (the clone requires at least <unk>).
        """
        vocab = [[tok, float(score)] for tok, score in vocab_scores]
        tokens = [tok for tok, _ in vocab]
        if unk_token not in tokens:
            raise ValueError("unk_token must be in the unigram vocab")
        return _land_json(self.space, "model:unigram",
                          {"type": "unigram_model", "vocab": vocab,
                           "unk_token": unk_token,
                           "unk_id": tokens.index(unk_token),
                           "min_score": min(score for _, score in vocab)})

    def model(self, model_address: str) -> dict:
        obj = _resolve_json(self.space, model_address)
        if obj.get("type") not in ("bpe_model", "wordpiece_model", "unigram_model"):
            raise ValueError("address does not resolve to a tokenizer model")
        return obj

    # -- BPE ---------------------------------------------------------------------
    def _bpe_symbols(self, model: dict, word: str) -> list[str]:
        vocab = model["vocab"]
        symbols = []
        for ch in word:
            if ch in vocab:
                symbols.append(ch)
            elif model["unk_token"] is not None:
                symbols.append(model["unk_token"])
            else:
                raise ValueError(f"character {ch!r} not in vocab and no unk_token")
        return symbols

    def bpe_encode_word(self, model_address: str, word: str) -> list[str]:
        """Apply the model's merges to one pretoken, lowest rank first.

        The genuine merge-application algorithm: while any adjacent
        pair has a merge, take the lowest-ranked such pair and merge
        every occurrence of it, left to right; repeat.
        """
        model = self.model(model_address)
        if model["type"] != "bpe_model":
            raise ValueError("not a BPE model")
        ranks = {tuple(pair): rank + 1 for rank, pair in enumerate(model["merges"])}
        symbols = self._bpe_symbols(model, word)
        while len(symbols) > 1:
            best_rank, best_pair = None, None
            for i in range(len(symbols) - 1):
                rank = ranks.get((symbols[i], symbols[i + 1]))
                if rank is not None and (best_rank is None or rank < best_rank):
                    best_rank, best_pair = rank, (symbols[i], symbols[i + 1])
            if best_pair is None:
                break
            merged, i = [], 0
            while i < len(symbols):
                if (i < len(symbols) - 1
                        and (symbols[i], symbols[i + 1]) == best_pair):
                    merged.append(symbols[i] + symbols[i + 1])
                    i += 2
                else:
                    merged.append(symbols[i])
                    i += 1
            symbols = merged
        return symbols

    # -- WordPiece -----------------------------------------------------------------
    def wordpiece_encode_word(self, model_address: str, word: str) -> list[str]:
        """Greedy longest-match-first, exactly the clone's rule."""
        model = self.model(model_address)
        if model["type"] != "wordpiece_model":
            raise ValueError("not a WordPiece model")
        vocab, prefix = model["vocab"], model["continuing_subword_prefix"]
        if len(word) > model["max_input_chars_per_word"]:
            return [model["unk_token"]]
        out, start = [], 0
        while start < len(word):
            end, match = len(word), None
            while end > start:
                piece = word[start:end] if start == 0 else prefix + word[start:end]
                if piece in vocab:
                    match = piece
                    break
                end -= 1
            if match is None:
                return [model["unk_token"]]  # one bad piece unks the whole word
            out.append(match)
            start = end
        return out

    # -- Unigram ---------------------------------------------------------------------
    def unigram_encode_word(self, model_address: str, word: str) -> list[str]:
        """Best-path segmentation: maximise the summed piece scores.

        Dynamic program over character positions (the clone's
        Viterbi lattice, in its portable form): best[i] is the best
        total score for word[:i] and the piece that achieved it.
        Unknown characters are single-char unk pieces scored
        min_score - K_UNK_PENALTY. Ties keep the earlier candidate
        in vocab order (strict >), stated here so the hand checks
        can rely on it.
        """
        model = self.model(model_address)
        if model["type"] != "unigram_model":
            raise ValueError("not a Unigram model")
        vocab = model["vocab"]
        unk_score = model["min_score"] - UNK_PENALTY
        n = len(word)
        best = [None] * (n + 1)
        best[0] = (0.0, None)  # (total score, (prev_pos, token))
        for end in range(1, n + 1):
            for start in range(end):
                if best[start] is None:
                    continue
                piece = word[start:end]
                for token, score in vocab:
                    if token == piece:
                        cand = best[start][0] + score
                        if best[end] is None or cand > best[end][0]:
                            best[end] = (cand, (start, token))
                if end - start == 1:
                    cand = best[start][0] + unk_score
                    if best[end] is None or cand > best[end][0]:
                        best[end] = (cand, (start, model["unk_token"]))
        if best[n] is None:
            raise ValueError("no segmentation found")
        out, pos = [], n
        while pos > 0:
            prev, token = best[pos][1]
            out.append(token)
            pos = prev
        return list(reversed(out))

    # -- dispatch / decode -----------------------------------------------------------
    def encode_word(self, model_address: str, word: str) -> list[str]:
        model = self.model(model_address)
        fn = {"bpe_model": self.bpe_encode_word,
              "wordpiece_model": self.wordpiece_encode_word,
              "unigram_model": self.unigram_encode_word}[model["type"]]
        return fn(model_address, word)

    def token_ids(self, model_address: str, tokens) -> list[int]:
        """The vocab ids of tokens — record content, read off the model.

        For Unigram the id is the token's position in the ordered
        vocab list; for BPE/WordPiece it is the vocab map's value.
        Id 0 is returned exactly like any other id: it is content.
        """
        model = self.model(model_address)
        if model["type"] == "unigram_model":
            index = {tok: i for i, (tok, _) in enumerate(model["vocab"])}
            return [index[t] for t in tokens]
        return [model["vocab"][t] for t in tokens]

    def tokens_for_ids(self, model_address: str, ids) -> list[str]:
        model = self.model(model_address)
        if model["type"] == "unigram_model":
            return [model["vocab"][i][0] for i in ids]
        by_id = {i: t for t, i in model["vocab"].items()}
        return [by_id[i] for i in ids]

    def decode(self, model_address: str, tokens) -> str:
        """Tokens back to text: concatenation, with WordPiece's
        continuing-subword prefix removed at joins (the clone's
        WordPiece decoder rule for the ported subset)."""
        model = self.model(model_address)
        if model["type"] == "wordpiece_model":
            prefix = model["continuing_subword_prefix"]
            return "".join(t[len(prefix):] if t.startswith(prefix) else t
                           for t in tokens)
        return "".join(tokens)

    # -- text level (whitespace pretokenizer subset) ----------------------------------
    def encode_text(self, model_address: str, text: str) -> list[str]:
        out = []
        for pretoken in text.split():
            out.extend(self.encode_word(model_address, pretoken))
        return out

    def land_encoding(self, model_address: str, text: str) -> tuple[str, str]:
        """Encode text and land the encoding as a payload.

        Returns (encoding_address, waveform_address). Whether each
        token is a multi-character (merged / subword-continued)
        token is binary state, so it rides the dynamic binary
        waveform alongside the encoding payload — never a static
        row of 0/1 at rest.
        """
        tokens = self.encode_text(model_address, text)
        bits = [1 if len(t) > 1 else 0 for t in tokens]
        wave_addr = self.space.land_waveform(f"encwave:{model_address[:12]}", bits)
        enc_addr = _land_json(self.space, "encoding",
                              {"type": "encoding", "model": model_address,
                               "text": text, "tokens": tokens,
                               "ids": self.token_ids(model_address, tokens),
                               "waveform": wave_addr})
        return enc_addr, wave_addr

    def encoding(self, encoding_address: str) -> dict:
        obj = _resolve_json(self.space, encoding_address)
        if obj.get("type") != "encoding":
            raise ValueError("address does not resolve to an encoding")
        return obj

    def encoding_multichar_bits(self, encoding_address: str) -> list[int]:
        """Decode the encoding's waveform track to per-token bits."""
        obj = self.encoding(encoding_address)
        phases = json.loads(self.space.resolve(obj["waveform"]).decode("utf-8"))
        return waveform_bits(phases)
