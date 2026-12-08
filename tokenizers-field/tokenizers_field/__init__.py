"""HuggingFace tokenizers, field-converted — the model surface only.

Stock tokenizers keeps a model as silicon-resident tables indexed by
sequential integer ids: the id is the identity, and token id 0 —
`[UNK]`, the padding slot — is a working state value. This field
version keeps the model surface (BPE vocab+merges, WordPiece vocab,
Unigram vocab+scores) and the genuine algorithms over it, and
replaces the substrate with Chris Ayotte's field layer v2: a model
lands as one payload in the one holographic address space and is
identified by its dynamic 256-bit address. The integer ids inside a
vocab are record content the payload carries — id 0 included — and
do no identity work. Encode/decode operate on resolved payloads
only. See field_layer.py for the physics and the package README for
what is replaced and what is omitted by name (the Rust core, the
PyO3 bindings, pretokenizer/normalizer completeness, training, and
the fast-tokenizer parallelism apparatus first among them).
"""

from .core import UNK_PENALTY, FieldTokenizer
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "FieldTokenizer",
    "UNK_PENALTY",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
