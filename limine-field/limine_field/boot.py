"""The Limine boot-protocol surface, re-expressed over field payloads.

Stock Limine (pristine clone `limine/`, HEAD recorded in the summary)
is a bootloader: a kernel image carries a `.limine_requests` section
of request structs (each with a 128-bit ID and a response pointer the
bootloader fills in), and `common/protos/limine.c` scans physical
memory for those structs, loads the executable and its modules from
a filesystem into physical RAM at physical addresses, builds a
physical memory map, and jumps to the kernel's entry point.

This field build ports ONLY that protocol surface — the
request/response model — over the shared field layer (v2):

* A request is a payload that lands in the one holographic address
  space and is resolved by its dynamic 256-bit address. There is no
  section to scan for, no response pointer to patch in place, and no
  physical address anywhere: the request/response pair is two
  payloads linked by address.
* The executable (kernel) file and module files land as payloads,
  byte for byte; a file descriptor payload records path, size and
  digest beside the file's address (the field form of stock's
  `struct limine_file`).
* The memory map is a list of named regions landed as payloads. In
  the field model a region is named and sized, not based at a
  physical address; the stock type names are kept (they are the
  protocol's vocabulary, evidenced in `test/limine.c`).
* The boot record is a phase-space record: a payload listing the
  addresses of the base revision, the requests and responses, the
  executable, the modules and the memmap entries, resolved by
  address. Boot state that is binary in stock (flags) rides the
  dynamic binary waveform (`land_waveform`), never a static 0/1.
* Zero does not exist in this model: revisions, lengths and steps
  start at 1; an absent response is a request with no response
  payload landed yet, never a null pointer.

A Python package does not boot a machine. The firmware stage
binaries, BIOS/UEFI entry code, the decompressor, port I/O and the
real-mode machinery are OMITTED BY NAME (see README) — this build is
the protocol's data model on the field, not a bootloader.

The public protocol header (`limine.h`, from the separate
limine-protocol repository, fetched by the clone's `bootstrap` at
build time) is not part of the pristine clone, so the request kinds
below are taken from the clone's own evidence: the request structs
instantiated in `test/limine.c` and consumed in
`common/protos/limine.c`.
"""

from __future__ import annotations

import hashlib
import json

from .field_layer import default_space, waveform_bits

# The Limine protocol request kinds, as instantiated in the clone's
# test kernel (test/limine.c) and consumed in common/protos/limine.c.
REQUEST_KINDS = (
    "entry_point",
    "framebuffer",
    "bootloader_info",
    "executable_cmdline",
    "firmware_type",
    "hhdm",
    "memmap",
    "executable_file",
    "module",
    "rsdp",
    "smbios",
    "efi_system_table",
    "tpm_event_log",
    "efi_memmap",
    "date_at_boot",
    "executable_address",
    "mp",
    "dtb",
    "paging_mode",
    "riscv_bsp_hartid",
    "tsc_frequency",
    "bootloader_performance",
    "flanterm_fb_init_params",
    "entropy",
)

# Memory-map region types: the protocol's vocabulary, by name as
# printed by the clone's test kernel (test/limine.c). Stock carries
# these as small integers in physical entries; the field model keeps
# the names and drops the physical base (see add_memmap_entry).
MEMMAP_TYPES = (
    "usable",
    "reserved",
    "reserved_mapped",
    "acpi_reclaimable",
    "acpi_nvs",
    "bad_memory",
    "bootloader_reclaimable",
    "executable_and_modules",
    "framebuffer",
)


def _space(space):
    return space if space is not None else default_space()


def _land_json(space, name, obj) -> str:
    return _space(space).land(name, json.dumps(obj, sort_keys=True).encode("utf-8"))


def _resolve_json(space, address):
    return json.loads(_space(space).resolve(address).decode("utf-8"))


def declare_base_revision(revision: int, space=None) -> str:
    """Land the base-revision declaration; returns its address.

    Stock: the kernel writes `LIMINE_BASE_REVISION(n)` as the first
    words of its requests section and the bootloader rewrites it to
    the loaded revision, or leaves it unsupported. Field form: the
    revision is a payload; support is a response payload, not an
    in-place rewrite. Zero does not exist: revisions start at 1.
    """
    if revision < 1:
        raise ValueError("zero does not exist: base revisions start at 1")
    return _land_json(space, "limine.base_revision", {
        "record": "base_revision",
        "revision": revision,
    })


def submit_request(kind: str, params: dict | None = None, space=None) -> str:
    """Land a protocol request payload; returns its address."""
    if kind not in REQUEST_KINDS:
        raise ValueError(f"unknown Limine request kind: {kind!r}")
    return _land_json(space, f"limine.request.{kind}", {
        "record": "request",
        "kind": kind,
        "params": dict(params or {}),
    })


def land_response(request_address: str, data: dict, space=None) -> str:
    """Land the response to a request; returns the response address.

    Stock fills a pointer inside the kernel's own memory. Field form:
    the response is its own payload, linked to the request by
    address; the request payload is never mutated.
    """
    request = _resolve_json(space, request_address)
    if request.get("record") != "request":
        raise ValueError("address does not name a Limine request payload")
    return _land_json(space, f"limine.response.{request['kind']}", {
        "record": "response",
        "kind": request["kind"],
        "request_address": request_address,
        "data": dict(data),
    })


def read_response(response_address: str, space=None) -> dict:
    obj = _resolve_json(space, response_address)
    if obj.get("record") != "response":
        raise ValueError("address does not name a Limine response payload")
    return obj


def land_file(path: str, data: bytes, role: str = "module",
              cmdline: str = "", space=None) -> str:
    """Land a kernel/module file payload plus its descriptor.

    Returns the descriptor address. The descriptor is the field form
    of stock's `struct limine_file`: path, size, digest — and the
    file's field address instead of a physical load address.
    """
    if role not in ("executable", "module"):
        raise ValueError("role must be 'executable' or 'module'")
    if len(data) < 1:
        raise ValueError("zero does not exist: a boot file is never empty")
    sp = _space(space)
    file_address = sp.land(f"limine.file.{path}", bytes(data))
    return _land_json(space, f"limine.file_descriptor.{path}", {
        "record": "file",
        "role": role,
        "path": path,
        "cmdline": cmdline,
        "size": len(data),
        "sha256": hashlib.sha256(bytes(data)).hexdigest(),
        "file_address": file_address,
    })


def read_file(descriptor_address: str, space=None) -> tuple[dict, bytes]:
    """Resolve a file descriptor to (descriptor, file bytes)."""
    desc = _resolve_json(space, descriptor_address)
    if desc.get("record") != "file":
        raise ValueError("address does not name a Limine file descriptor")
    data = _space(space).resolve(desc["file_address"])
    if hashlib.sha256(data).hexdigest() != desc["sha256"]:
        raise ValueError("file payload failed its descriptor digest")
    return desc, data


def add_memmap_entry(region_type: str, length: int, space=None) -> str:
    """Land one memory-map entry payload; returns its address.

    Stock entries are (physical base, length, type) triples over
    physical RAM. The field space has no physical bases — one
    holographic space, resolved by address — so an entry carries
    the protocol's type name and its length, and its identity is
    its field address. Zero does not exist: a zero-length region
    is not an entry.
    """
    if region_type not in MEMMAP_TYPES:
        raise ValueError(f"unknown memmap type: {region_type!r}")
    if length < 1:
        raise ValueError("zero does not exist: memmap lengths start at 1")
    return _land_json(space, f"limine.memmap.{region_type}", {
        "record": "memmap_entry",
        "type": region_type,
        "length": length,
    })


def land_boot_flags(bits, space=None) -> str:
    """Land binary boot state on the dynamic binary waveform.

    Stock boot state rests in static flag words. Field form: the
    bits ride the waveform (two phases of one moving waveform, per
    the shared layer) and decode with `read_boot_flags`.
    """
    return _space(space).land_waveform("limine.boot_flags", [1 if b else 0 for b in bits])


def read_boot_flags(address: str, space=None) -> list[int]:
    payload = _space(space).resolve(address)
    return waveform_bits(json.loads(payload.decode("utf-8")))


def build_boot_record(base_revision_address: str,
                      executable_address: str,
                      module_addresses=(),
                      request_addresses=(),
                      response_addresses=(),
                      memmap_addresses=(),
                      flags_address: str | None = None,
                      space=None) -> str:
    """Land the boot record: a phase-space index of one boot.

    The record names everything by address — base revision,
    executable descriptor, module descriptors, requests, responses,
    memmap entries, waveform flags. Resolving the record and then
    each address is the field form of the bootloader handing the
    kernel its filled-in request structs.
    """
    return _land_json(space, "limine.boot_record", {
        "record": "boot_record",
        "base_revision_address": base_revision_address,
        "executable_address": executable_address,
        "module_addresses": list(module_addresses),
        "request_addresses": list(request_addresses),
        "response_addresses": list(response_addresses),
        "memmap_addresses": list(memmap_addresses),
        "flags_address": flags_address,
    })


def resolve_boot_record(record_address: str, space=None) -> dict:
    """Resolve a boot record and everything it names.

    Returns a dict with the decoded base revision, the executable
    (descriptor, bytes), modules [(descriptor, bytes)], requests,
    responses, memmap entries, flags, and the total memmap length.
    """
    sp = _space(space)
    record = _resolve_json(space, record_address)
    if record.get("record") != "boot_record":
        raise ValueError("address does not name a Limine boot record")
    base = _resolve_json(space, record["base_revision_address"])
    executable = read_file(record["executable_address"], space=sp)
    modules = [read_file(a, space=sp) for a in record["module_addresses"]]
    memmap = [_resolve_json(space, a) for a in record["memmap_addresses"]]
    return {
        "base_revision": base["revision"],
        "executable": executable,
        "modules": modules,
        "requests": [_resolve_json(space, a) for a in record["request_addresses"]],
        "responses": [read_response(a, space=sp) for a in record["response_addresses"]],
        "memmap": memmap,
        "memmap_total_length": sum(e["length"] for e in memmap),
        "flags": (read_boot_flags(record["flags_address"], space=sp)
                  if record.get("flags_address") else None),
    }


def describe_uki_route() -> dict:
    """The UKI route, DOCUMENTED, NOT BUILT.

    A Unified Kernel Image is a single PE/COFF file (a UKI) carrying
    the kernel, initrd, cmdline and related sections (`.linux`,
    `.initrd`, `.cmdline`, `.osrel`, …) in one signed image, booted
    directly by UEFI firmware or by a bootloader that recognises it.
    On the field, a UKI would ride the same boot record as the
    Limine route: each UKI section would land as its own payload,
    a section descriptor would play the `limine_file` role for the
    whole image, and the boot record would name the section
    addresses instead of separate executable/module descriptors.
    No UKI parsing, PE handling, Secure Boot verification, or
    firmware handoff is implemented here — this function returns
    the description only, and nothing in this package boots a UKI.
    """
    return {
        "status": "documented-not-built",
        "image": "Unified Kernel Image (single PE/COFF file)",
        "sections_as_payloads": [".linux", ".initrd", ".cmdline", ".osrel"],
        "boot_record_role": (
            "the UKI section descriptor would be named by the same "
            "boot record that names Limine executable/module "
            "descriptors on the protocol route"
        ),
        "not_implemented": [
            "PE/COFF parsing", "Secure Boot signature verification",
            "UEFI firmware handoff", "initrd assembly",
        ],
    }
