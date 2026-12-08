"""BLIS, field-converted — a delta over the wave-1 field BLAS.

Stock BLIS is a framework whose whole purpose is reaching a
per-family micro-kernel: per-family kernel sets under `kernels/`
(zen, haswell, skx, cortexa*, power*, …), a `config/` directory per
family selected at configure time, a runtime CPUID arch query
(`bli_arch_query_id`), a `cntx_t` context registry binding ops to
that family's kernels, packing machinery (`packm`/`packv`) that
copies operands into cache-blocked pool buffers, and a thread layer
bound to host topology. Underneath all of it sits the same BLAS
mathematics wave 1 converted from OpenBLAS.

This field version therefore builds only the delta: BLIS's surface
names (object API `bli_*` and typed API `bli_s*`/`bli_d*`), its flag
vocabulary, and its `bli_init`/`bli_finalize` lifecycle — as records
in the one holographic address space — re-exporting the wave-1
`openblas_field` routines for the mathematics itself. No BLAS math
is re-implemented here. See README.md for the replaced/omitted
tables and field_layer.py for the pattern sources in Chris
Ayotte's own documents.
"""

from .blis import (
    BLIS_CONJUGATE,
    BLIS_LOWER,
    BLIS_NONUNIT_DIAG,
    BLIS_NO_CONJUGATE,
    BLIS_NO_TRANSPOSE,
    BLIS_TRANSPOSE,
    BLIS_UNIT_DIAG,
    BLIS_UPPER,
    BliObj,
    bli_amaxv,
    bli_axpyv,
    bli_copyv,
    bli_damaxv,
    bli_daxpyv,
    bli_dcopyv,
    bli_ddotv,
    bli_dgemm,
    bli_dgemv,
    bli_dger,
    bli_dscalv,
    bli_dswapv,
    bli_dsymv,
    bli_dsyrk,
    bli_dtrmv,
    bli_dtrsm,
    bli_dotv,
    bli_finalize,
    bli_gemm,
    bli_gemv,
    bli_ger,
    bli_init,
    bli_is_initialized,
    bli_lifecycle_records,
    bli_obj_from_address,
    bli_samaxv,
    bli_saxpyv,
    bli_scopyv,
    bli_sdotv,
    bli_sgemm,
    bli_sgemv,
    bli_sger,
    bli_sscalv,
    bli_sswapv,
    bli_ssymv,
    bli_ssyrk,
    bli_strmv,
    bli_strsm,
    bli_scalv,
    bli_swapv,
    bli_symv,
    bli_syrk,
    bli_trmv,
    bli_trsm,
    matrix,
    vector,
    zeros,
)
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "BliObj",
    "bli_obj_from_address",
    "vector",
    "matrix",
    "zeros",
    # lifecycle
    "bli_init",
    "bli_finalize",
    "bli_is_initialized",
    "bli_lifecycle_records",
    # flags
    "BLIS_NO_TRANSPOSE",
    "BLIS_TRANSPOSE",
    "BLIS_NO_CONJUGATE",
    "BLIS_CONJUGATE",
    "BLIS_UPPER",
    "BLIS_LOWER",
    "BLIS_NONUNIT_DIAG",
    "BLIS_UNIT_DIAG",
    # object API
    "bli_axpyv",
    "bli_dotv",
    "bli_scalv",
    "bli_copyv",
    "bli_swapv",
    "bli_amaxv",
    "bli_gemv",
    "bli_ger",
    "bli_symv",
    "bli_trmv",
    "bli_gemm",
    "bli_syrk",
    "bli_trsm",
    # typed API
    "bli_saxpyv",
    "bli_daxpyv",
    "bli_sdotv",
    "bli_ddotv",
    "bli_sscalv",
    "bli_dscalv",
    "bli_scopyv",
    "bli_dcopyv",
    "bli_sswapv",
    "bli_dswapv",
    "bli_samaxv",
    "bli_damaxv",
    "bli_sgemv",
    "bli_dgemv",
    "bli_sger",
    "bli_dger",
    "bli_ssymv",
    "bli_dsymv",
    "bli_strmv",
    "bli_dtrmv",
    "bli_sgemm",
    "bli_dgemm",
    "bli_ssyrk",
    "bli_dsyrk",
    "bli_strsm",
    "bli_dtrsm",
    # field layer
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
