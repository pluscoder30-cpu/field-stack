"""toybox, field-converted — a representative core-utility subset.

Stock toybox is one multicall C binary holding ~200 single-purpose
tools, dispatched by argv[0] and bound to host syscalls. This field
version replaces the multicall machinery with per-tool functions
over field payloads in one holographic address space (field layer
v2: phi walk, dynamic 256-bit addressing, wave carrier, coherence
vs 0.5618, zero does not exist). Ported tools, named in the README:
cat, echo, printf, ls, wc, head, tail, basename, dirname, and
true/false — whose stock job is literally producing an exit state,
and whose field state rides the dynamic binary waveform instead of
resting at 0/1. Everything else is omitted by name/family.
"""
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .tools import ExitState, Toybox, field_false, field_true

__all__ = [
    "Toybox",
    "ExitState",
    "field_true",
    "field_false",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
