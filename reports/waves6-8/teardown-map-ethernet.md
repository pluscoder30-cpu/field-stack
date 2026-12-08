# Teardown map — Linux Ethernet: net core + phylib (pristine clone, read-only inventory)

Clone source: `https://github.com/torvalds/linux` (sparse, `--depth 1 --filter=blob:none --sparse`, sparse-checkout `net/core net/ethernet drivers/net/phy include/net`)
Clone: `linux-eth/` — HEAD `36727e33dc6a7655d52370afb22696a0b418d70c` — 11,501,874 bytes / 647 files (working tree excl. `.git`). Read-only only — never executed, imported, or built.
Subtrees: `net/core` 2,456,354 B / 76 files; `net/ethernet` 16,708 B / 2; `drivers/net/phy` 2,827,465 B / 144; `include/net` 3,553,249 B / 365 (remainder: top-level/include scaffolding of the sparse checkout).

## Silicon-bound parts, inventoried

| Part | Size / evidence | Patterns | What binds it to silicon |
|---|---|---|---|
| `net/core/dev.c` — device core, NAPI, backlog | 360,785 B; `napi_hash`, `napi_by_id`, per-CPU backlog threads (`thread_backlog_napi`) | P1, P10 | Named-device registry/dispatch; polling scheduled across CPU topology; frames handed to DMA rings |
| `net/core/skbuff.c` + skbuff headers — the `sk_buff` model | 201,847 B (`skbuff.c` alone) | P4, P6 | A frame *is* a buffer chained through memory tiers (head/data/tail, frag lists, clones); residency in an allocator-managed pool is the substrate |
| `net/core/page_pool.c`, `devmem.c`, `hwbm.c` | in `net/core` total | P4, P6 | Page recycling, device-memory (DMA) buffers, zero-copy tiers between host RAM, NIC memory and disk |
| `drivers/net/phy/*.c` — per-chip PHY drivers | ~84 `.c` files (marvell, micrel, dp838xx, aquantia, realtek, …) in 2,827,465 B subtree | P2, P9 | The same link-state logic re-implemented per vendor chip/register map; selected by probing the MDIO bus |
| `drivers/net/phy/phy.c` (53,584 B), `phylink.c` (132,151 B), `mdio_bus.c`, `mdio_device.c`, `sfp*.c` | in phy subtree | P3, P9 | MDIO register polling, bus probing, HAL-style ops tables (`phy_driver` callbacks) per part |
| `net/core/dev_ioctl.c` + ethtool surfaces | in `net/core` total | P5 | Ioctl/netlink ABI registry keyed by command — behaviour selected from a table tied to the kernel/userspace ABI |
| `include/net/` protocol headers (365 files: sock, tcp/udp-adjacent, neighbour, routing…) | 3,553,249 B | P5, P7 | The stack above L2 lives here as header machinery; heterogeneous flows forced through unified socket types |
| `net/core/` offload & control plane: `gro.c`, `gso.c`, `tso.c`, `xdp.c`, `filter.c`, `net-sysfs.c`, `rtnetlink.c`, `net_namespace.c` | in `net/core` total | P2, P10 | Checksum/segmentation offload to NIC silicon, BPF/XDP hooks bound to driver models, topology-bound control plane |

## Patterns carried (catalogue numbers)

- **P1** — device dispatch/placement: `net_device` registry and named-device routing in `dev.c`.
- **P2** — same op per silicon target: per-chip PHY drivers; GRO/GSO/TSO offload variants per NIC capability.
- **P3** — host probing: MDIO bus/PHY probing, capability detection in `phy.c`/`phylink.c`.
- **P4** — host↔device transfer engines / memory hierarchies: sk_buff tiers, page_pool, devmem/DMA.
- **P5** — registries: ethtool/ioctl command tables, `phy_driver` ops tables.
- **P6** — local-memory allocators/residency: sk_buff/page-pool allocation; a frame must be resident in a pool before anything touches it.
- **P7** — unified-type promotion: flows forced through the unified socket/skb types in `include/net/`.
- **P9** — vendor HAL swapping: `phy_driver` callback tables swap register access per vendor part.
- **P10** — topology binding: NAPI/backlog polling bound to CPUs in `dev.c`.
- **candidate P-new: buffer-chain frame model** — the frame itself defined as a chain of allocated buffers with ownership/refcount handoffs between layers (`skbuff.c`); distinct from P4/P6 in that the *data unit*, not just its storage, is the chain. Field disposition: a frame is one landed payload with a header.

P8 does not materially appear (the kernel build system is outside the sparse scope).

## Disposition

Ported surface, replaced pieces, and every omitted piece by name (per-vendor NIC drivers, DMA/ring machinery, the protocol stack above L2 — TCP/IP is lwIP's item — ethtool ioctl ABI compat): `ethernet-field/README.md`.
