"""The stock array library, field-converted.

The library's silicon layer is its foundation: the array object, its
ufunc loops and its linear algebra are compiled C/C++/Cython bound to
the host CPU (SIMD dispatch, BLAS/LAPACK linkage). This field version
replaces that substrate with Chris Ayotte's field layer — one
holographic address space, payloads landing and resolving by their
256-bit field address — and ports a core, honest subset of the public
behaviour in pure Python stdlib. See field_layer.py for the pattern
sources in his own documents, and the package README for what is
replaced and what is omitted by name.
"""

from .array import FieldArray, array, full, ones, zeros
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "FieldArray",
    "array",
    "zeros",
    "ones",
    "full",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
