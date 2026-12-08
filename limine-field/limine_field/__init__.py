"""limine_field — the Limine boot-protocol surface on the field layer v2.

Pure Python stdlib. Ports the protocol's request/response model
(base revision, requests/responses, executable & module files,
memory map, boot record) over one holographic field address space.
It does not boot anything: the firmware stages, BIOS/UEFI entry
code, decompressor, port I/O and real-mode machinery of stock
Limine are omitted by name (see README).
"""

from .boot import (
    MEMMAP_TYPES,
    REQUEST_KINDS,
    add_memmap_entry,
    build_boot_record,
    declare_base_revision,
    describe_uki_route,
    land_boot_flags,
    land_file,
    land_response,
    read_boot_flags,
    read_file,
    read_response,
    resolve_boot_record,
    submit_request,
)

__all__ = [
    "MEMMAP_TYPES",
    "REQUEST_KINDS",
    "add_memmap_entry",
    "build_boot_record",
    "declare_base_revision",
    "describe_uki_route",
    "land_boot_flags",
    "land_file",
    "land_response",
    "read_boot_flags",
    "read_file",
    "read_response",
    "resolve_boot_record",
    "submit_request",
]
