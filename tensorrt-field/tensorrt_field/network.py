"""Network definition, build, and execution — the TensorRT surface,
field-converted.

Stock TensorRT's flow is: declare a network (INetworkDefinition),
then IBuilder benchmarks candidate kernels ("tactics") on the actual
GPU, fuses layers, applies the precision mode, and serializes the
winners into an ICudaEngine bound to that GPU generation; an
IExecutionContext then runs it through a CUDA context over device
buffers. The tactic search is P3 in its purest industrial form (the
host/GPU is interrogated by *running* on it), the serialized engine
is P2/P8 (one artifact per silicon target), execution is P1/P4/P6.

The field conversion keeps the shape of the flow and removes the
silicon from every step:

* A network definition is a **landed record of named layer nodes**.
  Each layer node lands as its own payload when it is added; the
  network record lands last, naming the nodes in order. There is no
  parser: networks are declared as records (the ONNX parser is
  omitted by name — see README).
* "Build" **validates the record and lands a build record** naming
  the dispatch unit set — one dispatch resolution per layer address
  across the 356-unit constitution. There is NO tactic benchmarking,
  no kernel candidate set, no timing cache, no fusion pass, no
  precision calibration: the build record states that plainly in its
  own ``"tactics"`` field (``"none — no tactic search in the field
  build"``).
* An execution context resolves input payloads by address, applies
  the registered layer operations in record order, and lands the
  outputs as new payloads. The matrix-multiply math is done locally
  in this module (plain Python triple loop — the openblas-style math
  written out here, NOT imported from openblas_field, so this package
  stands alone).

Ported layer set (representative, named): input, constant,
elementwise (add/subtract/multiply/divide), matrix_multiply,
activation (relu/sigmoid/tanh/identity). Everything else in
TensorRT's layer catalogue is omitted by name in the README.

PURE PYTHON STDLIB ONLY. The arithmetic executed here is plain
Python in this sandbox — the sandbox stand-in for field execution,
named as such in the README.
"""

from __future__ import annotations

import json
import math

from .field_layer import default_space
from .tensor import Tensor, tensor

ELEMENTWISE_OPS = ("add", "subtract", "multiply", "divide")
ACTIVATIONS = ("relu", "sigmoid", "tanh", "identity")


def _land_record(space, name, record: dict) -> str:
    return space.land(name, json.dumps(record, sort_keys=True).encode("utf-8"))


def _read_record(space, address: str) -> dict:
    return json.loads(space.resolve(address).decode("utf-8"))


class NetworkDefinition:
    """A network declared as named layer nodes, landed as a record.

    Mirrors INetworkDefinition's role (add_input / add_* layer /
    mark_output) without its builder-bound lifetime: the definition
    is a persistent record in the address space, not an in-memory
    object owned by a builder.
    """

    def __init__(self, name="network", space=None):
        self._space = space if space is not None else default_space()
        self.name = name
        self._layers: list[dict] = []       # each with its landed address
        self._tensors: dict[str, dict] = {}  # tensor name -> {kind, shape, address?}
        self._outputs: list[str] = []
        self.address: str | None = None      # set by _finalize()

    # -- declaration ---------------------------------------------------------
    def _require_new_tensor(self, out: str):
        if out in self._tensors:
            raise ValueError(f"tensor name {out!r} already declared in this network")

    def _require_tensor(self, name: str):
        if name not in self._tensors:
            raise ValueError(f"unknown tensor {name!r} in this network")

    def _add_layer(self, record: dict, out: str, out_shape) -> str:
        record = dict(record)
        record["output"] = out
        record["output_shape"] = list(out_shape)
        address = _land_record(self._space, f"layer:{record['type']}:{out}", record)
        record["address"] = address
        self._layers.append(record)
        self._tensors[out] = {"kind": "layer_output", "shape": tuple(out_shape)}
        return address

    def add_input(self, name: str, shape) -> str:
        """Declare a network input tensor by name and shape (no payload yet)."""
        self._require_new_tensor(name)
        shape = tuple(int(d) for d in shape)
        if len(shape) not in (1, 2) or any(d <= 0 for d in shape):
            raise ValueError(f"input shape must be a positive vector/matrix shape, got {shape}")
        self._tensors[name] = {"kind": "input", "shape": shape}
        return self._add_layer({"type": "input", "name": name}, name, shape)

    def add_constant(self, name: str, values) -> str:
        """Land a constant tensor and declare it as a layer node."""
        self._require_new_tensor(name)
        t = tensor(values, space=self._space)
        self._tensors[name] = {"kind": "constant", "shape": t.shape, "address": t.address}
        return self._add_layer(
            {"type": "constant", "name": name, "tensor_address": t.address},
            name, t.shape,
        )

    def add_elementwise(self, a: str, b: str, op: str, out: str) -> str:
        if op not in ELEMENTWISE_OPS:
            raise ValueError(f"elementwise op must be one of {ELEMENTWISE_OPS}, got {op!r}")
        self._require_tensor(a)
        self._require_tensor(b)
        self._require_new_tensor(out)
        sa, sb = self._tensors[a]["shape"], self._tensors[b]["shape"]
        if sa != sb:
            raise ValueError(f"elementwise {op} needs equal shapes, got {sa} and {sb}")
        return self._add_layer(
            {"type": "elementwise", "op": op, "inputs": [a, b]}, out, sa
        )

    def add_matrix_multiply(self, a: str, b: str, out: str) -> str:
        """Matrix multiply: vector@matrix, matrix@vector, or matrix@matrix.

        Shapes follow the plain product rule; a vector operand is a
        row (left) or column (right), as in TensorRT's
        IMatrixMultiplyLayer with op() = NONE on both sides.
        """
        self._require_tensor(a)
        self._require_tensor(b)
        self._require_new_tensor(out)
        sa, sb = self._tensors[a]["shape"], self._tensors[b]["shape"]
        out_shape = _matmul_shape(sa, sb)
        return self._add_layer(
            {"type": "matrix_multiply", "inputs": [a, b]}, out, out_shape
        )

    def add_activation(self, x: str, kind: str, out: str) -> str:
        if kind not in ACTIVATIONS:
            raise ValueError(f"activation must be one of {ACTIVATIONS}, got {kind!r}")
        self._require_tensor(x)
        self._require_new_tensor(out)
        return self._add_layer(
            {"type": "activation", "kind": kind, "inputs": [x]},
            out, self._tensors[x]["shape"],
        )

    def mark_output(self, name: str):
        self._require_tensor(name)
        if name not in self._outputs:
            self._outputs.append(name)

    # -- record ----------------------------------------------------------------
    @property
    def layers(self):
        return [dict(l) for l in self._layers]

    @property
    def outputs(self):
        return list(self._outputs)

    def _finalize(self) -> str:
        if self.address is not None:
            return self.address
        if not self._outputs:
            raise ValueError("network has no marked output; call mark_output() before building")
        record = {
            "kind": "tensorrt_field.network_definition",
            "name": self.name,
            "layers": [l["address"] for l in self._layers],
            "tensors": {
                n: {"kind": t["kind"], "shape": list(t["shape"]),
                    **({"address": t["address"]} if "address" in t else {})}
                for n, t in self._tensors.items()
            },
            "outputs": list(self._outputs),
        }
        self.address = _land_record(self._space, f"network:{self.name}", record)
        return self.address


def _matmul_shape(sa, sb):
    if len(sa) == 1 and len(sb) == 2:
        if sa[0] != sb[0]:
            raise ValueError(f"matmul inner dimensions differ: {sa} @ {sb}")
        return (sb[1],)
    if len(sa) == 2 and len(sb) == 1:
        if sa[1] != sb[0]:
            raise ValueError(f"matmul inner dimensions differ: {sa} @ {sb}")
        return (sa[0],)
    if len(sa) == 2 and len(sb) == 2:
        if sa[1] != sb[0]:
            raise ValueError(f"matmul inner dimensions differ: {sa} @ {sb}")
        return (sa[0], sb[1])
    raise ValueError(f"matmul needs a matrix on at least one side, got {sa} @ {sb}")


def _matmul(a: Tensor, b: Tensor) -> Tensor:
    """The product, computed locally in plain Python (see module docstring)."""
    sa, sb = a.shape, b.shape
    af, bf = a.flat(), b.flat()
    if len(sa) == 1 and len(sb) == 2:
        k, n = sb
        out = [sum(af[i] * bf[i * n + j] for i in range(k)) for j in range(n)]
        return Tensor(out, (n,), space=a._space)
    if len(sa) == 2 and len(sb) == 1:
        m, k = sa
        out = [sum(af[i * k + j] * bf[j] for j in range(k)) for i in range(m)]
        return Tensor(out, (m,), space=a._space)
    m, k = sa
    n = sb[1]
    out = [
        sum(af[i * k + p] * bf[p * n + j] for p in range(k))
        for i in range(m) for j in range(n)
    ]
    return Tensor(out, (m, n), space=a._space)


def _elementwise(a: Tensor, b: Tensor, op: str) -> Tensor:
    af, bf = a.flat(), b.flat()
    if op == "add":
        out = [x + y for x, y in zip(af, bf)]
    elif op == "subtract":
        out = [x - y for x, y in zip(af, bf)]
    elif op == "multiply":
        out = [x * y for x, y in zip(af, bf)]
    elif op == "divide":
        out = [x / y for x, y in zip(af, bf)]
    else:  # pragma: no cover - validated at declaration
        raise ValueError(op)
    return Tensor(out, a.shape, space=a._space)


def _activate(x: Tensor, kind: str) -> Tensor:
    if kind == "relu":
        out = [v if v > 0.0 else 0.0 for v in x.flat()]
    elif kind == "sigmoid":
        out = [1.0 / (1.0 + math.exp(-v)) for v in x.flat()]
    elif kind == "tanh":
        out = [math.tanh(v) for v in x.flat()]
    elif kind == "identity":
        out = x.flat()
    else:  # pragma: no cover - validated at declaration
        raise ValueError(kind)
    return Tensor(out, x.shape, space=x._space)


class Builder:
    """The field replacement for IBuilder + IBuilderConfig.

    Stock: buildSerializedNetwork() benchmarks tactics on the target
    GPU and serializes the winning plan. Field: build() validates
    the landed network record and lands a build record naming the
    dispatch unit set. No benchmarking, no timing, no device.
    """

    def build(self, network: NetworkDefinition) -> "Engine":
        space = network._space
        net_address = network._finalize()
        net_record = _read_record(space, net_address)
        layer_records = [_read_record(space, addr) for addr in net_record["layers"]]
        # Validation pass over the record itself (shapes were checked
        # at declaration; re-checked here from the landed records so
        # the build stands on the record, not on in-memory state).
        seen: dict[str, tuple] = {}
        for lr in layer_records:
            t = lr["type"]
            if t in ("input", "constant"):
                seen[lr["output"]] = tuple(lr["output_shape"])
            elif t == "elementwise":
                a, b = lr["inputs"]
                if seen[a] != seen[b]:
                    raise ValueError(f"build: elementwise shape mismatch at {lr['output']}")
                seen[lr["output"]] = seen[a]
            elif t == "matrix_multiply":
                a, b = lr["inputs"]
                seen[lr["output"]] = _matmul_shape(seen[a], seen[b])
            elif t == "activation":
                seen[lr["output"]] = seen[lr["inputs"][0]]
            else:
                raise ValueError(f"build: unknown layer type {t!r}")
        dispatch = [
            {"layer": lr["output"], "type": lr["type"], "address": addr,
             "dispatch_unit": space.dispatch_unit(addr)}
            for addr, lr in zip(net_record["layers"], layer_records)
        ]
        build_record = {
            "kind": "tensorrt_field.build_record",
            "network_address": net_address,
            "network_name": net_record["name"],
            "layers": dispatch,
            "dispatch_units": sorted({d["dispatch_unit"]["unit"] for d in dispatch}),
            "outputs": net_record["outputs"],
            "tactics": "none — no tactic search in the field build",
            "precision": "float64 as carried in each payload header; no calibration, no promotion",
            "serialization": "none — the engine is this record plus the network record; it is not bound to any device",
        }
        address = _land_record(space, f"build:{net_record['name']}", build_record)
        return Engine(address, space=space)


class Engine:
    """The field replacement for ICudaEngine: a build record, resolvable anywhere."""

    def __init__(self, build_address: str, space=None):
        self._space = space if space is not None else default_space()
        self.address = build_address
        self._record = _read_record(self._space, build_address)
        if self._record.get("kind") != "tensorrt_field.build_record":
            raise ValueError("address does not name a tensorrt_field build record")

    @classmethod
    def from_address(cls, address, space=None):
        return cls(address, space=space)

    def build_record(self) -> dict:
        return json.loads(json.dumps(self._record))

    @property
    def network_address(self) -> str:
        return self._record["network_address"]

    def create_execution_context(self) -> "ExecutionContext":
        return ExecutionContext(self, space=self._space)


class ExecutionContext:
    """The field replacement for IExecutionContext.

    Stock: bound to a CUDA context and a serialized engine, inputs
    and outputs are device buffers set by address (setTensorAddress)
    and launched with enqueueV3 on a CUDA stream. Field: inputs are
    named tensors resolved from the address space, layers apply in
    record order, outputs land as new payloads.
    """

    def __init__(self, engine: Engine, space=None):
        self._space = space if space is not None else default_space()
        self._engine = engine
        net = _read_record(self._space, engine.network_address)
        self._net = net
        self._layers = [_read_record(self._space, a) for a in net["layers"]]

    def execute(self, inputs: dict) -> dict:
        """Run the network. inputs: {input_name: Tensor or nested list}.

        Returns {output_name: Tensor} for the network's marked outputs.
        """
        values: dict[str, Tensor] = {}
        for lr in self._layers:
            t = lr["type"]
            out = lr["output"]
            if t == "input":
                name = lr["name"]
                if name not in inputs:
                    raise ValueError(f"execute: missing input tensor {name!r}")
                v = inputs[name]
                if not isinstance(v, Tensor):
                    v = tensor(v, space=self._space)
                if tuple(v.shape) != tuple(lr["output_shape"]):
                    raise ValueError(
                        f"execute: input {name!r} has shape {v.shape}, network declares {tuple(lr['output_shape'])}"
                    )
                values[out] = v
            elif t == "constant":
                values[out] = Tensor.from_address(lr["tensor_address"], space=self._space)
            elif t == "elementwise":
                a, b = (values[n] for n in lr["inputs"])
                values[out] = _elementwise(a, b, lr["op"])
            elif t == "matrix_multiply":
                a, b = (values[n] for n in lr["inputs"])
                values[out] = _matmul(a, b)
            elif t == "activation":
                values[out] = _activate(values[lr["inputs"][0]], lr["kind"])
            else:  # pragma: no cover - build validates types
                raise ValueError(f"execute: unknown layer type {t!r}")
        return {name: values[name] for name in self._net["outputs"]}
