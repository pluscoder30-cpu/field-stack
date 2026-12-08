"""FlatBuffers, field-converted — the wire format by hand, on the field layer.

Stock FlatBuffers is a compiler (flatc: an IDL parser plus a code
generator per language) and a per-language runtime census, all in
service of one idea: serialize once into a buffer of relative
offsets and read the fields back in place, zero-copy, where the
bytes lie in host memory. This field version ports that idea's core
— the wire format itself — for real, in pure Python stdlib: a
byte-by-byte builder for a hand-defined one-table schema (scalar,
string, vector) following the published format rules (vtable
layout, relative offsets, alignment padding), verified byte-exact
against the internals document's own worked encoding example, and a
zero-copy reader that resolves fields through the vtable at access
time and hands back memoryviews onto the buffer, never an unpacked
copy. The finished buffer then lands as a payload in Chris Ayotte's
field layer v2 (phi phase walk, dynamic binary waveform, dynamic
epoch-keyed 256-bit addressing, coherence vs 0.5618), where it is
resolved by the address it landed at — the contrast the teardown
map draws precisely. See field_layer.py for the physics and the
package README for what is replaced and what is omitted by name
(flatc's full grammar and codegen census, the per-language runtime
census, the verifier and reflection machinery beyond this slice,
and the test corpora first among them).
"""
from .core import (
    DOCS_MONSTER_FIELDS,
    SAMPLE_FIELDS,
    SAMPLE_SCHEMA,
    FieldFlatBuffer,
    ZeroCopyTable,
    build_docs_monster,
    build_sample,
    build_table_buffer,
    read_docs_monster,
    read_sample,
    root_table,
)

__all__ = [
    "DOCS_MONSTER_FIELDS",
    "SAMPLE_FIELDS",
    "SAMPLE_SCHEMA",
    "FieldFlatBuffer",
    "ZeroCopyTable",
    "build_docs_monster",
    "build_sample",
    "build_table_buffer",
    "read_docs_monster",
    "read_sample",
    "root_table",
]
