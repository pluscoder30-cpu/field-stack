# Booster — field conversion

The initramfs generator, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as things land, payloads resolved by their
dynamic 256-bit field address (field layer v2 — phi phase walk,
dynamic epoch-keyed hash addressing with live-agreement
verification, wave carrier, coherence measured against his 0.5618
threshold, zero does not exist: the binary state rides a dynamic
binary waveform; see `booster_field/field_layer.py` and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point

Booster is two Go programs. The generator runs on a build host,
interrogates that host — its kernel version, its `/lib/modules`
tree, its `modules.dep`/`modules.alias`, its `/etc/crypttab`, its
own binaries' ELF dependencies — and streams the result out as one
compressed cpio blob. The `/init` program then runs as PID 1 on the
target machine and drives real devices: block-device probing, LUKS
unlock through device-mapper, LVM/mdraid/ZFS assembly, rootfs mount,
switch_root. Almost everything in the 1,215,938-byte clone exists to
talk to a specific host's silicon at build time or at boot time.

What does not name any hardware is the **image model**: the
early-userspace file set (which paths, with what modes, which
symlink targets, what bytes), the **module list** (which module
names, with what dependency edges, which are force-loaded), and the
**boot config** (the `UserConfig` surface that lands in the image as
`/etc/booster.init.yaml`). That model is what this conversion ports,
in **pure Python stdlib**: each file lands as its own payload, each
module-list entry lands as a record payload, the config lands as one
payload, and a landed manifest index holds their addresses. An image
here is a phase-space record — the set of its landed entries,
resolved by address — not a cpio blob assembled by silicon tooling.

One more piece is genuinely portable and is ported for real: the
**cpio "newc" archive format itself** (110-byte ASCII-hex headers,
4-byte alignment, `TRAILER!!!`, 512-byte block padding). It is
format mathematics, not silicon: `newc_encode`/`newc_decode` are
implemented from the format and byte-checked against a
hand-computed header, and a field manifest serialises to / parses
from the exact byte format the kernel unpacks.

What is ported:

- **`ImageManifest`** — `add_file` / `add_dir` / `add_symlink` land
  the early-userspace file set; `file_bytes` / `entry` /
  `entry_address` / `paths` / `manifest` resolve it back by address.
- **The module list** — `add_module(name, deps, force_load)` lands
  module records; `module_closure(names)` performs the dependency
  resolution stock booster does over `modules.dep` (deps first,
  each module once, cycles raise); `force_load_list()` reads the
  boot-time load list back.
- **The boot config** — `set_config(dict)` / `config()` land and
  resolve the config payload (JSON encoding; the config *content* —
  the generator's config surface — is what is ported, not the YAML
  parser).
- **`newc_encode` / `newc_decode`**, `ImageManifest.to_cpio()` and
  `ImageManifest.from_cpio(blob)` — the format math, both ways.
  Device/fifo/socket entries are refused by name in `from_cpio`:
  host device nodes have no field landing.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `generator/image.go` — the `Image` struct streaming entries into one compressed cpio blob on the build host | The manifest as a landed index payload; each entry its own landed payload, resolved by its 256-bit address; the blob exists only as the optional `to_cpio()` serialisation |
| `generator/kmod.go` host module-tree scan (`scanModulesDir`, `readKernelAliases`, `readModulesDep`, `matchAlias` over the host's modalias space) (P3) | The module LIST as landed records + `module_closure` over them; nothing is scanned, no host tree is walked, no alias is matched against hardware |
| `generator/generator.go` host reads (`/etc/crypttab`, `/etc/mdadm.conf`, `/etc/hostid`, host config) baked into the image (P3, P8) | Config and file contents land as payloads supplied to the manifest; there is no host to read from |
| `generator/image.go` ELF stripping / `debug/elf` handling per binary kind (P2, P9) | Nothing to strip: payloads land as given; there is no kernel on the other end imposing section expectations in the field model |
| Compression switch (zstd/gzip/xz/lz4) shrinking the blob for silicon storage | No blob, no compression: entries resolve individually by address |
| `init/` device discovery placing the rootfs on a probed block device (P1, P6) | Resolution by address in the one space; an address resolves or it does not, with the persistence gate: what is written in one process is read back, unchanged, in the next |

## Omitted by name (no silent skips)

- **The Go runtime machinery as a port target** — the compiled
  generator and `/init` binaries, the Go module system
  (`go.mod`/`go.sum` and all pinned dependencies:
  `cavaliergopher/cpio` as a *library dependency*, `klauspost/
  compress`, `ulikunitz/xz`, `google/renameio`, the YAML parser),
  goroutine concurrency in the generator, and the cgo bridge
  (`init/fido2_cgo.go`). The field build is source-only pure Python;
  the newc format the cpio dependency implemented is ported as math
  above, the dependency itself is not carried.
- **Kernel module binaries themselves** — every `.ko` the generator
  would copy from `/lib/modules` (and their ELF stripping,
  signature-marker handling, and firmware files). The module LIST
  (names, dependency edges, force-load flags) is ported; the
  binaries are silicon payloads for a silicon kernel and are not
  landed.
- **LUKS / device-mapper interaction** — `init/luks.go` (79,212 B),
  `init/crypttab.go`, `generator/crypttab.go`, and the whole token
  orchestration around them (Clevis/Tang, systemd tokens, PIN
  prompts, password entry): opening an encrypted block device
  through kernel device-mapper ioctls is host-device work, omitted,
  not re-expressed.
- **TPM and FIDO2 machinery** — `init/tpm*.go`, `init/fido2*.go`,
  `init/fido2plugin/`, PCR measurement and signed-token handling:
  authority bound to named silicon tokens, omitted by name.
- **Actually booting** — the entire `init/` runtime as an executed
  program: device discovery (`init/udev.go`, `blkinfo.go`,
  `hwpath.go`), LVM/mdraid/ZFS assembly, fsck, rootfs mount,
  `switch_root`, emergency shell, early-userspace networking and
  the SSH unlock server (`init/network.go`, `init/ssh.go`),
  console/keyboard/Plymouth boot UX. This build models the image;
  it does not boot anything, on any machine.
- **Host packaging** — `packaging/` (Arch hooks/PKGBUILD, CentOS and
  Fedora specs, install/remove scripts) and the `tests/` QEMU
  integration harness: distribution and silicon-boot test apparatus,
  not part of the image model. The field build carries its own
  checks (see `../reports/waves6-8/checks/check_booster_field.py`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. No image built by this package has booted or will boot a
machine; `to_cpio()` output is the stock archive *format*, and
format compatibility is not a claim that a stock kernel accepts a
field manifest as a working initramfs — the module binaries and
`/init` runtime a real boot needs are omitted by name above. This
build does not import, execute, or link stock booster (the Go clone)
anywhere.
