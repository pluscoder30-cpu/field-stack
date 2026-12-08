# runit — field conversion

The stock Unix init / supervision suite, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer v2: one
holographic address space, phi walk, dynamic 256-bit hash
addressing, wave carrier, coherence vs 0.5618, and zero does not
exist — binary state is a dynamic binary waveform (see
`runit_field/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`,
verbatim from `field-layer-v2/`).

## Honest starting point

runit's portable core is a small state machine in `src/runsv.c`
(15,809 B): a service is `down`, `run`, or `finish`; its want is
`up`, `down`, or `exit`; a finished child restarts if the want is
up, runs its finish script first if it has one. Everything else in
the clone is Unix-process machinery around that machine: PID-1
stage logic (`src/runit.c`), process spawning and signal delivery,
FIFO control channels, and a vendored djb-style libc replacement
(the bulk of `src/`: `buffer_*`, `byte_*`, `error_*`, alloc, iopause).

So this conversion ports the supervision model, once, in **pure
Python stdlib**: services land as payloads, every state transition
lands a new phase-state record, and a service's history is its
chain of record addresses in a landed index. One honest divergence:
stock runsv encodes `S_DOWN` as `0`. The field model has no zero
state, so states and wants here are names only — there is no
numeric state to sit at zero.

What is ported:

- **Service definition** — `define(name, has_finish, autostart)`:
  lands `down` (want `up` or `down`), then `run` if autostart.
- **Intent commands** (`command`) — `u` (want up, start if down),
  `d` (want down; run → finish if a finish script exists, else
  down), `x` (want exit, same stop path), `o` (once: start with
  want down, so an exit does not restart).
- **Child lifecycle** — `child_exited` (run → finish, or immediate
  restart with the restart counter incremented if want is up, or
  down) and `finish_done` (finish → run with restart counted if
  want is up, else down).
- **Status and history** — current record by name; the full landed
  history of every transition, in order.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `src/runsv.c` in-RAM `struct sv` state + `supervise/` directory of host files (status, control FIFO) (P6) | Phase-state records landed as payloads; a landed index holds each service's current address and history chain |
| `src/runsvdir.c` (6,550 B) periodic host-directory scan for service changes (P3) | Nothing to scan: services are defined into the index; the index is the directory |
| `src/sv.c` (11,611 B) — writes command bytes to the control FIFO | `command()` lands the intent as the next state record; intent is data in the space, not bytes in a host FIFO |

## Omitted by name (no silent skips)

- **PID-1 machinery itself** — `src/runit.c` (8,919 B) and the
  stage-1/2/3 logic. A Python package is not an init; it cannot be
  PID 1, reap orphans, or take over a machine, and none of that is
  ported or claimed. This is plain, not a caveat to soften.
- **The actual signal handling** — every `kill(...)` path in
  `runsv.c`/`chpst.c` (SIGTERM/CONT/KILL/HUP/… delivery, signal
  setup in `runit.c`): no process exists here to signal.
- **utmpset** — `src/utmpset.c` (2,815 B), entire: host utmp/wtmp
  bookkeeping has no field analogue in this scope.
- **The /etc/runit stage scripts as shipped config** — `etc/` and
  the per-OS trees (`etc/freebsd`, `etc/macosx`, `etc/openbsd`,
  `etc/2` …): shipped host configuration, not the model.
- **Process execution machinery** — `runsv`'s fork/exec of
  `run`/`finish`/`check` scripts, `src/runsvchdir.c`,
  `src/chpst.c` (13,648 B, process-state changer), log piping via
  `svlogd` (`src/svlogd.c`): no child process is ever started.
- **The vendored djb libc layer** — `src/buffer_*`, `byte_*`,
  `error_*`, `alloc*`, `iopause*`, `fmt_*`, `lock_*`, `fifo*`,
  `coe*`, `env*` and the `has*`/`direntry` build probes (P3/P8 in
  stock form): a host-libc replacement, superseded by pure Python
  stdlib; the build probes have nothing to probe.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not establishable
here and are not claimed. This build does not interoperate with
stock runit: it supervises no process, sends no signal, reads no
`supervise/` directory, and cannot serve as an init. Performance
parity is neither achieved nor claimed.
