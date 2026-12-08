# toybox — field conversion

The core utilities, with their silicon apparatus removed and
replaced by Chris Ayotte's field layer: one holographic address
space, addresses assigned as things land, payloads resolved by their
dynamic 256-bit field address (field layer v2 — phi phase walk,
dynamic epoch-keyed hash addressing with live-agreement
verification, wave carrier, coherence measured against his 0.5618
threshold, zero does not exist: the binary state rides a dynamic
binary waveform; see `toybox_field/field_layer.py` and
`../reports/waves6-8/field-layer-extension.md`).

## Honest starting point

Toybox is one multicall C binary: 258 tool sources (about 200
distinct commands) compiled into a single executable, dispatched by
argv[0] through a generated registry (`toy_list[]` in `main.c`),
each tool a thin body over host syscalls — host filesystem paths,
host PIDs, host device nodes, host sockets. There is no data model
in toybox separate from the host kernel's syscall surface.

So this conversion does not port "toybox". It ports a
**representative, genuinely-working subset** of the single-purpose
tools, re-expressed over field payloads: a "file" is a payload
landed in the address space, named through a landed directory
index; tools resolve payloads by address and compute over the
resolved bytes, in **pure Python stdlib**. The multicall binary
machinery itself is replaced by per-tool functions over the address
space — there is no binary, no argv[0] trick, no symlink farm of
tool names; each tool is a function, called by its own name.

## What is ported (named tool by tool)

- **`cat`** — concatenate named payloads, in argument order.
- **`echo`** — join arguments with single spaces plus a trailing
  newline; the `-n` behaviour is the `newline=False` parameter, and
  stock `-e` escape interpretation is the separate `echo_e` method
  (named, not a flag).
- **`printf`** — the format core: `%s`, `%d`/`%i`, `%c`, `%%`, the
  `\n`/`\t`/`\\` escapes, and POSIX format reuse until the
  arguments are exhausted. Unsupported specifiers raise rather than
  half-parse.
- **`ls`** — the names in the field directory, sorted; `long=True`
  gives (name, size) pairs, the honest analogue of the size column.
  There are no owners, modes, or inode numbers to print — those
  columns describe a host filesystem that is not under the names.
- **`wc`** — line (newline count, the POSIX definition), word, and
  byte counts over a resolved payload, plus `wc_text` over raw
  bytes (the stdin analogue).
- **`head` / `tail`** — first / last *n* lines of a named payload.
- **`basename` / `dirname`** — the pure path-string math.
- **`true` / `false`** — see the next section; these get their own
  treatment because they are the item's most on-point detail.

## true and false, head-on

Stock `true.c` says what it is in its own header comment:
*"Return zero."* Its body is an empty function — the tool does
nothing except produce exit status 0. Stock `false` is the same
shape, producing exit status 1. They are the purest tools in the
tree: no data, no files, nothing but a **state**.

In the field layer, **zero does not exist**, and neither does any
resting integer state. So a field `true` cannot return 0, and a
field `false` cannot return 1, and neither outcome can be stored
as a static value anywhere. Instead, the outcome is carried on the
**dynamic binary waveform** — the layer's two states are two phases
of one waveform, a phase and its antiphase, advancing by the golden
angle and never at rest. `Toybox.true()` lands a one-step phase
track in the waveform's high state; `Toybox.false()` lands the low
state. The result is an `ExitState` holding only the track's
address; `succeeded()` *decodes the waveform at the reader's
position* (`waveform_bits`) rather than reading back a stored
verdict. The checks verify the actual phases: false's phase is the
walk's phase at step 1, true's is that phase + π, neither is 0, and
the verdict survives resolution in a separate process. That is the
whole of what true/false ever were — a state, produced — with the
state expressed in the only form the field has: a phase of the
waveform.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| The multicall binary + `toy_list[]` registry + argv[0] dispatch (`main.c`, `toys.h`) (candidate P-new: multicall dispatch; P5) | Per-tool Python functions on the `Toybox` class, each called by its own name over the address space; no binary, no registry, no invocation-name trick |
| The host filesystem as the tools' data model — paths opened with `open(2)`, `ls` stat-ing host inodes (P6, P1) | Landed payloads named through a landed directory index; a name resolves to a 256-bit address, an address resolves to bytes, with the persistence gate: what is written in one process is read back, unchanged, in the next |
| `lib/xwrap.c` / `lib/lib.c` syscall wrapper layer (candidate P-new: host-syscall surface as substrate) | Nothing wraps a syscall: there is no host kernel under the tools. Tools compute over resolved payloads directly |
| kconfig build (`Config.in`, `kconfig/`, `configure`, per-target generated headers) (P3, P8) | Nothing to build or probe: source-only pure Python, the constitution declared (356 units) in the shared field layer |
| `true`'s exit code 0 / `false`'s exit code 1 as resting integers | `ExitState`: the outcome landed as a waveform phase track and decoded at read time (see above) |

## Omitted by name (no silent skips)

Everything not in the ported list above is omitted. By family:

- **Shells and language runtimes** — `sh` (pending + other), `awk`,
  `bc`, `sed`, `grep`, `find`, `xargs`, `expr`, `test`/`[`, `env`,
  `nohup`, `timeout`-class process orchestration: their job is
  driving host processes; there are no host processes here.
- **The rest of the stream/text tools not in the subset** —
  `cut`, `sort`, `uniq`, `comm`, `paste`, `expand`, `fold`, `fmt`,
  `nl`, `od`, `cmp`, `cksum`, `md5sum`/`sha*sum` family, `base64`,
  `uuencode`/`uudecode`, `rev`, `strings`, `split`, `tee` (its
  write side is a host-file write), `dd`, `tar`, `cpio` (toybox's
  own — the format is ported under booster-field, not duplicated
  here), `patch`, `diff` (pending). Portable math in several of
  these is real, but the subset is representative by design; they
  are named here rather than silently skipped.
- **File-manipulation tools** — `cp`, `mv`-class operations, `rm`,
  `mkdir`, `rmdir`, `ln`, `link`, `unlink`, `touch`, `chmod`,
  `chgrp`, `chown`, `mkfifo`, `mknod`, `install`-class tools:
  operations on host inode metadata; a field directory entry is
  landed or superseded, never chmod-ed.
- **Process tools** — `ps`, `kill`, `killall`, `pidof`, `pmap`,
  `pwdx`, `nice`, `renice`, `ionice`, `chrt`, `setsid`, `nsenter`,
  `time`, `who`, `id` (host identity databases): the host process
  table and host user database as data model, omitted wholesale.
- **System and device tools** — `mount`, `umount`, `losetup`,
  `insmod`, `rmmod`, `lsmod`, `modinfo` (pending), `dmesg`,
  `hwclock`, `devmem`, `gpiod`, `i2ctools`, `lsusb`, `blkid`,
  `blockdev`, `fdisk`/`fsck` (pending), `reboot`, `su`, `login`,
  `passwd`, `getty`/`init` (pending), `syslogd`/`logger` family:
  ioctls, device nodes, and host boot/session state.
- **Network tools** — all of `toys/net/` (`ping`, `netcat`,
  `wget`, `ftpget`, `httpd`, `ifconfig`, `netstat`, `sntp`,
  `tunctl`, `microcom`, `host`, `rfkill`) and the pending network
  family (`ip`, `route`, `arp`, `dhcp*`, `brctl`): host sockets and
  NIC state; networking in this programme is its own wave's items,
  not a toybox side-port.
- **Android tools** — all of `toys/android/` (`getenforce`,
  `setenforce`, `load_policy`, `restorecon`, `runcon`, `log`,
  `sendevent`): SELinux and Android device state.
- **The example/demonstration toys** — all of `toys/example/`
  (`hello`, `skeleton`, `demo_*`, `hostid`, `logpath`): teaching
  skeletons for writing new toys, not a utility surface.
- **The remaining pending tools** — the rest of `toys/pending/`
  (52 sources, 1,227,140 B — the largest single block of the clone:
  `git`, `strace`, `lsof`, `man`, `crond`/`crontab`, `mdev`,
  `bootchartd`, …): unfinished upstream, and every one bound to a
  host subsystem named in the families above.
- **All host-syscall execution** — categorically: no tool in this
  build opens, forks, execs, signals, mounts, or ioctls anything.
  Where a stock tool's *computation* was portable it is in the
  subset or named above; where its substance was a syscall, it is
  omitted, not simulated.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
Payload residence in Chris's actual field, and any run on his field
computer or Field OS, are not establishable here and are not
claimed. The ported tools are functional analogues over field
payloads, not drop-in replacements for the host utilities: they do
not read or write the host filesystem, are not POSIX-certified, and
their `printf`/`echo` surfaces are the named subsets above, not the
full stock grammars. This build does not import, execute, or link
stock toybox (the C clone) anywhere.
