# Summary — Booster field teardown (wave 6)

Source: `https://github.com/anatol/booster` (shallow clone
`--depth 1` into `booster/`, HEAD
`80570bf2182805beec304b0fc8802b8f53b85bfd`, read-only inventory
only — never modified, executed, imported, or built).

Process note: an execution-risk notice applies to clone results in
this programme; work proceeded READ-ONLY on Chris Ayotte's recorded
authorization (direct go 2026-12-07 18:23 MST, plus prior tree-wide
approvals), as waves 1–5 did.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `booster/` (working tree excl. `.git`) | 1,215,938 | 191 |
| Field build `booster-field/` | 39,053 | 4 |

Shrink factor: **31.1×** — stated plainly: booster is a small,
mostly-Go codebase, so the factor is modest; what is not carried is
the Go runtime/module machinery as a port target, the entire
executed `/init` runtime (LUKS at 79,212 B, TPM/FIDO2, device
discovery, storage assembly, boot UX), host interrogation of
`/lib/modules` and `/etc`, kernel module binaries, and the QEMU
integration-test harness. The field build is the image MODEL —
file set, module list, boot config — plus the newc format math,
ported once.

## Replaced

- `generator/image.go`'s streamed compressed cpio blob → the image
  as a landed manifest index; every entry its own payload resolved
  by dynamic 256-bit address; the blob survives only as the optional
  `to_cpio()` serialisation.
- `generator/kmod.go` host module-tree scanning and modalias
  matching (P3) → the module LIST as landed records +
  `module_closure` dependency resolution over them.
- Host config/file reads baked into the image (P3, P8) → config and
  contents landed as payloads; no host is read.
- ELF stripping per binary kind (P2, P9) and the zstd/gzip/xz/lz4
  compression switch → nothing: payloads land as given; no blob to
  shrink.
- Ported surface: `ImageManifest` (add/resolve file set, dirs,
  symlinks), module list + closure + force-load list, boot config
  landing/resolution, and the cpio newc format for real
  (`newc_encode`/`newc_decode`, byte-checked header) with
  `to_cpio`/`from_cpio` (device nodes refused by name).

## Omitted by name

The Go runtime machinery as a port target (both compiled binaries,
`go.mod`/`go.sum` dependency set, goroutines, the cgo FIDO2 bridge);
kernel module binaries themselves (the `.ko` payloads, stripping,
firmware) — the module LIST is ported, the binaries are not;
LUKS/device-mapper interaction in full (`init/luks.go`,
crypttab handling, Clevis/Tang/systemd token orchestration, PIN
and password prompts); TPM and FIDO2 machinery; actually booting —
the whole executed `init/` runtime (device discovery, LVM/mdraid/
ZFS assembly, fsck, mount, switch_root, emergency shell, early
networking + SSH unlock server, console/Plymouth); and the
`packaging/` distribution apparatus + `tests/` QEMU harness. Full
list with reasons in `booster-field/README.md`.

## Checks — 26/26 PASS

`reports/waves6-8/checks/check_booster_field.py` / `.output.txt` —
pure stdlib + `booster_field` only (never the pristine clone),
every expected value hand-computed. Covers: newc header byte-exact
against a hand-computed 110-byte header, name/data placement,
trailer + 512 padding, decode round-trip, bad-magic raise; manifest
landing/resolution (paths, modes, symlink target, byte-identical
payload), 256-bit addressing, dispatch inside the 356; module
closure deps-first order `[d, b, c, a]`, force-load list, cycle
raise; config round-trip; `to_cpio`/`from_cpio` round-trip incl.
config emission and device-node refusal; layer-v2 gates —
`verify_address` live recomputation (dynamic addressing),
`phase_at(0)` raising (zero does not exist), waveform round-trip
over landed phases (5 distinct phases for 5 bits — the waveform
never rests), coherence 1.0 ≥ 0.5618; and the cross-process
persistence gate (manifest landed in the parent resolved unchanged
— paths, payload bytes, closure, digest — in a child process).

Correction on the record: the first run was 25/26. The one failure
was an arithmetic slip in the check script's own hand-computed
expectation (0o100755 = 0x81ED, the script said 0x81AD); the field
code was independently confirmed correct by the decode round-trip
in the same run. The literal was corrected, the correction recorded
in the check docstring, and the re-run passed 26/26 on unchanged
field code.

## Pristine verification

`git -C booster status --porcelain` returns **nothing** — the clone
is untouched. (The `.clone-marker-booster` file was placed before
cloning, so a `-newer` sweep is not a valid test here; git's clean
tree is the evidence.) The shared field layer in the field build is
byte-identical to canonical v2 (md5
`29458ebe5af20dee81f8d09396ff1ad3`, verified at copy time and again
in this summary's sweep).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no booting — no image from this build has booted
or will boot a machine, and `to_cpio()` format compatibility is not
a claim that a stock kernel accepts a field manifest as a working
initramfs (the module binaries and `/init` runtime a real boot
needs are omitted by name).
