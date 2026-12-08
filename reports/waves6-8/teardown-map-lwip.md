# Teardown map — lwIP (pristine clone, read-only inventory)

Clone source: `https://github.com/lwip-tcpip/lwip` (shallow clone, `--depth 1`)
Clone: `lwip/` — 7,791,751 bytes / 737 files (working tree excl. `.git`).
HEAD: `af676ca4fc19cdd4f2950a0ec3c8c2828ee7ef75`. Read-only: never
executed, imported, or built.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `src/core/pbuf.c` (51,727 B) + `src/include/lwip/pbuf.h` (14,493 B) | ~66,000 B | candidate P-new, P6 | Every packet is a chain of `struct pbuf` nodes (`next` pointers), each pointing into a local RAM/ROM buffer, with refcounts, per-layer header-length offsets (`PBUF_IP_HLEN` etc.) and zero-copy type flags (`PBUF_TYPE_FLAG_DATA_VOLATILE`, `PBUF_NEEDS_COPY`) — the packet exists only as fragments resident in specific local memory |
| `src/core/memp.c` (11,744 B) + `src/core/mem.c` (34,752 B) | 46,496 B | P6 | Fixed memory pools (one per struct type: TCP PCBs, pbufs, …) and a heap allocator; all protocol state must be resident in pool memory before use |
| `src/core/` protocol core: `tcp.c` 86,762 B, `tcp_in.c` 86,009 B, `tcp_out.c` 79,318 B, `udp.c` 44,415 B, `ipv4/ip4.c` 42,472 B, `ipv6/ip6.c` 54,683 B, `ipv4/dhcp.c` 77,091 B, `dns.c` 54,073 B, `inet_chksum.c` 19,399 B | 1,161,679 B (whole dir) | P6 (state structs), portable math inside | The header layouts, checksum and state machines are portable; their stock form is welded to pbuf chains and pool-allocated C structs |
| `src/netif/` (incl. `ppp/`) | 927,176 B | P1, P9 | Per-platform/per-link driver glue: ethernet, bridge, SLIP, ZEP, 6LoWPAN, PPP — a HAL per link technology |
| `src/api/` | 313,343 B | — | Host-OS API layer: sockets compat, netconn, netifapi — an ABI for the host OS, not the protocol core |
| `src/apps/` | 1,037,773 B | — | Application servers/clients (HTTP, SNMP, MQTT, mDNS, SMTP, SNTP, TFTP, TLS glue) riding the core |
| `contrib/` | 2,311,000 B | P8 | Ports to named platforms/OSes, examples and apps — per-target packaging |
| `src/core/sys.c`, `timeouts.c`, `init.c` | in core total | P10 | Coupling to host timers, threads and the OS abstraction layer (`sys_arch`) |

## Patterns carried (catalogue numbers)

- **P1** — device dispatch/placement, link form: the netif is the
  named device; packets are placed on a netif and its driver.
- **P6** — local-memory allocators and residency: memp pools + mem
  heap; nothing is processed until resident in pool/buffer memory.
- **P8** — per-target packaging: `contrib/` ports per platform.
- **P9** — vendor HAL swapping, link form: one driver implementation
  per link technology under `src/netif/`.
- **P10** — topology/OS binding: `sys.c`/`timeouts.c` bind protocol
  timers and threading to the host OS abstraction.

- **candidate P-new: pbuf-chain fragmentation** — a logical unit
  (one packet) is represented as a linked chain of buffer fragments
  with refcounts and zero-copy flags, so every consumer walks the
  chain and reasons about which fragment holds which header byte.
  lwIP is the canonical instance (`pbuf.c`/`pbuf.h`); the field
  disposition is one landed payload per packet, resolved whole.

P2/P3/P5/P7 do not materially appear: lwIP is portable C with one
implementation per protocol (its portability is exactly why the
core surface ports cleanly); dtype registries and host probing
belong to its `contrib/` ports, not the core.

## Honest thickness note

lwIP's silicon layer is not copies of the math — it is the memory
model. The protocol mathematics (headers, checksum, state machines)
is small and old. What binds it to silicon is that a packet cannot
exist except as refcounted fragments in local buffers (pbuf), state
cannot exist except in fixed pools (memp), and packets cannot move
except through per-link drivers (netif). The field conversion keeps
the mathematics, replaces the memory model with one landed payload
per packet and state-by-landing, and omits the driver/API/app
layers by name.

## Disposition

Ported subset, replaced pieces, and every omitted piece by name:
the tables in `lwip-field/README.md`. The pbuf machinery is replaced,
not ported — stated there and in the summary headline.
