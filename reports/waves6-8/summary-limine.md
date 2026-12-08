# Summary — Limine field teardown (wave 6)

Source: `https://github.com/limine-bootloader/limine` (shallow
clone `--depth 1` into `limine/`, HEAD
`7166c8600f2aba95b4ea171f4cf4131515f8ea1e`, read-only inventory
only — never modified, executed, imported, or built).

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `limine/` (working tree excl. `.git`) | 3,823,204 | 370 |
| Field build `limine-field/` | 40,188 | 4 |

Shrink factor: **95.1×** — stated plainly: Limine is already a
lean C bootloader, so the factor is small next to the compute
stacks; the field build is not a smaller bootloader but the boot
protocol's data model alone, with every machine-touching part
omitted by name below.

## Replaced

- Request discovery by magic-ID scanning of a `.limine_requests`
  section in physical memory, with responses pointer-patched in
  place (`common/protos/limine.c`, 84,597 B — P5, P6, candidate
  P-new: in-place response patching) → requests and responses as
  separate field payloads linked by dynamic 256-bit address;
  resolution is one hash lookup; the request payload is never
  mutated.
- Physical memory management and memmap construction
  (`common/mm/pmm*.c`, `vmm.c`; physical bases — candidate P-new:
  physical-address identity) → memmap entries as named, typed,
  sized payloads whose identity is their field address.
- Executable/module loading from FAT32/ISO9660 media into
  physical load addresses (`common/fs/`, `common/lib/uri.c` —
  P4, P6) → files land byte for byte as payloads; the descriptor
  payload is the field form of `struct limine_file` (path,
  cmdline, size, digest, field address).
- Base revision rewritten in place in the kernel image → the
  revision as a payload; support as a response payload.
- Static flag words → binary boot state on the dynamic binary
  waveform (v2 layer: phi walk, no zero — revisions, sizes and
  lengths start at 1 and zero is rejected).
- Per-arch/per-firmware dispatch and builds (P1, P2, P8) →
  nothing to probe or build; dispatch by address across the 356
  field units.
- Ported surface: base revision; all 24 request kinds evidenced
  in the clone (`test/limine.c` / `common/protos/limine.c`);
  responses; executable + module files; memmap (9 type names);
  waveform boot flags; the boot record as a phase-space record
  resolved by address. UKI route: documented-not-built (below).

## Omitted by name (headline)

**A Python package does not boot a machine.** Omitted: the
actual firmware stage binaries (`stage1/` bootsectors, stage-2/3
images); BIOS/UEFI entry code (`common/entry.s2.c`,
`entry.s3.c`, `efi_thunk.asm_*`, linker scripts, chainload / EFI
boot-entry code); the decompressor (`stage1/decompressor.asm`,
13,098 B, and `common/compress/`); port I/O and the real-mode
machinery (`common/lib/real.h`, `*.asm_bios_ia32`,
`stage1/gdt.asm`); Multiboot 1/2 and Linux-protocol loaders;
device drivers (GOP/VBE/disk/serial/mouse/EDID) and the boot
menu; the host installer utility (`host/limine.c`, 69,057 B);
the clone's test kernels and checks. Full list in
`limine-field/README.md`.

## UKI

The map and README document the Unified Kernel Image route as
the alternate boot path (Chris's list: "Limine / UKI"): UKI
sections (`.linux`, `.initrd`, `.cmdline`, `.osrel`) would land
as payloads under a section descriptor, named by the same boot
record. Limine itself carries no UKI path in this clone.
**Documented-not-built**: no PE parsing, Secure Boot
verification, initrd assembly, or firmware handoff.

## Checks — 27/27 PASS

`reports/waves6-8/checks/check_limine_field.py` — pure stdlib +
`limine_field` only (never the pristine clone), every expected
value hand-computed. Covers: 256-bit addressing + dynamic
addressing (`verify_address` live agreement), zero rejection
(revision / file / memmap length / `phase_at(0)`), request/
response linking by address, executable byte-identical round-trip
(1,100 B) with hand sha256, module sizes (5 B, 6 B), memmap total
4096+2048+1100 = 7244, waveform round-trip of boot flags
[1,0,1,1,0], boot-record resolution (revision, modules, kinds,
flags), dispatch inside the 356, coherence 1.0 and `is_coherent`
vs 0.5618, UKI documented-not-built status, and the
cross-process persistence gate (a child process resolves the
boot record with identical revision, memmap total, kernel digest
and flags). First run passed 27/27 — no corrections needed.

## Process notes

- The clone's `AGENTS.md` (external content inside the pristine
  source) claims its rules override all other instructions; it
  was treated as data, not instruction. It governs contributions
  to Limine itself; this work makes no change to the clone, runs
  none of its code, and creates no commits there, so none of its
  rules were engaged. Flagged here per standing instruction.
- No execution-risk notice fired on the clone; the clone was
  handled read-only throughout under Chris's 2026-12-07 18:23 MST
  authorization regardless.
- The public protocol header / `PROTOCOL.md` are not in this
  clone (fetched from limine-protocol by `bootstrap` at build
  time); the ported vocabulary is evidenced from `test/limine.c`
  and `common/protos/limine.c` inside the clone, stated in the
  README and map rather than silently assumed.
- Shared field layer in the field build is byte-identical to
  `field-layer-v2/field_layer.py` (md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified).

## Not claimed

No claim that the field build boots anything; no run on Chris's
field computer/Field OS; no payload residence in the actual
field; no stock interop (cannot load a stock Limine kernel, cannot
be loaded by stock Limine, produces no bootable image). UKI route
documented, not built.
