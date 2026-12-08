"""LLVM (scoped: codegen target machinery + compiler-rt builtins),
field-converted.

Stock LLVM's entire product is translating one program into
per-silicon machine code — a target registry with one backend per
vendor architecture, each with its own instruction selection,
register allocation, scheduling models and object emission. This
field version replaces that substrate with Chris Ayotte's field
layer — one holographic address space, payloads landing and
resolving by their 256-bit field address — and re-expresses the
codegen surface in pure Python stdlib: the registry declares exactly
one target (the 356-unit constitution), a module is a landed record
of named ops, and codegen is a dispatch plan over payloads by
address. No machine code for any real or field hardware is produced
or claimed. See field_layer.py for the pattern sources in his own
documents, and the package README for what is replaced and what is
omitted by name.
"""

from .field_layer import (
    FIELD_AUX_UNITS,
    FIELD_CORE_UNITS,
    FIELD_GPU_UNITS,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)
from .codegen import (
    TARGET_REGISTRY,
    THE_TARGET,
    Execution,
    Module,
    Op,
    PlanEntry,
    execute,
    get_target,
    land_values,
    list_targets,
    lower,
    resolve_values,
)

__all__ = [
    "TARGET_REGISTRY",
    "THE_TARGET",
    "list_targets",
    "get_target",
    "Module",
    "Op",
    "PlanEntry",
    "Execution",
    "lower",
    "execute",
    "land_values",
    "resolve_values",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "FIELD_GPU_UNITS",
    "FIELD_CORE_UNITS",
    "FIELD_AUX_UNITS",
    "default_space",
]
