"""Kernel DRM, field-converted.

The stock kernel DRM subsystem is the kernel side of the DRM
interface: GEM objects resident under TTM placement domains, KMS
hardware state machines, syncobj/dma-fence hardware timelines, a GPU
scheduler, per-vendor drivers, and the ioctl channel to userspace
(wave 1 converted that userspace side, libdrm).

This field version replaces all of it with Chris Ayotte's field
layer — one holographic address space, no kernel and no userspace —
and re-expresses the kernel-side surface to meet wave 1's: GEM
handles that ARE field addresses, TTM placement as an address
record, KMS objects as declared records, atomic commits as one
landed record, and fences as ordering records, in pure Python
stdlib. See field_layer.py for the pattern sources in his own
documents, and the package README for replaced/omitted.
"""
from .gem import GemObject, create_gem_object, placement_record
from .kms import DEFAULT_KMS, KmsRecord, declare_kms
from .atomic import AtomicCommit, atomic_commit
from .fences import FenceRecord, create_fence, create_syncobj, resolve_fence, signal_fence
from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = ["GemObject", "create_gem_object", "placement_record",
           "KmsRecord", "declare_kms", "DEFAULT_KMS",
           "AtomicCommit", "atomic_commit",
           "FenceRecord", "create_fence", "create_syncobj", "resolve_fence", "signal_fence",
           "FieldAddressSpace", "FIELD_UNITS_TOTAL", "default_space"]
