"""oneMKL BLAS surface under oneMKL's names — field-converted.

The public oneAPI specification (oneMath element, formerly oneMKL)
defines every BLAS routine twice: once taking ``sycl::buffer<T,1>``
arguments (the buffer model, where SYCL accessors manage residency
and dependencies) and once taking USM pointers plus input/output
``sycl::event`` dependencies (the pointer model), both taking a
``sycl::queue`` bound to a hardware device as the first argument.

In the field there is one holographic address space and no device to
be resident on, so the two surfaces collapse: a buffer-style handle
and a USM-style handle are two names for the same kind of thing — a
payload that landed and got its 256-bit hash address as it landed.
Both styles resolve by that address, compute through the already
field-converted BLAS surface in ``openblas_field`` (wave 1), and land
the result as a new payload. The ``queue`` is a dispatch-context
record, not a device: it records the call and the dispatch of the
result address across the 356-unit constitution.

No unified-type promotion: dtype is carried in each payload's header
(by openblas_field's operand encoding); mismatched dtypes raise.
"""
from __future__ import annotations

import os
import sys

# openblas-field is a sibling build in this teardown tree.
_SIBLING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "openblas-field")
if os.path.isdir(_SIBLING) and _SIBLING not in sys.path:
    sys.path.insert(0, _SIBLING)

import openblas_field as _ob  # noqa: E402
from openblas_field import FieldOperand  # noqa: E402

# NOTE: operands land in openblas_field's default space (its field_layer
# is the same shared layer). Dispatch must go through each operand's own
# space object — a second FieldAddressSpace over the same store would
# hold a stale in-memory registry. The persisted registry on disk is
# the shared record; fresh instances reload it.


class Queue:
    """A dispatch-context record — the field replacement for sycl::queue.

    Stock: a queue names a hardware device (and subdevice partition);
    all computation is enqueued on that device. Field: there is no
    device to bind to. A Queue records calls made in its context and,
    for each result, the field unit its address dispatches to.
    """

    def __init__(self, name="default"):
        self.name = str(name)
        self.calls = []  # list of dicts: routine, style, result address, dispatch

    def record(self, routine, style, result):
        dispatch = None
        address = None
        if isinstance(result, FieldOperand):
            address = result.address
            dispatch = result._space.dispatch_unit(address)
        entry = {"routine": routine, "style": style,
                 "result_address": address, "dispatch": dispatch}
        self.calls.append(entry)
        return entry

    def __repr__(self):
        return f"Queue(name={self.name!r}, calls={len(self.calls)})"


def default_queue():
    return Queue()


class BufferHandle:
    """Buffer-model handle: wraps a landed FieldOperand.

    Stock analogue: ``sycl::buffer<T,1>`` + accessors managing device
    residency. Here the handle simply carries the field address.
    """
    style = "buffer"

    def __init__(self, operand):
        if not isinstance(operand, FieldOperand):
            raise TypeError("BufferHandle wraps a FieldOperand")
        self.operand = operand

    @property
    def address(self):
        return self.operand.address

    def tolist(self):
        return self.operand.tolist()


class USMPointer:
    """USM-model handle: wraps a landed FieldOperand.

    Stock analogue: a device-accessible USM pointer from
    ``sycl::malloc_device`` / ``malloc_shared``, valid only on the
    queue's device. Here the 'pointer' is the field address itself —
    resolvable anywhere, because there is one space.
    """
    style = "usm"

    def __init__(self, operand):
        if not isinstance(operand, FieldOperand):
            raise TypeError("USMPointer wraps a FieldOperand")
        self.operand = operand

    @property
    def address(self):
        return self.operand.address

    def tolist(self):
        return self.operand.tolist()


def _unwrap(x):
    if isinstance(x, (BufferHandle, USMPointer)):
        return x.operand
    if isinstance(x, FieldOperand):
        return x
    raise TypeError(f"expected BufferHandle, USMPointer or FieldOperand, got {type(x).__name__}")


def buffer_vector(values, dtype="float64"):
    return BufferHandle(_ob.vector(values, dtype=dtype))


def buffer_matrix(rows, dtype="float64"):
    return BufferHandle(_ob.matrix(rows, dtype=dtype))


def usm_vector(values, dtype="float64"):
    return USMPointer(_ob.vector(values, dtype=dtype))


def usm_matrix(rows, dtype="float64"):
    return USMPointer(_ob.matrix(rows, dtype=dtype))


def _event(queue, routine, result):
    """The USM surface's return value: stock returns a sycl::event.
    Field: an event is a plain completion record — the call has
    completed synchronously in this sandbox stand-in, and the record
    carries the result address and its dispatch."""
    entry = queue.record(routine, "usm", result)
    return {"routine": routine, "complete": True,
            "result_address": entry["result_address"], "dispatch": entry["dispatch"]}


# --- gemm -------------------------------------------------------------------
def gemm_buffer(queue, transa, transb, alpha, a, b, beta, c):
    result = _ob.gemm(transa, transb, alpha, _unwrap(a), _unwrap(b), beta, _unwrap(c))
    queue.record("gemm", "buffer", result)
    return BufferHandle(result)


def gemm_usm(queue, transa, transb, alpha, a, b, beta, c, dependencies=()):
    result = _ob.gemm(transa, transb, alpha, _unwrap(a), _unwrap(b), beta, _unwrap(c))
    return USMPointer(result), _event(queue, "gemm", result)


# --- gemv -------------------------------------------------------------------
def gemv_buffer(queue, trans, alpha, a, x, beta, y):
    result = _ob.gemv(trans, alpha, _unwrap(a), _unwrap(x), beta, _unwrap(y))
    queue.record("gemv", "buffer", result)
    return BufferHandle(result)


def gemv_usm(queue, trans, alpha, a, x, beta, y, dependencies=()):
    result = _ob.gemv(trans, alpha, _unwrap(a), _unwrap(x), beta, _unwrap(y))
    return USMPointer(result), _event(queue, "gemv", result)


# --- axpy -------------------------------------------------------------------
def axpy_buffer(queue, alpha, x, y):
    result = _ob.axpy(alpha, _unwrap(x), _unwrap(y))
    queue.record("axpy", "buffer", result)
    return BufferHandle(result)


def axpy_usm(queue, alpha, x, y, dependencies=()):
    result = _ob.axpy(alpha, _unwrap(x), _unwrap(y))
    return USMPointer(result), _event(queue, "axpy", result)


# --- dot ----------------------------------------------------------------------
def dot_buffer(queue, x, y):
    result = _ob.dot(_unwrap(x), _unwrap(y))
    queue.record("dot", "buffer", None)
    return result


def dot_usm(queue, x, y, dependencies=()):
    result = _ob.dot(_unwrap(x), _unwrap(y))
    queue.record("dot", "usm", None)
    return result
