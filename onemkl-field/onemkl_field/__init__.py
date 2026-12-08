"""oneMKL (oneMath in the current public oneAPI spec), field-converted
— API-surface rebuild from public material only.

oneMKL is closed source. Nothing proprietary was seen, fetched, or
cloned: the surface inventoried here comes from the published oneAPI
specification (uxlfoundation/oneAPI-spec, oneMath element) and Intel's
public oneMKL documentation. The spec defines two memory models —
SYCL buffers and USM pointers — both existing to manage device
residency. In the field both collapse to one thing: payloads land in
the one holographic address space and resolve by their 256-bit hash
address. The queue becomes a dispatch-context record, not a device.

Implemented: the BLAS domain surface under oneMKL's names, for a
representative subset (gemm, gemv, axpy, dot), in both surface styles,
riding the wave-1 openblas_field BLAS conversion. DFT, RNG, LAPACK,
VM and sparse BLAS are omitted by name — see the package README.
"""
from .blas_onemkl import (
    BufferHandle,
    Queue,
    USMPointer,
    axpy_buffer,
    axpy_usm,
    buffer_matrix,
    buffer_vector,
    default_queue,
    dot_buffer,
    dot_usm,
    gemm_buffer,
    gemm_usm,
    gemv_buffer,
    gemv_usm,
    usm_matrix,
    usm_vector,
)
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "Queue", "default_queue", "BufferHandle", "USMPointer",
    "buffer_vector", "buffer_matrix", "usm_vector", "usm_matrix",
    "gemm_buffer", "gemm_usm", "gemv_buffer", "gemv_usm",
    "axpy_buffer", "axpy_usm", "dot_buffer", "dot_usm",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space",
]
