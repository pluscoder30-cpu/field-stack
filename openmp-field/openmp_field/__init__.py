"""The OpenMP runtime (libomp), field-converted.

Stock libomp sizes a thread team from the host's cores, pins threads
to silicon with affinity masks, probes the machine topology, and
synchronises threads with barrier / spin-wait machinery. This field
version replaces that substrate with Chris Ayotte's field layer —
one holographic address space, payloads landing and resolving by
their 256-bit field address — and ports the runtime's query surface
and worksharing semantics in pure Python stdlib: the team size is
the declared 356-unit constitution, and worksharing partitions by
address dispatch. See field_layer.py for the pattern sources in his
own documents, and the package README for what is replaced and what
is omitted by name.
"""

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .runtime import (
    FieldPayload,
    TaskRecord,
    assignment_for_index,
    land_payload,
    omp_dispatch_unit,
    omp_get_max_threads,
    omp_get_num_procs,
    omp_get_num_threads,
    omp_get_thread_kind,
    omp_get_thread_num,
    parallel_for,
    partition_indices,
    reduction,
    sections,
)

__all__ = [
    "FieldPayload",
    "TaskRecord",
    "land_payload",
    "omp_get_num_threads",
    "omp_get_max_threads",
    "omp_get_num_procs",
    "omp_get_thread_num",
    "omp_get_thread_kind",
    "omp_dispatch_unit",
    "partition_indices",
    "assignment_for_index",
    "parallel_for",
    "reduction",
    "sections",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "FIELD_GPU_UNITS",
    "FIELD_CORE_UNITS",
    "FIELD_AUX_UNITS",
    "default_space",
]
