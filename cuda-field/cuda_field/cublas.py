"""cuBLAS surface under cuBLAS names — field-converted, riding openblas_field.

cuBLAS is BLAS on top of the CUDA runtime (NVIDIA's public cuBLAS
documentation, saved in cuda-docs/cublas-index.html): a handle-bound
library whose operands are device pointers and whose storage is
column-major. In the field the handle is a call record, the pointers
are field addresses in the one space (the cuda runtime surface in
runtime.py), and the mathematics rides the wave-1 openblas_field BLAS
conversion — one implementation per routine, no per-SM kernels.

Datatype is kept, never promoted: cublasGemmEx carries an explicit
data/compute type in stock CUDA precisely so mixed types can be
requested; here the compute type must equal the operands' recorded
dtype or the call raises (P7 — no unified-type promotion anywhere).

Storage convention: as in stock cuBLAS, matrix payloads behind the
pointers are column-major flat lists; they are decoded to logical
matrices, computed on, and written back column-major.
"""
from __future__ import annotations

import os
import sys

_SIBLING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "openblas-field")
if os.path.isdir(_SIBLING) and _SIBLING not in sys.path:
    sys.path.insert(0, _SIBLING)

import openblas_field as _ob  # noqa: E402

from .field_layer import default_space as _cuda_space  # noqa: E402
from .runtime import read_alloc, write_alloc  # noqa: E402

CUBLAS_STATUS_SUCCESS = 0
CUDA_R_64F = "float64"
CUDA_R_32F = "float32"
_OPS = {0: "N", 1: "T", 2: "T", "N": "N", "T": "T", "C": "T"}


class CublasHandle:
    """The field form of cublasHandle_t: a record of calls, not a device context."""

    def __init__(self):
        self.calls = []
        self.stream = None
        self.destroyed = False

    def record(self, routine, result_ptr=None):
        entry = {"seq": len(self.calls) + 1, "routine": routine, "result": result_ptr}
        self.calls.append(entry)
        return entry

    def __repr__(self):
        return f"CublasHandle(calls={len(self.calls)})"


def cublasCreate():
    return CublasHandle()


def cublasDestroy(handle):
    handle.destroyed = True
    return CUBLAS_STATUS_SUCCESS


def cublasSetStream(handle, stream):
    handle.stream = stream
    return CUBLAS_STATUS_SUCCESS


def cublasGetStream(handle):
    return handle.stream


def _op(trans):
    try:
        return _OPS[trans]
    except KeyError:
        raise ValueError(f"unsupported cublasOperation_t {trans!r}")


def _check_types(ptrs, data_type, compute_type=None):
    dtypes = []
    for p in ptrs:
        dt, _ = read_alloc(p)
        dtypes.append(dt)
    if len(set(dtypes)) != 1:
        raise ValueError(f"cuBLAS operand dtypes must all match (no promotion), got {dtypes}")
    if data_type is not None and dtypes[0] != data_type:
        raise ValueError(f"operands are {dtypes[0]}, call declares {data_type} (no promotion)")
    if compute_type is not None and compute_type != dtypes[0]:
        raise ValueError(f"compute type {compute_type} != data type {dtypes[0]} (no promotion)")
    return dtypes[0]


def _colmajor_to_rows(flat, rows, cols):
    return [[flat[j * rows + i] for j in range(cols)] for i in range(rows)]


def _rows_to_colmajor(rows):
    m = len(rows)
    n = len(rows[0]) if m else 0
    return [rows[i][j] for j in range(n) for i in range(m)]


def cublasGemmEx(handle, transa, transb, m, n, k, alpha, A, lda, B, ldb,
                 beta, C, ldc, compute_type=None, data_type="float64", algo=None):
    """C := alpha*op(A)*op(B) + beta*C, via openblas_field.gemm.

    A, B, C are cuda pointers (field addresses) holding column-major
    float64 payloads. The datatype is kept: compute_type, if given,
    must equal the operands' dtype — a mixed-type request raises
    instead of promoting (stock GemmEx's mixed-precision surface is
    the P7 instance in this domain and is not reproduced)."""
    ta, tb = _op(transa), _op(transb)
    _check_types([A, B, C], data_type, compute_type)
    _, a_flat = read_alloc(A)
    _, b_flat = read_alloc(B)
    _, c_flat = read_alloc(C)
    a_rows = _colmajor_to_rows(a_flat, m, k) if ta == "N" else _colmajor_to_rows(a_flat, k, m)
    b_rows = _colmajor_to_rows(b_flat, k, n) if tb == "N" else _colmajor_to_rows(b_flat, n, k)
    c_rows = _colmajor_to_rows(c_flat, m, n)
    result = _ob.gemm(ta, tb, float(alpha),
                      _ob.matrix(a_rows, dtype="float64", space=_cuda_space()),
                      _ob.matrix(b_rows, dtype="float64", space=_cuda_space()),
                      float(beta), _ob.matrix(c_rows, dtype="float64", space=_cuda_space()))
    write_alloc(C, _rows_to_colmajor(result.tolist()))
    if handle is not None:
        handle.record("cublasGemmEx", C)
    return CUBLAS_STATUS_SUCCESS


def cublasDgemm(handle, transa, transb, m, n, k, alpha, A, lda, B, ldb, beta, C, ldc):
    return cublasGemmEx(handle, transa, transb, m, n, k, alpha, A, lda, B, ldb,
                        beta, C, ldc, data_type="float64")


def cublasAxpy(handle, n, alpha, x, incx, y, incy):
    """y := alpha*x + y, via openblas_field.axpy. Strides must be 1."""
    if incx != 1 or incy != 1:
        raise ValueError("field cuBLAS surface carries unit strides only")
    _check_types([x, y], None)
    _, xv = read_alloc(x)
    _, yv = read_alloc(y)
    result = _ob.axpy(float(alpha), _ob.vector(xv[:n], dtype="float64", space=_cuda_space()),
                      _ob.vector(yv[:n], dtype="float64", space=_cuda_space()))
    write_alloc(y, result.tolist())
    if handle is not None:
        handle.record("cublasAxpy", y)
    return CUBLAS_STATUS_SUCCESS


cublasDaxpy = cublasAxpy


def cublasDdot(handle, n, x, incx, y, incy):
    """Return x . y (stock writes through a result pointer; the field
    surface returns the scalar directly — noted in the README)."""
    if incx != 1 or incy != 1:
        raise ValueError("field cuBLAS surface carries unit strides only")
    _check_types([x, y], None)
    _, xv = read_alloc(x)
    _, yv = read_alloc(y)
    out = _ob.dot(_ob.vector(xv[:n], dtype="float64", space=_cuda_space()), _ob.vector(yv[:n], dtype="float64", space=_cuda_space()))
    if handle is not None:
        handle.record("cublasDdot", None)
    return float(out)


def cublasDscal(handle, n, alpha, x, incx):
    if incx != 1:
        raise ValueError("field cuBLAS surface carries unit strides only")
    _check_types([x], None)
    _, xv = read_alloc(x)
    result = _ob.scal(float(alpha), _ob.vector(xv[:n], dtype="float64", space=_cuda_space()))
    write_alloc(x, result.tolist())
    if handle is not None:
        handle.record("cublasDscal", x)
    return CUBLAS_STATUS_SUCCESS


def cublasDgemv(handle, trans, m, n, alpha, A, lda, x, incx, beta, y, incy):
    """y := alpha*op(A)*x + beta*y, via openblas_field.gemv. A is m x n column-major."""
    if incx != 1 or incy != 1:
        raise ValueError("field cuBLAS surface carries unit strides only")
    t = _op(trans)
    _check_types([A, x, y], None)
    _, a_flat = read_alloc(A)
    _, xv = read_alloc(x)
    _, yv = read_alloc(y)
    a_rows = _colmajor_to_rows(a_flat, m, n)
    result = _ob.gemv(t, float(alpha), _ob.matrix(a_rows, dtype="float64", space=_cuda_space()),
                      _ob.vector(xv, dtype="float64", space=_cuda_space()), float(beta),
                      _ob.vector(yv, dtype="float64", space=_cuda_space()))
    write_alloc(y, result.tolist())
    if handle is not None:
        handle.record("cublasDgemv", y)
    return CUBLAS_STATUS_SUCCESS
