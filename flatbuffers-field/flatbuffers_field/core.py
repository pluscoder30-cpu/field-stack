"""FlatBuffers' wire format, ported by hand onto the field layer.

Two halves, both real:

1. A byte-by-byte BUILDER for the published FlatBuffers format
   (docs/source/internals.md in the pristine clone): a buffer is a
   leading uoffset to the root table; a table starts with a signed
   soffset back to its vtable (vtable = table_pos - soffset, the
   offset is SUBTRACTED); a vtable is uint16 vtable-size, uint16
   object-size, then one uint16 per field giving the field's offset
   from the table start (0 = field absent); scalars sit inline in
   the table, each aligned to its own size, little-endian; strings
   and vectors are never inline — the table holds a uoffset
   (unsigned, forward: target = field_pos + value) to a uint32
   length followed by the data (strings add a NUL terminator, then
   padding to a 4-byte boundary). The builder here computes that
   layout forward, in the order the internals document's worked
   example uses (root offset, vtable, table, children), inserting
   alignment padding where the rules require it.

2. A ZERO-COPY READER: fields are read in place from the buffer
   bytes, at access time, through the vtable — no unpacking pass,
   no intermediate object graph. A string or vector accessor hands
   back a memoryview onto the caller's own buffer; mutating the
   underlying bytes changes what a later read returns, which is
   the operational meaning of zero-copy and is checked as such.

The hand schema for the main fixture (defined here, not by flatc):

    table Sample { hp: int (id 0); name: string (id 1);
                   scores: [int] (id 2); }

The second fixture is the internals document's own worked example
(samples/monster.fbs subset): { pos: {x:1,y:2,z:3}, name: "fred",
hp: 50 } over the Monster field ids (pos 0, mana 1, hp 2, name 3,
inventory 4, color 5), whose documented byte layout the checks
reproduce exactly.

Field side: a finished buffer is ONE landed payload in the field
address space, plus a schema record payload and the field-presence
bits carried on the dynamic binary waveform. The contrast the map
draws: stock zero-copy means the data is read WHERE IT LIES — a
reader walks relative offsets inside one contiguous block of host
memory, and the block's location is the whole addressing story. The
field model reads the data WHERE IT LANDED — the payload's identity
is the dynamic 256-bit address assigned at landing, resolution is
one hash lookup with live-agreement verification, and the wire
format's in-place reading then runs over the resolved payload.
Relative offsets address inside a buffer; field addresses address
the buffer itself, in the one space, from any process.
"""
from __future__ import annotations

import json
import struct

from .field_layer import default_space

# ---------------------------------------------------------------------------
# The hand schema and the documented worked example
# ---------------------------------------------------------------------------

SAMPLE_SCHEMA = "table Sample { hp: int (id: 0); name: string (id: 1); scores: [int] (id: 2); }"
SAMPLE_FIELDS = ("hp", "name", "scores")

# Monster field ids from samples/monster.fbs, as used by the internals
# document's worked encoding example (docs/source/internals.md).
DOCS_MONSTER_FIELDS = ("pos", "mana", "hp", "name", "inventory", "color")

_KIND_INFO = {
    # kind: (inline size, alignment, is_child)
    "int32": (4, 4, False),
    "int16": (2, 2, False),
    "struct_f32x3": (12, 4, False),   # Vec3: three floats, inline like any struct
    "string": (4, 4, True),           # inline part is the uoffset
    "vector_int32": (4, 4, True),     # inline part is the uoffset
}


def _align(pos: int, alignment: int) -> int:
    return (pos + alignment - 1) // alignment * alignment


def build_table_buffer(n_fields: int, placements) -> bytes:
    """Build a one-table FlatBuffer byte-by-byte per the format rules.

    `placements` is a list of (field_id, kind, value) in INLINE
    PLACEMENT ORDER (the order fields occupy inside the table);
    fields of the schema that are not placed get a 0 vtable entry
    (absent). Layout, following the internals document's worked
    example: [root uoffset][vtable][pad][table][children in
    placement order], every scalar aligned to its own size.
    """
    # Inline layout inside the table: soffset occupies bytes 0..3.
    inline_offsets = {}
    cursor = 4
    table_align = 4
    for field_id, kind, _value in placements:
        size, align, _is_child = _KIND_INFO[kind]
        cursor = _align(cursor, align)
        inline_offsets[field_id] = cursor
        cursor += size
        table_align = max(table_align, align)
    table_size = cursor

    vtable_size = 4 + 2 * n_fields
    vtable_pos = 4                                # right after the root uoffset
    table_pos = _align(vtable_pos + vtable_size, table_align)

    # Children (strings / vectors) follow the table, in placement order.
    child_pos = {}
    end = table_pos + table_size
    for field_id, kind, value in placements:
        if not _KIND_INFO[kind][2]:
            continue
        end = _align(end, 4)
        child_pos[field_id] = end
        if kind == "string":
            raw = value.encode("utf-8")
            end += _align(4 + len(raw) + 1, 4)    # length + bytes + NUL + padding
        elif kind == "vector_int32":
            end += 4 + 4 * len(value)             # length + int32 elements
    buf = bytearray(end)

    struct.pack_into("<I", buf, 0, table_pos)                 # root uoffset
    # Vtable: size, object size, one entry per field id.
    struct.pack_into("<HH", buf, vtable_pos, vtable_size, table_size)
    for field_id in range(n_fields):
        struct.pack_into("<H", buf, vtable_pos + 4 + 2 * field_id,
                         inline_offsets.get(field_id, 0))
    # Table: signed soffset (vtable = table_pos - soffset), then fields.
    struct.pack_into("<i", buf, table_pos, table_pos - vtable_pos)
    for field_id, kind, value in placements:
        pos = table_pos + inline_offsets[field_id]
        if kind == "int32":
            struct.pack_into("<i", buf, pos, value)
        elif kind == "int16":
            struct.pack_into("<h", buf, pos, value)
        elif kind == "struct_f32x3":
            struct.pack_into("<fff", buf, pos, *value)
        elif kind == "string":
            target = child_pos[field_id]
            struct.pack_into("<I", buf, pos, target - pos)     # forward uoffset
            raw = value.encode("utf-8")
            struct.pack_into("<I", buf, target, len(raw))
            buf[target + 4: target + 4 + len(raw)] = raw
            buf[target + 4 + len(raw)] = 0                    # NUL terminator
        elif kind == "vector_int32":
            target = child_pos[field_id]
            struct.pack_into("<I", buf, pos, target - pos)     # forward uoffset
            struct.pack_into("<I", buf, target, len(value))
            for i, item in enumerate(value):
                struct.pack_into("<i", buf, target + 4 + 4 * i, item)
    return bytes(buf)


def build_sample(hp: int, name: str, scores) -> bytes:
    """The hand schema's buffer: one scalar, one string, one vector."""
    return build_table_buffer(3, [
        (0, "int32", hp),
        (1, "string", name),
        (2, "vector_int32", list(scores)),
    ])


def build_docs_monster() -> bytes:
    """The internals document's worked example, same construction rules.

    { pos: {x:1,y:2,z:3}, name: "fred", hp: 50 } — mana, inventory and
    color are absent (vtable entries 0). Inline placement order is the
    document's: the Vec3 struct, then the name uoffset, then hp, then
    alignment padding.
    """
    return build_table_buffer(6, [
        (0, "struct_f32x3", (1.0, 2.0, 3.0)),
        (3, "string", "fred"),
        (2, "int16", 50),
    ])


# ---------------------------------------------------------------------------
# The zero-copy reader — fields read in place, no unpacking pass
# ---------------------------------------------------------------------------

class ZeroCopyTable:
    """Reads a table's fields in place from the buffer, via its vtable.

    Holds only a memoryview of the caller's buffer. Every accessor
    resolves the field's position at call time (vtable lookup, then
    a struct read at that offset) — nothing is copied out ahead of
    time, and string/vector accessors return memoryviews onto the
    same underlying buffer.
    """

    def __init__(self, buf):
        self._view = memoryview(buf)

    @property
    def buffer_view(self) -> memoryview:
        return self._view

    def root_table_pos(self) -> int:
        return struct.unpack_from("<I", self._view, 0)[0]

    def vtable_pos(self, table_pos: int) -> int:
        # soffset is subtracted from the table start (internals doc).
        return table_pos - struct.unpack_from("<i", self._view, table_pos)[0]

    def field_pos(self, table_pos: int, field_id: int):
        """Absolute position of a field, or None if absent.

        The vtable entry is checked against the vtable's own size
        first (newer code reading older data), then 0 means absent —
        exactly the generated accessors' rule in the internals doc.
        """
        vt = self.vtable_pos(table_pos)
        entry_pos = vt + 4 + 2 * field_id
        if entry_pos + 2 > vt + struct.unpack_from("<H", self._view, vt)[0]:
            return None
        rel = struct.unpack_from("<H", self._view, entry_pos)[0]
        if rel == 0:
            return None
        return table_pos + rel

    # -- inline scalars, read where they lie --------------------------------
    def get_int32(self, table_pos: int, field_id: int, default=None):
        pos = self.field_pos(table_pos, field_id)
        return default if pos is None else struct.unpack_from("<i", self._view, pos)[0]

    def get_int16(self, table_pos: int, field_id: int, default=None):
        pos = self.field_pos(table_pos, field_id)
        return default if pos is None else struct.unpack_from("<h", self._view, pos)[0]

    def get_struct_f32x3(self, table_pos: int, field_id: int):
        pos = self.field_pos(table_pos, field_id)
        if pos is None:
            return None
        return struct.unpack_from("<fff", self._view, pos)

    # -- offset children: string and vector, viewed in place -----------------
    def _child_pos(self, table_pos: int, field_id: int):
        pos = self.field_pos(table_pos, field_id)
        if pos is None:
            return None
        return pos + struct.unpack_from("<I", self._view, pos)[0]   # forward uoffset

    def string_view(self, table_pos: int, field_id: int) -> memoryview | None:
        """The string's bytes as a view onto the buffer (no copy)."""
        pos = self._child_pos(table_pos, field_id)
        if pos is None:
            return None
        length = struct.unpack_from("<I", self._view, pos)[0]
        return self._view[pos + 4: pos + 4 + length]

    def get_string(self, table_pos: int, field_id: int):
        view = self.string_view(table_pos, field_id)
        return None if view is None else view.tobytes().decode("utf-8")

    def vector_length(self, table_pos: int, field_id: int) -> int | None:
        pos = self._child_pos(table_pos, field_id)
        return None if pos is None else struct.unpack_from("<I", self._view, pos)[0]

    def vector_int32_at(self, table_pos: int, field_id: int, index: int) -> int:
        """One vector element, read in place at access time."""
        pos = self._child_pos(table_pos, field_id)
        length = struct.unpack_from("<I", self._view, pos)[0]
        if not 0 <= index < length:
            raise IndexError(f"vector index {index} out of range (length {length})")
        return struct.unpack_from("<i", self._view, pos + 4 + 4 * index)[0]

    def vector_int32_view(self, table_pos: int, field_id: int) -> memoryview | None:
        pos = self._child_pos(table_pos, field_id)
        if pos is None:
            return None
        length = struct.unpack_from("<I", self._view, pos)[0]
        return self._view[pos + 4: pos + 4 + 4 * length]


def root_table(buf) -> ZeroCopyTable:
    return ZeroCopyTable(buf)


def read_sample(buf) -> dict:
    """Read the hand schema's three fields, zero-copy, from a buffer."""
    table = ZeroCopyTable(buf)
    root = table.root_table_pos()
    scores_len = table.vector_length(root, 2)
    return {
        "hp": table.get_int32(root, 0),
        "name": table.get_string(root, 1),
        "scores": [table.vector_int32_at(root, 2, i) for i in range(scores_len)],
    }


def read_docs_monster(buf) -> dict:
    """Read the worked example's fields; absent fields give defaults."""
    table = ZeroCopyTable(buf)
    root = table.root_table_pos()
    return {
        "pos": table.get_struct_f32x3(root, 0),
        "mana": table.get_int16(root, 1, 150),     # documented default
        "hp": table.get_int16(root, 2, 100),       # documented default
        "name": table.get_string(root, 3),
        "inventory": table.field_pos(root, 4),     # absent -> None
        "color": table.get_int16(root, 5, 2),      # absent -> documented default... via int16 read path returns default only when entry is 0/out of range
    }


# ---------------------------------------------------------------------------
# The field side — the buffer as a landed payload
# ---------------------------------------------------------------------------

class FieldFlatBuffer:
    """A built buffer landed in the field address space.

    The wire bytes are one payload; the schema text is a second
    payload; the field-presence bits (one per schema field: was it
    placed?) ride the dynamic binary waveform as a phase track.
    Reading resolves the buffer payload by its address and runs the
    zero-copy reader over the resolved bytes.
    """

    def __init__(self, space=None):
        self.space = space if space is not None else default_space()

    def land(self, name: str, buf: bytes, present_bits) -> dict:
        buffer_address = self.space.land(name + ":buffer", bytes(buf))
        schema_address = self.space.land(name + ":schema", SAMPLE_SCHEMA.encode("utf-8"))
        presence_address = self.space.land_waveform(name + ":presence", list(present_bits))
        return {
            "buffer": buffer_address,
            "schema": schema_address,
            "presence": presence_address,
        }

    def open(self, buffer_address: str) -> ZeroCopyTable:
        return ZeroCopyTable(self.space.resolve(buffer_address))

    def read_sample_at(self, buffer_address: str) -> dict:
        return read_sample(self.space.resolve(buffer_address))

    def presence_bits(self, presence_address: str):
        from .field_layer import waveform_bits
        import json as _json
        phases = _json.loads(self.space.resolve(presence_address).decode("utf-8"))
        return waveform_bits(phases)
