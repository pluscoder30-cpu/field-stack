# Teardown map — toybox (pristine clone, read-only inventory)

Clone: `toybox/` — 6,541,359 bytes / 599 files (working tree excl.
`.git`). Source: `git clone --depth 1 https://github.com/landley/toybox`,
HEAD `6a0c0ef5eeb2c43e4feef9781398c1718b8bddcb`. Untouched: verified
with `git -C toybox status --porcelain` — clean tree (see summary).
Toybox is one multicall C binary: 258 tool sources under `toys/`
(posix 70, other 95, pending 52, lsb 14, net 12, example 8,
android 7) compiled into a single executable and dispatched by
argv[0].

## What the stock stack is

`main.c` (10,791 B) holds the multicall machinery: the generated
`toy_list[]` table, `toy_find()` binary search over tool names, and
the argv[0] dispatch — one binary that *becomes* whichever tool its
invocation name selects, including via symlinks/hardlinks named
after tools. `lib/` (221,123 B incl. headers) is the shared syscall
wrapper layer (`lib/xwrap.c` 27,396 B of `x*()` wrappers that die on
syscall failure, `lib/lib.c` 37,847 B). Every tool is then a thin
body over host syscalls: files are host filesystem paths opened
with `open(2)`, processes are host PIDs, devices are host device
nodes. The build is kconfig-driven (`Config.in`, `kconfig/`,
`configure`, `Makefile`) — a per-target compiled artifact (P8).

## Silicon-bound parts, inventoried (by catalogue pattern)

| Part | Evidence | Pattern |
|---|---|---|
| The multicall binary machinery itself | `main.c`: `toy_list[]`, `toy_find()`, argv[0] dispatch, the generated `toys.h` (4,083 B) registry of `NEWTOY`/`OLDTOY` entries | candidate P-new: **multicall single-binary dispatch** — ~200 tools fused into one executable whose identity is selected by invocation name against a compiled registry; the registry and the fusion exist because silicon distribution wants one static binary |
| The dtype/backend-style tool registry | `toys.h` + per-tool `USE_*`/`NEWTOY` config blocks in every `toys/*/*.c`, resolved at build time by kconfig | P5 (behaviour selected from a compiled registry), P8 |
| Host filesystem binding | Nearly every tool: `toys/posix/ls.c` (20,461 B) stats and reads host directory entries; `cat.c`, `cp.c`, `dd.c`, `tar.c`, `cpio.c` stream host files; ownership/mode tools (`chgrp.c`, `chmod.c`, `chown` family) edit host inode metadata | P6 (payloads must be resident as host files before a tool can touch them), P1 (paths name locations on one host's fs) |
| Host process/syscall binding | `toys/posix/ps.c`, `kill.c`, `toys/other/pmap.c`, `pwdx.c`, `lsof` (pending): the host process table as the data model; `lib/xwrap.c` wrappers over `fork`/`exec`/`open`/`ioctl` | candidate P-new: **host-syscall surface as substrate** — the tools' data model *is* the host kernel's syscall surface (procfs, signals, ioctls); there is no data model separate from the host |
| Device-node and kernel-interface tools | `toys/lsb/mknod.c`, `mount.c`, `toys/other/losetup.c`, `insmod.c`, `rmmod.c`, `devmem.c`, `gpiod.c`, `i2ctools.c`, `hwclock.c`: ioctls and `/dev` nodes for named silicon | P1, P3 (probes host hardware: `lsusb.c`, `lsmod.c`, `free.c`, `df.c`) |
| Shells and interpreters | `toys/pending/sh.c`, `toys/other/sh.c` family, `toys/pending/awk.c`, `bc.c`, `toys/posix/sed.c`, `grep.c`: full language runtimes whose job is orchestrating host processes | P10 (process topology: fork/exec pipelines, job control) |
| Network tools | `toys/net/` (12 tools, 91,614 B): `ping.c`, `netcat.c`, `wget.c`, `httpd.c`, `ifconfig.c` — host sockets and NIC state | P1, P10 |
| Build-time interrogation | `configure`, `Makefile`, `kconfig/`, `scripts/`: probes the host compiler/libc, generates per-target config headers and the toy registry | P3, P8 |

## Not silicon-bound (the ported surface)

A representative subset of the single-purpose tools is pure data
transformation once the "file" is bytes rather than a host path:

- **Stream tools over payloads** — `cat.c` (1,530 B; concatenation),
  `echo.c`, `printf.c` (3,957 B; format math), `tee.c`'s read side.
- **Listing** — `ls.c`'s core act: the names in a directory, sorted,
  with sizes. (Its host metadata columns — owners, modes, inode
  numbers — are the silicon-bound part and are not ported.)
- **Counting and slicing** — `wc.c` (3,509 B; line/word/byte
  counting is arithmetic over bytes), `head.c`, `tail.c`.
- **Path math** — `basename.c`, `dirname.c`: pure string structure.
- **The exit-state tools** — `true.c` / `false.c`. Stock `true.c`
  states its whole job in its header: "Return zero." Its body is an
  empty `return`. These two are the most on-point tools in the
  whole tree for the field layer: their entire function is
  producing a *state* (exit 0 / exit nonzero), and the field layer
  has no zero and no resting values — so in the field build their
  state rides the dynamic binary waveform (see README).

## Disposition

The multicall machinery is replaced by per-tool functions over the
address space (stated plainly in the README). The ported subset is
named tool by tool there; everything else — the remaining ~190
tools — is omitted by name/family, and all host-syscall execution
is omitted wholesale. Full table in `toybox-field/README.md`.
