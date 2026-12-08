# libusb — field conversion

libusb, the userspace USB device-access library — instruments
without kernel drivers — with its per-OS backend census and transfer
machinery removed, and its descriptor model ported for real onto
Chris Ayotte's field layer v2: one holographic address space,
payloads assigned a dynamic 256-bit hash address as they land,
endpoint direction bits carried on the dynamic binary waveform,
coherence measured against the 0.5618 threshold (see
`libusb_field/field_layer.py`, byte-identical to canonical
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Before → after

| | Bytes | Files |
|---|---|---|
| Stock clone `libusb/` (working tree excl. `.git`) | 2,112,873 | 187 |
| Field build `libusb-field/` | 46,055 | 4 |

Shrink factor: **45.9×**. What is not carried is the reason libusb
is large: 812,282 B of per-OS backends under `libusb/os/` alone,
the transfer engine (`io.c`, 112,807 B), device lifecycle and
enumeration (`core.c`, 111,061 B), and the examples/tests corpus.
What is carried is the part that is pure spec: the descriptor model.

## Ported for real

- **Device descriptor parsing** — the 18-byte layout (USB spec
  9.6.1): `bLength`/`bDescriptorType` first, little-endian
  `bcdUSB`, `idVendor`, `idProduct`, `bcdDevice` assembled by hand
  (stock `ReadLittleEndian16/32`), BCD release strings
  (`0x0200 → "2.00"`), and the `VID:PID` catalogue label.
- **Configuration tree parsing** — stock `parse_configuration` /
  `parse_interface` / `parse_endpoint` from `descriptor.c`
  (65,484 B), ported: the 9-byte config header (`wTotalLength`,
  `bNumInterfaces`, `bmAttributes`, `MaxPower`), interfaces grouped
  by `bInterfaceNumber` with altsettings, endpoints under each
  altsetting, and class/vendor descriptors skipped into `extra`
  storage at config, interface, and endpoint level, as stock does.
  Malformed input (wrong type, `bLength` below the spec size,
  `wTotalLength` beyond the supplied bytes) raises, as stock returns
  `LIBUSB_ERROR_IO`.
- **Endpoint and transfer arithmetic, by hand** — endpoint number
  `bEndpointAddress & 0x0f`, direction `& 0x80` (IN/OUT), transfer
  type `bmAttributes & 0x03` (control/isochronous/bulk/interrupt,
  with iso sync/usage decode), `wMaxPacketSize` decode (bits 0:10
  size, bits 11:12 additional transactions, multiplier = stored + 1,
  effective bytes per microframe), and `MaxPower` in 2 mA units.
- **The catalogue** — `FieldUSBCatalogue`: a parsed device, its raw
  descriptor bytes, and its endpoint-direction waveform are landed
  payloads; the catalogue state is a landed payload re-landed on
  every add. A device can be re-parsed from its landed raw bytes in
  any process (the persistence gate, cross-process checked).

## Device identity, examined

Stock libusb knows a device two ways, and neither is the device:

1. **VID:PID** — carried in the device descriptor itself, so it is
   intrinsic; but it names a *product*, not a unit. Two identical
   instruments share it exactly (the checks land the same descriptor
   bytes twice: one label, two devices).
2. **Bus / device address** — `libusb_get_bus_number()` /
   `libusb_get_device_address()` (`core.c`) return numbers the host
   assigned during enumeration: sequential per bus, with 0 as the
   default address every device holds before assignment. Replug or
   reboot and the same physical device can hold a different address
   while its descriptors are byte-identical. This is the catalogue's
   **P18 (physical-address identity)** in topological form — identity
   by where a thing sits, here on a bus rather than in memory — with
   **P19 (sequential-number identity)** in the assignment itself:
   the address is counted out, not derived from the device.

In the field build neither is identity. Identity is the 256-bit
address assigned at landing; VID:PID and bus/address are payload
content inside the device record (`enumeration_label` is the stock
`bus.address` string, kept as data), readable without being
believed as a name. Trust is live agreement (`verify_address`),
recomputed, not a stored table (P15 disposition).

## Replaced

| Stock piece | Field replacement |
|---|---|
| Malloc'd descriptor structs (`libusb_device_descriptor`, `libusb_config_descriptor`, …) built by `descriptor.c` into host RAM (P6) | The parse produces plain records; the record, the raw bytes, and the direction waveform land as payloads in the one address space |
| Bus/address + VID:PID as device identity (P18/P19) | The dynamic 256-bit field address at landing; VID:PID and bus/address are payload data |
| Per-OS backend dispatch table (`usbi_backend` ops, one backend per OS) (P1, P5) | No backend: there is no OS device node to open. Dispatch is by address across the 356 field units |
| `libusb_context` / device lists as long-lived mutable C state (P23) | The catalogue state is one landed payload, re-landed on change; history is the address chain |

## Omitted by name (no silent skips)

- **The per-OS backend census** — `libusb/os/`, 812,282 B total:
  Linux `linux_usbfs.c` (90,196 B) + `linux_usbfs.h`, Linux hotplug
  sources `linux_netlink.c` (10,426 B) and `linux_udev.c` (8,702 B);
  Darwin `darwin_usb.c` (149,709 B) + header (IOKit); Windows
  `windows_winusb.c` (232,141 B) + header, `windows_usbdk.c`
  (25,110 B), `windows_common.c` (37,769 B), `windows_hotplug.c`
  (13,431 B); plus Haiku, NetBSD, OpenBSD, SunOS, Emscripten/WebUSB,
  and the null backend, and the events/threads POSIX/Windows pairs.
  These exist to talk to each OS's kernel USB stack; there is no
  kernel stack in the field model.
- **The transfer machinery** — `io.c` (112,807 B: async transfers,
  transfer allocation, event handling/polling), `sync.c` (13,285 B:
  synchronous bulk/interrupt/control wrappers). The field build
  parses and catalogues; it submits no transfers.
- **Device lifecycle and enumeration in `core.c`** (111,061 B) —
  context init/exit, device discovery against backends, open/close,
  claim/release interface, kernel-driver attach/detach, string
  descriptor retrieval over the wire. Only its bus/address getters
  are examined (above), as the identity pattern.
- **The hotplug/event machinery beyond the slice** — `hotplug.c`
  (17,101 B) plus the per-OS hotplug sources named above: arrival/
  removal callbacks driven by netlink/udev/IOKit/Windows device
  notifications. No bus events exist in the catalogue model.
- **BOS and capability descriptor getters beyond the core tree** —
  BOS, USB 2.0 extension, SuperSpeed / SuperSpeedPlus, container ID,
  platform, and SS endpoint companion parsing in `descriptor.c`, and
  the interface-association (IAD) array parser. The device/config/
  interface/endpoint tree is the ported slice; these are named, not
  carried.
- **String descriptor decoding** — `libusb_get_string_descriptor_ascii`
  and the language-ID walk (UTF-16LE over the wire). String indices
  are parsed as fields; the strings themselves are not fetched.
- **The examples and tests corpus** — `examples/` (131,167 B:
  `xusb`, `ezusb`/`fxload`, `dpfp`, `hotplugtest`, `listdevs`, …)
  and `tests/` (97,213 B, incl. the fuzz corpus and umockdev suite).
- **The build systems** — autotools (`configure.ac`, `Makefile.am`),
  MSVC solution/projects, Xcode project: per-OS/per-arch packaging
  (P8). The field build is source-only pure Python.
- **`strerror.c`, `libusbi.h` internals, logging** — error-name
  tables and the internal header (60,352 B) are not part of the
  descriptor surface.

## What is NOT claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field (the local store is the named stand-in); no actual
USB device access — no device is opened, enumerated, or transferred
with, and no stock-libusb interop is claimed. The checks use one
hand-constructed descriptor set, byte-exact against the spec layout
and cross-checked by an independent construction in the check
script, and say so.
