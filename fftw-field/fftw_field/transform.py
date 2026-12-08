"""FFTW's plan/execute surface, re-expressed over the field layer.

Stock FFTW: a plan is the *result of runtime benchmarking* — the
planner (kernel/planner.c, api/the-planner.c) times candidate
algorithm decompositions on the host, picks the fastest, and caches
the verdict as "wisdom" for reuse. The transform itself is not one
algorithm: it is whichever tree of genfft-generated codelets (per
size, per SIMD ISA) the planner assembled.

Field version: a plan is a *landed record*, not a benchmark result.
Creating a plan lands a small JSON record naming the transform kind,
size/shape, direction, and normalization in the one holographic
address space; the plan is that record's 256-bit address. There is
nothing to benchmark and nothing to cache — no wisdom. Execution
resolves the plan record and the input payload by address, computes
the DFT with the one algorithm (the direct DFT definition, applied
separably for 2-D), and lands the result payload.

Conventions honoured exactly (api/fftw3.h in the pristine clone):
  FFTW_FORWARD = -1, FFTW_BACKWARD = +1 — the sign is the exponent
  sign in exp(sign * 2*pi*i*j*k/n).
  FFTW is unnormalized in both directions: backward(forward(x)) is
  n * x (for 2-D, (n0*n1) * x). No 1/n factor is applied anywhere.

No type promotion (pattern P7): the ported precision is double, and
each payload keeps its own encoding end to end — a DFT payload is
encoded "complex128" (pairs of doubles), an r2c input payload is
encoded "float64" (doubles), and neither is ever converted into the
other's encoding by a helper. The float (fftwf_), long-double
(fftwl_), and quad (fftwq_) variants are omitted by name in the
README, not silently unified into this one.
"""

from __future__ import annotations

import cmath
import json
import math

from .field_layer import default_space

FFTW_FORWARD = -1
FFTW_BACKWARD = +1

_KINDS = ("dft_1d", "dft_2d", "r2c_1d")


def _land_json(name: str, record: dict) -> str:
    return default_space().land(name, json.dumps(record).encode("utf-8"))


def _resolve_json(address: str) -> dict:
    return json.loads(default_space().resolve(address).decode("utf-8"))


class Plan:
    """A landed plan record. The plan *is* its field address."""

    def __init__(self, address: str):
        self.address = address
        record = _resolve_json(address)
        if record.get("record") != "plan":
            raise ValueError(f"address {address} is not a plan record")
        self.kind = record["kind"]
        self.shape = tuple(record["shape"])
        self.direction = record["direction"]  # dft kinds only; None for r2c
        self.normalization = record["normalization"]
        self.encoding_in = record["encoding_in"]
        self.encoding_out = record["encoding_out"]

    @classmethod
    def from_address(cls, address: str) -> "Plan":
        return cls(address)

    def dispatch_unit(self) -> dict:
        return default_space().dispatch_unit(self.address)

    def __repr__(self) -> str:
        return (f"Plan(kind={self.kind!r}, shape={self.shape}, "
                f"direction={self.direction}, address={self.address[:16]}…)")


def _make_plan(kind, shape, direction, encoding_in, encoding_out) -> Plan:
    record = {
        "record": "plan",
        "kind": kind,
        "shape": list(shape),
        "direction": direction,
        "normalization": "none (FFTW unnormalized convention)",
        "encoding_in": encoding_in,
        "encoding_out": encoding_out,
    }
    return Plan(_land_json(f"plan:{kind}:{shape}:{direction}", record))


def plan_dft_1d(n: int, direction: int = FFTW_FORWARD) -> Plan:
    """Land a 1-D complex DFT plan record for size n."""
    if not isinstance(n, int) or n <= 0:
        raise ValueError("n must be a positive int")
    if direction not in (FFTW_FORWARD, FFTW_BACKWARD):
        raise ValueError("direction must be FFTW_FORWARD (-1) or FFTW_BACKWARD (+1)")
    return _make_plan("dft_1d", (n,), direction, "complex128", "complex128")


def plan_dft_2d(n0: int, n1: int, direction: int = FFTW_FORWARD) -> Plan:
    """Land a 2-D complex DFT plan record for shape (n0, n1)."""
    for n in (n0, n1):
        if not isinstance(n, int) or n <= 0:
            raise ValueError("dimensions must be positive ints")
    if direction not in (FFTW_FORWARD, FFTW_BACKWARD):
        raise ValueError("direction must be FFTW_FORWARD (-1) or FFTW_BACKWARD (+1)")
    return _make_plan("dft_2d", (n0, n1), direction, "complex128", "complex128")


def plan_dft_r2c_1d(n: int) -> Plan:
    """Land a 1-D real-to-complex plan record for size n.

    FFTW's r2c transform is forward-only; the output holds the
    non-redundant half, n//2 + 1 complex values.
    """
    if not isinstance(n, int) or n <= 0:
        raise ValueError("n must be a positive int")
    return _make_plan("r2c_1d", (n,), FFTW_FORWARD, "float64", "complex128")


# --- payload landing ---------------------------------------------------------

def _land_complex(name: str, flat: list[complex], shape) -> str:
    record = {
        "record": "payload",
        "encoding": "complex128",
        "shape": list(shape),
        "data": [[z.real, z.imag] for z in flat],
    }
    return _land_json(name, record)


def _land_real(name: str, flat: list[float], shape) -> str:
    record = {
        "record": "payload",
        "encoding": "float64",
        "shape": list(shape),
        "data": [float(v) for v in flat],
    }
    return _land_json(name, record)


def fetch(address: str):
    """Resolve any landed payload address back to Python values.

    Complex payloads come back as complex numbers (nested per shape),
    real payloads as floats. The encoding is read from the payload's
    own header — never promoted, never unified.
    """
    record = _resolve_json(address)
    if record.get("record") != "payload":
        raise ValueError(f"address {address} is not a payload")
    shape = record["shape"]
    if record["encoding"] == "complex128":
        flat = [complex(re, im) for re, im in record["data"]]
    elif record["encoding"] == "float64":
        flat = [float(v) for v in record["data"]]
    else:
        raise ValueError(f"unknown encoding {record['encoding']!r}")
    return _nest(flat, shape)


def _nest(flat, shape):
    if len(shape) == 1:
        return list(flat)
    n0 = shape[0]
    step = len(flat) // n0
    return [_nest(flat[i * step:(i + 1) * step], shape[1:]) for i in range(n0)]


def _flatten(values):
    if isinstance(values, (list, tuple)) and values and isinstance(values[0], (list, tuple)):
        flat = []
        for row in values:
            flat.extend(row)
        return flat
    return list(values)


# --- the one algorithm --------------------------------------------------------

def _dft_1d(values: list[complex], sign: int) -> list[complex]:
    """The direct DFT: X_k = sum_j x_j * exp(sign * 2*pi*i*j*k/n).

    One algorithm for every size — no codelets, no radix tree, no
    planner-chosen decomposition. Unnormalized, as FFTW is.
    """
    n = len(values)
    out = []
    for k in range(n):
        total = 0j
        for j, x in enumerate(values):
            total += x * cmath.exp(sign * 2j * math.pi * j * k / n)
        out.append(total)
    return out


def land_input(plan: Plan, values) -> str:
    """Land input values as a payload in the plan's own encoding.

    Returns the payload's field address, for use with
    execute_address(). The encoding is the plan's: complex128 for
    DFT plans, float64 for r2c — never promoted, never unified.
    """
    flat = _flatten(values)
    if len(flat) != _size(plan.shape):
        raise ValueError(
            f"plan shape {plan.shape} needs {_size(plan.shape)} values, "
            f"got {len(flat)}")
    if plan.encoding_in == "float64":
        if any(isinstance(v, complex) for v in flat):
            raise ValueError("r2c input must be real (float64 encoding)")
        return _land_real("input:r2c_1d", [float(v) for v in flat], plan.shape)
    return _land_complex("input:dft", [complex(v) for v in flat], plan.shape)


# --- execution ------------------------------------------------------------------

def execute(plan: Plan, data):
    """Execute a landed plan.

    `data` is either the input values (a list of complex for DFT
    plans, nested for 2-D; a list of real numbers for r2c) or the
    field address of an already-landed input payload. The input is
    landed (if given as values), resolved by address, transformed,
    and the result payload is landed. Returns the result values;
    the result payload's address is on `execute.last_output_address`
    and is also what `execute_address` returns directly.
    """
    out_address = execute_address(plan, data)
    execute.last_output_address = out_address
    return fetch(out_address)


execute.last_output_address = None


def execute_address(plan: Plan, data) -> str:
    """Like execute(), but returns the output payload's field address."""
    if isinstance(data, str):
        in_address = data
        record = _resolve_json(in_address)
        if record.get("record") != "payload":
            raise ValueError("input address is not a payload")
        if record["encoding"] != plan.encoding_in:
            raise ValueError(
                f"plan expects {plan.encoding_in} input, payload is "
                f"{record['encoding']} — encodings are not promoted")
        if tuple(record["shape"]) != plan.shape:
            raise ValueError(
                f"plan shape {plan.shape} != payload shape {tuple(record['shape'])}")
        values = fetch(in_address)
    else:
        values = data
        in_address = land_input(plan, values)

    flat = _flatten(values)
    if plan.kind == "dft_1d":
        result = _dft_1d([complex(v) for v in flat], plan.direction)
        return _land_complex("output:dft_1d", result, plan.shape)
    if plan.kind == "dft_2d":
        n0, n1 = plan.shape
        rows = [flat[i * n1:(i + 1) * n1] for i in range(n0)]
        rows = [_dft_1d([complex(v) for v in row], plan.direction) for row in rows]
        cols = [[rows[i][j] for i in range(n0)] for j in range(n1)]
        cols = [_dft_1d(col, plan.direction) for col in cols]
        result = [cols[j][i] for i in range(n0) for j in range(n1)]
        return _land_complex("output:dft_2d", result, plan.shape)
    if plan.kind == "r2c_1d":
        full = _dft_1d([complex(v) for v in flat], FFTW_FORWARD)
        return _land_complex("output:r2c_1d", full[: plan.shape[0] // 2 + 1],
                             (plan.shape[0] // 2 + 1,))
    raise ValueError(f"unknown plan kind {plan.kind!r}")


def _size(shape) -> int:
    n = 1
    for d in shape:
        n *= d
    return n
