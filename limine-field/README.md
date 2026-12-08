# Limine — field conversion

The Limine boot protocol's request/response surface, with its
silicon apparatus removed and replaced by Chris Ayotte's field
layer v2: one holographic address space, dynamic 256-bit hash
addressing on a phi phase walk, data carried as a wave carrier,
binary state on the dynamic binary waveform (zero does not exist),
and coherence measured against his 0.5618 threshold (see
`limine_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, and
`../reports/waves6-8/field-layer-extension.md`).

**A Python package does not boot a machine.** This build is the
protocol's data model re-expressed on the field. It contains no
firmware stage, no entry code, and nothing that could load or jump
to a kernel on real hardware.

## Honest starting point

Stock Limine is a bootloader for x86-64, AArch64, RISC-V and
LoongArch, BIOS and UEFI. A kernel declares what it wants as
request structs in a `.limine_requests` ELF section; the
bootloader scans physical memory for them, loads the executable
and modules from a filesystem into physical RAM, builds a physical
memory map, fills in response pointers in place, and jumps to the
entry point. Almost everything in the 3,823,204-byte clone exists
to touch silicon: stage-1 bootsectors, a decompressor, real-mode
and port-I/O machinery, per-architecture entry assembly, GOP/VBE
framebuffer drivers, FAT32/ISO9660 readers, a physical memory
manager.

The portable part — the part that is a *protocol* rather than a
machine program — is the request/response model itself: base
revision, named requests, responses, executable/module files, and
the memory map's type vocabulary. That is what is ported here,
once, in **pure Python stdlib**:

- `declare_base_revision(n)` — the revision as a payload (stock
  rewrites the kernel's revision word in place; the field form
  lands a payload, and support is a response payload).
- `submit_request(kind, params)` / `land_response(addr, data)` —
  the 24 request kinds evidenced by the clone's own test kernel
  (`test/limine.c`) and protocol implementation
  (`common/protos/limine.c`): entry point, framebuffer, bootloader
  info, executable cmdline, firmware type, HHDM, memmap,
  executable file, module, RSDP, SMBIOS, EFI system table, TPM
  event log, EFI memmap, date at boot, executable address, MP,
  DTB, paging mode, RISC-V BSP hart ID, TSC frequency, bootloader
  performance, flanterm FB init params, entropy. A response is its
  own payload linked to its request by address; nothing is patched
  in place, and an unanswered request is simply a request with no
  response payload yet — never a null pointer.
- `land_file(path, data, role, cmdline)` / `read_file(addr)` —
  executable and module files land byte for byte; the descriptor
  payload is the field form of `struct limine_file` (path, cmdline,
  size, digest, and the file's field address instead of a physical
  load address).
- `add_memmap_entry(type, length)` — memory-map entries keep the
  protocol's type names (`usable`, `reserved`, `acpi_reclaimable`,
  `executable_and_modules`, `framebuffer`, …). The field space has
  no physical bases, so an entry is named, typed and sized, and its
  identity is its address.
- `land_boot_flags(bits)` / `read_boot_flags(addr)` — binary boot
  state rides the dynamic binary waveform: two phases of one
  moving waveform, never a static 0/1 resting value.
- `build_boot_record(...)` / `resolve_boot_record(addr)` — the
  boot record is a phase-space record naming the base revision,
  executable, modules, requests, responses, memmap entries and
  flags by address; resolving it is the field form of the kernel
  reading its filled-in requests.
- Zero does not exist in the model: revisions, file sizes and
  memmap lengths start at 1, and zero values are rejected, not
  stored.

Note on sources: the public protocol header (`limine.h`, from the
separate limine-protocol repository) and `PROTOCOL.md` are **not**
in the pristine clone — the clone's `bootstrap` fetches
limine-protocol at build time. The request kinds and memmap type
names above are therefore taken from the clone's own evidence
(`test/limine.c`, `common/protos/limine.c`), not from the external
header.

## The UKI route (documented, not built)

Chris's list names "Limine / UKI" as one item, so the alternate
boot path is documented here and in the teardown map. A Unified
Kernel Image is a single PE/COFF file carrying the kernel,
initrd, cmdline and related sections (`.linux`, `.initrd`,
`.cmdline`, `.osrel`, …) in one signed image, booted directly by
UEFI firmware or by a UKI-aware bootloader. On the field, a UKI
would ride the same boot record as the Limine route: each UKI
section would land as its own payload, a section descriptor would
play the `limine_file` role for the whole image, and the boot
record would name the section addresses instead of separate
executable/module descriptors. `describe_uki_route()` in
`boot.py` returns exactly this description. **No UKI parsing, PE
handling, Secure Boot verification, initrd assembly, or firmware
handoff is implemented** — documented-not-built, by design.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `.limine_requests` section scanning in `common/protos/limine.c` (84,597 B) — requests found by magic IDs in physical memory, responses patched in place via pointers (P1, P6) | Requests and responses as separate payloads in one holographic address space, linked by dynamic 256-bit address; resolution is one hash lookup, nothing is patched in place |
| Physical memory manager / memmap machinery (`common/mm/`, `common/protos/limine.c` sanitise/alloc paths) — regions at physical bases in RAM (P6) | Memmap entries as named, typed, sized payloads; identity is the field address, no physical base exists |
| File loading via `common/fs/` (FAT32, ISO9660) + `common/lib/uri.c` into physical load addresses (P4, P6) | Files land as payloads byte for byte; the descriptor carries the field address instead of a load address; no filesystem or transfer tier |
| Per-architecture dispatch: BIOS vs UEFI, x86-64/AArch64/RISC-V/LoongArch entry and spinup assembly (P1, P2, P8) | Nothing to dispatch: the field build is pure Python, loads identically everywhere; dispatch of payloads is by address across the 356 field units |
| Static flag/state words in request structs and config (P5-adjacent registry of request IDs) | Boot state on the dynamic binary waveform; request kinds are names validated against the protocol vocabulary, not magic-ID registries scanned in memory |
| `host/limine.c` (69,057 B) — the host utility that patches boot images / installs stage binaries onto disks | Nothing: there is no disk image and no stage binary to install |

## Omitted by name (no silent skips)

- **The actual firmware stage binaries** — `stage1/` bootsectors
  (HDD/CD/PXE) and the stage-2/3 images built from `common/`. A
  Python package does not boot a machine.
- **BIOS/UEFI entry code** — `common/entry.s2.c`,
  `common/entry.s3.c`, the `efi_thunk.asm_*` files, per-arch
  `linker_*.ld.in` scripts, and the chainload/EFI boot-entry
  protocol code (`common/protos/chainload.c`,
  `efi_boot_entry.c`).
- **The decompressor** — `stage1/decompressor.asm` (13,098 B) and
  `common/compress/` (pdgzip). Payloads land as they are; there is
  no compressed stage to inflate.
- **Port I/O and the real-mode machinery** — `common/lib/real.h`
  and the `*.asm_bios_ia32` real-mode/spinup files, GDT assembly
  (`stage1/gdt.asm`), and the BIOS disk/PXE bootsector code.
- **The other boot protocols** — Multiboot 1/2 and Linux-protocol
  loaders (`common/protos/multiboot*.c`, `linux*.c`): this item is
  the Limine protocol surface only.
- **Device drivers and the boot menu** — `common/drivers/` (GOP,
  VBE, disk, serial, mouse, EDID), `common/menu.c`, the terminal
  (`common/lib/gterm.c`, `term.c`): display and device machinery
  for hardware this build never touches.
- **The host installer utility** — `host/limine.c`: enrolling /
  deploying binaries onto boot media is silicon-side work.
- **The clone's test kernels and checks** — `test/`, `checks/`:
  the field build carries its own checks (see
  `../reports/waves6-8/checks/check_limine_field.py`).

## What is NOT claimed

The field layer's addressing, waveform, coherence, dispatch and
persistence behaviour run and are checked in this sandbox (see
`../reports/waves6-8/`). **This build does not boot anything** —
no machine, no kernel, no UKI — and no boot on Chris's field
computer or Field OS is claimed. No payload residence in the
actual field is claimed; the local payload store is the sandbox
stand-in for the field side. No stock interop is claimed: this
package cannot load a stock Limine kernel image, cannot be loaded
by stock Limine, produces no bootable image, and speaks the
protocol's model only as field payloads. The UKI route is
documented, not built.
