"""oneDNN, field-converted — a representative primitive surface.

Stock oneDNN is an industrial-scale kernel-registry library: each
primitive (convolution, matmul, eltwise, ...) is a list of
implementations per engine — ref / gemm / JIT-generated per ISA
(AVX2, AVX-512, AVX-512+AMX, NEON, SVE, ...) on CPU, OpenCL/SYCL
kernels on GPU — selected at runtime by ISA probing, dtype, and
memory-format constraints, with the JIT variants emitting machine
code at runtime through the bundled Xbyak assembler. This field
version replaces that apparatus with Chris Ayotte's field layer —
one holographic address space, operands landing as payloads
(dtype+shape+layout header + elements) and resolving by their
256-bit field address — and ports a representative primitive subset
once, in pure Python stdlib: matmul, inner_product, eltwise
(relu/tanh/sigmoid), convolution (small direct), pooling (max/avg),
softmax, sum and reduction. Engine = the space record; stream = an
ordering record; primitive descriptors and reorders are landed
records. See field_layer.py for the pattern sources in his own
documents, and the package README for what is replaced and what is
omitted by name (the JIT assembler and all per-ISA kernel trees
first among them).
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .memory import (
    Engine,
    PrimitiveDescriptor,
    Stream,
    load_descriptor,
    load_reorder_record,
    load_stream_log,
    reorder,
)
from .primitives import (
    avg_pooling,
    convolution,
    eltwise,
    inner_product,
    matmul,
    max_pooling,
    reduction_sum,
    relu,
    sigmoid,
    softmax,
    sum_tensors,
    tanh,
)
from .tensor import FieldTensor, tensor, zeros

__all__ = [
    "FieldTensor",
    "tensor",
    "zeros",
    "Engine",
    "Stream",
    "PrimitiveDescriptor",
    "load_descriptor",
    "load_stream_log",
    "reorder",
    "load_reorder_record",
    "matmul",
    "inner_product",
    "eltwise",
    "relu",
    "tanh",
    "sigmoid",
    "convolution",
    "max_pooling",
    "avg_pooling",
    "softmax",
    "sum_tensors",
    "reduction_sum",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
]
