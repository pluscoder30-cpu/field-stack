"""SQLite's file-format core, ported onto the field layer (v2).

What is ported here is the part of SQLite that is a *documented byte
format*, not the engine that happens to implement it in C:

* **Varints** — SQLite's variable-length integer (documented in the
  file-format spec and in the comment over `sqlite3PutVarint` in the
  pristine `src/util.c`): big-endian, 7 bits per byte, high bit =
  continuation, and if a 9th byte is reached it carries all 8 bits.
  Values are unsigned 64-bit.
* **Records / serial types** — the record format from the same spec
  (table in the pristine `src/vdbeaux.c` comment): a header holding
  its own length as a varint followed by one serial-type varint per
  column, then the body. Serial types: 0 NULL, 1/2/3/4/5/6 signed
  integers of 1/2/3/4/6/8 bytes, 7 IEEE 754 float64, 8 = the integer
  0, 9 = the integer 1, N>=12 even = BLOB of (N-12)/2 bytes,
  N>=13 odd = TEXT of (N-13)/2 bytes. Encoding picks the smallest
  integer serial type, exactly as the stock OP_MakeRecord does
  (0 and 1 use the zero-length types 8 and 9).
* **Table B-tree leaf pages** — the documented page layout: an
  8-byte page header (type 0x0D for a table leaf, first freeblock,
  cell count, cell-content-area start, fragmented free bytes), a
  cell-pointer array of 2-byte big-endian offsets in key (rowid)
  order, and cells growing from the end of the page. A leaf cell is
  payload-length varint, rowid varint, then the record payload.
  Page 1 is special (its B-tree header starts at offset 100, after
  the 100-byte database header) — `parse_table_leaf_page` takes
  that offset. **There is no page 0**: page numbers start at 1,
  which is also the field layer's rule (steps start at 1; zero does
  not exist). `FieldPageStore` refuses page 0 outright.
* **A page-addressed store** — SQLite addresses its database by
  page number; the pager patches those pages in place (rollback
  journal) or appends replacement frames (WAL). Here each page is a
  landed payload in the one field address space: the page number is
  payload content in the store's landed state record, identity is
  the 256-bit address assigned at landing, and replacing a page is a
  NEW landing (the WAL shape, carried to its conclusion — the old
  page payload remains, addressed, in its own layer). Nothing is
  patched in place.

Omitted by name (see README): the SQL compiler and its grammar, the
VDBE bytecode engine, interior B-tree pages and balancing, overflow
pages, the pager/journal/WAL machinery itself, the VFS/OS layer,
and every extension. This module is the format, not the engine.
"""

from __future__ import annotations

import json
import struct

from .field_layer import FieldAddressSpace, default_space, waveform_phases, waveform_bits

PAGE_TYPE_TABLE_LEAF = 0x0D
MIN_PAGE_SIZE = 512
MAX_PAGE_SIZE = 65536


# --------------------------------------------------------------------------
# Varints (documented format; src/util.c comment over sqlite3PutVarint)
# --------------------------------------------------------------------------

def encode_varint(value: int) -> bytes:
    """Encode an unsigned 64-bit integer as a SQLite varint.

    1-8 bytes carry 7 bits each, most-significant group first, high
    bit set on every byte except the last; a value needing a 9th
    byte stores its low 8 bits whole in that byte.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError("varint value must be an int")
    if value < 0 or value > 0xFFFFFFFFFFFFFFFF:
        raise ValueError("SQLite varints are unsigned 64-bit")
    if value <= 0x7F:
        return bytes([value])
    # Count the 7-bit groups; the 9-byte form is special.
    if value > 0x00FFFFFFFFFFFFFF:  # needs more than 56 bits -> 9 bytes
        out = bytearray(9)
        out[8] = value & 0xFF
        v = value >> 8
        for i in range(7, -1, -1):
            out[i] = (v & 0x7F) | 0x80
            v >>= 7
        return bytes(out)
    groups = []
    v = value
    while v:
        groups.append(v & 0x7F)
        v >>= 7
    groups.reverse()
    out = bytearray(groups)
    for i in range(len(out) - 1):
        out[i] |= 0x80
    return bytes(out)


def decode_varint(data: bytes, offset: int = 0) -> tuple[int, int]:
    """Decode a SQLite varint at `offset`; returns (value, bytes read)."""
    value = 0
    for i in range(9):
        if offset + i >= len(data):
            raise ValueError("truncated varint")
        byte = data[offset + i]
        if i == 8:
            value = (value << 8) | byte
            return value, 9
        value = (value << 7) | (byte & 0x7F)
        if not (byte & 0x80):
            return value, i + 1
    raise AssertionError("unreachable")  # pragma: no cover


# --------------------------------------------------------------------------
# Records and serial types (documented format; src/vdbeaux.c table)
# --------------------------------------------------------------------------

_INT_SERIAL_SIZES = {1: 1, 2: 2, 3: 3, 4: 4, 5: 6, 6: 8}


def serial_type_for(value) -> int:
    """The serial type the stock encoder assigns to a Python value."""
    if value is None:
        return 0
    if isinstance(value, bool):
        raise TypeError("SQLite has no boolean storage class; store 0/1 ints")
    if isinstance(value, int):
        if value == 0:
            return 8
        if value == 1:
            return 9
        for serial, size in ((1, 1), (2, 2), (3, 3), (4, 4), (5, 6), (6, 8)):
            bits = size * 8
            if -(1 << (bits - 1)) <= value < (1 << (bits - 1)):
                return serial
        raise ValueError("integer out of SQLite's signed 64-bit range")
    if isinstance(value, float):
        return 7
    if isinstance(value, (bytes, bytearray)):
        return 12 + 2 * len(value)
    if isinstance(value, str):
        return 13 + 2 * len(value.encode("utf-8"))
    raise TypeError(f"no SQLite storage class for {type(value).__name__}")


def serial_type_length(serial: int) -> int:
    """Body bytes occupied by one value of the given serial type."""
    if serial in (0, 8, 9):
        return 0
    if serial in _INT_SERIAL_SIZES:
        return _INT_SERIAL_SIZES[serial]
    if serial == 7:
        return 8
    if serial >= 12:
        return (serial - 12) // 2 if serial % 2 == 0 else (serial - 13) // 2
    raise ValueError(f"serial type {serial} is reserved (10, 11) or invalid")


def _encode_body(serial: int, value) -> bytes:
    if serial in (0, 8, 9):
        return b""
    if serial in _INT_SERIAL_SIZES:
        return value.to_bytes(_INT_SERIAL_SIZES[serial], "big", signed=True)
    if serial == 7:
        return struct.pack(">d", value)
    if isinstance(value, str):
        return value.encode("utf-8")
    return bytes(value)


def encode_record(values) -> bytes:
    """Encode a row as a SQLite record (header of serial types + body)."""
    serials = [serial_type_for(v) for v in values]
    serial_bytes = b"".join(encode_varint(s) for s in serials)
    header_len = len(serial_bytes) + len(encode_varint(len(serial_bytes) + 1))
    # Header length counts itself; if the length's own varint grows the
    # header, recompute once (the stock code does the same fixpoint).
    while len(encode_varint(header_len)) + len(serial_bytes) != header_len:
        header_len = len(encode_varint(header_len)) + len(serial_bytes)
    header = encode_varint(header_len) + serial_bytes
    body = b"".join(_encode_body(s, v) for s, v in zip(serials, values))
    return header + body


def decode_record(data: bytes, offset: int = 0) -> tuple[list, int]:
    """Decode a record at `offset`; returns (values, bytes consumed)."""
    header_len, n = decode_varint(data, offset)
    pos = offset + n
    header_end = offset + header_len
    serials = []
    while pos < header_end:
        serial, n = decode_varint(data, pos)
        serials.append(serial)
        pos += n
    if pos != header_end:
        raise ValueError("record header overruns its declared length")
    values = []
    body = header_end
    for serial in serials:
        size = serial_type_length(serial)
        chunk = data[body:body + size]
        if len(chunk) != size:
            raise ValueError("truncated record body")
        body += size
        if serial == 0:
            values.append(None)
        elif serial == 8:
            values.append(0)
        elif serial == 9:
            values.append(1)
        elif serial in _INT_SERIAL_SIZES:
            values.append(int.from_bytes(chunk, "big", signed=True))
        elif serial == 7:
            values.append(struct.unpack(">d", chunk)[0])
        elif serial % 2 == 0:
            values.append(bytes(chunk))
        else:
            values.append(chunk.decode("utf-8"))
    return values, body - offset


# --------------------------------------------------------------------------
# Table B-tree leaf pages (documented format)
# --------------------------------------------------------------------------

def build_table_leaf_cell(rowid: int, values) -> bytes:
    """One table-leaf cell: payload-length varint, rowid varint, record."""
    if rowid < 1:
        raise ValueError("rowids in a table B-tree start at 1 in this port")
    payload = encode_record(values)
    return encode_varint(len(payload)) + encode_varint(rowid) + payload


def build_table_leaf_page(rows, page_size: int = MIN_PAGE_SIZE) -> bytes:
    """Build a complete table B-tree leaf page for `rows`.

    `rows` is a list of (rowid, values). Cells are laid down from
    the end of the page in rowid order and the cell-pointer array
    lists them in rowid order — the layout the stock B-tree
    produces for a freshly built leaf (verified byte-for-byte
    against an independent database in the checks). Overflow pages
    are omitted by name: a row whose cell cannot fit raises.
    """
    if page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE or page_size & (page_size - 1):
        raise ValueError("page size must be a power of two, 512..65536")
    rows = sorted(rows, key=lambda r: r[0])
    cells = [build_table_leaf_cell(rowid, values) for rowid, values in rows]
    total = sum(len(c) for c in cells)
    header_and_ptrs = 8 + 2 * len(cells)
    if header_and_ptrs + total > page_size:
        raise ValueError(
            "cells do not fit on one leaf page (overflow/interior pages are omitted by name)"
        )
    page = bytearray(page_size)
    content_start = page_size - total
    page[0] = PAGE_TYPE_TABLE_LEAF
    page[1:3] = (0).to_bytes(2, "big")                    # first freeblock: none
    page[3:5] = len(cells).to_bytes(2, "big")             # cell count
    page[5:7] = (content_start % 65536).to_bytes(2, "big")  # 0 encodes 65536
    page[7] = 0                                           # fragmented free bytes
    pos = page_size
    for i, cell in enumerate(cells):
        pos -= len(cell)
        page[pos:pos + len(cell)] = cell
        page[8 + 2 * i:10 + 2 * i] = pos.to_bytes(2, "big")
    return bytes(page)


def parse_table_leaf_page(page: bytes, header_offset: int = 0) -> list[tuple[int, list]]:
    """Parse a table B-tree leaf page back to [(rowid, values), ...].

    `header_offset` is 100 for page 1 (the B-tree header follows the
    100-byte database header there) and 0 for every other page.
    Returns rows in cell-pointer (rowid) order.
    """
    if len(page) < header_offset + 8:
        raise ValueError("page too short for a B-tree page header")
    if page[header_offset] != PAGE_TYPE_TABLE_LEAF:
        raise ValueError(f"not a table leaf page (type 0x{page[header_offset]:02x})")
    n_cells = int.from_bytes(page[header_offset + 3:header_offset + 5], "big")
    rows = []
    for i in range(n_cells):
        ptr = int.from_bytes(
            page[header_offset + 8 + 2 * i:header_offset + 10 + 2 * i], "big"
        )
        payload_len, n1 = decode_varint(page, ptr)
        rowid, n2 = decode_varint(page, ptr + n1)
        payload_start = ptr + n1 + n2
        payload = page[payload_start:payload_start + payload_len]
        if len(payload) != payload_len:
            raise ValueError("cell payload overruns the page (overflow pages omitted by name)")
        values, used = decode_record(payload)
        if used != payload_len:
            raise ValueError("record does not fill its cell payload")
        rows.append((rowid, values))
    return rows


def parse_db_header(page1: bytes) -> dict:
    """Parse the documented 100-byte database header from page 1."""
    if len(page1) < 100 or page1[:16] != b"SQLite format 3\x00":
        raise ValueError("not a SQLite database page 1 (bad magic)")
    page_size = int.from_bytes(page1[16:18], "big")
    if page_size == 1:
        page_size = 65536
    return {
        "page_size": page_size,
        "write_version": page1[18],
        "read_version": page1[19],
        "file_change_counter": int.from_bytes(page1[24:28], "big"),
        "database_size_pages": int.from_bytes(page1[28:32], "big"),
        "schema_cookie": int.from_bytes(page1[40:44], "big"),
        "schema_format": int.from_bytes(page1[44:48], "big"),
        "text_encoding": int.from_bytes(page1[56:60], "big"),  # 1=UTF-8
    }


# --------------------------------------------------------------------------
# The page-addressed store on the field layer
# --------------------------------------------------------------------------

class FieldPageStore:
    """SQLite's page-numbered database, mapped onto landed payloads.

    A page number is an *address inside the file* in stock SQLite
    (page N lives at offset (N-1)*page_size — P18's physical-address
    identity, and page 1 is special-cased). Here a page number is
    content in the store's landed state record; the page itself is a
    landed payload whose identity is its dynamic 256-bit field
    address. Writing a page lands a new payload and re-lands the
    state; the superseded page payload is never patched (cf. the
    rollback journal's in-place patching, P17/P23 — examined in the
    teardown map; WAL's append-frames shape is the closer relative).

    There is no page 0. Stock SQLite has none either (its page
    numbers start at 1; 0 appears in stock headers only as a null
    sentinel, e.g. "no overflow page"), and the field layer's steps
    start at 1 — the two models agree here, and this store refuses
    0 rather than treating it as a resting value.
    """

    def __init__(self, space: FieldAddressSpace | None = None):
        self.space = space if space is not None else default_space()
        self._pages: dict[int, str] = {}
        self._history_bits: list[int] = []
        self._state_address: str | None = None

    # -- state record ------------------------------------------------------
    def _land_state(self) -> str:
        state = {
            "pages": {str(n): a for n, a in sorted(self._pages.items())},
            "history_bits": list(self._history_bits),
        }
        self._state_address = self.space.land(
            "sqlite-page-store-state", json.dumps(state, sort_keys=True).encode("utf-8")
        )
        return self._state_address

    @classmethod
    def adopt(cls, space: FieldAddressSpace, state_address: str) -> "FieldPageStore":
        """Rebuild a store in another process from its state address."""
        store = cls(space)
        state = json.loads(space.resolve(state_address).decode("utf-8"))
        store._pages = {int(n): a for n, a in state["pages"].items()}
        store._history_bits = list(state["history_bits"])
        store._state_address = state_address
        return store

    def state_address(self) -> str | None:
        return self._state_address

    # -- page operations -----------------------------------------------------
    def put_page(self, pgno: int, payload: bytes) -> str:
        """Land page `pgno`'s payload; returns its field address."""
        if pgno < 1:
            raise ValueError("there is no page 0: SQLite page numbers start at 1")
        is_new = pgno not in self._pages
        address = self.space.land(f"sqlite-page-{pgno}", bytes(payload))
        self._pages[pgno] = address
        self._history_bits.append(1 if is_new else 0)
        self._land_state()
        return address

    def get_page(self, pgno: int) -> bytes:
        if pgno < 1:
            raise ValueError("there is no page 0: SQLite page numbers start at 1")
        return self.space.resolve(self._pages[pgno])

    def page_address(self, pgno: int) -> str:
        return self._pages[pgno]

    def page_numbers(self) -> list[int]:
        return sorted(self._pages)

    def __len__(self) -> int:
        return len(self._pages)

    # -- the write history on the dynamic binary waveform --------------------
    def history_bits(self) -> list[int]:
        """One bit per put: 1 = first landing of that page, 0 = supersession."""
        return list(self._history_bits)

    def history_phases(self) -> list[float]:
        return waveform_phases(self._history_bits)

    def history_roundtrip(self) -> list[int]:
        return waveform_bits(self.history_phases())
