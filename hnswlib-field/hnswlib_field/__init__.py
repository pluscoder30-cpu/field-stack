"""hnswlib, field-converted — the HNSW algorithm over landed payloads.

Stock hnswlib is a C++ header library whose graph lives in flat
malloc'd arrays indexed by sequential internal ids, whose labels
resolve through a stored unordered_map lookup table, and whose
distances are SIMD specializations chosen by runtime CPU probing.
This field version ports the algorithm itself — graph construction
with the documented -ln(uniform)/ln(M) level rule, the L2 /
inner-product / cosine distance functions, and search — once, in
pure Python stdlib, over Chris Ayotte's field layer v2: elements,
edge lists, and index state are payloads in one holographic address
space, identified by their dynamic 256-bit field addresses and
resolved by hash. The graph walk is the ported algorithm; the hash
is where its data lives — the build does not claim the hash replaces
the search. See field_layer.py for the physics and the package
README for what is replaced and what is omitted by name (the SIMD
distance specializations, the Python binding machinery, the
multi-threaded build apparatus, and serialization format compat
first among them).
"""

from .core import (
    SPACES,
    FieldHNSWIndex,
    cosine_distance,
    distance,
    inner_product,
    ip_distance,
    l2_sqr,
    level_for_uniform,
)
from .field_layer import (
    COHERENCE_THRESHOLD,
    FIELD_UNITS_TOTAL,
    FieldAddressSpace,
    default_space,
)

__all__ = [
    "FieldHNSWIndex",
    "SPACES",
    "l2_sqr",
    "inner_product",
    "ip_distance",
    "cosine_distance",
    "distance",
    "level_for_uniform",
    "FieldAddressSpace",
    "FIELD_UNITS_TOTAL",
    "COHERENCE_THRESHOLD",
    "default_space",
]
