"""TensorRT, field-converted — the inference surface only.

Stock TensorRT is a closed inference engine (libnvinfer — not in the
public repo, never seen here) whose builder benchmarks candidate
kernels ("tactics") on the actual GPU, serializes the winners into an
engine bound to that GPU generation, and executes through CUDA
contexts over device buffers. This field version re-expresses the
inference surface — network definition, build, execution context —
over Chris Ayotte's field layer: one holographic address space,
payloads landing with a 256-bit hash address, resolution = one hash
lookup, dispatch by address across the 356-unit constitution. A
network is a landed record of named layer nodes; "building" validates
the record and lands a build record naming the dispatch unit set —
there is no tactic search. See field_layer.py for the pattern
sources in his own documents, and the package README for what is
replaced and what is omitted by name (the closed libnvinfer core
itself first among them).
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .network import (
    ACTIVATIONS,
    ELEMENTWISE_OPS,
    Builder,
    Engine,
    ExecutionContext,
    NetworkDefinition,
)
from .tensor import Tensor, tensor

__all__ = [
    "Tensor",
    "tensor",
    "NetworkDefinition",
    "Builder",
    "Engine",
    "ExecutionContext",
    "ELEMENTWISE_OPS",
    "ACTIVATIONS",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
