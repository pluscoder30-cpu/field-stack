"""Piper, field-converted — the TTS pipeline model only.

Stock piper is a shell around two external engines: espeak-ng
(via the piper-phonemize native package) turns text into phonemes,
and ONNX Runtime executes a VITS voice model (a .onnx blob, 27 MB
for the shipped test voice) to turn phoneme ids into audio. This
field version ports the pipeline's own data model, once, in pure
Python stdlib: the voice config model, the phoneme/id mapping data
and arithmetic, and the text -> phoneme -> utterance record flow,
each stage landed as a payload in one holographic address space
(field layer v2), resolved by address. The utterance record is
where the pipeline stops: the ONNX inference itself is the omitted
execution boundary, and no speech is synthesized.
"""
from .core import (
    BOS,
    DEFAULT_HOP_LENGTH,
    EOS,
    PAD,
    PHONEME_TYPES,
    TEST_VOICE_PHONEME_ID_MAP,
    TtsPipeline,
    VoiceConfig,
    phoneme_samples,
    phonemes_to_ids,
    samples_to_seconds,
    silence_samples,
    utterance_samples,
)
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "TtsPipeline", "VoiceConfig", "phonemes_to_ids", "silence_samples",
    "phoneme_samples", "utterance_samples", "samples_to_seconds",
    "PAD", "BOS", "EOS", "PHONEME_TYPES", "DEFAULT_HOP_LENGTH",
    "TEST_VOICE_PHONEME_ID_MAP",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "COHERENCE_THRESHOLD", "default_space",
]
