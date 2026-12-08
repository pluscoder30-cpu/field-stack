"""Triton, field-converted.

The stock GPU kernel language and compiler: a Python-spelled language
(`tl`) traced into MLIR, compiled per vendor to PTX/HSACO, specialized
and cached per GPU architecture, and launched through drivers that
dlopen libcuda / libamdhip64. This field version replaces that
substrate with Chris Ayotte's field layer — one holographic address
space, payloads landing and resolving by their 256-bit field address,
dispatch by address across the 356 field units — and ports the
language's portable semantics in pure Python stdlib: @jit kernel
registration, grid launch with program_id, and tl.load / tl.store
over resolved payload arrays by offset masks. The compiler is omitted
by name, not reimplemented. See field_layer.py for the pattern
sources in his own documents, and the package README for what is
replaced and what is omitted by name.
"""

from . import language as tl
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .kernel import KERNEL_REGISTRY, AutotunedKernel, autotune, jit, registry_note
from .payload import FieldPayload, payload

__all__ = [
    "tl",
    "jit",
    "autotune",
    "AutotunedKernel",
    "registry_note",
    "KERNEL_REGISTRY",
    "FieldPayload",
    "payload",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
