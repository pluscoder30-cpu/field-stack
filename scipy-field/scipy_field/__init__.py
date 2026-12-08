"""scipy — field conversion (ported slice over the numpy-field shape).

SciPy rides NumPy the way LAPACK rides BLAS; this build rides the
numpy-field conversion the same way — it reuses the numpy-field
payload convention (header: encoding + shape, then values) and does
not re-convert NumPy. Ported, for real, on the v2 field layer:
golden-section minimization (optimize), direct convolution + FIR
lfilter (signal), normal pdf/cdf + descriptive stats (stats), and a
CSR matrix in the SuiteSparse shape (sparse). Everything else in
SciPy is omitted BY NAME in ../README.md.
"""

from .scipy_field import (
    GOLDEN_RATIO,
    CSRMatrix,
    convolve,
    convolve_address,
    describe,
    describe_address,
    fetch,
    lfilter_fir,
    lfilter_fir_address,
    minimize_scalar_golden,
    norm_cdf,
    norm_cdf_address,
    norm_pdf,
)

__all__ = [
    "GOLDEN_RATIO",
    "CSRMatrix",
    "convolve",
    "convolve_address",
    "describe",
    "describe_address",
    "fetch",
    "lfilter_fir",
    "lfilter_fir_address",
    "minimize_scalar_golden",
    "norm_cdf",
    "norm_cdf_address",
    "norm_pdf",
]
