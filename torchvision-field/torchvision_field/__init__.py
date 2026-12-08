"""torchvision, field-converted.

The silicon layer of stock torchvision — the compiled C++/CUDA/MPS op
kernels (torchvision/csrc), the image/video codecs, and torch's device
dispatch underneath every op — is removed. What is ported here runs on
FieldTensors: payloads land in Chris Ayotte's one holographic address
space and are resolved by 256-bit field address; dispatch resolves
across his 356 field units. There is no extension loader, no _C module,
and no device argument anywhere.

Ported: ops.boxes (convert / area / IoU family / nms / batched_nms /
utilities), ops.losses (focal + GIoU/DIoU/CIoU losses), and a tensor-path
subset of transforms.functional. Everything not ported is listed by name
in this package's README — no silent skips.
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .field_tensor import FieldTensor
from . import ops, transforms

__all__ = [
    "FieldTensor",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
    "ops",
    "transforms",
]
