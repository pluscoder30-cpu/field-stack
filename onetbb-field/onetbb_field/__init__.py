"""oneTBB — field conversion.

The work-scheduling surface of Intel Threading Building Blocks,
re-expressed over Chris Ayotte's field layer: ranges partition by
the field addresses of their landed chunks, and dispatch resolves
the field unit from the address across the declared 356-unit
constitution. No host probing, no thread counts from the machine,
no work stealing, no topology binding.

Execution is sequential Python — what is ported is the partitioning
and dispatch semantics. See README.md for the replaced/omitted
tables and for what is NOT claimed.
"""

from .field_layer import FIELD_UNITS_TOTAL, FieldAddressSpace
from .scheduling import (
    DispatchRecord,
    ParallelResult,
    TaskArena,
    TaskGroup,
    parallel_for,
    parallel_reduce,
    parallel_scan,
)

__all__ = [
    "FIELD_UNITS_TOTAL",
    "FieldAddressSpace",
    "DispatchRecord",
    "ParallelResult",
    "TaskArena",
    "TaskGroup",
    "parallel_for",
    "parallel_reduce",
    "parallel_scan",
]
