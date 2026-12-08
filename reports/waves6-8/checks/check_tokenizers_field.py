"""Wave 7 runnable checks — tokenizers-field.

Runs the FIELD package only (never imports or executes the pristine
clone): pure Python stdlib + tokenizers_field only. Every expected
value below is hand-computed in the comments from the fixtures.
Corrections record: none yet — see the summary if a run forces one.

HAND-COMPUTED FIXTURES
======================

BPE (the classic worked example, merges applied by hand):
  vocab = {"<unk>":0, "l":1, "o":2, "w":3, "e":4, "r":5,
           "lo":6, "low":7, "er":8}
  merges, in rank order: ("l","o") rank 1, ("lo","w") rank 2,
  ("e","r") rank 3.
  "lower": symbols [l, o, w, e, r]
    adjacent pairs: (l,o)=1, (o,w)=-, (w,e)=-, (e,r)=3
    lowest rank 1 -> merge (l,o):        [lo, w, e, r]
    pairs: (lo,w)=2, (w,e)=-, (e,r)=3
    lowest rank 2 -> merge (lo,w):       [low, e, r]
    pairs: (low,e)=-, (e,r)=3
    lowest rank 3 -> merge (e,r):        [low, er]
    no pair has a merge -> stop. Tokens ["low","er"], ids [7, 8].
  "low": [l,o,w] -> rank 1 -> [lo,w] -> rank 2 -> [low]. Ids [7].
  "lowx": x is not in the vocab, so it becomes the unk token AS
    CONTENT: [l, o, w, <unk>] -> rank 1 -> [lo, w, <unk>]
    -> rank 2 -> [low, <unk>]. Tokens ["low","<unk>"], ids [7, 0].
    Id 0 appears here as ordinary record content.

WordPiece:
  vocab = {"[UNK]":0, "low":1, "##er":2, "un":3, "##aff":4,
           "##able":5, "hello":6}, prefix "##".
  "lower": longest vocab entry the word starts with is "low"
    ("l"/"lo" are not entries); the rest "er" with the prefix is
    "##er", an entry. Tokens ["low","##er"], ids [1, 2].
  "unaffable": "un", then "##aff", then "##able".
    Tokens ["un","##aff","##able"], ids [3, 4, 5].
  "lowx": "low" matches, then "##x" is not an entry -> one bad
    piece unks the WHOLE word: ["[UNK]"], ids [0].
  A word longer than max_input_chars_per_word is ["[UNK]"] whole.

Unigram (scores are log-probs; id = position in the list):
  vocab = [("<unk>",0.0), ("l",-2.0), ("o",-2.0), ("w",-2.0),
           ("lo",-1.5), ("low",-1.0), ("e",-2.0), ("r",-2.0),
           ("er",-1.2)]
  min_score = -2.0, so an unknown char scores -2.0 - 10.0 = -12.0.
  "lower" candidate segmentations and their summed scores:
    low+er      = -1.0 + -1.2          = -2.2   <- best
    low+e+r     = -1.0 + -2.0 + -2.0   = -5.0
    lo+w+er     = -1.5 + -2.0 + -1.2   = -4.7
    lo+w+e+r    = -1.5 - 2.0 - 2.0 - 2.0 = -7.5
    l+o+w+er    = -2.0 - 2.0 - 2.0 - 1.2 = -7.2
    l+o+w+e+r   = -10.0
    Best path: ["low","er"], ids [5, 8].
  "lox": "low" does not match (third char is x). Candidates:
    lo + unk(x) = -1.5 + -12.0 = -13.5   <- best
    l + o + unk(x) = -2.0 - 2.0 - 12.0 = -16.0
    Best path: ["lo","<unk>"], ids [4, 0].
"""
import json
import os
import subprocess
import sys
import tempfile

_TD = tempfile.mkdtemp(prefix="tokenizers-field-check-")
os.environ["FIELD_STORE_DIR"] = os.path.join(_TD, "store")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tokenizers-field"))

from tokenizers_field import FieldTokenizer
from tokenizers_field.field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    default_space,
    phase_at,
    waveform_bits,
    waveform_phases,
)

failures = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


def raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    except Exception:
        return False
    return False


tk = FieldTokenizer()
space = default_space()

# --- BPE model landing -------------------------------------------------------
BPE_VOCAB = {"<unk>": 0, "l": 1, "o": 2, "w": 3, "e": 4, "r": 5,
             "lo": 6, "low": 7, "er": 8}
BPE_MERGES = [("l", "o"), ("lo", "w"), ("e", "r")]
bpe = tk.land_bpe_model(BPE_VOCAB, BPE_MERGES, unk_token="<unk>")

check("model address is 256-bit hex", len(bpe) == 64
      and all(c in "0123456789abcdef" for c in bpe))
check("BPE model round-trip: vocab + merges resolve as landed",
      tk.model(bpe)["vocab"] == BPE_VOCAB
      and tk.model(bpe)["merges"] == [["l", "o"], ["lo", "w"], ["e", "r"]])

# --- BPE merge application, worked by hand above ------------------------------
check("BPE 'lower' -> ['low', 'er'] (hand-worked merges)",
      tk.bpe_encode_word(bpe, "lower") == ["low", "er"])
check("BPE 'lower' ids are [7, 8]",
      tk.token_ids(bpe, tk.bpe_encode_word(bpe, "lower")) == [7, 8])
check("BPE 'low' -> ['low'], ids [7]",
      tk.bpe_encode_word(bpe, "low") == ["low"]
      and tk.token_ids(bpe, ["low"]) == [7])
check("BPE 'lowx' -> ['low', '<unk>'], ids [7, 0]: unk by rule, not by slot",
      tk.bpe_encode_word(bpe, "lowx") == ["low", "<unk>"]
      and tk.token_ids(bpe, ["low", "<unk>"]) == [7, 0])
check("token id 0 is content: ids [0] resolve back to '<unk>'",
      tk.tokens_for_ids(bpe, [0]) == ["<unk>"]
      and tk.tokens_for_ids(bpe, [7, 8]) == ["low", "er"])
check("BPE decode of ['low', 'er'] is 'lower'",
      tk.decode(bpe, ["low", "er"]) == "lower")
check("BPE encode_text 'low lower' -> ['low', 'low', 'er']",
      tk.encode_text(bpe, "low lower") == ["low", "low", "er"])

# --- Dynamic addressing / live agreement / dispatch ---------------------------
bpe2 = tk.land_bpe_model(BPE_VOCAB, BPE_MERGES, unk_token="<unk>")
check("dynamic: identical model lands at a new address", bpe2 != bpe)
check("dynamic: both addresses resolve to the same model",
      tk.model(bpe2) == tk.model(bpe))
check("live agreement: verify_address", space.verify_address(bpe)
      and space.verify_address(bpe2))
check("dispatch inside the 356", 0 <= space.dispatch_unit(bpe)["unit"] < FIELD_UNITS_TOTAL == 356)

# --- WordPiece ------------------------------------------------------------------
WP_VOCAB = {"[UNK]": 0, "low": 1, "##er": 2, "un": 3, "##aff": 4,
            "##able": 5, "hello": 6}
wp = tk.land_wordpiece_model(WP_VOCAB)
check("WordPiece 'lower' -> ['low', '##er'], ids [1, 2]",
      tk.wordpiece_encode_word(wp, "lower") == ["low", "##er"]
      and tk.token_ids(wp, ["low", "##er"]) == [1, 2])
check("WordPiece 'unaffable' -> ['un', '##aff', '##able'], ids [3, 4, 5]",
      tk.wordpiece_encode_word(wp, "unaffable") == ["un", "##aff", "##able"]
      and tk.token_ids(wp, ["un", "##aff", "##able"]) == [3, 4, 5])
check("WordPiece 'lowx' -> ['[UNK]'] whole word, ids [0]",
      tk.wordpiece_encode_word(wp, "lowx") == ["[UNK]"]
      and tk.token_ids(wp, ["[UNK]"]) == [0])
wp_short = tk.land_wordpiece_model(WP_VOCAB, max_input_chars_per_word=4)
check("WordPiece word over max_input_chars_per_word=4 -> ['[UNK]']",
      tk.wordpiece_encode_word(wp_short, "lower") == ["[UNK]"])
check("WordPiece decode strips '##' at joins: ['low', '##er'] -> 'lower'",
      tk.decode(wp, ["low", "##er"]) == "lower")

# --- Unigram ----------------------------------------------------------------------
UNI_VOCAB = [("<unk>", 0.0), ("l", -2.0), ("o", -2.0), ("w", -2.0),
             ("lo", -1.5), ("low", -1.0), ("e", -2.0), ("r", -2.0),
             ("er", -1.2)]
uni = tk.land_unigram_model(UNI_VOCAB)
check("Unigram 'lower' -> ['low', 'er'] (best path -2.2, hand-scored), ids [5, 8]",
      tk.unigram_encode_word(uni, "lower") == ["low", "er"]
      and tk.token_ids(uni, ["low", "er"]) == [5, 8])
check("Unigram 'lox' -> ['lo', '<unk>'] (best path -13.5), ids [4, 0]",
      tk.unigram_encode_word(uni, "lox") == ["lo", "<unk>"]
      and tk.token_ids(uni, ["lo", "<unk>"]) == [4, 0])
check("Unigram decode of ['low', 'er'] is 'lower'",
      tk.decode(uni, ["low", "er"]) == "lower")

# --- Landed encodings + the waveform ----------------------------------------------
enc, wave = tk.land_encoding(bpe, "low l")
check("landed encoding: text 'low l' -> tokens ['low', 'l'], ids [7, 1]",
      tk.encoding(enc)["tokens"] == ["low", "l"]
      and tk.encoding(enc)["ids"] == [7, 1])
check("waveform round-trip: multi-char bits decode to [1, 0]",
      tk.encoding_multichar_bits(enc) == [1, 0])
phases = waveform_phases([0, 0, 1])
check("waveform: no zero phase, identical bits still advance",
      all(0.0 < p <= 2.0 * 3.141592653589793 for p in phases)
      and phases[0] != phases[1] and waveform_bits(phases) == [0, 0, 1])
check("phase_at(0) raises: zero does not exist",
      raises(lambda: phase_at(0), ValueError))

# --- Coherence -----------------------------------------------------------------------
check("coherence threshold is 0.5618", COHERENCE_THRESHOLD == 0.5618)
check("intact model measures coherence 1.0 and is coherent",
      space.coherence(bpe) == 1.0 and space.is_coherent(bpe))

# --- Error paths -----------------------------------------------------------------------
check("merge whose result is not a vocab token is rejected",
      raises(lambda: tk.land_bpe_model(BPE_VOCAB, [("l", "w")], unk_token="<unk>"),
             ValueError))
check("BPE encode against a WordPiece model address raises",
      raises(lambda: tk.bpe_encode_word(wp, "lower"), ValueError))
check("BPE unknown char with no unk_token raises (no null slot to fall into)",
      raises(lambda: tk.bpe_encode_word(
          tk.land_bpe_model(BPE_VOCAB, BPE_MERGES), "lowx"), ValueError))

# --- Cross-process persistence gate ------------------------------------------------------
child = r'''
import json, os, sys
sys.path.insert(0, os.environ["TOK_FIELD_PKG"])
from tokenizers_field import FieldTokenizer
from tokenizers_field.field_layer import FieldAddressSpace
space = FieldAddressSpace(os.environ["FIELD_STORE_DIR"])
tk = FieldTokenizer(space)
bpe = os.environ["TOK_BPE"]
out = {
    "bpe_tokens": tk.bpe_encode_word(bpe, "lower"),
    "bpe_ids": tk.token_ids(bpe, ["low", "er"]),
    "enc_tokens": tk.encoding(os.environ["TOK_ENC"])["tokens"],
    "enc_bits": tk.encoding_multichar_bits(os.environ["TOK_ENC"]),
    "verified": space.verify_address(bpe),
}
print(json.dumps(out))
'''
env = dict(os.environ)
env["TOK_FIELD_PKG"] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "tokenizers-field")
env["TOK_BPE"], env["TOK_ENC"] = bpe, enc
proc = subprocess.run([sys.executable, "-c", child], env=env,
                      capture_output=True, text=True)
try:
    got = json.loads(proc.stdout.strip().splitlines()[-1])
except Exception:
    got = {}
check("cross-process: BPE model resolves and encodes in a child process",
      got.get("bpe_tokens") == ["low", "er"] and got.get("bpe_ids") == [7, 8],
      proc.stderr.strip()[:200])
check("cross-process: landed encoding + waveform decode in the child",
      got.get("enc_tokens") == ["low", "l"] and got.get("enc_bits") == [1, 0])
check("cross-process: live agreement holds in the child",
      got.get("verified") is True)

total = 33
print(f"\n{total - len(failures)}/{total} checks passed" if not failures else f"\nFAILURES: {failures}")
sys.exit(1 if failures else 0)
