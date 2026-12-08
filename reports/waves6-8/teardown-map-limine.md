# Teardown map — Limine (bootloader), wave 6

Pristine source: `limine/` — shallow clone of
`https://github.com/limine-bootloader/limine`, HEAD
`7166c8600f2aba95b4ea171f4cf4131515f8ea1e`, read-only (never
executed, imported, or built). **3,823,204 B / 370 files**
excluding `.git`.

Field build: `limine-field/` — **40,188 B / 4 files**
(`limine_field/field_layer.py` verbatim v2, md5
`29458ebe5af20dee81f8d09396ff1ad3`; `limine_field/boot.py`;
`limine_field/__init__.py`; `README.md`). Shrink **95.1×** —
small next to the compute stacks, stated plainly: Limine is
already a lean C bootloader; most of its bulk is per-architecture
and per-firmware machinery, and the field build carries only the
protocol's data model, not a smaller bootloader.

Scope ported: the Limine protocol's request/response model —
base revision, the 24 request kinds, responses, executable/module
files (`struct limine_file` form), the memory map, and the boot
record as a phase-space record resolved by address.

Source-evidence note: the public protocol header (`limine.h`,
limine-protocol repo) and `PROTOCOL.md` are NOT in this clone —
`bootstrap` (lines 67–68) clones limine-protocol at build time.
Request kinds and memmap type names are evidenced inside the
clone: `test/limine.c` (request structs instantiated, memmap type
names printed) and `common/protos/limine.c` (2,345 lines; requests
consumed, responses allocated and pointer-patched).

## Patterns carried (catalogue P-numbers)

- **P1 — Device dispatch and placement.** Evidence: the whole
  tree is split by silicon/firmware target — `common/entry.s2.c` /
  `entry.s3.c`, `efi_thunk.asm_uefi_{x86_64,ia32,aarch64,riscv64,
  loongarch64}`, five `linker_*.ld.in` variants, BIOS vs UEFI vs
  PXE paths in `stage1/{hdd,cd,pxe}/`. Field disposition: no
  targets; one pure-Python build, dispatch by address across the
  356 units.
- **P2 — Same op compiled once per silicon target.** Evidence:
  per-arch spinup (`common/lib/spinup.asm_{bios_ia32,x86_64,
  aarch64,riscv64,loongarch64}`, `spinup_uefi_*`), per-arch menu
  thunks (`menu_thunk.asm_*` ×5), `limine_32.asm_x86` /
  `multiboot_32.asm_x86` 32-bit entry copies. Disposition: one
  implementation of the protocol model, once.
- **P3 — Runtime host probing.** Evidence: `common/drivers/edid.c`,
  GOP/VBE capability paths (`common/drivers/gop.c`, `vbe.c`),
  firmware-type detection feeding the `firmware_type` response.
  Disposition: nothing to probe; the constitution is declared.
- **P4 — Host↔device transfer engines.** Evidence: file loading
  from boot media through `common/fs/file.s2.c`, `fat32.s2.c`,
  `iso9660.s2.c` and `common/lib/uri.c` into physical RAM — bytes
  shuttled from disk tier to memory tier before the kernel can
  see them. Disposition: landing *is* the placement; files land
  as payloads, resolution is the read.
- **P5 — Registries keyed by magic IDs.** Evidence: requests are
  found by scanning for 128-bit request ID constants
  (`LIMINE_*_REQUEST_ID` in `test/limine.c`; `get_request(...)`
  throughout `common/protos/limine.c`) — behaviour selected from
  an ID registry embedded in the kernel image. Disposition:
  request kinds are protocol names on payloads, validated against
  the vocabulary; no scanning, no magic.
- **P6 — Local-memory allocators and residency.** Evidence:
  `common/mm/pmm.c` / `pmm.s2.c` (physical memory manager),
  `vmm.c` (page tables), `efi_pt.c`, `ext_mem_alloc*` in
  `limine.c` — everything, responses included, must be allocated
  in and resident at physical addresses. Disposition: payloads
  land in the one address space; an address resolves or it does
  not; the persistence gate replaces residency.
- **P8 — Build-time silicon interrogation / per-arch packaging.**
  Evidence: `configure.ac`, `GNUmakefile.in`, `bootstrap`
  fetching per-target toolchains and the limine-protocol repo;
  a different boot binary per arch/firmware pair. Disposition:
  no build step; source-only pure Python.
- **P10 — Topology binding.** Evidence: the MP request path in
  `common/protos/limine.c` enumerates and spins up the host's
  actual CPUs (per-CPU info structs, AP entry spinup assembly).
  Disposition: the `mp` request kind is carried as protocol
  vocabulary only; no CPU is enumerated or started — dispatch is
  by address across the declared 356 units.

## Candidate new patterns

- **candidate P-new: in-place response patching** — the protocol's
  responses are written back into the requester's own memory by
  pointer (`limine.c`: `request->response = reported_addr(...)`),
  so the data model is inseparable from shared mutable physical
  memory. Not P5 (not a registry) and not P6 (not residency): it
  is a *write-back into the caller's image*. Field disposition:
  a response is a separate payload linked by address; the request
  payload is never mutated.
- **candidate P-new: physical-address identity** — files, regions
  and responses are identified by where they sit in physical RAM
  (`struct limine_file`'s address field, memmap bases), so
  identity = location in silicon memory. Field disposition:
  identity is the dynamic 256-bit field address, assigned at
  landing, independent of any location.

## UKI (Unified Kernel Image) — alternate boot path, documented-not-built

Chris's list names "Limine / UKI" as one item. Limine itself has
no UKI support in this clone (no UKI/PE-section boot path found in
`common/protos/`; the only "unified" hit in the tree is an
unrelated config-namespace line in `CONFIG.md`). The UKI route is
therefore documented as the alternate path, not found code: a UKI
is one signed PE/COFF image whose sections (`.linux`, `.initrd`,
`.cmdline`, `.osrel`, …) would each land as a field payload, with
a section descriptor in the `limine_file` role and the same boot
record naming section addresses in place of executable/module
descriptors. `limine_field.describe_uki_route()` returns this
description. No PE parsing, Secure Boot verification, initrd
assembly or firmware handoff is built. Full statement in
`limine-field/README.md`.

## Omitted by name (headline)

The actual firmware stage binaries (`stage1/`, stage-2/3 images);
BIOS/UEFI entry code (`entry.s2.c`, `entry.s3.c`, `efi_thunk.*`,
linker scripts, chainload/EFI boot-entry); the decompressor
(`stage1/decompressor.asm`, `common/compress/`); port I/O and the
real-mode machinery (`common/lib/real.h`, `*.asm_bios_ia32`,
`stage1/gdt.asm`); Multiboot 1/2 and Linux-protocol loaders;
device drivers and the boot menu; the host installer
(`host/limine.c`, 69,057 B); the clone's test kernels/checks.
A Python package does not boot a machine — said plainly in the
README and the summary.
