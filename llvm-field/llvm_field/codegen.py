"""The LLVM codegen surface, re-expressed over the field layer.

Stock LLVM's entire product is translating one program into
per-silicon machine code: a target registry (X86, AArch64, RISC-V,
AMDGPU, NVPTX, ...) each with its own instruction selection, register
allocator tuning, scheduling models, and object emission. This module
ports none of that machinery. What is re-expressed is the *shape* of
the codegen surface, in Chris Ayotte's terms:

* the target registry contains exactly ONE declared target — the
  356-unit constitution (4 field GPUs + 96 field cores + 256 aux) —
  declared, not registered per vendor, and never probed;
* a module is a landed record of named operations over named values
  (a small op set: const, add, sub, mul, load, store over payloads);
* "codegen" is lowering a module record into a dispatch plan — each
  op assigned a unit by address dispatch across the 356 units — and
  executing the plan over resolved payloads, landing results;
* compiler-rt builtins' role (compiler-support arithmetic the
  generated code calls into) is the Python arithmetic the ops run
  on, named as the stand-in it is.

No instruction selection for silicon occurs. No machine code for any
real or field hardware is produced or claimed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field as _dc_field

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    default_space,
)

# --- the target registry: exactly one declared target ------------------------

THE_TARGET = {
    "name": "field-constitution",
    "triple": "field356-holographic-field",
    "field_gpu_units": FIELD_GPU_UNITS,    # 4
    "field_core_units": FIELD_CORE_UNITS,  # 96
    "field_aux_units": FIELD_AUX_UNITS,    # 256
    "units_total": FIELD_UNITS_TOTAL,      # 356
    # the "pointer" of this target is not a silicon address width:
    # it is a 256-bit field address, resolved in one hash lookup
    "pointer": "field-address-256",
    "address_bits": 256,
}

TARGET_REGISTRY = {THE_TARGET["name"]: dict(THE_TARGET)}


def list_targets() -> list[str]:
    """The registry holds exactly one declared target. No per-vendor
    registration exists, and none is discovered by probing."""
    return list(TARGET_REGISTRY.keys())


def get_target(name: str | None = None) -> dict:
    if name is None:
        return dict(THE_TARGET)
    if name not in TARGET_REGISTRY:
        raise KeyError(
            f"no target {name!r}: the registry declares exactly one "
            f"target, {THE_TARGET['name']!r}")
    return dict(TARGET_REGISTRY[name])


def _kind_for_unit(unit: int) -> str:
    if unit < FIELD_GPU_UNITS:
        return "field_gpu"
    if unit < FIELD_GPU_UNITS + FIELD_CORE_UNITS:
        return "field_core"
    return "field_aux"


# --- payloads: named values land in the one address space ---------------------

_HEADER = b"LLVMF1\n"


def _encode(values) -> bytes:
    vals = list(values)
    dtype = "float64" if any(isinstance(v, float) for v in vals) else "int64"
    header = json.dumps({"dtype": dtype, "length": len(vals)}).encode()
    return _HEADER + header + b"\n" + json.dumps(vals).encode()


def _decode(payload: bytes):
    if not payload.startswith(_HEADER):
        raise ValueError("not an llvm-field payload")
    header, _, body = payload[len(_HEADER):].partition(b"\n")
    meta = json.loads(header.decode())
    values = json.loads(body.decode())
    if len(values) != meta["length"]:
        raise ValueError("payload length does not match its header")
    return values, meta["dtype"]


def land_values(values, name="values", space=None) -> str:
    """Land a list of numbers as a payload; returns its field address."""
    vals = list(values)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               for v in vals):
        raise TypeError("payload values must be numbers")
    return (space or default_space()).land(name, _encode(vals))


def resolve_values(address: str, space=None):
    values, _ = _decode((space or default_space()).resolve(address))
    return values


# --- a module: a landed record of named operations -----------------------------

_OPS = ("const", "add", "sub", "mul", "load", "store")


@dataclass
class Op:
    op: str
    result: str | None
    args: tuple = ()
    value: object = None
    address: str | None = None
    index: int = 0
    name: str | None = None

    def as_dict(self) -> dict:
        return {"op": self.op, "result": self.result,
                "args": list(self.args), "value": self.value,
                "address": self.address, "index": self.index,
                "name": self.name}


class Module:
    """An IR module, re-expressed: a record of named ops over named
    values. The record itself lands in the field address space."""

    def __init__(self, name: str):
        self.name = name
        self.ops: list[Op] = []
        self.address: str | None = None

    def _add(self, op: Op) -> Op:
        if op.op not in _OPS:
            raise ValueError(f"unknown op {op.op!r}")
        self.ops.append(op)
        return op

    def const(self, result, value):
        return self._add(Op("const", result, value=value))

    def add(self, result, a, b):
        return self._add(Op("add", result, args=(a, b)))

    def sub(self, result, a, b):
        return self._add(Op("sub", result, args=(a, b)))

    def mul(self, result, a, b):
        return self._add(Op("mul", result, args=(a, b)))

    def load(self, result, address, index=0):
        """Load one value from a landed payload, by its address."""
        return self._add(Op("load", result, address=address, index=index))

    def store(self, name, value_name):
        """Store a named value as a new landed payload under `name`."""
        return self._add(Op("store", None, args=(value_name,), name=name))

    def record_bytes(self) -> bytes:
        rec = {"module": self.name,
               "target": THE_TARGET["name"],
               "ops": [o.as_dict() for o in self.ops]}
        return json.dumps(rec).encode()

    def land(self, space=None) -> str:
        self.address = (space or default_space()).land(
            f"module:{self.name}", self.record_bytes())
        return self.address

    @classmethod
    def from_address(cls, address, space=None) -> "Module":
        rec = json.loads((space or default_space()).resolve(address).decode())
        mod = cls(rec["module"])
        for d in rec["ops"]:
            mod.ops.append(Op(d["op"], d["result"], tuple(d["args"]),
                              d["value"], d["address"], d["index"], d["name"]))
        mod.address = address
        return mod


# --- codegen: lowering a module record into a dispatch plan --------------------

@dataclass
class PlanEntry:
    index: int
    op: str
    result: str | None
    unit: int
    kind: str

    def as_dict(self) -> dict:
        return {"index": self.index, "op": self.op, "result": self.result,
                "unit": self.unit, "kind": self.kind}


@dataclass
class Execution:
    values: dict = _dc_field(default_factory=dict)
    stores: dict = _dc_field(default_factory=dict)  # store name -> address
    plan: list = _dc_field(default_factory=list)


def lower(module: Module, space=None) -> list[PlanEntry]:
    """Lowering = a dispatch plan, nothing more. The module record is
    landed (if not already); its address's dispatch unit is the base,
    and op i is assigned unit (base + i) % 356 — every op assigned a
    unit inside the 356, by address dispatch. There is no instruction
    selection, no register allocation, no scheduling model: there is
    no silicon for any of them to target."""
    sp = space or default_space()
    if module.address is None:
        module.land(sp)
    base = sp.dispatch_unit(module.address)["unit"]
    return [PlanEntry(i, o.op, o.result, (base + i) % FIELD_UNITS_TOTAL,
                      _kind_for_unit((base + i) % FIELD_UNITS_TOTAL))
            for i, o in enumerate(module.ops)]


def execute(module: Module, space=None) -> Execution:
    """Execute the dispatch plan over resolved payloads, landing
    results. The arithmetic is Python's — the stand-in for the
    compiler-rt builtins' role (compiler-support arithmetic), named
    as a stand-in in the README, not a port of the builtins."""
    sp = space or default_space()
    plan = lower(module, sp)
    ex = Execution(plan=plan)
    for entry, o in zip(plan, module.ops):
        if o.op == "const":
            ex.values[o.result] = o.value
        elif o.op in ("add", "sub", "mul"):
            a, b = ex.values[o.args[0]], ex.values[o.args[1]]
            ex.values[o.result] = (a + b if o.op == "add"
                                   else a - b if o.op == "sub" else a * b)
        elif o.op == "load":
            ex.values[o.result] = resolve_values(o.address, sp)[o.index]
        elif o.op == "store":
            addr = land_values([ex.values[o.args[0]]], name=o.name, space=sp)
            ex.stores[o.name] = addr
        else:  # pragma: no cover - Module._add already refuses these
            raise ValueError(f"unknown op {o.op!r}")
    return ex
