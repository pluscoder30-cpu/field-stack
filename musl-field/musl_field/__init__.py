"""musl, field-converted — a libc CORE surface over field payloads.

Stock musl is a C library built on the silicon machine's deepest
zero: the null pointer, the zeroed buffer, the '\\0' terminator that
gives every string its length by where it stops. This field version
ports a core surface only — string/memory semantics over landed
wholes whose length lives in a header record (never a terminator
scan), the ctype classification formulas and the verbatim
__ctype_b_loc table, and the portable scalar math subset named in
core.py — in pure Python stdlib over the field layer v2 (phi walk,
dynamic 256-bit addressing, wave carrier, coherence vs 0.5618, zero
does not exist). It is NOT a libc: no ABI, no syscalls, no loader.
See ../README.md for what is omitted by name.
"""
from .core import (
    cbrt, ceil, classify, copysign, ctype_b, fdim, floor, fmax, fmin,
    fmod, fpclassify, frexp, hypot, isalnum, isalpha, isascii, isblank,
    iscntrl, isdigit, isgraph, islower, isprint, ispunct, isspace,
    isupper, isxdigit, isnan, isinf, isfinite, land_bytes, land_text,
    ldexp, llround, lround, memchr, memcmp, memcpy, memmem, memmove,
    memrchr, memset, modf, nearbyint, recorded_length, remainder,
    resolve_bytes, rint, round, signbit, sqrt, strcat, strcasecmp,
    strcmp, strcpy, strcspn, strdup, strchr, strlen, strncasecmp,
    strncat, strncmp, strncpy, strndup, strnlen, strpbrk, strrchr,
    strspn, strstr, toascii, tolower, tokenize,
    toupper, trunc, fabs,
)
from .field_layer import (
    COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace,
    default_space, waveform_bits, waveform_phases,
)

# strtok_r's field form: tokens land as separate payloads.
strtok_r_tokens = tokenize

__all__ = [n for n in dir() if not n.startswith("_")]
