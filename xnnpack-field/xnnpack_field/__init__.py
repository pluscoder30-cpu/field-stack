"""XNNPACK, field-converted — a representative fp32 operator surface.

Stock XNNPACK is 173 MB whose core is the same operator rewritten as
dozens of per-ISA microkernels per datatype (``src/f32-gemm/``,
``src/f32-vbinary/``, ``src/qs8-qc8w-gemm/``, ...), selected at
runtime by cpuinfo probing through datatype-specialized config
registries, run over indirection buffers and workspace-resident
buffers on a pthreadpool. This field version replaces that apparatus
with Chris Ayotte's field layer — one holographic address space,
operands landing as payloads (dtype+shape header + raw element
bytes) and resolving by their 256-bit field address — and ports a
representative fp32 operator subset once, in pure Python stdlib:
binary elementwise ops, clamp/sigmoid/tanh, fully_connected as GEMM,
2-D pooling and global average pooling, plus the subgraph concept
as a landed record of operator nodes executed in order. See
field_layer.py for the pattern sources in his own documents, and
the package README for what is replaced and what is omitted by name
(all per-ISA microkernel variants first among them).
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .ops import (
    add,
    average_pooling_2d,
    clamp,
    divide,
    fully_connected,
    global_average_pooling,
    max_pooling_2d,
    maximum,
    minimum,
    multiply,
    sigmoid,
    subtract,
    tanh,
)
from .subgraph import Subgraph, load_record
from .tensor import FieldTensor, tensor, zeros

__all__ = [
    "FieldTensor",
    "tensor",
    "zeros",
    "add",
    "subtract",
    "multiply",
    "divide",
    "maximum",
    "minimum",
    "clamp",
    "sigmoid",
    "tanh",
    "fully_connected",
    "average_pooling_2d",
    "max_pooling_2d",
    "global_average_pooling",
    "Subgraph",
    "load_record",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
