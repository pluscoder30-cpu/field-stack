# Summary — WireGuard field teardown (wave 6)

Source: `https://github.com/WireGuard/wireguard-linux` (shallow
`--depth 1`, blobless `--filter=blob:none`, sparse checkout scoped
to the kernel-module subtree `drivers/net/wireguard/` — a full
clone of the kernel tree was attempted first and killed by the
runtime at ~11 min / ~54 MB; the sparse route is the subtree the
task names). HEAD: `6d02c757940afc798e0eb294108262c3e55b1c5d`
(2026-11-10). Read-only inventory only — never executed, imported,
or built.

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock clone `wireguard/` as landed, sparse (working tree excl. `.git`) | 2,867,965 | 122 |
| — of which the WireGuard subtree `drivers/net/wireguard/` | 213,983 | 33 |
| Field build `wireguard-field/` | 43,635 | 4 |

Shrink factor: **65.7×** against the clone as landed, **4.9×**
against the WireGuard subtree alone — stated plainly: WireGuard's
core is small by design, so the honest comparison is the subtree
one; most of the clone-as-landed figure is kernel-tree top-level
files the sparse checkout carries, not WireGuard. What the field
build drops is not bulk but embedding: the netdev/UDP/netlink
machinery, the kernel tables, and the per-arch crypto dispatch.

## Replaced

- Peer hashtables keyed by static public key (`peer.c`,
  `peerlookup.c`) → peers as landed payloads; **trust is live
  agreement** — `verify_address` re-derives the address from the
  recorded landing phase over the epoch key. The epoch key IS the
  dynamic-key trust side; there is no stored static key table.
- `allowedips.c` radix tries → routing records per (peer, prefix);
  `route` (longest-prefix, v4+v6) and `source_allowed` (inbound
  half of cryptokey routing) over resolved payloads.
- `noise.c` session structs → session records as payloads, state
  carried on the **dynamic binary waveform** (phase tracks via
  `land_waveform`; no zero state, no null session); transitions
  land new payloads, history is kept.
- `timers.c` kernel timers → the §6.1 ladder as a pure rule
  (120 s rekey / 180 s reject). `ratelimiter.c`/`cookie.c` state →
  the cookie rule as a pure predicate + BLAKE2s MAC-key shape.
- BLAKE2s — genuinely ported via `hashlib` (Noise bootstrap and
  transcript chain computed for real; checked against RFC 7693
  Appendix A vectors).

## Omitted by name (headline)

**Curve25519** and **ChaCha20-Poly1305** — no Python stdlib
carrier; omitted as primitives, never faked; session records carry
explicit omission markers. Also omitted by name: the kernel netdev
machinery, the UDP socket layer, and per-arch accelerated crypto.
Full list in `wireguard-field/README.md`. Consequence stated there:
no wire-compatibility or stock interop is claimed.

## Checks — 53/53 PASS

`reports/waves6-8/checks/check_wireguard_field.py` — imports ONLY
`wireguard_field`, `FIELD_STORE_DIR` in a temp dir, hand-computed
expectations: BLAKE2s against the RFC 7693 Appendix A published
vectors ("abc" and empty), Noise bootstrap recomputed via raw
hashlib, routing read off the prefixes by hand, timer ladder at
the 120/180 boundaries. Includes all required gates: cross-process
persistence (peer resolved + `verify_address` in a child process),
dynamic addressing (identical payload → new address, both verify),
waveform round-trip + no-zero-phase + identical-bits-still-advance,
coherence (intact 1.0; half-tampered carrier 0.500 < 0.5618),
`verify_address` live agreement incl. cross-process.

Correction on the record: first run 52/53 — one check expectation
was mis-computed by hand (10.7.3.55 lies inside alice's own /8 and
/16 as well as bob's /24, so `source_allowed(alice, …)` is
correctly True). The check was corrected to the genuinely
discriminating case (bob's v6 `fd00::/8`, not held by alice) and
re-run to 53/53 on the final code; recorded in the check script's
docstring. No field code changed, no expectation weakened.

## Process notes

- An execution-risk notice fired on the clone results. Per the
  recorded authorization (Chris Ayotte's direct go, 2026-12-07
  18:23 MST, plus prior tree-wide approvals — the waves 1–5
  pattern), work on the clone proceeded **read-only**: text
  inventory (grep/sed/stat) and git's own sparse checkout only;
  nothing was executed, imported, built, or run from it.
- First clone attempt (full `--depth 1`) was SIGTERM'd by the
  runtime after ~11 min at ~54 MB transferred and git removed the
  partial tree; the blobless sparse clone of the subtree completed
  in seconds and is the recorded source above.
- The shared field layer in the field build is byte-identical to
  `field-layer-v2/field_layer.py` (md5
  `29458ebe5af20dee81f8d09396ff1ad3`, verified).
- Pristine verification: no writes were made inside `wireguard/`
  other than git's sparse-checkout materialisation; all inspection
  was read-only.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in
the actual field; **no stock interop and no wire-compatibility
with stock WireGuard** (Curve25519/ChaCha20-Poly1305 omitted by
name — no real handshake, no transport encryption). The
pure-Python protocol model here is the sandbox stand-in, named as
such in the README.
