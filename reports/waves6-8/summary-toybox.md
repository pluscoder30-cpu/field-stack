# Summary — toybox field teardown (wave 6)

Source: `https://github.com/landley/toybox` (shallow clone
`--depth 1` into `toybox/`, HEAD
`6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb`, read-only inventory
only — never modified, executed, imported, or built).

Process note: an execution-risk notice applies to clone results in
this programme; work proceeded READ-ONLY on Chris Ayotte's recorded
authorization (direct go 2026-12-07 18:23 MST, plus prior tree-wide
approvals), as waves 1–5 did.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `toybox/` (working tree excl. `.git`) | 6,541,359 | 599 |
| Field build `toybox-field/` | 38,279 | 4 |

Shrink factor: **170.9×** — stated plainly: most of that is the
~190 tools not ported at all (named by family in the README,
including the 52-source / 1,227,140 B `pending/` tree), plus the
multicall machinery, the `lib/` syscall-wrapper layer (221,123 B),
and the kconfig build system. The field build is a representative
11-tool subset re-expressed over field payloads, not the whole
surface in smaller form.

## Replaced

- The multicall binary + `toy_list[]` registry + argv[0] dispatch
  (`main.c`, `toys.h` — candidate P-new: multicall dispatch; P5) →
  per-tool Python functions on the `Toybox` class, each called by
  its own name over the address space.
- The host filesystem as data model (P6, P1) → landed payloads
  named through a landed directory index, resolved by dynamic
  256-bit address.
- `lib/xwrap.c`/`lib/lib.c` syscall wrappers (candidate P-new:
  host-syscall surface as substrate) → nothing: no host kernel
  under the tools; computation runs over resolved payloads.
- kconfig build-time probing (P3, P8) → source-only pure Python;
  the 356-unit constitution declared in the shared layer.
- Ported subset, named tool by tool: `cat`, `echo` (+ `echo_e`),
  `printf` (`%s %d %i %c %%` + escapes + format reuse), `ls`
  (names, and sizes in long form), `wc`, `head`, `tail`,
  `basename`, `dirname`, and `true`/`false` as `ExitState` — the
  outcome landed as a waveform phase track (high state / low
  state), decoded at read time, never a resting 0 or 1.

## Omitted by name

The remaining ~190 commands, by family (full list in
`toybox-field/README.md`): shells and language runtimes (`sh`,
`awk`, `bc`, `sed`, `grep`, `find`, `xargs`, …); the non-subset
stream/text tools (`cut`, `sort`, `uniq`, checksums, `base64`,
`dd`, `tar`, toybox's own `cpio`, …); file-manipulation tools
(`cp`, `rm`, `mkdir`, `ln`, `chmod`, `mknod`, …); process tools
(`ps`, `kill`, `pidof`, `pmap`, …); system/device tools (`mount`,
`insmod`, `dmesg`, `devmem`, `reboot`, `su`, …); all of
`toys/net/`; all of `toys/android/`; all of `toys/example/`; the
rest of `toys/pending/`; and all host-syscall execution,
categorically.

## Checks — 40/40 PASS

`reports/waves6-8/checks/check_toybox_field.py` / `.output.txt` —
pure stdlib + `toybox_field` only (never the pristine clone), every
expected value hand-computed. Covers: landing + `ls` (sorted names,
long-form sizes), 256-bit addressing, dispatch inside the 356;
`cat` order and identity; `echo` joining/newline/`echo_e` escapes;
`printf` specifiers, literal `%%`, format reuse, unsupported
specifier and missing argument raising; `wc` counts for three
payloads incl. empty; `head`/`tail` line slicing; `basename`/
`dirname` path math incl. root and bare-name edges; **true/false**:
`succeeded()` both ways, the exact phases (false = walk phase at
step 1, true = that phase + π, checked to 1e-9), neither phase 0 or
a stored integer; layer-v2 gates — `verify_address` live
recomputation (dynamic addressing), `phase_at(0)` raising,
waveform round-trip over landed phases (5 distinct phases for 5
bits), coherence 1.0 ≥ 0.5618; and the cross-process persistence
gate (directory, payloads, wc counts, a landed `true` ExitState,
and the payload digest all resolved unchanged in a child process).

Correction on the record: none needed — the first run passed 40/40.

## Pristine verification

`git -C toybox status --porcelain` returns **nothing** — the clone
is untouched. The shared field layer in the field build is
byte-identical to canonical v2 (md5
`29458ebe5af20dee81f8d09396ff1ad3`, verified at copy time and again
in this summary's sweep).

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock-toybox interop — the ported tools are
functional analogues over field payloads, not drop-in host
utilities: they do not touch the host filesystem, are not
POSIX-certified, and the `printf`/`echo` surfaces are the named
subsets, not the full stock grammars.
