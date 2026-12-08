"""SQLite's file-format core on the field layer (v2).

Ports the documented byte format — varints, records/serial types,
table B-tree leaf pages — and a page-addressed store whose pages are
landed payloads. The SQL engine itself is omitted by name; see the
package README for the full omission list.
"""

from .core import (
    FieldPageStore,
    build_table_leaf_cell,
    build_table_leaf_page,
    decode_record,
    decode_varint,
    encode_record,
    encode_varint,
    parse_db_header,
    parse_table_leaf_page,
    serial_type_for,
    serial_type_length,
)

__all__ = [
    "FieldPageStore",
    "build_table_leaf_cell",
    "build_table_leaf_page",
    "decode_record",
    "decode_varint",
    "encode_record",
    "encode_varint",
    "parse_db_header",
    "parse_table_leaf_page",
    "serial_type_for",
    "serial_type_length",
]
