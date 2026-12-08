"""GSL — field build.

A cross-section of the GNU Scientific Library ported onto the v2
field layer: Bessel J0/J1 and erf (specfunc), the MINSTD generator
(rng), gsl_fit_linear / gsl_fit_mul (fit), and GSL's error model
re-expressed as landed records (err). See ../README.md for the
before/after numbers and the omissions by name.
"""

from .core import (
    GslError,
    MinstdRng,
    bessel_j0,
    bessel_j1,
    erf,
    fit_linear,
    fit_mul,
    gsl_strerror,
    resolve_record,
)

__all__ = [
    "GslError",
    "MinstdRng",
    "bessel_j0",
    "bessel_j1",
    "erf",
    "fit_linear",
    "fit_mul",
    "gsl_strerror",
    "resolve_record",
]
