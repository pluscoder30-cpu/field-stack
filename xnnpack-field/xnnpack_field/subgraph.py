"""Subgraph — a landed record of operator nodes executed in order.

Stock XNNPACK's subgraph (``src/subgraph.c``, 5,201 lines, plus
``src/subgraph/*.c`` per node type and ``src/runtime.c``) defines
nodes, rewrites/fuses them, plans workspace memory
(``src/memory-planner.c``), builds indirection buffers, and runs the
graph on a pthreadpool. The field version keeps only the concept
that survives the conversion: a subgraph is a sequence of operator
nodes, each executed by address over field payloads, and the record
of that execution — op name, input addresses, parameter values,
output address, in order — is itself landed in the address space.
There is no workspace to plan, no indirection buffer to build, and
no threadpool to bind: each node's output is a landed payload and
the next node resolves it by address.
"""

from __future__ import annotations

import json

from . import ops as _ops
from .field_layer import default_space
from .tensor import FieldTensor

_BINARY = {
    "add": _ops.add,
    "subtract": _ops.subtract,
    "multiply": _ops.multiply,
    "divide": _ops.divide,
    "maximum": _ops.maximum,
    "minimum": _ops.minimum,
}
_UNARY = {"sigmoid": _ops.sigmoid, "tanh": _ops.tanh}


class Subgraph:
    """Execute operator nodes in order; land the execution record."""

    def __init__(self, space=None):
        self._space = space if space is not None else default_space()
        self.nodes = []
        self.record_address = None

    def _record(self, op, inputs, output, params=None):
        self.nodes.append(
            {
                "index": len(self.nodes),
                "op": op,
                "inputs": [t.address for t in inputs],
                "output": output.address,
                "params": params or {},
            }
        )
        return output

    def binary(self, op, a, b):
        if op not in _BINARY:
            raise ValueError(f"unknown binary op for subgraph: {op!r}")
        return self._record(op, [a, b], _BINARY[op](a, b))

    def unary(self, op, x):
        if op not in _UNARY:
            raise ValueError(f"unknown unary op for subgraph: {op!r}")
        return self._record(op, [x], _UNARY[op](x))

    def clamp(self, x, minimum_value, maximum_value):
        out = _ops.clamp(x, minimum_value, maximum_value)
        return self._record(
            "clamp", [x], out,
            {"minimum_value": float(minimum_value), "maximum_value": float(maximum_value)},
        )

    def fully_connected(self, input_tensor, weights, bias=None):
        inputs = [input_tensor, weights] + ([bias] if bias is not None else [])
        return self._record(
            "fully_connected", inputs,
            _ops.fully_connected(input_tensor, weights, bias),
        )

    def average_pooling_2d(self, x, pooling_height, pooling_width,
                           stride_height=None, stride_width=None):
        out = _ops.average_pooling_2d(x, pooling_height, pooling_width,
                                      stride_height, stride_width)
        return self._record(
            "average_pooling_2d", [x], out,
            {"pooling_height": pooling_height, "pooling_width": pooling_width,
             "stride_height": stride_height, "stride_width": stride_width},
        )

    def max_pooling_2d(self, x, pooling_height, pooling_width,
                       stride_height=None, stride_width=None):
        out = _ops.max_pooling_2d(x, pooling_height, pooling_width,
                                  stride_height, stride_width)
        return self._record(
            "max_pooling_2d", [x], out,
            {"pooling_height": pooling_height, "pooling_width": pooling_width,
             "stride_height": stride_height, "stride_width": stride_width},
        )

    def global_average_pooling(self, x):
        return self._record("global_average_pooling", [x],
                            _ops.global_average_pooling(x))

    def finalize(self):
        """Land the node record (JSON) in the address space; return its address."""
        payload = json.dumps({"nodes": self.nodes}).encode("utf-8")
        self.record_address = self._space.land("FieldSubgraphRecord", payload)
        return self.record_address


def load_record(address, space=None):
    """Resolve a landed subgraph record back to its node list dict."""
    sp = space if space is not None else default_space()
    return json.loads(sp.resolve(address).decode("utf-8"))
