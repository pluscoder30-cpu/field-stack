# Summary — Linux Ethernet (net core + phylib) field teardown (wave 6)

Source: `https://github.com/torvalds/linux` (sparse shallow clone into `linux-eth/`, scope `net/core net/ethernet drivers/net/phy include/net`, read-only inventory only — never modified, executed, imported, or built).
HEAD: `36727e33dc6a7655d52370afb22696a0b418d70c`

## Before / after

| | Bytes | Files |
|---|---|---|
| Stock scope `linux-eth/` (working tree excl. `.git`) | 11,501,874 | 647 |
| Field build `ethernet-field/` | 30,513 | 4 |

Shrink factor: **376.9×** — stated plainly: most of that is apparatus not carried at all — the sk_buff buffer-chain machinery, DMA/page-pool tiers, ~84 per-chip PHY drivers, and the `include/net/` protocol-stack headers above L2 — plus the device/queue/link surface ported once, not the whole tree in smaller form.

## Ported / replaced

Devices (`register_device`/`NetDevice`), FIFO queues (`Queue`, `transmit`), frames as header+payload payloads with CRC-32 FCS (`land_frame`/`resolve_frame` — the sk_buff counterpart), and PHY link state with link/duplex on the dynamic binary waveform (`land_phy`/`resolve_phy`) — all over field layer v2 (verbatim, md5 `29458ebe5af20dee81f8d09396ff1ad3` verified). Full Replaced table: `ethernet-field/README.md`.

## Omitted by name (headline)

Per-vendor NIC drivers (none in scope); DMA/ring hardware machinery; the full protocol stack above L2 (TCP/IP is lwIP's item); ethtool ioctl ABI compat; XDP/BPF, GRO/GSO offloads, netpoll/sysfs/rtnetlink control plane; SFP/MDIO bus plumbing. Full list in the README.

## Checks — 19/19 PASS

`reports/waves6-8/checks/check_ethernet_field.py` — imports only `ethernet_field`, temp `FIELD_STORE_DIR`, hand-computed expectations (incl. CRC-32 check value 0xCBF43926 for `b"123456789"`). Covers device landing/dispatch, frame round-trip + FCS, queue FIFO + transmit, PHY waveform round-trip (up/full and down/half), dynamic addressing, `verify_address` live agreement, waveform no-zero/advance, coherence intact = 1.0 vs threshold 0.5618, and the cross-process persistence gate. First run 19/19 (a count-print bug in the check script itself was fixed to 19 and re-run 19/19; no FIELD-code changes, no weakened expectations).

## Process notes

An execution-risk notice fired on the clone result; per Chris Ayotte's direct go (2026-12-07 18:23 MST) and prior tree-wide approvals, work proceeded READ-ONLY on that recorded authorization, as waves 1–5 did — the pristine tree was only inventoried (listings, sizes, grep), never executed, imported, or built.

## Not claimed

No run on Chris's field computer/Field OS; no payload residence in the actual field; no stock interop (no real NIC/PHY/wire, no Linux ABI compatibility).
