"""whisper.cpp, field-converted — the transcription PIPELINE MODEL.

Stock whisper.cpp is a speech-to-text engine whose portable surface
is small — the documented framing parameters (16 kHz, 400-sample
frames, 160-sample hop, 30 s chunks), the mel-scale mathematics
behind its precomputed filters, segment/token record shapes, and
the language/token tables — wrapped around a very large silicon
substrate: the ggml tensor machinery vendored into the repo, model
weights, transformer inference, SIMD/BLAS kernels, and the
examples' audio I/O. This field version ports the portable surface
only, in pure Python stdlib over the field layer v2 (phi walk,
dynamic 256-bit addressing, wave carrier, coherence vs 0.5618,
zero does not exist). It transcribes NOTHING. See ../README.md
for what is omitted by name, and core.py's docstring for the
honest waveform note (audio signal != field carrier).
"""
from .core import (
    CHUNK_SIZE_S, HOP_LENGTH, N_FFT, N_FFT_BINS, N_MEL_DEFAULT,
    N_VOCAB_DEFAULT, SAMPLE_RATE, SPECIAL_TOKENS, STAGE_1_PAD,
    STAGE_2_PAD, TOKEN_BEG, TOKEN_EOT, TOKEN_NOT, TOKEN_NOSP,
    TOKEN_PREV, TOKEN_SOLM, TOKEN_SOT, TOKEN_TRANSCRIBE,
    TOKEN_TRANSLATE, centiseconds_to_samples, chunk_count,
    describe_audio, fft_bin_frequency, frame_start_sample,
    hann_window, hz_to_mel, land_audio, land_segment,
    land_token_record, lang_id, lang_max_id, lang_str, lang_str_full,
    language_token_id, mel_centre_frequencies, mel_filter_weight,
    mel_filterbank_points, mel_frame_count, mel_to_hz,
    padded_frame_count, resolve_audio, resolve_record,
    samples_to_centiseconds,
)
from .lang_data import LANGUAGES
from .field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    default_space, waveform_bits, waveform_phases,
)

__all__ = [n for n in dir() if not n.startswith("_")]
