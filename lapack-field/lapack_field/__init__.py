"""LAPACK, field-converted — the factorization core.

This package closes the named omission of the OpenBLAS field
conversion (wave 1), where all of LAPACK was omitted by name: it is
not BLAS. Here the factorization core — LU with partial pivoting,
Householder QR, the symmetric eigenproblem, and SVD for small
matrices — is ported for real onto Chris Ayotte's field layer v2:
operands land as payloads at 256-bit dynamic addresses, routines
resolve them by address, compute, and land factors as new payloads.

The BLAS layer underneath is the already-converted OpenBLAS-field
surface, ridden not re-converted: the factorizations are written
over its Level 1/2/3 shapes (IDAMAX/DSCAL/DGER inside DGETRF,
DLARF-shaped reflector application inside DGEQRF, DDOT/DNRM2 inside
the Jacobi eigensolvers). See the package README for what is ported,
what is replaced, and every omission by name.
"""

from .core import dgeqrf, dgesvd, dgetrf, dgetrs, dsyev
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .operand import FieldOperand, matrix, vector

__all__ = [
    "FieldOperand",
    "matrix",
    "vector",
    "dgetrf",
    "dgetrs",
    "dgeqrf",
    "dsyev",
    "dgesvd",
    "FIELD_UNITS_TOTAL",
    "FieldAddressSpace",
    "default_space",
]
