"""fftw — field conversion (ported subset: double-precision plans).

Plans are landed records, not benchmark results; execution is one
algorithm (the direct DFT) over payloads resolved by their 256-bit
field address. See ../README.md for what is replaced and what is
omitted by name.
"""

from .transform import (
    FFTW_BACKWARD,
    FFTW_FORWARD,
    Plan,
    execute,
    execute_address,
    fetch,
    land_input,
    plan_dft_1d,
    plan_dft_2d,
    plan_dft_r2c_1d,
)

__all__ = [
    "FFTW_FORWARD",
    "FFTW_BACKWARD",
    "Plan",
    "plan_dft_1d",
    "plan_dft_2d",
    "plan_dft_r2c_1d",
    "execute",
    "execute_address",
    "fetch",
    "land_input",
]
