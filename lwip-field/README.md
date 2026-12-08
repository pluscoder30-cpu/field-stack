# lwIP — field conversion

The portable TCP/IP stack, with its silicon apparatus removed and
replaced by Chris Ayotte's field layer v2: one holographic address
space, phi phase walk, dynamic 256-bit hash addressing, wave carrier
at landing, coherence measured against 0.5618, and zero does not
exist — protocol state is carried as phases/waveform where binary
(see `lwip_field/field_layer.py`, byte-identical to
`field-layer-v2/field_layer.py`, md5
`29458ebe5af20dee81f8d09396ff1ad3`).

## Honest starting point

The TCP/IP mathematics is small and portable — header layouts and
the internet checksum. What makes the stock clone 7,791,751 bytes
is everything around it that exists only because of silicon memory:
the **pbuf chain** (`src/core/pbuf.c`, 51,727 B; `pbuf.h`) — every
packet fragmented into a linked list of nodes, each pointing into a
local RAM/ROM buffer, with refcounts, per-layer header offsets and
zero-copy flags — the fixed memory pools behind it (`memp.c`,
`mem.c`), the netif/driver glue per platform (`src/netif/`,
927,176 B), and the `contrib/` tree (2,311,000 B).

So this conversion ports the TCP/IP core surface itself, once, in
**pure Python stdlib**: a packet is ONE landed payload (JSON header
record + raw wire bytes), resolved whole by its field address —
lwIP's pbuf chains and zero-copy buffers are the silicon pattern
here, and in the field build there is no chain to walk and nothing
to copy: the payload lands once and resolves whole. Protocol state
machines advance by landing a NEW state payload; the prior address
stays resolvable as the record.

What is ported:

- **Internet checksum** (`inet_chksum.c`) — ported for real, checked
  against hand-computed values (RFC 1071 example → 0x220d; textbook
  IPv4 header → 0xb861).
- **IPv4 / IPv6** header build/parse (`prot/ip4.h`, `prot/ip6.h`).
- **UDP** datagrams and **TCP** segments (build/parse, flags,
  pseudo-header checksums) plus the **TCP state model**
  (CLOSED…TIME_WAIT, `tcp.c` transitions) — open/closed carried on
  the dynamic binary waveform, never a resting 0/1.
- **ICMP** messages incl. echo request.
- **DHCP** (INIT…REBINDING) and **DNS** client state models, plus
  DNS wire query build/parse, per `src/core/ipv4/dhcp.c` and
  `src/core/dns.c` headers.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `src/core/pbuf.c` + `pbuf.h` — pbuf chains, refcounts, zero-copy buffer types (candidate P-new: pbuf-chain fragmentation) | One landed payload per packet (`core.FieldPacket`); resolution is one hash lookup, whole |
| `src/core/memp.c` / `mem.c` — fixed pools / heap allocator for PCBs and buffers (P6) | Field landing/resolution; state lives only in the address space, with the persistence gate |
| `src/core/sys.c`, `timeouts.c`, `stats.c` — host timer/OS coupling (P10) | Nothing to bind: state advances by landing, not by host timers |
| Per-protocol C structs in caller memory (P6) | Header record carried inside the payload itself |

## Omitted by name (no silent skips)

- **The netif/driver glue** — all of `src/netif/` (ethernet,
  bridgeif, slipif, zepif, lowpan6, PPP under `src/netif/ppp/`):
  platform link layers, not the TCP/IP core.
- **The pbuf memory machinery itself** — `pbuf.c`'s allocation,
  chaining, refcounting, copy and zero-copy paths: REPLACED, not
  ported (see above). `mem.c`/`memp.c` go with it.
- **Sockets API compat** — `src/api/sockets.c`, `netbuf.c`,
  `api_lib.c`, `api_msg.c`, `netifapi.c`, `if_api.c`, `netdb.c`
  and `src/include/compat/` POSIX shims: a host-OS ABI, not the core.
- **The `contrib/` tree** (2,311,000 B) — ports, examples, apps.
- **PPP/SNMP/HTTP app servers beyond naming** — `src/apps/http/`,
  `src/apps/snmp/`, `src/apps/mqtt/`, `mdns/`, `smtp/`, `sntp/`,
  `tftp/`, `lwiperf/`, `altcp_tls/`: named here, not ported. The
  DHCP/DNS *client state models* are ported (above); their full
  wire servers/clients are not.
- **Fragmentation/reassembly, ARP/ND6, IGMP/MLD, AutoIP/ACD** —
  `ip4_frag.c`, `ip6_frag.c`, `etharp.c`, `nd6.c`, `igmp.c`,
  `mld6.c`, `autoip.c`, `acd.c`: link/neighbour machinery tied to
  the omitted netif layer, named rather than faked.
- **The clone's `doc/` and test trees** — the field build carries
  its own checks (see `../reports/waves6-8/checks/`).

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see `../reports/waves6-8/`).
No run on Chris's field computer or Field OS is claimed. No payload
residence in the actual field is claimed. No stock interop is
claimed: this build does not import or link stock lwIP, exposes no
lwIP C API or sockets ABI, and no claim of on-wire interop testing
with a stock stack is made — headers and checksums follow the
protocol layouts, verified against hand-computed values only. The
pure-Python execution here is the sandbox stand-in for field
execution, named as such.
