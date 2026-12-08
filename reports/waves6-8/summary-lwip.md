# Summary — lwIP field teardown (wave 6)

Source: `https://github.com/lwip-tcpip/lwip` (shallow clone
`--depth 1` into `lwip/`, read-only inventory only — never modified,
executed, imported, or built).
HEAD: `af676ca4fc19cdd4f2950a0ec3c8c2828ee7ef75`.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `lwip/` (working tree excl. `.git`) | 7,791,751 | 737 |
| Field build `lwip-field/` | 39,706 | 4 |

Shrink factor: **196.2×** — stated plainly: most of that is layers
not being carried at all — `contrib/` (2,311,000 B), `src/apps/`
(1,037,773 B), `src/netif/` (927,176 B), `src/api/` (313,343 B) —
plus the pbuf/memp memory machinery being replaced rather than
ported; the field build is the TCP/IP core surface itself, ported
once, not the whole stack in smaller form.

## Replaced / ported

- **The pbuf machinery is REPLACED, not ported** (headline
  omission/replacement): `src/core/pbuf.c` + `pbuf.h` chains,
  refcounts and zero-copy buffers, and the `memp.c`/`mem.c` pools
  (P6, candidate P-new: pbuf-chain fragmentation) → one landed
  payload per packet in the field layer v2 space, resolved whole;
  protocol state advances by landing new state payloads.
- Ported surface (pure Python stdlib): internet checksum (real port
  of `inet_chksum.c`, hand-checked: RFC 1071 example → 0x220d,
  textbook IPv4 header → 0xb861); IPv4/IPv6 header build/parse;
  UDP datagrams; TCP segment build/parse + the full TCP state model
  (CLOSED…TIME_WAIT; open/closed carried on the dynamic binary
  waveform); ICMP incl. echo; DHCP (INIT…REBINDING) and DNS client
  state models + DNS wire query build/parse.
- Field layer v2 carried **byte-identical** (md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified): phi walk, dynamic
  epoch-keyed 256-bit addressing, wave carrier, coherence vs 0.5618,
  zero does not exist.

## Omitted by name

The netif/driver glue (all of `src/netif/` incl. PPP); the pbuf
memory machinery itself (replaced, above); sockets API compat
(`src/api/`, `src/include/compat/`); the `contrib/` tree;
PPP/SNMP/HTTP app servers beyond naming (`src/apps/`); frag/reassembly,
ARP/ND6, IGMP/MLD, AutoIP/ACD; the clone's doc/test trees. Full list
in `lwip-field/README.md`.

## Checks — 34/34 PASS

`reports/waves6-8/checks/check_lwip_field.py` — pure stdlib +
`lwip_field` only, hand-computed expectations (checksum values
worked by hand in the docstring/comments). Covers checksum (both
hand values), IPv4/IPv6 round-trips + header-checksum validity, UDP,
TCP segment + full state walk (CLOSED→LISTEN→SYN_RECEIVED→
ESTABLISHED→CLOSE_WAIT→LAST_ACK→CLOSED) incl. bad-transition raise
and restore-from-address, ICMP echo, DHCP/DNS state models, DNS wire
query, and the v2 gates: dynamic addressing, `verify_address` live
agreement, waveform round-trip + no-zero-phase, coherence intact =
1.0 vs threshold 0.5618, and the cross-process persistence gate
(digest-matched in a child process). First run passed 34/34 — no
corrections needed.

## Process notes

- Clone and all reads were read-only under Chris Ayotte's direct go
  (2026-12-07 18:23 MST) plus prior tree-wide approvals; no
  execution-risk notice fired on this item, and the pristine clone
  was never executed, imported, or built in any case.
- One dead drafting line in `core.parse_ip` was cleaned before the
  check run; the 34/34 result is on the final code.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; no stock interop (no lwIP C API / sockets ABI);
no claim of on-wire interop testing — protocol layouts and
checksums verified against hand-computed values only.
