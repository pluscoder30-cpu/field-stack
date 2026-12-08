# Teardown map — dnsmasq (pristine clone, read-only inventory)

Clone source: `https://github.com/imp/dnsmasq` (public mirror of the
thekelleys.org.uk source; shallow clone `--depth 1`)
Clone HEAD: `cf08eeee12b0f76a1259736c7795bfae82e08d2c`
Clone: `dnsmasq/` — 3,488,378 bytes / 150 files (working tree excl. `.git`).
Never executed, imported, or built. Process note: an execution-risk
notice fired on the clone result; work proceeded READ-ONLY on Chris
Ayotte's recorded authorization (2026-12-07 18:23 MST), as waves 1–5 did.

## Silicon-bound parts, inventoried

| Part | Size | Patterns | What binds it to silicon |
|---|---|---|---|
| `src/network.c` + `src/netlink.c` + `src/bpf.c` — socket creation, interface binding, netlink route/link interrogation | 48,093 B (`network.c`) + 11,678 B + bpf | P1, P3 | Payloads are placed on named host interfaces/sockets; the host's interfaces are probed at startup and on netlink events |
| `src/dnsmasq.c` (71,325 B) + `src/poll.c` (2,613 B) + `src/loop.c` — the poll/event main loop | ~77,000 B | P10 | One process bound to the host's fd set; execution is the host's event loop, not address dispatch |
| `src/cache.c` (74,674 B) — in-RAM cache: hash table, TTL expiry sweeps, per-struct residency | 74,674 B | P6 | Answers must be resident in local RAM structs before anything can read them; a local allocator/residency model |
| `src/lease.c` (35,194 B) — lease database persisted to a host file, re-read at startup | 35,194 B | P6 | Lease state lives in host RAM + a host filesystem file — a local store, not an address space |
| `src/forward.c` (103,830 B) + `src/rfc1035.c` (65,857 B) — upstream forwarding and DNS wire encode/decode | 169,687 B | P4 (analogue) | Bytes are shuttled host↔upstream servers by a dedicated forwarding engine; the wire form exists to move data between silicon endpoints |
| `src/rfc2131.c` (103,595 B) + `src/rfc3315.c` (69,220 B) + `src/dhcp.c`/`dhcp6.c`/`radv.c`/`slaac.c` — DHCP/RA wire protocol state machines | ~240,000 B | P1 | Protocol exchanges bound to broadcast sockets and host interfaces |
| `src/option.c` (172,966 B) — config/CLI parsing incl. per-interface directives | 172,966 B | P3 | Configuration names host interfaces, host paths, and host users — host interrogation by declaration |
| `src/dnssec.c` (71,701 B) + `src/crypto.c` | ~80,000 B | — | DNSSEC validation internals; named, not ported beyond naming (per scope) |
| `src/tftp.c` (30,335 B) | 30,335 B | — | TFTP server; omitted by name |
| `src/dbus.c` (32,577 B) + `src/ubus.c` (10,563 B) + `ipset.c`/`nftset.c`/`conntrack.c` | ~49,000 B | — | Host IPC / firewall glue; omitted by name |

## Patterns carried (catalogue numbers)

- **P1** — device/placement: sockets bound to named host interfaces.
- **P3** — host probing: interface/netlink interrogation, host-named config.
- **P6** — local-memory residency: in-RAM cache and lease structs plus a host lease file.
- **P10** — process topology binding (weak form): the single poll loop owns all work on the host's fd set.
- **candidate P-new: wire-protocol state machine as the product surface** — the bulk of the clone is per-protocol wire encode/decode + exchange state machines (`rfc1035`/`forward`/`rfc2131`/`rfc3315`); the portable part is the *state* those machines maintain (cache, leases), which is what the field build ports.

P2/P5/P7/P8/P9 do not materially appear: dnsmasq is a single portable
C program with no per-ISA copies, dtype registries, or build-time
silicon interrogation beyond ordinary autotools-style config.

## Disposition

Ported state model, replaced pieces, and every omitted piece by
name: `dnsmasq-field/README.md`. Socket/event loop, DNSSEC internals,
TFTP, and dbus/ubus glue are omitted by name, per scope.
