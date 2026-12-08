# Linux Ethernet (net core + phylib) — field conversion

The Linux networking core's device/queue surface and the phylib link
surface, with the silicon apparatus removed and replaced by Chris
Ayotte's field layer v2: one holographic address space, dynamic
256-bit hash addressing on the phi walk, the dynamic binary waveform
(zero does not exist), wave carriers at landing, and coherence
measured against 0.5618 (see `ethernet_field/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`, verbatim from
`field-layer-v2/field_layer.py`).

## Honest starting point

The stock scope (sparse checkout of torvalds/linux: `net/core`,
`net/ethernet`, `drivers/net/phy`, `include/net`) is 11,501,874
bytes / 647 files, and most of it is not the device/queue/link logic
itself: it is `sk_buff` buffer management (`net/core/skbuff.c`,
201,847 B) chaining frames through silicon memory tiers, the device
core (`net/core/dev.c`, 360,785 B) with NAPI polling bound to CPU
topology and DMA-mapped rings, page-pool allocators, and ~84
per-vendor/per-chip PHY driver files in `drivers/net/phy/` that each
re-implement register polling for one silicon part. `include/net/`
(365 files) is mostly the protocol stack above L2, which is not this
item's surface at all.

So this conversion ports the surface itself, once, in **pure Python
stdlib**: devices, queues, frames and PHY link state land as field
payloads and resolve by address.

What is ported:

- **Network devices** — `register_device` / `NetDevice`: name, MAC,
  MTU, queue count, landed as a record; dispatch by address.
- **Queues** — `Queue`: FIFO of frame addresses per device queue;
  enqueue/dequeue land updated records; `transmit` moves a frame
  from a TX queue to an RX queue.
- **Frames** — `land_frame` / `resolve_frame`: the sk_buff model's
  field counterpart — a frame is a payload with a header (dst, src,
  ethertype, CRC-32 FCS) plus its bytes; FCS verified at resolution.
- **PHY link state** — `land_phy` / `resolve_phy`: device, speed,
  autoneg, and link-up/duplex carried as bits on the dynamic binary
  waveform (`waveform_phases`/`waveform_bits`), never static 0/1.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `struct net_device` + `net/core/dev.c` device registry / named-device dispatch (P1) | `NetDevice` landed records; `dispatch_unit(address)` across the 356 units |
| `sk_buff` chain (`net/core/skbuff.c`, `include/linux/skbuff.h`) — buffers chained through memory tiers (P4, P6) | A frame is one payload with a header, landed and resolved by address; no buffer, no tiers |
| TX/RX descriptor rings + DMA mapping in `net/core/dev.c`, `page_pool.c` (P4, P6) | `Queue` landed records holding frame addresses in FIFO order |
| Per-chip PHY drivers in `drivers/net/phy/*.c` (~84 files, P2, P9) + MDIO register polling (`phy.c`, `phylink.c`) | One `land_phy`/`resolve_phy` over resolved payloads; link/duplex on the waveform |
| NAPI / backlog polling bound to CPU topology (`net/core/dev.c`, P10) | Dispatch by address; no polling loop, no topology |
| Runtime probing of hardware/MDIO buses (P3) | Nothing to probe: the constitution is declared (356 units) |

## Omitted by name (no silent skips)

- **Per-vendor NIC drivers** — none in scope (they live in
  `drivers/net/ethernet/<vendor>/`, outside the sparse checkout);
  named here so their absence is a decision, not a gap.
- **DMA / ring hardware machinery** — descriptor rings, DMA
  mapping/coherence, page-pool recycling (`net/core/page_pool.c`),
  devmem / zero-copy machinery (`net/core/devmem.c`).
- **The full protocol stack above L2** — TCP/IP and everything over
  it in `include/net/` and `net/core/` (`sock.c`, `datagram.c`,
  neighbour/ARP, routing, qdiscs beyond the queue surface): TCP/IP
  is lwIP's item in this programme, not this one's.
- **Ethtool ioctl ABI compat** — `net/core/dev_ioctl.c`, ethtool
  netlink/ioctl surfaces and their userspace ABI.
- **The rest of net/core** — XDP/BPF (`xdp.c`, `filter.c`), GRO/GSO
  offload engines (`gro.c`, `gso.c`, `tso.c`), netpoll, drop monitor,
  pktgen, sysfs/procfs surfaces (`net-sysfs.c`, `net-procfs.c`),
  namespaces (`net_namespace.c`), rtnetlink: offload, observability
  and control-plane machinery bound to the kernel, not the
  device/queue/link surface ported here.
- **SFP / MDIO bus plumbing** — `sfp.c`, `sfp-bus.c`, `mdio_bus.c`,
  `mdio_device.c`, PHY fixups and LED triggers: bus hardware
  machinery; the link *state* is ported, the bus is not.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/checks/check_ethernet_field.py`). No run on
Chris's field computer or Field OS is claimed. No payload residence
in the actual field is claimed — the local payload store is the
sandbox stand-in, named as such. No stock interop is claimed: this
build talks to no real NIC, PHY, MDIO bus or kernel, is not ABI
compatible with Linux networking, and sends no frames on any wire.
