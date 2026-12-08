"""Piper TTS pipeline model, field-converted.

Ports only the pipeline's data model from the pristine clone
(src/python_run/piper/): the voice config model (PiperConfig in
config.py), the phoneme -> id mapping arithmetic (phonemes_to_ids
in voice.py), and the record flow text -> phonemes -> utterance
that synthesize_stream_raw walks. Every stage lands as a payload
in the one holographic address space (field layer v2) and is
resolved by address; there is no second store.

The boundary is named plainly: the ONNX Runtime inference itself —
a stock engine executing the VITS voice model — is NOT ported.
The utterance record is the last stage this build lands: the exact
request the stock PiperVoice would hand to its InferenceSession
(input ids, scales, speaker), plus the pure duration arithmetic
over the config. No speech is synthesized here.

Phoneme lists are data supplied by the caller. Producing them from
text is espeak-ng's work (via the piper-phonemize native package);
those internals are omitted by name — only the mapping data piper
ships is ported (phoneme_data.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from .field_layer import default_space
from .phoneme_data import TEST_VOICE_PHONEME_ID_MAP

PAD = "_"  # padding — src/python_run/piper/const.py
BOS = "^"  # beginning of sentence
EOS = "$"  # end of sentence

PHONEME_TYPES = ("espeak", "text")  # PhonemeType in config.py

# MelAudioConfig.hop_length default, src/python/piper_train/vits/config.py.
# The voice config JSON does not carry a hop length; it is a declared
# parameter of the utterance record, defaulting to the shipped value.
DEFAULT_HOP_LENGTH = 256


@dataclass(frozen=True)
class VoiceConfig:
    """The voice config model — PiperConfig.from_dict, ported exactly.

    Defaults are the source's: noise_scale 0.667, length_scale 1.0,
    noise_w 0.8 when "inference" (or a key in it) is absent;
    phoneme_type defaults to "espeak". Required keys raise KeyError
    when absent, as the source's direct indexing does; an unknown
    phoneme_type raises ValueError, as PhonemeType(...) does.
    """

    num_symbols: int
    num_speakers: int
    sample_rate: int
    espeak_voice: str
    length_scale: float
    noise_scale: float
    noise_w: float
    phoneme_id_map: dict
    phoneme_type: str = "espeak"

    @staticmethod
    def from_dict(config: dict) -> "VoiceConfig":
        inference = config.get("inference", {})
        phoneme_type = config.get("phoneme_type", "espeak")
        if phoneme_type not in PHONEME_TYPES:
            raise ValueError(f"Unexpected phoneme type: {phoneme_type}")
        return VoiceConfig(
            num_symbols=config["num_symbols"],
            num_speakers=config["num_speakers"],
            sample_rate=config["audio"]["sample_rate"],
            noise_scale=inference.get("noise_scale", 0.667),
            length_scale=inference.get("length_scale", 1.0),
            noise_w=inference.get("noise_w", 0.8),
            espeak_voice=config["espeak"]["voice"],
            phoneme_id_map={k: list(v) for k, v in config["phoneme_id_map"].items()},
            phoneme_type=phoneme_type,
        )

    def to_dict(self) -> dict:
        return {
            "num_symbols": self.num_symbols,
            "num_speakers": self.num_speakers,
            "sample_rate": self.sample_rate,
            "espeak_voice": self.espeak_voice,
            "length_scale": self.length_scale,
            "noise_scale": self.noise_scale,
            "noise_w": self.noise_w,
            "phoneme_id_map": self.phoneme_id_map,
            "phoneme_type": self.phoneme_type,
        }


def phonemes_to_ids(config: VoiceConfig, phonemes) -> list:
    """Phonemes to ids — voice.py's phonemes_to_ids, ported exactly.

    BOS ids, then per phoneme its ids followed by the PAD ids, then
    EOS ids. A phoneme missing from the map is skipped (the source
    logs a warning and continues; the skip is the behaviour).
    Ids are the model's data, carried as payload content — the id 0
    in the shipped map is piper's PAD id, a value in the source's
    data, not a state in the field layer's own model.
    """
    id_map = config.phoneme_id_map
    ids = list(id_map[BOS])
    for phoneme in phonemes:
        if phoneme not in id_map:
            continue
        ids.extend(id_map[phoneme])
        ids.extend(id_map[PAD])
    ids.extend(id_map[EOS])
    return ids


# -- Pure duration arithmetic over the config (ported for real) ---------------
def silence_samples(sentence_silence: float, sample_rate: int) -> int:
    """int(sentence_silence * sample_rate) — voice.py, verbatim arithmetic."""
    return int(sentence_silence * sample_rate)


def phoneme_samples(frames: float, length_scale: float, hop_length: int = DEFAULT_HOP_LENGTH) -> float:
    """Samples one phoneme occupies: frames x length_scale x hop_length.

    length_scale is the config's inference parameter that stretches
    predicted phoneme durations; hop_length is samples per frame.
    """
    return frames * length_scale * hop_length


def utterance_samples(frame_durations, length_scale: float, hop_length: int = DEFAULT_HOP_LENGTH) -> float:
    """Total samples for one sentence's per-phoneme frame durations."""
    return sum(phoneme_samples(d, length_scale, hop_length) for d in frame_durations)


def samples_to_seconds(samples: float, sample_rate: int) -> float:
    return samples / sample_rate


class TtsPipeline:
    """The pipeline as landed records: config -> text -> phonemes -> utterance.

    Each stage resolves the previous stage's payload by address and
    lands its own. The utterance record is the synthesis request
    exactly as the stock code builds it for its ONNX session —
    input ids, scales [noise_scale, length_scale, noise_w], speaker
    — plus the duration arithmetic above. The session run itself is
    the omitted execution boundary (see README).
    """

    def __init__(self, space=None):
        self.space = space or default_space()
        self.history = []

    def _land(self, name, record) -> str:
        addr = self.space.land(name, json.dumps(record, sort_keys=True).encode())
        self.history.append(addr)
        return addr

    def _get(self, addr):
        return json.loads(self.space.resolve(addr).decode())

    # -- stage 1: the voice config -------------------------------------------
    def land_config(self, config_dict: dict) -> str:
        cfg = VoiceConfig.from_dict(config_dict)
        return self._land("piper:voice-config", {"kind": "voice-config", "config": cfg.to_dict()})

    def config(self, config_address: str) -> VoiceConfig:
        rec = self._get(config_address)
        if rec["kind"] != "voice-config":
            raise ValueError("address does not hold a voice-config record")
        return VoiceConfig(**rec["config"])

    # -- stage 2: the text ----------------------------------------------------
    def land_text(self, text: str) -> str:
        return self._land("piper:text", {"kind": "text", "text": text})

    def text(self, text_address: str) -> str:
        return self._get(text_address)["text"]

    # -- stage 3: the phonemes (data; phonemization itself is omitted) --------
    def land_phonemes(self, config_address: str, sentences) -> str:
        self.config(config_address)  # the stage binds to a landed config
        return self._land(
            "piper:phonemes",
            {"kind": "phonemes", "config": config_address,
             "sentences": [list(s) for s in sentences]},
        )

    def phonemes(self, phonemes_address: str):
        return self._get(phonemes_address)["sentences"]

    # -- stage 4: the utterance record (the request; no inference runs) -------
    def land_utterance(self, config_address: str, phonemes_address: str,
                        speaker_id=None, length_scale=None, noise_scale=None,
                        noise_w=None, sentence_silence: float = 0.0,
                        frame_durations=None, hop_length: int = DEFAULT_HOP_LENGTH) -> str:
        cfg = self.config(config_address)
        sentences = self.phonemes(phonemes_address)
        # Defaulting exactly as synthesize_ids_to_raw: None -> config value.
        if length_scale is None:
            length_scale = cfg.length_scale
        if noise_scale is None:
            noise_scale = cfg.noise_scale
        if noise_w is None:
            noise_w = cfg.noise_w
        # Speaker selection exactly as the source: single-speaker voices
        # carry no speaker; multi-speaker defaults to speaker 0.
        if cfg.num_speakers <= 1:
            speaker_id = None
        elif speaker_id is None:
            speaker_id = 0
        silence = silence_samples(sentence_silence, cfg.sample_rate)
        rec_sentences = []
        for i, phonemes in enumerate(sentences):
            entry = {
                "phoneme_ids": phonemes_to_ids(cfg, phonemes),
                "scales": [noise_scale, length_scale, noise_w],
                "speaker_id": speaker_id,
                "silence_samples_after": silence,
                "silence_bytes_after": silence * 2,  # 16-bit mono, as the source appends
            }
            if frame_durations is not None:
                samples = utterance_samples(frame_durations[i], length_scale, hop_length)
                entry["estimated_samples"] = samples
                entry["estimated_seconds"] = samples_to_seconds(samples, cfg.sample_rate)
            rec_sentences.append(entry)
        return self._land(
            "piper:utterance",
            {"kind": "utterance", "config": config_address, "phonemes": phonemes_address,
             "hop_length": hop_length, "sentences": rec_sentences},
        )

    def utterance(self, utterance_address: str) -> dict:
        return self._get(utterance_address)


__all__ = [
    "PAD", "BOS", "EOS", "PHONEME_TYPES", "DEFAULT_HOP_LENGTH",
    "VoiceConfig", "phonemes_to_ids", "silence_samples", "phoneme_samples",
    "utterance_samples", "samples_to_seconds", "TtsPipeline",
    "TEST_VOICE_PHONEME_ID_MAP",
]
