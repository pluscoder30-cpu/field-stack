# Teardown map — runit (pristine clone, read-only inventory)

Clone source: primary `https://github.com/imeyer/runit` FAILED
(repository unavailable — git asked for credentials, i.e. not
publicly readable). Fallback used and recorded:
`git clone --depth 1 https://github.com/void-linux/runit runit`
(the Void Linux public mirror/fork of smarden.org runit).
Clone HEAD (from `.git/logs/HEAD`, plain file read):
`2b8000f1ebd07fd68ee0e3c32737d97bcd1687fb`
Clone: `runit/` — 393,865 bytes / 271 files (working tree excl. `.git`).
Never executed, imported, or built. Process note: an execution-risk
notice fired on a clone result in this wave; work proceeded
READ-ONLY on Chris Ayotte's recorded authorization (2026-12-07
18:23 MST), as waves 1–5 did.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `src/runit.c` (8,919 B) — PID-1 stage machine | 8,919 B | P10 | Must literally be process 1 on a Unix host; binds to host signals, `/etc/runit` paths, process reaping |
| `src/runsv.c` (15,809 B) — supervisor: `S_DOWN 0 / S_RUN 1 / S_FINISH 2`, `W_UP/W_DOWN/W_EXIT`, fork/exec, `kill()` delivery, `supervise/` FIFO + status files | 15,809 B | P6, P10 | State lives in RAM structs + host files in a `supervise/` directory; control is bytes written to a host FIFO; action is Unix signals to host PIDs |
| `src/runsvdir.c` (6,550 B) — scans the service directory on the host fs, starts/stops runsv per entry | 6,550 B | P3 | The service set is discovered by interrogating a host directory, repeatedly |
| `src/sv.c` (11,611 B) — control client | 11,611 B | P6 | Writes to host FIFOs, reads host status files, with host-side timeouts |
| `src/chpst.c` (13,648 B) + `src/runsvchdir.c` — process-state changer (uid/limits/nice/lockfiles) | ~15,000 B | P1 | Mutates host process credentials and host resource limits |
| `src/utmpset.c` (2,815 B) | 2,815 B | — | Host utmp/wtmp records; omitted by name |
| `etc/` + per-OS trees (`etc/freebsd`, `macosx`, `openbsd`, `debian`) — stage scripts as shipped config | tree | P8 | Host configuration shipped per operating system |
| `src/buffer_*`/`byte_*`/`error_*`/`alloc*`/`iopause*`/`fmt_*`/`has*` probes — vendored djb libc replacement + build-time feature probes | bulk of `src/` (~271 files total in clone) | P3, P8 | A replacement for the host C library, plus compile-time probes (`hasflock.h1/.h2`, `hassgact…`) that interrogate the build host |

## Patterns carried (catalogue numbers)

- **P3** — host probing: runsvdir's directory scans; the `has*`
  build-time feature probes.
- **P6** — local residency: supervisor state in RAM structs backed
  by host `supervise/` files; control via host FIFOs.
- **P8** — build-time interrogation: the djb-style probe/configure
  scripts (`choose.sh`, `find-systype.sh`, `conf-cc`/`conf-ld`).
- **P10** — process topology binding, in its purest form in the
  whole programme: the software *is* the host's process tree —
  PID 1, one runsv per service, one child per runsv.
- **candidate P-new: zero-encoded state** — `S_DOWN` is literally
  `#define S_DOWN 0` (`src/runsv.c:31`): the resting state of the
  whole supervision model is encoded as zero. The field model
  cannot carry that encoding (zero does not exist) and carries
  named states instead; recorded as a candidate pattern for the
  coordinator.

P1 appears in chpst's host credential/limit mutation; P2/P5/P7/P9
do not materially appear.

## Disposition

Ported supervision model, replaced pieces, and every omitted piece
by name: `runit-field/README.md`. PID-1 machinery, signal handling,
utmpset, and the shipped stage scripts are omitted by name, per
scope — a Python package is not an init, said plainly there.
