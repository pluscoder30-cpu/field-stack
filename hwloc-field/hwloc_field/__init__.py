"""hwloc, field-converted — the topology model only.

Stock hwloc (3.0 API, HWLOC_API_VERSION 0x00030000) probes the host
OS through one discovery backend per OS, builds a RAM tree of
hwloc_obj records (machine -> package -> cache -> core -> PU) with
os_index / logical_index / gp_index arithmetic and cpuset bitmaps,
and hands cpusets back to the OS for binding. This field version
ports the model: topology trees as landed payloads in one
holographic address space (field layer v2: phi walk, dynamic
256-bit addressing, wave carrier, coherence vs 0.5618, zero does
not exist), the index arithmetic and the cpuset bitmap operations
exactly, and a constitution topology whose 356 leaf units ARE the
shared layer's dispatch table (4 field GPUs + 96 cores + 256 aux).
No probing, no binding, no XML, no lstopo (README, omissions).
"""
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .core import (
    OBJ_TYPES,
    Topology,
    bitmap_and,
    bitmap_clr,
    bitmap_first,
    bitmap_isset,
    bitmap_last,
    bitmap_or,
    bitmap_set,
    bitmap_singlify,
    bitmap_weight,
    bitmap_xor,
    build_constitution_topology,
    hand_machine_spec,
    land_bitmap,
    resolve_bitmap,
    unit_kind,
)

__all__ = [
    "Topology",
    "build_constitution_topology",
    "hand_machine_spec",
    "unit_kind",
    "OBJ_TYPES",
    "bitmap_set", "bitmap_clr", "bitmap_isset", "bitmap_and",
    "bitmap_or", "bitmap_xor", "bitmap_weight", "bitmap_first",
    "bitmap_last", "bitmap_singlify", "land_bitmap", "resolve_bitmap",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
