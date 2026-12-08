"""diffusers, field-converted.

The silicon layer of stock diffusers — torch underneath everything,
pipelines placing models on devices with `.to(device)` and CPU-offload
hooks, attention processors dispatching to external accelerator
attention kernels — is removed. What is ported here runs on
FieldTensors: payloads land in Chris Ayotte's one holographic address
space and are resolved by 256-bit field address; dispatch resolves
across his 356 field units. There is no device argument anywhere.

Ported: the DDPM and DDIM scheduler step math (schedulers.py) and the
pipeline placement concept, replaced by field landing/resolution
(placement.py). Everything not ported is listed by name in this
package's README — no silent skips.
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space
from .field_tensor import FieldTensor
from .placement import FieldPlacement
from .schedulers import DDIMScheduler, DDPMScheduler, SchedulerOutput, betas_for_alpha_bar

__all__ = [
    "FieldTensor",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "default_space",
    "FieldPlacement",
    "DDPMScheduler",
    "DDIMScheduler",
    "SchedulerOutput",
    "betas_for_alpha_bar",
]
