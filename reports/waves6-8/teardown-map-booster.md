# Teardown map — booster (pristine clone, read-only inventory)

Clone: `booster/` — 1,215,938 bytes / 191 files (working tree excl.
`.git`). Source: `git clone --depth 1 https://github.com/anatol/booster`,
HEAD `80570bf2182805beec304b0fc8802b8f53b85bfd`. Untouched: verified
with `find booster -newer reports/waves6-8/.clone-marker-booster`
— 0 files modified after placement (see summary). Booster is two Go
programs: `generator/` (host-side image builder, 124 `.go` files /
837,802 B across generator+init) and `init/` (the early-userspace
`/init` binary that runs inside the image).

## What the stock stack is

The generator interrogates the host it runs on — the running
kernel's `/lib/modules` tree, `modules.dep`/`modules.alias`/
`modules.softdep`, `/etc/crypttab`, `/etc/booster.yaml`, host
binaries' ELF dependencies — resolves a module set, and streams one
compressed cpio "newc" archive (`generator/image.go`: cpio writer
over zstd/gzip/xz/lz4 compressors). The `init/` program then runs as
PID 1 in early userspace: it drives udev-less device discovery,
LUKS unlock (79,212 B of `init/luks.go` alone, plus TPM/FIDO2/
Clevis token machinery), LVM/mdraid/ZFS assembly, rootfs mount and
switch_root.

## Silicon-bound parts, inventoried (by catalogue pattern)

| Part | Evidence | Pattern |
|---|---|---|
| Host interrogation for the module set | `generator/kmod.go` (26,152 B): `scanModulesDir` walks the host `/lib/modules/<kver>` tree, `readKernelAliases` parses `modules.alias`, `readModulesDep`/`readModulesSoftDep` parse dep files, `matchAlias` expands modalias patterns against host hardware naming | P3 (runtime host probing), P1 (the set is placed for one named host/kernel) |
| Per-kernel, per-host image assembly | `generator/generator.go` (17,145 B): `generatorConfig` binds `kernelVersion`, `modulesDir`, host paths (`/etc/crypttab`, `/etc/mdadm.conf`, `/etc/zfs/zpool.cache`, `/etc/hostid` read straight off the host into the image) | P3, P8 (the artifact is built per target machine/kernel) |
| ELF stripping of binaries/modules for the image | `generator/image.go` `stripArgs` / module-signature handling: shells out to `strip`, reads `debug/elf`, preserves ORC/BTF because the *kernel* reads them | P2/P9 (handling differs per binary kind and kernel expectation) |
| The Go runtime + module machinery itself | `go.mod`/`go.sum` (103 lines of pinned deps: `cavaliergopher/cpio`, `klauspost/compress`, `ulikunitz/xz`, …); both binaries are compiled Go, statically bound to the host's architecture | P8 (per-arch compiled packaging) |
| Device discovery in early userspace | `init/udev.go` (7,275 B), `init/blkinfo.go`, `init/hwpath.go`, `init/wwid.go`: sysfs/uevent walking, block-device probing, GPT/LVM/mdraid header reading on raw devices | P1, P6 (payloads must be resident on probed block devices before anything can touch them) |
| LUKS / device-mapper interaction | `init/luks.go` (79,212 B), `init/crypttab.go`, `generator/crypttab.go`: cryptsetup semantics, dm-crypt device creation, key slots | candidate P-new: **crypto-device unlock machinery** — the image's payload set is gated on opening a silicon storage device through kernel device-mapper ioctls; no field disposition beyond omission (named, not ported) |
| TPM / FIDO2 token machinery | `init/tpm.go` (14,552 B), `init/tpm_signed.go`, `init/fido2_cgo.go` (cgo into libfido2), `init/fido2plugin/` | candidate P-new: **hardware-token attestation binding** — unlock authority bound to a named silicon token (TPM chip / FIDO2 authenticator) via cgo and PCR state |
| Early-userspace networking for remote unlock | `init/network.go` (5,038 B), `init/ssh.go`: brings up host NICs, runs an SSH server in the initramfs | P1, P10 (bound to the host's network topology) |
| Console/keyboard/plymouth boot UX | `init/console*.go`, `generator/console.go`, `generator/plymouth.go` (font resolution via host `fc-match`) | P3 |
| Compression of the image blob | `generator/image.go` compressor switch (zstd/gzip/xz/lz4), `generator/lz4.go` | The blob exists to be small on silicon storage; the field model has no blob (see README) |

## Not silicon-bound (the ported surface)

- **The image model itself** — the early-userspace file set (paths,
  modes, symlink targets, file bytes), the module LIST (names,
  dependency edges from `modules.dep`, softdeps, force-load list),
  and the boot config (`UserConfig` in `generator/config.go`, landed
  into the image as `/etc/booster.init.yaml`). This is data and set
  structure; it names no hardware. Ported as landed payloads +
  a landed manifest index.
- **The cpio "newc" archive format** — pure format mathematics
  (110-byte ASCII-hex headers, 4-byte alignment, `TRAILER!!!`
  terminator, 512-byte block padding), implemented by the vendored
  `cavaliergopher/cpio` in the clone. Portable; ported for real
  (`newc_encode`/`newc_decode`), so a field manifest serialises to
  and parses from the exact byte format.
- **Module dependency resolution** — the graph walk in
  `resolveDependencies` is portable set math over the module list;
  ported over landed module records (`module_closure`).

## Disposition

Every part above is either replaced in `booster-field/` or omitted
by name there — full table in `booster-field/README.md`. Omitted by
name includes: the Go runtime machinery as a port target, kernel
module binaries themselves, LUKS/device-mapper interaction, TPM/
FIDO2 machinery, and actually booting.
