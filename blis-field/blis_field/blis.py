"""The BLIS delta — BLIS's surface names over the wave-1 field BLAS.

BLIS (flame/blis) is a framework for the *same* BLAS mathematics that
wave 1 converted from OpenBLAS. Nothing in this module re-implements
BLAS math: every routine below is a re-export of an `openblas_field`
routine under BLIS's naming, reached by adding the sibling
`openblas-field/` directory to the import path (the same way the
check scripts add package paths).

What is genuinely BLIS's, and therefore what this module adds:

* Two naming layers, both macro-generated in stock BLIS
  (`frame/include/bli_tapi_*`, `bli_oapi_*`):
  - the object API — `bli_gemm`, `bli_axpyv`, … taking `obj_t`
    records; here the operands are field operands (dtype+shape
    header + payload at a 256-bit field address), the field form
    of `obj_t`;
  - the typed API — `bli_dgemm`, `bli_sgemm`, `bli_daxpyv`, …
    where the s/d prefix names the dtype. Here a typed call checks
    every operand's header dtype against its prefix and raises on
    a mismatch — per-dtype by construction, never a promotion
    (no P7, exactly as stock BLIS and stock BLAS both behave).
* BLIS's flag vocabulary as named constants
  (`BLIS_NO_TRANSPOSE`, `BLIS_TRANSPOSE`, `BLIS_UPPER`,
  `BLIS_LOWER`, `BLIS_NONUNIT_DIAG`, `BLIS_UNIT_DIAG`), mapped onto
  the one-letter flags the wave-1 routines already honour. The
  long enum spellings are also accepted as arguments.
* The library lifecycle, `bli_init()` / `bli_finalize()`
  (`frame/base/bli_init.h`). Stock BLIS uses them to initialise
  its context registry, arch query and thread infrastructure —
  none of which exists in the field. Here each call lands a
  lifecycle *record* (a small JSON payload named for the event)
  in the one field address space — the same space the operands
  live in, via `openblas_field`'s default space, so there is
  exactly one registry, not two — and the records persist across
  processes under the field layer's persistence gate.
  `bli_is_initialized()` reports this process's lifecycle state;
  `bli_lifecycle_records()` resolves every recorded init/finalize
  event, in landing order.

PURE PYTHON STDLIB ONLY, plus the wave-1 `openblas_field` package.
"""

from __future__ import annotations

import json
import os
import sys

# --- ride wave 1: add the sibling openblas-field/ to the path ---------------
_HERE = os.path.dirname(os.path.abspath(__file__))
_SIBLING = os.path.normpath(os.path.join(_HERE, "..", "..", "openblas-field"))
if os.path.isdir(_SIBLING) and _SIBLING not in sys.path:
    sys.path.insert(0, _SIBLING)

import openblas_field as _ob  # noqa: E402
from openblas_field import FieldOperand  # noqa: E402

# The field form of BLIS's obj_t: a record carrying dtype + shape in its
# payload header, the payload itself at a field address (not a host
# buffer pointer). It is wave 1's FieldOperand, aliased, not extended.
BliObj = FieldOperand

# Operand constructors (wave 1), re-exported: operands land as field
# payloads and get their 256-bit address as they land.
vector = _ob.vector
matrix = _ob.matrix
zeros = _ob.zeros


def bli_obj_from_address(address, space=None):
    """Rebuild an operand view of an already-landed payload."""
    return FieldOperand.from_address(address, space=space)


# --- BLIS flag vocabulary -----------------------------------------------------
BLIS_NO_TRANSPOSE = "N"
BLIS_TRANSPOSE = "T"
BLIS_NO_CONJUGATE = "N"  # conjugation has no float64/float32-ported meaning here;
# the constant is carried for name fidelity and rejected by routines that
# would need it (none of the ported real routines conjugate).
BLIS_CONJUGATE = "C"
BLIS_UPPER = "U"
BLIS_LOWER = "L"
BLIS_NONUNIT_DIAG = "N"
BLIS_UNIT_DIAG = "U"

_FLAG_ALIASES = {
    "BLIS_NO_TRANSPOSE": "N",
    "BLIS_TRANSPOSE": "T",
    "BLIS_NO_CONJUGATE": "N",
    "BLIS_CONJUGATE": "C",
    "BLIS_UPPER": "U",
    "BLIS_LOWER": "L",
    "BLIS_NONUNIT_DIAG": "N",
    "BLIS_UNIT_DIAG": "U",
}


def _flag(value):
    return _FLAG_ALIASES.get(str(value), value)


# --- object API (bli_* over field operands) ------------------------------------
def bli_axpyv(alpha, x, y):
    return _ob.axpy(alpha, x, y)


def bli_dotv(x, y):
    return _ob.dot(x, y)


def bli_scalv(alpha, x):
    return _ob.scal(alpha, x)


def bli_copyv(x):
    return _ob.copy(x)


def bli_swapv(x, y):
    return _ob.swap(x, y)


def bli_amaxv(x):
    """0-based index of the first maximum-|.| element (wave-1 iamax)."""
    return _ob.iamax(x)


def bli_gemv(trans, alpha, A, x, beta, y):
    return _ob.gemv(_flag(trans), alpha, A, x, beta, y)


def bli_ger(alpha, x, y, A):
    return _ob.ger(alpha, x, y, A)


def bli_symv(uplo, alpha, A, x, beta, y):
    return _ob.symv(_flag(uplo), alpha, A, x, beta, y)


def bli_trmv(uplo, trans, diag, A, x):
    return _ob.trmv(_flag(uplo), _flag(trans), _flag(diag), A, x)


def bli_gemm(transa, transb, alpha, A, B, beta, C):
    return _ob.gemm(_flag(transa), _flag(transb), alpha, A, B, beta, C)


def bli_syrk(uplo, trans, alpha, A, beta, C):
    return _ob.syrk(_flag(uplo), _flag(trans), alpha, A, beta, C)


def bli_trsm(side, uplo, trans, diag, alpha, A, B):
    return _ob.trsm(side, _flag(uplo), _flag(trans), _flag(diag), alpha, A, B)


# --- typed API (bli_s* / bli_d*) -------------------------------------------------
_PREFIX_DTYPE = {"s": "float32", "d": "float64"}


def _typed(prefix, ops):
    want = _PREFIX_DTYPE[prefix]
    for op in ops:
        if isinstance(op, FieldOperand) and op.dtype != want:
            raise ValueError(
                f"bli_{prefix}* typed call needs {want} operands, got {op.dtype} "
                "(per-dtype by construction — no promotion)"
            )


def _make_typed(prefix, fn, operand_positions):
    def wrapper(*args):
        _typed(prefix, [args[i] for i in operand_positions])
        return fn(*args)

    wrapper.__name__ = f"bli_{prefix}{fn.__name__[4:]}"
    return wrapper


# Level 1 typed: (alpha, x, y) / (x, y) / (alpha, x) / (x) / (x, y)
bli_saxpyv = _make_typed("s", bli_axpyv, (1, 2))
bli_daxpyv = _make_typed("d", bli_axpyv, (1, 2))
bli_sdotv = _make_typed("s", bli_dotv, (0, 1))
bli_ddotv = _make_typed("d", bli_dotv, (0, 1))
bli_sscalv = _make_typed("s", bli_scalv, (1,))
bli_dscalv = _make_typed("d", bli_scalv, (1,))
bli_scopyv = _make_typed("s", bli_copyv, (0,))
bli_dcopyv = _make_typed("d", bli_copyv, (0,))
bli_sswapv = _make_typed("s", bli_swapv, (0, 1))
bli_dswapv = _make_typed("d", bli_swapv, (0, 1))
bli_samaxv = _make_typed("s", bli_amaxv, (0,))
bli_damaxv = _make_typed("d", bli_amaxv, (0,))

# Level 2 typed
bli_sgemv = _make_typed("s", bli_gemv, (2, 3, 5))
bli_dgemv = _make_typed("d", bli_gemv, (2, 3, 5))
bli_sger = _make_typed("s", bli_ger, (1, 2, 3))
bli_dger = _make_typed("d", bli_ger, (1, 2, 3))
bli_ssymv = _make_typed("s", bli_symv, (2, 3, 5))
bli_dsymv = _make_typed("d", bli_symv, (2, 3, 5))
bli_strmv = _make_typed("s", bli_trmv, (3, 4))
bli_dtrmv = _make_typed("d", bli_trmv, (3, 4))

# Level 3 typed
bli_sgemm = _make_typed("s", bli_gemm, (3, 4, 6))
bli_dgemm = _make_typed("d", bli_gemm, (3, 4, 6))
bli_ssyrk = _make_typed("s", bli_syrk, (3, 5))
bli_dsyrk = _make_typed("d", bli_syrk, (3, 5))
bli_strsm = _make_typed("s", bli_trsm, (5, 6))
bli_dtrsm = _make_typed("d", bli_trsm, (5, 6))


# --- lifecycle: bli_init / bli_finalize as registry records ---------------------
_initialized = False
_init_count = 0
_finalize_count = 0


def _space():
    # The ONE field address space — the space operands live in, reached
    # through wave 1's default space so init records and operands share
    # a single registry (never a second, competing one).
    return _ob.default_space()


def _land_lifecycle(event):
    global _init_count, _finalize_count
    if event == "bli_init":
        _init_count += 1
        seq = _init_count
    else:
        _finalize_count += 1
        seq = _finalize_count
    payload = json.dumps(
        {"event": event, "seq": seq, "surface": "blis_field"}
    ).encode("utf-8")
    return _space().land(event, payload)


def bli_init():
    """Land a bli_init lifecycle record; returns its field address."""
    global _initialized
    address = _land_lifecycle("bli_init")
    _initialized = True
    return address


def bli_finalize():
    """Land a bli_finalize lifecycle record; returns its field address."""
    global _initialized
    address = _land_lifecycle("bli_finalize")
    _initialized = False
    return address


def bli_is_initialized():
    return _initialized


def bli_lifecycle_records():
    """All init/finalize records in the space, in landing order."""
    sp = _space()
    records = []
    for address in sp.addresses():
        entry = sp.entry(address)
        if entry["name"] in ("bli_init", "bli_finalize"):
            record = json.loads(sp.resolve(address).decode("utf-8"))
            record = dict(record)
            record["address"] = address
            record["landing_index"] = entry["landing_index"]
            records.append(record)
    records.sort(key=lambda r: r["landing_index"])
    return records
