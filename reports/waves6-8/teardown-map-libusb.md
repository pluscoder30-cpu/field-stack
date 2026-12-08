# Teardown map — libusb (pristine clone, read-only inventory)

Clone source: `https://github.com/libusb/libusb` (shallow clone,
`--depth 1`) into `libusb/` — 2,112,873 bytes / 187 files (working
tree excl. `.git`). HEAD: `93aa71564a94d6f017aa5b80aa29a8e3d7c5e76e`
(`refs/heads/master`). Read-only only — never executed, imported, or
built. (An execution-risk notice fired on the clone result; work
proceeded read-only on Chris's recorded authorization, as in waves
1–7. The clone's own `AGENTS.md` is upstream contributor rules for
commits to that repo; no commits are made there and it does not
govern this teardown.)

## What libusb is

A C library giving userspace programs USB device access without a
kernel driver for the device: enumerate devices, read their
descriptors, claim interfaces, and submit control/bulk/interrupt/
isochronous transfers. Its portable core is small and spec-defined;
its bulk is a census of per-OS backends, each translating the same
API onto that OS's kernel USB stack.

## Silicon/host-bound parts, inventoried

| Part | Size | Patterns | What binds it |
|---|---|---|---|
| `libusb/descriptor.c` — device/config/interface/endpoint/BOS parsing into malloc'd structs; `ReadLittleEndian16/32`; extra-descriptor skipping | 65,484 B | P6 | The parse itself is portable spec math; its output lives only as host-RAM structs with malloc'd `extra` blobs and arrays |
| `libusb/libusb.h` — public API + all descriptor structs/enums (descriptor types, sizes 18/9/9/7, endpoint masks 0x0f/0x80, transfer-type enum) | 92,628 B | — | The spec surface the port follows, plus the API contract |
| `libusb/core.c` — contexts, enumeration, open/close, claim/release, `libusb_get_bus_number()` / `libusb_get_device_address()` returning host-assigned numbers | 111,061 B | P18, P19, P23 | Device identity in the API is bus + enumeration-assigned address; device objects are long-lived mutable state |
| `libusb/io.c` — async transfer engine, transfer structs, event handling over OS polling | 112,807 B | P10, P6 | Transfers are host-memory buffers submitted through OS fds/handles, completed by polling the OS |
| `libusb/sync.c` — synchronous transfer wrappers over io.c | 13,285 B | — | Same substrate, blocking face |
| `libusb/hotplug.c` + OS hotplug sources — arrival/removal callbacks | 17,101 B + below | P13-like (see candidate note) | Events originate in OS notification systems (netlink/udev, IOKit, Windows device notifications) and are dispatched to registered callbacks |
| `libusb/os/linux_usbfs.c` + `.h` — Linux backend over usbfs ioctls | 90,196 + 7,010 B | P1, P5 | One backend implementation of the `usbi_backend` ops table, bound to Linux kernel interfaces |
| `libusb/os/linux_netlink.c` / `linux_udev.c` — Linux enumeration/hotplug sources | 10,426 / 8,702 B | P3 | The backend interrogates the host (netlink socket, udev) to discover what exists |
| `libusb/os/darwin_usb.c` + `.h` — macOS backend over IOKit | 149,709 + 6,588 B | P1, P5 | As above, for Darwin |
| `libusb/os/windows_winusb.c` + `.h`, `windows_usbdk.c`, `windows_common.c/.h`, `windows_hotplug.c` — Windows backends (WinUSB, UsbDk) | 232,141 + 25,362 / 25,110 / 37,769 + 17,885 / 13,431 B | P1, P5 | Two interchangeable driver stacks behind one backend surface — HAL swapping in OS form |
| `libusb/os/` remainder — Haiku, NetBSD, OpenBSD, SunOS, Emscripten/WebUSB, null backend, events/threads POSIX/Windows pairs | remainder of 812,282 B os/ total | P1, P5, P10 | The census completes: one implementation per OS, threads/events bound to host primitives |
| `libusb/libusbi.h` — internal header, backend ops table definition | 60,352 B | P5 | The `usbi_backend` struct is a registry of function pointers per OS |
| `examples/` (xusb, ezusb/fxload, dpfp, hotplugtest, listdevs, …) | 131,167 B | — | Programs against real hardware; not the library surface |
| `tests/` (stress, umockdev, fuzz corpus, …) | 97,213 B | — | Test corpus, incl. descriptor-parser fuzz seeds |
| Build systems — `configure.ac`, `Makefile.am`, MSVC, Xcode | — | P8 | Per-OS/per-arch build and packaging |

## Patterns carried (catalogue numbers)

- **P18 — physical-address identity, topological form (the headline).**
  A device *is*, to the API, its `bus_number.device_address`
  (`core.c` getters). The address is not a memory offset (Limine's
  P18) but a bus-topology locator the host assigned at enumeration —
  where the device sits, not what it is. It changes on replug/reboot
  while the device descriptor is byte-identical. Filed under P18
  with the difference stated, not as a new pattern: the catalogue's
  disposition (identity is the hash resolution, independent of any
  location) covers it exactly.
- **P19 — sequential-number identity, in the assignment.** USB
  device addresses are counted out per bus during enumeration
  (1, 2, 3, …; every device starts at the default address 0 before
  SET_ADDRESS). The sequential assignment is P19's mechanism, here
  applied to the P18 locator. Reported as an instance pair, not a
  new pattern.
- **P21 — the null-terminated / zero-state model, in miniature.**
  Address 0 is a working state in stock USB: the default address a
  device answers at before enumeration assigns it one. In the field
  model zero does not exist; 0 appears only as parsed payload data
  (e.g. endpoint 0's address arithmetic), never as a state.
- **P1 / P5 — device dispatch and registries.** The `usbi_backend`
  ops table is one registry keyed by OS, dispatching every operation
  to a named host stack; Windows carries two driver stacks (WinUSB /
  UsbDk) behind it (also P9 in OS form).
- **P3 — runtime host probing.** Enumeration *is* probing:
  netlink/udev on Linux, IOKit on Darwin, device interfaces on
  Windows — the library discovers what the host has attached.
- **P6 — local-memory allocators and residency.** Parsed descriptors
  exist only as malloc'd structs/arrays in host RAM (`extra` blobs,
  altsetting/endpoint arrays sized from the descriptor's own counts).
- **P10 — thread/process topology binding.** Event handling and
  hotplug dispatch ride host threads and OS polling primitives
  (events_posix/windows, threads_posix/windows).
- **P23 — in-place state mutation.** `libusb_device` / context /
  device-list state is long-lived C state mutated across the
  library's life.
- **P8 — build-time interrogation/packaging.** Autotools + MSVC +
  Xcode matrices per OS/arch.

P2/P4/P7 do not appear in the ported slice (no per-ISA copies, no
host↔device memory tiers in the descriptor model, no type
promotion).

## Candidate pattern — none proposed

The one candidate considered was the hotplug apparatus as a
"daemon-as-event-source" pattern (cf. P13). It does not clear the
bar: hotplug is OS notification plumbing over the same backend
census (P1/P5/P3), carries no data model of its own, and is omitted
by name — the same judgement the coordinator applied to wifi's
observability apparatus in wave 6. The bus/address identity is
filed under P18+P19 as above, with a fallback: if the coordinator
judges topological location distinct from memory location, the
candidate would be "topological-address identity" — the argument
for it is exactly the paragraph under P18 above, and the fallback
filing is P18.

## Disposition

The descriptor model is ported for real (device/config/interface/
endpoint parsing byte-exact against the spec layout, endpoint and
transfer arithmetic by hand); the backend census, transfer engine,
enumeration/lifecycle, hotplug machinery, BOS/capability getters
beyond the core tree, examples/tests, and build systems are omitted
by name — full tables in `libusb-field/README.md`.
