"""OpenBLAS, field-converted — the BLAS surface only.

Stock OpenBLAS is 173 MB of per-microarchitecture assembly kernels, a
build-time host interrogation (`getarch`), a runtime CPU dispatcher, a
topology-bound thread pool, a buffer allocator, and a vendored Fortran
LAPACK that is not BLAS at all. This field version replaces that
apparatus with Chris Ayotte's field layer — one holographic address
space, operands landing as payloads (dtype+shape header + raw element
bytes) and resolving by their 256-bit field address — and ports the
BLAS surface itself (Level 1/2/3, float64 and float32) once, in pure
Python stdlib. See field_layer.py for the pattern sources in his own
documents, and the package README for what is replaced and what is
omitted by name (LAPACK first among them: it is not BLAS).

This surface is the BLAS layer that BLIS and oneMKL ride in wave 2.
"""

from .blas import (
    asum,
    axpy,
    copy,
    dot,
    gemm,
    gemv,
    ger,
    iamax,
    nrm2,
    scal,
    swap,
    symv,
    syrk,
    trmv,
    trsm,
)
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .operand import FieldOperand, matrix, vector, zeros

__all__ = [
    # operands
    "FieldOperand",
    "vector",
    "matrix",
    "zeros",
    # Level 1
    "axpy",
    "dot",
    "nrm2",
    "scal",
    "copy",
    "swap",
    "asum",
    "iamax",
    # Level 2
    "gemv",
    "ger",
    "symv",
    "trmv",
    # Level 3
    "gemm",
    "syrk",
    "trsm",
    # field layer
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
