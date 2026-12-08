# dnsmasq — field conversion

The stock DNS forwarder + DHCP server, with its silicon apparatus
removed and replaced by Chris Ayotte's field layer v2: one
holographic address space, phi walk, dynamic 256-bit hash addressing,
wave carrier, coherence vs 0.5618, and zero does not exist — binary
state is a dynamic binary waveform (see
`dnsmasq_field/field_layer.py`, md5 `29458ebe5af20dee81f8d09396ff1ad3`,
verbatim from `field-layer-v2/`).

## Honest starting point

dnsmasq's portable core is a state model: a cache of answers
(`src/cache.c`) and a table of DHCP leases (`src/lease.c`,
`src/rfc2131.c`). Everything around it exists to move packets on
silicon hosts: sockets and interface binding (`src/network.c`,
48,093 B), the poll/event loop (`src/dnsmasq.c`, `src/poll.c`), and
wire-format protocol code (`src/rfc1035.c`, `src/forward.c`,
103,830 B). So this conversion ports the state model, once, in
**pure Python stdlib**: answers and leases land as payloads, a
landed index payload maps names/MACs/IPs to addresses, and lookups
resolve by address.

A note on the rhyme, stated honestly and not oversold: in stock
dnsmasq a DNS answer *is* a resolution — a name resolves to a
record. In the field build that is literal (the record is resolved
by its field address). That is a naming rhyme, not a claim that the
field layer is a DNS protocol implementation. No wire packets are
produced or parsed here.

What is ported:

- **DNS cache** (`DnsCache`) — `put` / `lookup` / `resolve_name` /
  `address_of`, case-insensitive names, per-qtype records, TTL
  carried in the record (TTL < 1 rejected).
- **DHCP leases** (`LeasePool`) — first-free allocation from a
  declared pool, idempotent re-allocation for an active MAC,
  renewal (counted), release as a new landed record with state
  `released` (no deletion, no null), lookup by MAC or IP, active
  count, pool-exhaustion error.
- **Waveform flags** — flag sets landed on the dynamic binary
  waveform (`land_waveform`) and decoded back.

## Replaced

| Stock piece (pristine clone) | Field replacement |
|---|---|
| `src/cache.c` in-RAM cache structs + hash table (P6) | Answers landed as payloads; a landed index payload holds name→address; resolution is one hash lookup |
| `src/lease.c` lease file + in-RAM lease list (P6) | Leases landed as payloads; lease index landed; persistence gate replaces the lease file |
| `src/network.c` / `src/dnsmasq.c` socket/interface binding and event loop (P1, P10) | Nothing to bind: dispatch by address across the 356 field units |
| Host/interface probing in `src/network.c`, `src/netlink.c` (P3) | Nothing to probe: the constitution is declared (356 units) in the shared field layer |

## Omitted by name (no silent skips)

- **The socket/event loop machinery** — `src/dnsmasq.c`,
  `src/poll.c`, `src/network.c`, `src/netlink.c`, `src/bpf.c`,
  `src/loop.c`, the whole packet receive/forward path incl.
  `src/forward.c` and `src/rfc1035.c` wire encode/decode. No
  packets exist in this build.
- **DNSSEC validation internals beyond naming** — `src/dnssec.c`
  (71,701 B) and `src/crypto.c` are named here and not ported; no
  validation is performed or claimed.
- **TFTP** — `src/tftp.c` (30,335 B), entire.
- **The dbus/ubus glue** — `src/dbus.c` (32,577 B), `src/ubus.c`
  (10,563 B), plus `src/ipset.c` / `src/nftset.c` /
  `src/conntrack.c` host-firewall glue.
- **DHCP wire protocol** — `src/rfc2131.c`, `src/rfc3315.c`,
  `src/dhcp.c`, `src/dhcp6.c`, `src/radv.c`, `src/slaac.c`,
  `src/auth.c`, `src/dump.c`, `src/helper.c` (the DHCP script
  helper): the lease *state* is ported, the wire exchanges are not.
- **Option/config parsing at stock scale** — `src/option.c`
  (172,966 B): the pool and TTL are constructor arguments here, not
  a parsed config file.

## What is NOT claimed

The field layer's addressing, dispatch, and persistence behaviour
run and are checked in this sandbox (see
`../reports/waves6-8/`). Payload residence in Chris's actual field,
and any run on his field computer or Field OS, are not establishable
here and are not claimed. This build does not interoperate with
stock dnsmasq: it speaks no DNS or DHCP wire protocol, binds no
socket, and cannot answer a real DNS query. Performance parity is
neither achieved nor claimed.
